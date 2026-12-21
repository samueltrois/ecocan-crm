"""Anmeldung, Abmeldung, eigener Benutzer, persönliche Token [R-01] [T-05] [T-08]."""

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import (
    angemeldeter_benutzer,
    anmelden,
    jetzt,
    sitzung_anlegen,
    token_anlegen,
    token_pruefen,
)
from app.config import einstellungen
from app.db import db_sitzung, kontext_setzen
from app.fehler import ApiFehler
from app.modelle import Benutzer, Zugangstoken
from app.rechte import Angemeldet, wirksame_rechte
from app.schemas import (
    AnmeldenAntwort,
    AnmeldenEingabe,
    BenutzerIch,
    Fehler,
    RollenvorlageKurz,
    TokenAntwort,
    TokenEingabe,
    TokenInfo,
)

router = APIRouter(prefix="/auth", tags=["Anmeldung"])
FEHLER_401 = {401: {"model": Fehler, "description": "nicht angemeldet"}}


def benutzer_ich(sitzung: Session, benutzer: Benutzer, rechte: list[str] | None = None) -> BenutzerIch:
    return BenutzerIch(
        id=benutzer.id,
        name=benutzer.name,
        kuerzel=benutzer.kuerzel,
        email=benutzer.email,
        rollenvorlage=RollenvorlageKurz(
            code=benutzer.rollenvorlage.code, bezeichnung=benutzer.rollenvorlage.bezeichnung
        ),
        rechte=sorted(rechte) if rechte is not None else wirksame_rechte(sitzung, benutzer.id),
    )


def _cookie_setzen(response: Response, wert: str) -> None:
    e = einstellungen()
    response.set_cookie(
        key=e.sitzung_cookie_name,
        value=wert,
        max_age=e.sitzung_stunden * 3600,
        httponly=True,
        samesite="lax",
        secure=e.sitzung_cookie_secure,
        path="/",
    )


@router.post(
    "/anmelden",
    response_model=AnmeldenAntwort,
    summary="Anmelden (setzt das Sitzungs-Cookie)",
    responses=FEHLER_401,
)
def post_anmelden(eingabe: AnmeldenEingabe, response: Response, sitzung: Session = Depends(db_sitzung)):
    """[R-01] Login mit Kürzel oder E-Mail und Passwort. Setzt das httpOnly-Cookie `ecocan_sitzung`."""
    benutzer = anmelden(sitzung, eingabe.login, eingabe.passwort)
    if benutzer is None:
        raise ApiFehler(401, "anmeldung_fehlgeschlagen", "Anmeldename oder Passwort ist falsch.")
    kontext_setzen(sitzung, benutzer.id, "web")
    _, klartext = sitzung_anlegen(sitzung, benutzer.id)
    sitzung.commit()
    _cookie_setzen(response, klartext)
    return AnmeldenAntwort(benutzer=benutzer_ich(sitzung, benutzer))


@router.post("/abmelden", status_code=status.HTTP_204_NO_CONTENT, summary="Abmelden (löscht das Cookie)")
def post_abmelden(request: Request, sitzung: Session = Depends(db_sitzung)):
    """[R-01] Widerruft die Sitzung serverseitig und löscht das Cookie. Auch ohne gültige Sitzung 204."""
    e = einstellungen()
    eintrag = token_pruefen(sitzung, request.cookies.get(e.sitzung_cookie_name), ("sitzung",))
    if eintrag is not None:
        eintrag.widerrufen_am = jetzt()
        sitzung.commit()
    antwort = Response(status_code=status.HTTP_204_NO_CONTENT)
    antwort.delete_cookie(e.sitzung_cookie_name, path="/", httponly=True, samesite="lax", secure=e.sitzung_cookie_secure)
    return antwort


@router.get("/ich", response_model=BenutzerIch, summary="Angemeldeter Benutzer mit Rechten", responses=FEHLER_401)
def get_ich(angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[R-01] Eigener Benutzer inkl. wirksamer Rechte."""
    return benutzer_ich(sitzung, angemeldet.benutzer, list(angemeldet.rechte))


@router.post(
    "/token",
    response_model=TokenAntwort,
    status_code=status.HTTP_201_CREATED,
    summary="Persönliches Token anlegen (API/MCP)",
    responses=FEHLER_401,
)
def post_token(
    eingabe: TokenEingabe,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[T-05] [T-08] Legt ein persönliches Token an. Gespeichert wird nur der Hash; der Klartext
    kommt einmalig in der Antwort. Nutzung: `Authorization: Bearer <token>`. Das Token hat die
    Rechte seines Inhabers."""
    eintrag, klartext = token_anlegen(
        sitzung,
        angemeldet.benutzer.id,
        eingabe.art,
        jetzt() + timedelta(days=eingabe.gueltig_tage),
        name=eingabe.name,
    )
    sitzung.commit()
    return TokenAntwort(id=eintrag.id, name=eintrag.name, art=eintrag.art, gueltig_bis=eintrag.gueltig_bis, token=klartext)


@router.get("/token", response_model=list[TokenInfo], summary="Eigene persönliche Token", responses=FEHLER_401)
def get_token(angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[T-05] Eigene API- und MCP-Token (ohne Klartext)."""
    return sitzung.scalars(
        select(Zugangstoken)
        .where(Zugangstoken.benutzer_id == angemeldet.benutzer.id, Zugangstoken.art.in_(("api", "mcp")))
        .order_by(Zugangstoken.id)
    ).all()


@router.delete(
    "/token/{token_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Eigenes Token widerrufen", responses=FEHLER_401
)
def delete_token(
    token_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)
):
    """[T-05] Widerruft ein eigenes Token."""
    eintrag = sitzung.get(Zugangstoken, token_id)
    if eintrag is None or eintrag.benutzer_id != angemeldet.benutzer.id or eintrag.art == "sitzung":
        raise ApiFehler(404, "nicht_gefunden", "Das Token wurde nicht gefunden.")
    if eintrag.widerrufen_am is None:
        eintrag.widerrufen_am = jetzt()
        sitzung.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

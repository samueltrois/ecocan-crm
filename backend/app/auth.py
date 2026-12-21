"""Anmeldung: Sitzungs-Cookie und persönliche Token [R-01] [T-05] [T-08].

* Browser: httpOnly-Cookie ecocan_sitzung (SameSite=Lax). Das Cookie enthält ein
  zufälliges Token; in zugangstoken (art = sitzung) steht nur dessen SHA-256-Hash.
* API/MCP: Authorization: Bearer <token>, zugangstoken art = api oder mcp.
* Jede Anfrage setzt app.benutzer_id und app.kanal für das Änderungsprotokoll [T-06].
"""

from datetime import UTC, datetime, timedelta

from fastapi import Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import einstellungen
from app.db import db_sitzung, kontext_setzen
from app.fehler import ApiFehler
from app.modelle import Benutzer, Zugangstoken
from app.rechte import Angemeldet, wirksame_rechte
from app.sicherheit import passwort_pruefen, token_erzeugen, token_hash

KANAL_JE_TOKENART = {"sitzung": "web", "api": "api", "mcp": "mcp"}


def jetzt() -> datetime:
    return datetime.now(UTC)


def nicht_angemeldet() -> ApiFehler:
    return ApiFehler(401, "nicht_angemeldet", "Bitte melden Sie sich an.")


def benutzer_zum_login(sitzung: Session, login: str) -> Benutzer | None:
    """Login = E-Mail (enthält @, ohne Groß-/Kleinschreibung) oder Kürzel (benutzer.kuerzel)."""
    login = (login or "").strip()
    if not login:
        return None
    if "@" in login:
        bedingung = func.lower(Benutzer.email) == login.lower()
    else:
        bedingung = Benutzer.kuerzel == login.upper()
    return sitzung.scalars(select(Benutzer).where(bedingung)).first()


def anmelden(sitzung: Session, login: str, passwort: str) -> Benutzer | None:
    benutzer = benutzer_zum_login(sitzung, login)
    ok = passwort_pruefen(benutzer.passwort_hash if benutzer else None, passwort)
    if not ok or benutzer is None or not benutzer.aktiv or not benutzer.passwort_hash:
        return None
    return benutzer


def token_anlegen(
    sitzung: Session, benutzer_id: int, art: str, gueltig_bis: datetime, name: str | None = None
) -> tuple[Zugangstoken, str]:
    klartext = token_erzeugen()
    eintrag = Zugangstoken(
        benutzer_id=benutzer_id, art=art, name=name, token_hash=token_hash(klartext), gueltig_bis=gueltig_bis
    )
    sitzung.add(eintrag)
    sitzung.flush()
    return eintrag, klartext


def sitzung_anlegen(sitzung: Session, benutzer_id: int) -> tuple[Zugangstoken, str]:
    dauer = timedelta(hours=einstellungen().sitzung_stunden)
    return token_anlegen(sitzung, benutzer_id, "sitzung", jetzt() + dauer, name="Browser-Sitzung")


def _token_aus_anfrage(request: Request) -> tuple[str | None, tuple[str, ...]]:
    kopf = request.headers.get("authorization", "")
    if kopf.lower().startswith("bearer "):
        return kopf[7:].strip() or None, ("api", "mcp")
    return request.cookies.get(einstellungen().sitzung_cookie_name), ("sitzung",)


def token_pruefen(sitzung: Session, klartext: str | None, arten: tuple[str, ...]) -> Zugangstoken | None:
    if not klartext:
        return None
    eintrag = sitzung.scalars(
        select(Zugangstoken).where(Zugangstoken.token_hash == token_hash(klartext))
    ).first()
    if (
        eintrag is None
        or eintrag.art not in arten
        or eintrag.widerrufen_am is not None
        or eintrag.gueltig_bis <= jetzt()
    ):
        return None
    return eintrag


# [T-08] [K-21] Über ein MCP-Token wird nur über Entwürfe geschrieben (Entscheidung des orchestrators):
# erlaubt sind lesende Aufrufe, Entwürfe/Sprachnotizen (inkl. Bestätigen) und der Widerruf eigener Token.
MCP_SCHREIBEN_ERLAUBT = ("/api/v1/entwuerfe", "/api/v1/sprachnotizen")
LESEND = ("GET", "HEAD", "OPTIONS")


def mcp_schreiben_pruefen(request: Request) -> None:
    pfad = request.url.path.rstrip("/")
    if request.method in LESEND:
        return
    if any(pfad == p or pfad.startswith(p + "/") for p in MCP_SCHREIBEN_ERLAUBT):
        return
    if request.method == "DELETE" and pfad.startswith("/api/v1/auth/token/"):
        return
    raise ApiFehler(
        403,
        "mcp_nur_ueber_entwurf",
        "Über MCP wird nur über einen Entwurf geschrieben, den der Nutzer bestätigt (POST /entwuerfe, /sprachnotizen).",
        {"kanal": "mcp"},
    )


def angemeldeter_benutzer(request: Request, sitzung: Session = Depends(db_sitzung)) -> Angemeldet:
    """FastAPI-Abhängigkeit: angemeldeter Benutzer oder 401 [R-01]."""
    if hasattr(request.state, "angemeldet"):
        return request.state.angemeldet
    klartext, arten = _token_aus_anfrage(request)
    eintrag = token_pruefen(sitzung, klartext, arten)
    if eintrag is None:
        raise nicht_angemeldet()
    benutzer = sitzung.get(Benutzer, eintrag.benutzer_id)
    if benutzer is None or not benutzer.aktiv:
        raise nicht_angemeldet()
    kanal = KANAL_JE_TOKENART[eintrag.art]
    if kanal == "mcp":
        mcp_schreiben_pruefen(request)
    kontext_setzen(sitzung, benutzer.id, kanal)  # [T-06]
    eintrag.zuletzt_genutzt_am = jetzt()  # zugangstoken hat keinen Protokoll-Trigger
    sitzung.commit()  # neue Transaktion setzt den Protokoll-Kontext erneut (after_begin)
    angemeldet = Angemeldet(
        benutzer=benutzer, rechte=set(wirksame_rechte(sitzung, benutzer.id)), kanal=kanal, token_id=eintrag.id
    )
    request.state.angemeldet = angemeldet
    return angemeldet

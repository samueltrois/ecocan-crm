"""Ausschreibungen je Projekt mit Abgabefrist und Erinnerung [P-12] [R-01] [R-02].

Schreiben mit projekt.bearbeiten (docs/architektur.md 11.9), Lesen und Schreiben nur für sichtbare
Projekte. Die Erinnerung erzeugt der Worker-Job „fristen“ (app/fristen_dienst.py).
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session
from sqlalchemy.types import Date

from app.auth import angemeldeter_benutzer
from app.config import einstellungen
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.fristen_dienst import stichtag_oder_heute
from app.modelle import Ausschreibung, Firma, Projekt
from app.rechte import RECHT_PROJEKT_BEARBEITEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import Seite
from app.schemas_personen import FirmaKurz
from app.schemas_projekte_b import AusschreibungAenderung, AusschreibungAusgabe, AusschreibungNeu, ProjektKurz
from app.sichtbarkeit import firma_ist_sichtbar, projekt_sichtbar

router = APIRouter(tags=["Ausschreibungen"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_SCHREIBEN = {
    **FEHLER,
    403: {"model": Fehler, "description": "projekt.bearbeiten fehlt"},
    404: {"model": Fehler, "description": "nicht vorhanden oder nicht sichtbar"},
    422: {"model": Fehler, "description": "projekt_unbekannt, firma_unbekannt, validierung"},
}
bearbeiten = recht_erforderlich(RECHT_PROJEKT_BEARBEITEN)


def _frist_datum(zeit: datetime):
    return zeit.astimezone(ZoneInfo(einstellungen().zeitzone)).date()


def _ausgeben(sitzung: Session, liste: list[Ausschreibung]) -> list[AusschreibungAusgabe]:
    if not liste:
        return []
    heute = stichtag_oder_heute(sitzung, None)
    projekte = {p.id: p for p in sitzung.scalars(select(Projekt).where(Projekt.id.in_({a.projekt_id for a in liste})))}
    fids = {a.ausschreibende_firma_id for a in liste if a.ausschreibende_firma_id}
    firmen = {f.id: f for f in sitzung.scalars(select(Firma).where(Firma.id.in_(fids)))} if fids else {}
    aus = []
    for a in liste:
        p = projekte[a.projekt_id]
        rest = (_frist_datum(a.abgabefrist) - heute).days
        aus.append(
            AusschreibungAusgabe(
                id=a.id,
                projekt=ProjektKurz(id=p.id, nummer=p.nummer, name=p.name),
                bezeichnung=a.bezeichnung,
                ausschreibende_firma=FirmaKurz(id=a.ausschreibende_firma_id, name=firmen[a.ausschreibende_firma_id].name)
                if a.ausschreibende_firma_id
                else None,
                abgabefrist=a.abgabefrist,
                erinnerung_tage_vorher=list(a.erinnerung_tage_vorher or []),
                abgegeben_am=a.abgegeben_am,
                notiz=a.notiz,
                tage_bis_frist=rest,
                status="abgegeben" if a.abgegeben_am else ("frist_abgelaufen" if rest < 0 else "offen"),
                erstellt_am=a.erstellt_am,
                geaendert_am=a.geaendert_am,
            )
        )
    return aus


def _holen(sitzung: Session, angemeldet: Angemeldet, aid: int) -> Ausschreibung:
    a = sitzung.scalars(select(Ausschreibung).where(Ausschreibung.id == aid, projekt_sichtbar(angemeldet, Ausschreibung.projekt_id))).first()
    if a is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Ausschreibung wurde nicht gefunden.", {"ausschreibung_id": aid})
    return a


def _stufen(werte: list[int] | None) -> list[int] | None:
    if werte is None:
        return None
    if len(set(werte)) != len(werte):
        raise ApiFehler(422, "validierung", "Jeder Vorlauf darf nur einmal vorkommen.", {"feld": "erinnerung_tage_vorher"})
    return sorted(werte, reverse=True)


def _firma_pruefen(sitzung: Session, angemeldet: Angemeldet, firma_id: int | None) -> None:
    if firma_id is not None and (sitzung.get(Firma, firma_id) is None or not firma_ist_sichtbar(sitzung, angemeldet, firma_id)):
        raise ApiFehler(422, "firma_unbekannt", "Diese Firma gibt es nicht.", {"feld": "ausschreibende_firma_id", "wert": firma_id})


@router.get("/ausschreibungen", response_model=Seite[AusschreibungAusgabe], summary="Ausschreibungen", responses=FEHLER)
def get_ausschreibungen(
    projekt_id: int | None = None,
    offen: bool | None = Query(default=None, description="true = noch nicht abgegeben, false = abgegeben"),
    frist_bis: datetime | None = Query(default=None, description="Abgabefrist bis (Datum oder Zeitpunkt)"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-12] [R-02] Sortiert nach Abgabefrist."""
    q = select(Ausschreibung).where(projekt_sichtbar(angemeldet, Ausschreibung.projekt_id))
    if projekt_id is not None:
        q = q.where(Ausschreibung.projekt_id == projekt_id)
    if offen is not None:
        q = q.where(Ausschreibung.abgegeben_am.is_(None) if offen else Ausschreibung.abgegeben_am.is_not(None))
    if frist_bis is not None:
        q = q.where(cast(Ausschreibung.abgabefrist, Date) <= frist_bis.date())
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    zeilen = sitzung.scalars(q.order_by(Ausschreibung.abgabefrist, Ausschreibung.id).offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[AusschreibungAusgabe](eintraege=_ausgeben(sitzung, list(zeilen)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get("/ausschreibungen/{ausschreibung_id}", response_model=AusschreibungAusgabe, summary="Eine Ausschreibung", responses={**FEHLER, 404: {"model": Fehler}})
def get_ausschreibung(ausschreibung_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    return _ausgeben(sitzung, [_holen(sitzung, angemeldet, ausschreibung_id)])[0]


@router.post("/ausschreibungen", response_model=AusschreibungAusgabe, status_code=status.HTTP_201_CREATED, summary="Ausschreibung anlegen", responses=FEHLER_SCHREIBEN)
def post_ausschreibung(eingabe: AusschreibungNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[P-12] Abgabefrist und Erinnerung n Tage vorher (Standard 7 und 2)."""
    if sitzung.scalar(select(Projekt.id).where(Projekt.id == eingabe.projekt_id, projekt_sichtbar(angemeldet, Projekt.id))) is None:
        raise ApiFehler(422, "projekt_unbekannt", "Dieses Projekt gibt es nicht.", {"feld": "projekt_id", "wert": eingabe.projekt_id})
    _firma_pruefen(sitzung, angemeldet, eingabe.ausschreibende_firma_id)
    bezeichnung = eingabe.bezeichnung.strip()
    if not bezeichnung:
        raise ApiFehler(422, "validierung", "Die Bezeichnung darf nicht leer sein.", {"feld": "bezeichnung"})
    a = Ausschreibung(
        projekt_id=eingabe.projekt_id,
        bezeichnung=bezeichnung,
        ausschreibende_firma_id=eingabe.ausschreibende_firma_id,
        abgabefrist=eingabe.abgabefrist,
        erinnerung_tage_vorher=_stufen(eingabe.erinnerung_tage_vorher),
        notiz=(eingabe.notiz or "").strip() or None,
    )
    sitzung.add(a)
    sitzung.commit()
    sitzung.refresh(a)
    return _ausgeben(sitzung, [a])[0]


@router.patch("/ausschreibungen/{ausschreibung_id}", response_model=AusschreibungAusgabe, summary="Ausschreibung ändern oder als abgegeben markieren", responses=FEHLER_SCHREIBEN)
def patch_ausschreibung(
    ausschreibung_id: int, eingabe: AusschreibungAenderung, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)
):
    """[P-12] Nur gesendete Felder; abgegeben_am setzen beendet die Erinnerungen."""
    a = _holen(sitzung, angemeldet, ausschreibung_id)
    daten = eingabe.model_dump(exclude_unset=True)
    for feld in ("bezeichnung", "abgabefrist", "erinnerung_tage_vorher"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": feld})
    if "bezeichnung" in daten:
        daten["bezeichnung"] = daten["bezeichnung"].strip()
        if not daten["bezeichnung"]:
            raise ApiFehler(422, "validierung", "Die Bezeichnung darf nicht leer sein.", {"feld": "bezeichnung"})
    if "erinnerung_tage_vorher" in daten:
        daten["erinnerung_tage_vorher"] = _stufen(daten["erinnerung_tage_vorher"])
    if "notiz" in daten:
        daten["notiz"] = (daten["notiz"] or "").strip() or None
    if daten.get("ausschreibende_firma_id") not in (None, a.ausschreibende_firma_id):
        _firma_pruefen(sitzung, angemeldet, daten["ausschreibende_firma_id"])
    for feld, wert in daten.items():
        if getattr(a, feld) != wert:
            setattr(a, feld, wert)
    sitzung.commit()
    sitzung.refresh(a)
    return _ausgeben(sitzung, [a])[0]


@router.delete(
    "/ausschreibungen/{ausschreibung_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Ausschreibung löschen",
    responses={k: v for k, v in FEHLER_SCHREIBEN.items() if k != 422},
)
def delete_ausschreibung(ausschreibung_id: int, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[P-12] Löscht die Ausschreibung (Fehleingabe). Das Änderungsprotokoll behält sie (T-06); weitere
    Fristerinnerungen entfallen."""
    sitzung.delete(_holen(sitzung, angemeldet, ausschreibung_id))
    sitzung.commit()

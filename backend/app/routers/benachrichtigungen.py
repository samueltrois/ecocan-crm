"""Benachrichtigungen der angemeldeten Person lesen und als gelesen markieren [K-04] [K-21] [K-20] [P-08].

Jede Person sieht nur ihre eigenen Benachrichtigungen (fremde: 404). Erzeugt werden sie von der
API (z. B. Freigaben, Website-Anfragen) und vom Worker (Erinnerungen).
"""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Benachrichtigung
from app.rechte import Angemeldet
from app.schemas import Fehler
from app.schemas_firmen import Seite

router = APIRouter(tags=["Benachrichtigungen"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}


class BenachrichtigungAusgabe(BaseModel):
    id: int
    art: str
    titel: str
    text: str | None
    bezug_tabelle: str | None
    bezug_id: int | None
    projekt_id: int | None = None  # [P-12] [P-15] [P-17] [P-18] Projekt zum Bezug, zum Verlinken (abgeleitet)
    erstellt_am: datetime
    gelesen_am: datetime | None


class BenachrichtigungAnzahl(BaseModel):
    ungelesen: int


class AlleGelesen(BaseModel):
    markiert: int


# Bezugstabelle -> SQL, das die Projekt-ID liefert (nichts gespeichert, nur abgeleitet)
PROJEKT_ZUM_BEZUG = {
    "projekt": "SELECT id, id FROM projekt WHERE id = ANY(:ids)",
    "ausschreibung": "SELECT id, projekt_id FROM ausschreibung WHERE id = ANY(:ids)",
    "foerderung": "SELECT id, projekt_id FROM foerderung WHERE id = ANY(:ids)",
    # [P-18] wirksames Projekt: eigenes oder (mit Lieferung) das der Lieferung (13.9)
    "reklamation": "SELECT r.id, coalesce(r.projekt_id, l.projekt_id, b.projekt_id) FROM reklamation r "
                   "LEFT JOIN lieferung l ON l.id = r.lieferung_id LEFT JOIN bestellung b ON b.id = l.bestellung_id WHERE r.id = ANY(:ids)",
    "aufgabe": "SELECT id, projekt_id FROM aufgabe WHERE id = ANY(:ids)",
    "angebot": "SELECT id, projekt_id FROM angebot WHERE id = ANY(:ids)",   # [A-08] „Projekt auf Auftrag setzen“
    "lieferung": "SELECT l.id, coalesce(l.projekt_id, b.projekt_id) FROM lieferung l JOIN bestellung b ON b.id = l.bestellung_id WHERE l.id = ANY(:ids)",
}


def _projekte(sitzung: Session, liste: list[Benachrichtigung]) -> dict[tuple[str, int], int | None]:
    aus: dict[tuple[str, int], int | None] = {}
    for tabelle, sql in PROJEKT_ZUM_BEZUG.items():
        ids = [b.bezug_id for b in liste if b.bezug_tabelle == tabelle and b.bezug_id]
        if ids:
            for bid, pid in sitzung.execute(text(sql), {"ids": ids}):
                aus[(tabelle, bid)] = pid
    return aus


def _aus_liste(sitzung: Session, liste: list[Benachrichtigung]) -> list[BenachrichtigungAusgabe]:
    projekte = _projekte(sitzung, liste)
    return [
        BenachrichtigungAusgabe(
            id=b.id, art=b.art, titel=b.titel, text=b.text, bezug_tabelle=b.bezug_tabelle, bezug_id=b.bezug_id,
            projekt_id=projekte.get((b.bezug_tabelle, b.bezug_id)), erstellt_am=b.erstellt_am, gelesen_am=b.gelesen_am,
        )
        for b in liste
    ]


def _aus(b: Benachrichtigung, sitzung: Session | None = None) -> BenachrichtigungAusgabe:
    return _aus_liste(sitzung, [b])[0]


@router.get("/benachrichtigungen", response_model=Seite[BenachrichtigungAusgabe], summary="Eigene Benachrichtigungen", responses=FEHLER)
def get_benachrichtigungen(
    filter_: Literal["alle", "ungelesen", "gelesen"] = Query(default="alle", alias="filter"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """Neueste zuerst. `filter=ungelesen` nur ungelesene."""
    q = select(Benachrichtigung).where(Benachrichtigung.benutzer_id == angemeldet.benutzer.id)
    if filter_ == "ungelesen":
        q = q.where(Benachrichtigung.gelesen_am.is_(None))
    elif filter_ == "gelesen":
        q = q.where(Benachrichtigung.gelesen_am.is_not(None))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    zeilen = sitzung.scalars(
        q.order_by(Benachrichtigung.erstellt_am.desc(), Benachrichtigung.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite)
    )
    return Seite[BenachrichtigungAusgabe](eintraege=_aus_liste(sitzung, list(zeilen)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get("/benachrichtigungen/anzahl", response_model=BenachrichtigungAnzahl, summary="Anzahl ungelesener Benachrichtigungen", responses=FEHLER)
def get_anzahl(angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """Für das Glockensymbol in der Kopfzeile."""
    n = sitzung.scalar(
        select(func.count()).select_from(Benachrichtigung).where(
            Benachrichtigung.benutzer_id == angemeldet.benutzer.id, Benachrichtigung.gelesen_am.is_(None)
        )
    )
    return BenachrichtigungAnzahl(ungelesen=n or 0)


@router.post("/benachrichtigungen/alle-gelesen", response_model=AlleGelesen, summary="Alle eigenen als gelesen markieren", responses=FEHLER)
def post_alle_gelesen(angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    ergebnis = sitzung.execute(
        update(Benachrichtigung)
        .where(Benachrichtigung.benutzer_id == angemeldet.benutzer.id, Benachrichtigung.gelesen_am.is_(None))
        .values(gelesen_am=datetime.now(UTC))
    )
    sitzung.commit()
    return AlleGelesen(markiert=ergebnis.rowcount or 0)


@router.post(
    "/benachrichtigungen/{benachrichtigung_id}/gelesen",
    response_model=BenachrichtigungAusgabe,
    summary="Als gelesen markieren",
    responses={**FEHLER, 404: {"model": Fehler}},
)
def post_gelesen(
    benachrichtigung_id: int,
    ungelesen: bool = Query(default=False, description="true = wieder als ungelesen markieren"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """Nur eigene Benachrichtigungen (fremde: 404). Wiederholtes Markieren ändert den Zeitpunkt nicht."""
    b = sitzung.scalars(
        select(Benachrichtigung).where(
            Benachrichtigung.id == benachrichtigung_id, Benachrichtigung.benutzer_id == angemeldet.benutzer.id
        )
    ).first()
    if b is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Benachrichtigung wurde nicht gefunden.", {"benachrichtigung_id": benachrichtigung_id})
    if ungelesen:
        b.gelesen_am = None
    elif b.gelesen_am is None:
        b.gelesen_am = datetime.now(UTC)
    sitzung.commit()
    sitzung.refresh(b)
    return _aus(b, sitzung)

"""Ansicht „Heute anrufen“ [K-09] [K-08] [R-02].

Fällige Firmen (aktiv, naechster_kontakt <= heute) aus der Sicht v_heute_anrufen, sortiert nach
der Sortierung des Kundenstatus (Angebote zuerst), dann nach Datum (älteste Fälligkeit zuerst).
"""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import BigInteger, Column, Date, Integer, MetaData, Table, Text, func, select
from sqlalchemy.orm import Session, aliased

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.modelle import Auswahlwert, Firma
from app.rechte import Angemeldet
from app.schemas import Fehler
from app.schemas_firmen import Seite, WertKurz
from app.schemas_personen import HeuteAnrufenEintrag
from app.sichtbarkeit import firma_sichtbar

router = APIRouter(tags=["Heute anrufen"])

v_heute = Table(
    "v_heute_anrufen",
    MetaData(),
    Column("firma_id", BigInteger, primary_key=True),
    Column("name", Text),
    Column("naechster_kontakt", Date),
    Column("betreuer_id", BigInteger),
    Column("telefon", Text),
    Column("status_code", Text),
    Column("status", Text),
    Column("status_sortierung", Integer),
    Column("klassifizierung", Text),
)


def _faellig_bis(bis: date):
    """Wie v_heute_anrufen, aber mit naechster_kontakt <= bis statt <= heute."""
    status_w, klass_w = aliased(Auswahlwert), aliased(Auswahlwert)
    return (
        select(
            Firma.id.label("firma_id"),
            Firma.name,
            Firma.naechster_kontakt,
            Firma.betreuer_id,
            Firma.telefon,
            status_w.code.label("status_code"),
            status_w.bezeichnung.label("status"),
            status_w.sortierung.label("status_sortierung"),
            klass_w.code.label("klassifizierung"),
            klass_w.bezeichnung.label("klassifizierung_bezeichnung"),
        )
        .join(status_w, status_w.id == Firma.status_id)
        .outerjoin(klass_w, klass_w.id == Firma.klassifizierung_id)
        .where(Firma.aktiv, Firma.naechster_kontakt <= bis)
        .subquery("faellig")
    )


@router.get(
    "/heute-anrufen",
    response_model=Seite[HeuteAnrufenEintrag],
    summary="Heute anrufen: fällige Firmen",
    responses={401: {"model": Fehler}},
)
def get_heute_anrufen(
    benutzer: int | None = Query(default=None, description="nur Firmen dieses Betreuers (benutzer.id); leer = alle sichtbaren"),
    bis: date | None = Query(default=None, description="[T-08] fällig bis zu diesem Datum (Standard heute), z. B. für MCP faellige_kunden"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=100, ge=1, le=500),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-09] Fällig = aktiv und nächster Kontakt heute oder früher (Datum der Datenbank).
    Sortierung: Status (Angebot, Chance, Interesse, Kontakt halten, derzeit kein Bedarf), dann
    nächster Kontakt aufsteigend, dann Name. [R-02] nur sichtbare Firmen."""
    if bis is None:
        k = aliased(Auswahlwert)
        quelle = (
            select(v_heute, k.bezeichnung.label("klassifizierung_bezeichnung"))
            .outerjoin(k, (k.liste == "klassifizierung") & (k.code == v_heute.c.klassifizierung))
            .subquery("heute")
        )
    else:
        quelle = _faellig_bis(bis)
    q = select(quelle, func.current_date().label("heute")).where(firma_sichtbar(angemeldet, quelle.c.firma_id))
    if benutzer is not None:
        q = q.where(quelle.c.betreuer_id == benutzer)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    zeilen = sitzung.execute(
        q.order_by(quelle.c.status_sortierung, quelle.c.naechster_kontakt, quelle.c.name, quelle.c.firma_id)
        .offset((seite - 1) * pro_seite)
        .limit(pro_seite)
    ).all()
    eintraege = []
    for z in zeilen:
        heute: date = z.heute  # ueberfaellig_tage < 0: erst in Zukunft fällig (nur mit `bis`)
        eintraege.append(
            HeuteAnrufenEintrag(
                firma_id=z.firma_id,
                name=z.name,
                naechster_kontakt=z.naechster_kontakt,
                ueberfaellig_tage=(heute - z.naechster_kontakt).days,
                status=WertKurz(code=z.status_code, bezeichnung=z.status),
                status_sortierung=z.status_sortierung,
                klassifizierung=WertKurz(code=z.klassifizierung, bezeichnung=z.klassifizierung_bezeichnung) if z.klassifizierung else None,
                klassifizierung_code=z.klassifizierung,
                telefon=z.telefon,
                betreuer_id=z.betreuer_id,
            )
        )
    return Seite[HeuteAnrufenEintrag](eintraege=eintraege, gesamt=gesamt, seite=seite, pro_seite=pro_seite)

"""Auswahllisten lesen [R-03] [T-04] [K-01] [K-08] [K-11] [K-12].

Die Oberfläche braucht die Werte für Firmentyp, Kundenstatus, A/B/C, Lead-Quelle usw.
Neue Werte anlegen (POST /auswahllisten/{code}/werte, Recht felder.verwalten) folgt mit R-03.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.modelle import Auswahlliste, Auswahlwert
from app.rechte import Angemeldet
from app.schemas import Fehler
from app.schemas_firmen import AuswahllisteAusgabe, AuswahlwertAusgabe

router = APIRouter(tags=["Auswahllisten"])


@router.get(
    "/auswahllisten",
    response_model=list[AuswahllisteAusgabe],
    summary="Alle Auswahllisten mit Werten",
    responses={401: {"model": Fehler}},
)
def get_auswahllisten(
    nur_aktive: bool = Query(default=True, description="inaktive Werte ausblenden"),
    _: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-03] [T-04] Listen (code, bezeichnung) mit Werten, sortiert nach `sortierung`.
    `uebersetzungen` enthält weitere Sprachen, z. B. {"it": "..."}."""
    q = select(Auswahlwert).order_by(Auswahlwert.liste, Auswahlwert.sortierung, Auswahlwert.code)
    if nur_aktive:
        q = q.where(Auswahlwert.aktiv.is_(True))
    werte: dict[str, list[AuswahlwertAusgabe]] = {}
    for w in sitzung.scalars(q):
        werte.setdefault(w.liste, []).append(
            AuswahlwertAusgabe(
                id=w.id,
                code=w.code,
                bezeichnung=w.bezeichnung,
                uebersetzungen=w.uebersetzungen or {},
                sortierung=w.sortierung,
                aktiv=w.aktiv,
                system=w.system,
                merkmale=w.merkmale or {},
            )
        )
    return [
        AuswahllisteAusgabe(
            code=l.code, bezeichnung=l.bezeichnung, erweiterbar=l.erweiterbar, system=l.system, werte=werte.get(l.code, [])
        )
        for l in sitzung.scalars(select(Auswahlliste).order_by(Auswahlliste.code))
    ]

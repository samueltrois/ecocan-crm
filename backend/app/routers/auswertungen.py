"""Auswertungen: Ist-Soll und Umsatz/Marge (Konzernumsatz) [W-01] [W-02] [K-06] [R-02] (Vertrag W0, W3, W4; §15).

* Rechte: auswertung.alle = alles; nur auswertung.eigene = eigene Verkäufer-Zeile bzw. eigene Anteile; sonst 403.
* Alle Query-Parameter sind optional. Basisfilter R-02 in der SQL-Abfrage (app.auswertung_dienst).
* Ohne preise.ek_sehen fehlen die EK-/Margenschlüssel ganz (response_model_exclude_unset).
"""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import auswertung_dienst as ad
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fristen_dienst import stichtag_oder_heute
from app.rechte import Angemeldet
from app.schemas import Fehler
from app.schemas_auswertungen import IstSoll, UmsatzMarge

router = APIRouter(tags=["Auswertungen"])
FEHLER = {
    401: {"model": Fehler, "description": "nicht angemeldet"},
    403: {"model": Fehler, "description": "keine_berechtigung (auswertung.alle / auswertung.eigene), ek_recht_noetig"},
    422: {"model": Fehler, "description": "validierung, benutzer_unbekannt, team_unbekannt"},
}
DATUM_MIN, DATUM_MAX = date(2000, 1, 1), date(2099, 12, 31)


@router.get("/auswertungen/ist-soll", response_model=IstSoll, response_model_exclude_unset=True, summary="Ist-Soll je Monat und Geschäftsjahr",
            responses=FEHLER)
def get_ist_soll(
    gj: int | None = Query(default=None, ge=2000, le=2098, description="Geschäftsjahr (Startjahr); Standard laufendes"),
    ebene: Literal["gesamt", "team", "verkaeufer"] | None = Query(default=None, description="Standard: gesamt (alle) bzw. verkaeufer (eigene)"),
    benutzer_id: int | None = Query(default=None, description="ein Verkäufer (setzt ebene=verkaeufer)"),
    team_id: int | None = Query(default=None, description="ein Team (setzt ebene=team)"),
    vergleich: Literal["zeitraum", "ganzes_jahr"] | None = Query(default=None, description="Standard: zeitraum im laufenden GJ, sonst ganzes_jahr"),
    stichtag: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX, description="Stichtag (Standard heute)"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[W-01] Soll, Ist (nach einstellung.auswertung_ist_basis, beide Größen), Vorjahr, Erreichung; Monatsreihe Juli–Juni."""
    return ad.ist_soll(sitzung, angemeldet, gj=gj, ebene=ebene, benutzer_id=benutzer_id, team_id=team_id, vergleich=vergleich,
                       stichtag=stichtag_oder_heute(sitzung, stichtag))


@router.get("/auswertungen/umsatz-marge", response_model=UmsatzMarge, response_model_exclude_unset=True,
            summary="Umsatz und Marge je Verkäufer, Team, Kunde, Konzern, Lieferant oder Monat", responses=FEHLER)
def get_umsatz_marge(
    gruppe: Literal["verkaeufer", "team", "kunde", "konzern", "lieferant", "monat"] = Query(default="verkaeufer"),
    gj: int | None = Query(default=None, ge=2000, le=2098),
    von: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    bis: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    benutzer_id: int | None = Query(default=None),
    team_id: int | None = Query(default=None),
    kunde_id: int | None = Query(default=None),
    konzern_id: int | None = Query(default=None, description="[K-06] nur Kunden dieses Konzerns"),
    lieferant_id: int | None = Query(default=None),
    sortierung: str | None = Query(default=None, description="ist (Standard absteigend), name, auftragseingang, umsatz_rechnung, "
                                   "mit EK-Recht marge_bestellung_eur, marge_rechnung_eur; Präfix - = absteigend"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    stichtag: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[W-02] [K-06] Beide Größen je Zeile, mit EK-Recht beide Margen; Sonderzeilen am Ende; Σ Zeilen = summe."""
    f = ad.Filter(benutzer_id=benutzer_id, team_id=team_id, kunde_id=kunde_id, konzern_id=konzern_id, lieferant_id=lieferant_id)
    return ad.umsatz_marge(sitzung, angemeldet, gruppe=gruppe, gj=gj, von=von, bis=bis, f=f, sortierung=sortierung, seite=seite,
                           pro_seite=pro_seite, stichtag=stichtag_oder_heute(sitzung, stichtag))

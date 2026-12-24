"""Auswertungen: Ist-Soll, Umsatz/Marge (Konzernumsatz), Forecast, Pipeline, Lead-Quellen, Verlust [W-01] [W-02] [W-03] [W-04]
[K-06] [R-02] (Vertrag W0, W3 bis W7; §15).

* Rechte: auswertung.alle = alles; nur auswertung.eigene = eigene Verkäufer-Zeile bzw. eigene Anteile; sonst 403.
* Alle Query-Parameter sind optional. Basisfilter R-02 in der SQL-Abfrage (app.auswertung_dienst).
* Ohne preise.ek_sehen fehlen die EK-/Margenschlüssel ganz (response_model_exclude_unset).
* `format=csv|xlsx` liefert dieselben Zeilen als Datei (app.auswertung_export). Die Pipeline-Ampel steht in routers/wiedervorlagen.
"""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import auswertung_dienst as ad
from app import auswertung_projekte as ap
from app.auswertung_export import datei
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fristen_dienst import stichtag_oder_heute
from app.rechte import Angemeldet
from app.schemas import Fehler
from app.schemas_auswertungen import Forecast, IstSoll, LeadQuellen, Pipeline, UmsatzMarge, Verlust

router = APIRouter(tags=["Auswertungen"])
FEHLER = {
    401: {"model": Fehler, "description": "nicht angemeldet"},
    403: {"model": Fehler, "description": "keine_berechtigung (auswertung.alle / auswertung.eigene), ek_recht_noetig"},
    422: {"model": Fehler, "description": "validierung, benutzer_unbekannt, team_unbekannt, zu_viele_zeilen (Export)"},
}
MIT_DATEI = {**FEHLER, 200: {"description": "JSON oder Datei (format=csv|xlsx)", "content": {
    "text/csv": {}, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}}}}
Format = Literal["json", "csv", "xlsx"]
FORMAT = Query(default="json", description="json oder Datei: csv (Semikolon, Dezimalkomma, UTF-8 mit BOM), xlsx")
DATUM_MIN, DATUM_MAX = date(2000, 1, 1), date(2099, 12, 31)


@router.get("/auswertungen/ist-soll", response_model=IstSoll, response_model_exclude_unset=True, summary="Ist-Soll je Monat und Geschäftsjahr",
            responses=MIT_DATEI)
def get_ist_soll(
    gj: int | None = Query(default=None, ge=2000, le=2098, description="Geschäftsjahr (Startjahr); Standard laufendes"),
    ebene: Literal["gesamt", "team", "verkaeufer"] | None = Query(default=None, description="Standard: gesamt (alle) bzw. verkaeufer (eigene)"),
    benutzer_id: int | None = Query(default=None, description="ein Verkäufer (setzt ebene=verkaeufer)"),
    team_id: int | None = Query(default=None, description="ein Team (setzt ebene=team)"),
    vergleich: Literal["zeitraum", "ganzes_jahr"] | None = Query(default=None, description="Standard: zeitraum im laufenden GJ, sonst ganzes_jahr"),
    stichtag: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX, description="Stichtag (Standard heute)"),
    format: Format = FORMAT,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[W-01] Soll, Ist (nach einstellung.auswertung_ist_basis, beide Größen), Vorjahr, Erreichung; Monatsreihe Juli–Juni."""
    d = ad.ist_soll(sitzung, angemeldet, gj=gj, ebene=ebene, benutzer_id=benutzer_id, team_id=team_id, vergleich=vergleich,
                    stichtag=stichtag_oder_heute(sitzung, stichtag))
    return d if format == "json" else datei("ist-soll", d, format)


@router.get("/auswertungen/umsatz-marge", response_model=UmsatzMarge, response_model_exclude_unset=True,
            summary="Umsatz und Marge je Verkäufer, Team, Kunde, Konzern, Lieferant oder Monat", responses=MIT_DATEI)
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
    format: Format = FORMAT,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[W-02] [K-06] Beide Größen je Zeile, mit EK-Recht beide Margen; Sonderzeilen am Ende; Σ Zeilen = summe."""
    f = ad.Filter(benutzer_id=benutzer_id, team_id=team_id, kunde_id=kunde_id, konzern_id=konzern_id, lieferant_id=lieferant_id)
    d = ad.umsatz_marge(sitzung, angemeldet, gruppe=gruppe, gj=gj, von=von, bis=bis, f=f, sortierung=sortierung, seite=seite,
                        pro_seite=pro_seite if format == "json" else None, stichtag=stichtag_oder_heute(sitzung, stichtag))
    return d if format == "json" else datei("umsatz-marge", d, format)


@router.get("/auswertungen/forecast", response_model=Forecast, response_model_exclude_unset=True,
            summary="Forecast je Monat, Verkäufer, Team oder gesamt", responses=MIT_DATEI)
def get_forecast(
    gruppe: Literal["monat", "verkaeufer", "team", "gesamt"] = Query(default="monat"),
    von: str | None = Query(default=None, description="JJJJ-MM; bei gruppe=monat Standard laufender Monat"),
    bis: str | None = Query(default=None, description="JJJJ-MM; bei gruppe=monat Standard von + 11 Monate (höchstens 120 Monate)"),
    umfang: Literal["pipeline", "offen"] = Query(default="pipeline", description="pipeline = Anfrage bis Verhandlung, offen = mit Auftrag/Lieferung"),
    benutzer_id: int | None = Query(default=None, description="Verantwortlicher"),
    team_id: int | None = Query(default=None),
    stichtag: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    format: Format = FORMAT,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[W-03] [P-06] Planwerte der sichtbaren Projekte nach Vergabemonat; Σ zeilen = summe (Sonderzeilen ueberfaellig, spaeter, ohne_monat)."""
    d = ap.forecast(sitzung, angemeldet, gruppe=gruppe, von=von, bis=bis, umfang=umfang, benutzer_id=benutzer_id, team_id=team_id,
                    stichtag=stichtag_oder_heute(sitzung, stichtag))
    return d if format == "json" else datei("forecast", d, format)


@router.get("/auswertungen/pipeline", response_model=Pipeline, response_model_exclude_unset=True, summary="Pipeline je Phase", responses=FEHLER)
def get_pipeline(
    benutzer_id: int | None = Query(default=None, description="Verantwortlicher"),
    team_id: int | None = Query(default=None),
    stichtag: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[W-03] [P-09] Je offener Phase Anzahl, Budget, Planwerte und überfällige Wiedervorlagen; nur sichtbare Projekte."""
    return ap.pipeline(sitzung, angemeldet, benutzer_id=benutzer_id, team_id=team_id, stichtag=stichtag_oder_heute(sitzung, stichtag))


@router.get("/auswertungen/lead-quellen", response_model=LeadQuellen, response_model_exclude_unset=True, summary="Auswertung der Lead-Quellen",
            responses=MIT_DATEI)
def get_lead_quellen(
    gj: int | None = Query(default=None, ge=2000, le=2098),
    von: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    bis: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    stichtag: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    format: Format = FORMAT,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[W-04] [K-12] Leads, neue Firmen, Projekte (Kohorte) und Umsatz je Quelle; nur mit auswertung.alle."""
    d = ap.lead_quellen(sitzung, angemeldet, gj=gj, von=von, bis=bis, stichtag=stichtag_oder_heute(sitzung, stichtag))
    return d if format == "json" else datei("lead-quellen", d, format)


@router.get("/auswertungen/verlustgruende", response_model=Verlust, response_model_exclude_unset=True, summary="Auswertung der Verlustgründe",
            responses=MIT_DATEI)
def get_verlustgruende(
    gj: int | None = Query(default=None, ge=2000, le=2098),
    von: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    bis: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    benutzer_id: int | None = Query(default=None, description="Verantwortlicher"),
    stichtag: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX),
    format: Format = FORMAT,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[W-04] [P-07] Verlorene Projekte (phase_seit im Zeitraum) je Grund und Mitbewerber; nur mit auswertung.alle."""
    d = ap.verlust(sitzung, angemeldet, gj=gj, von=von, bis=bis, benutzer_id=benutzer_id, stichtag=stichtag_oder_heute(sitzung, stichtag))
    return d if format == "json" else datei("verlustgruende", d, format)

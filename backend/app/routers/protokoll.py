"""Änderungsprotokoll lesen: GET /protokoll [T-06] [R-01] [R-02] (docs/architektur.md 14.6, Vertrag Block R, R5).

* Nur mit protokoll.lesen (Startwert GF).
* Gesamtliste (ohne objekt): zusätzlich firma.lesen_alle, sonst 403.
* Reiter „Änderungen“ (objekt + objekt_id): Datensatz muss wie bei seinem GET sichtbar sein, sonst 404. Ein gelöschter
  Datensatz lässt sich nicht mehr auf Sichtbarkeit prüfen: sein Verlauf erscheint nur mit firma.lesen_alle.
* Einträge zu benutzer, benutzer_recht, rollenvorlage_recht, benutzer_verbindung, recht nur mit benutzer.verwalten.
* GET /protokoll/tabellen: protokollierte Tabellen für den Filter (aus den Triggern).
* Ohne preise.ek_sehen: EK-Felder je Tabelle entfernt, aufschlagsfaktor/projekt_faktor/Lieferantenrechnungen ganz weg.
Kein MCP-Werkzeug (14.6).
"""

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Benutzer
from app.protokoll import KANAELE, OBJEKT_TABELLEN, geaenderte_felder, protokoll_abfrage, protokollierte_tabellen
from app.rechte import RECHT_BENUTZER_VERWALTEN, RECHT_FIRMA_LESEN_ALLE, RECHT_PREISE_EK_SEHEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import BenutzerKurz, Seite
from app.sichtbarkeit import firma_holen, person_holen, projekt_pruefen, sieht_alle

router = APIRouter(tags=["Änderungsprotokoll"])
RECHT_PROTOKOLL_LESEN = "protokoll.lesen"
lesen = recht_erforderlich(RECHT_PROTOKOLL_LESEN)

Objekt = Literal["firma", "person", "projekt", "angebot", "bestellung", "lead"]
Kanal = Literal["web", "api", "mcp", "job", "import", "integration", "abmeldung", "kunde", "ohne"]
assert set(Kanal.__args__) == set(KANAELE) | {"ohne"}  # noqa: S101 – Liste der Kanäle an einer Stelle pflegen
assert set(Objekt.__args__) == set(OBJEKT_TABELLEN)  # noqa: S101

# Feste Abfragen je Objekt (kein Tabellenname aus der Eingabe im SQL)
_VORHANDEN = {o: text("SELECT 1 FROM " + o + " WHERE id = :i") for o in OBJEKT_TABELLEN}


class Protokolleintrag(BaseModel):
    id: int
    zeitpunkt: datetime
    benutzer: BenutzerKurz | None = Field(description="auch inaktive Benutzer; null bei integration/abmeldung/kunde")
    kanal: str | None
    tabelle: str
    datensatz_id: str | None = Field(description="null bei Tabellen ohne Spalte id (firma_typ, projekt_faktor, aufschlagsfaktor)")
    aktion: Literal["INSERT", "UPDATE", "DELETE"]
    geaenderte_felder: list[str] | None = Field(description="nur bei UPDATE: Schlüssel mit alt ≠ neu nach dem Feldfilter, "
                                                            "ohne geaendert_am/geaendert_von")
    alt: dict | None
    neu: dict | None


FEHLER = {
    401: {"model": Fehler, "description": "nicht angemeldet"},
    403: {"model": Fehler, "description": "keine_berechtigung: protokoll.lesen, bei der Gesamtliste auch firma.lesen_alle"},
    404: {"model": Fehler, "description": "nicht_gefunden: Datensatz (objekt) nicht sichtbar oder nicht vorhanden"},
    422: {"model": Fehler, "description": "validierung"},
}


def _vorhanden(sitzung: Session, objekt: str, objekt_id: int) -> bool:
    return sitzung.execute(_VORHANDEN[objekt], {"i": objekt_id}).first() is not None


def _nicht_gefunden(objekt: str, objekt_id: int) -> ApiFehler:
    return ApiFehler(404, "nicht_gefunden", "Der Datensatz wurde nicht gefunden.", {"objekt": objekt, "objekt_id": objekt_id})


def _objekt_pruefen(sitzung: Session, angemeldet: Angemeldet, objekt: str, objekt_id: int) -> None:
    """[R-02] Gleiche Prüfung wie das GET des Datensatzes (404). Gelöschte Datensätze nur mit firma.lesen_alle."""
    if not _vorhanden(sitzung, objekt, objekt_id):
        if sieht_alle(angemeldet):
            return   # Verlauf eines gelöschten Datensatzes; ohne Einträge 404 (im Endpunkt)
        raise _nicht_gefunden(objekt, objekt_id)
    if objekt == "firma":
        firma_holen(sitzung, angemeldet, objekt_id)
    elif objekt == "person":
        person_holen(sitzung, angemeldet, objekt_id)
    elif objekt == "projekt":
        projekt_pruefen(sitzung, angemeldet, objekt_id)
    elif objekt == "angebot":
        from app.angebot_dienst import angebot_holen

        angebot_holen(sitzung, angemeldet, objekt_id)
    elif objekt == "bestellung":
        from app.bestellung_dienst import bestellung_holen

        bestellung_holen(sitzung, angemeldet, objekt_id)
    elif objekt == "lead":
        from app.modelle import Lead
        from app.routers.leads import lead_sichtbar  # im Funktionskörper: sonst Zirkelimport

        if sitzung.scalar(select(Lead.id).where(Lead.id == objekt_id, lead_sichtbar(angemeldet))) is None:
            raise ApiFehler(404, "nicht_gefunden", "Der Lead wurde nicht gefunden.", {"lead_id": objekt_id})


def _datum_pruefen(feld: str, wert: date | None) -> None:
    if wert is not None and not (2000 <= wert.year <= 2099):
        raise ApiFehler(422, "validierung", "Das Datum muss zwischen 2000 und 2099 liegen.", {"feld": feld})


@router.get("/protokoll/tabellen", response_model=list[str], summary="Protokollierte Tabellen (für den Filter)",
            responses={401: FEHLER[401], 403: FEHLER[403]})
def get_protokoll_tabellen(angemeldet: Angemeldet = Depends(lesen), sitzung: Session = Depends(db_sitzung)):
    """[T-06] [R-01] [R-02] Alphabetisch, aus information_schema.triggers. Ohne benutzer.verwalten fehlen die
    Benutzer-Tabellen, ohne preise.ek_sehen aufschlagsfaktor und projekt_faktor. Gleiches Recht wie die Gesamtliste."""
    if not angemeldet.hat(RECHT_FIRMA_LESEN_ALLE):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": RECHT_FIRMA_LESEN_ALLE})
    return protokollierte_tabellen(
        sitzung, darf_ek=angemeldet.hat(RECHT_PREISE_EK_SEHEN), darf_benutzer=angemeldet.hat(RECHT_BENUTZER_VERWALTEN)
    )


@router.get("/protokoll", response_model=Seite[Protokolleintrag], summary="Änderungsprotokoll lesen", responses=FEHLER)
def get_protokoll(
    objekt: Objekt | None = Query(default=None, description="Reiter „Änderungen“: Datensatz und seine Unterdaten"),
    objekt_id: int | None = Query(default=None, description="Pflicht zusammen mit objekt"),
    tabelle: str | None = Query(default=None, max_length=63, description="Gesamtliste: eine Tabelle"),
    datensatz_id: str | None = Query(default=None, max_length=40, description="Gesamtliste: id in der Tabelle"),
    benutzer_id: int | None = None,
    kanal: list[Kanal] | None = Query(default=None, description="wiederholbar; `ohne` = ohne Kanal"),
    aktion: Literal["INSERT", "UPDATE", "DELETE"] | None = None,
    von: date | None = Query(default=None, description="Kalendertag Europe/Vienna, inklusiv"),
    bis: date | None = Query(default=None, description="Kalendertag Europe/Vienna, inklusiv"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(lesen),
    sitzung: Session = Depends(db_sitzung),
):
    """[T-06] [R-01] [R-02] Neueste zuerst. Ganze Einträge (Benutzer-Tabellen ohne benutzer.verwalten; aufschlagsfaktor,
    projekt_faktor, Lieferantenrechnungen ohne preise.ek_sehen) filtert die Abfrage, damit `gesamt` stimmt."""
    if objekt is not None and (tabelle is not None or datensatz_id is not None):
        raise ApiFehler(422, "validierung", "objekt und tabelle lassen sich nicht zusammen angeben.", {"feld": "tabelle"})
    if (objekt is None) != (objekt_id is None):
        feld = "objekt_id" if objekt is not None else "objekt"
        raise ApiFehler(422, "validierung", "objekt und objekt_id gehören zusammen.", {"feld": feld})
    if datensatz_id is not None and tabelle is None:
        raise ApiFehler(422, "validierung", "datensatz_id braucht eine Tabelle.", {"feld": "tabelle"})
    _datum_pruefen("von", von)
    _datum_pruefen("bis", bis)
    if von is not None and bis is not None and von > bis:
        raise ApiFehler(422, "validierung", "„von“ liegt nach „bis“.", {"feld": "bis"})
    if objekt is None:
        if not angemeldet.hat(RECHT_FIRMA_LESEN_ALLE):
            raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": RECHT_FIRMA_LESEN_ALLE})
    else:
        _objekt_pruefen(sitzung, angemeldet, objekt, objekt_id)
    eintraege, gesamt = protokoll_abfrage(
        sitzung,
        darf_ek=angemeldet.hat(RECHT_PREISE_EK_SEHEN),
        darf_benutzer=angemeldet.hat(RECHT_BENUTZER_VERWALTEN),
        objekt=objekt, objekt_id=objekt_id, tabelle=tabelle, datensatz_id=datensatz_id, benutzer_id=benutzer_id,
        kanaele=list(kanal) if kanal else None, aktion=aktion, von=von, bis=bis, seite=seite, pro_seite=pro_seite,
    )
    if objekt is not None and gesamt == 0 and not _vorhanden(sitzung, objekt, objekt_id):
        raise _nicht_gefunden(objekt, objekt_id)
    ids = {e["benutzer_id"] for e in eintraege if e["benutzer_id"] is not None}
    benutzer = {b.id: BenutzerKurz(id=b.id, kuerzel=b.kuerzel, name=b.name)
                for b in sitzung.scalars(select(Benutzer).where(Benutzer.id.in_(ids)))} if ids else {}
    return {
        "eintraege": [
            Protokolleintrag(
                id=e["id"], zeitpunkt=e["zeitpunkt"], benutzer=benutzer.get(e["benutzer_id"]), kanal=e["kanal"],
                tabelle=e["tabelle"], datensatz_id=e["datensatz_id"], aktion=e["aktion"], geaenderte_felder=geaenderte_felder(e),
                alt=e["alt"], neu=e["neu"],
            )
            for e in eintraege
        ],
        "gesamt": gesamt, "seite": seite, "pro_seite": pro_seite,
    }

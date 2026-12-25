"""Monatsberichte [W-05] [R-02] (Vertrag W8, §15.8).

Alle Endpunkte nur für Berichtsberechtigte: bericht.empfangen und auswertung.alle und firma.lesen_alle, sonst 403 mit dem ersten
fehlenden Recht. Ohne preise.ek_sehen fehlen die EK-/Margenschlüssel in `inhalt` und die Hinweise, die auf ihnen beruhen.
"""

from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import auswertung_dienst as ad
from app import bericht_dienst as dienst
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Benutzer, Bericht
from app.rechte import Angemeldet
from app.schemas import Fehler
from app.schemas_auswertungen import Zeitraum
from app.schemas_firmen import BenutzerKurz, Seite

router = APIRouter(tags=["Berichte"])
FEHLER = {
    401: {"model": Fehler, "description": "nicht angemeldet"},
    403: {"model": Fehler, "description": "keine_berechtigung (bericht.empfangen, auswertung.alle, firma.lesen_alle)"},
}
FEHLER_404 = {404: {"model": Fehler, "description": "nicht vorhanden"}}


class MonatsberichtEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    monat: str | None = Field(default=None, pattern=r"^20\d{2}-(0[1-9]|1[0-2])$", description="JJJJ-MM, Standard: Vormonat")
    neu_berechnen: bool = Field(default=False, description="nur, solange an niemanden versendet wurde")
    versenden: bool = Field(default=True, description="false = nur erstellen")


class BerichtKurz(BaseModel):
    id: int
    monat: str
    zeitraum: Zeitraum
    erstellt_am: datetime
    erstellt_von: BenutzerKurz | None = Field(description="null = Job")
    versendet_am: datetime | None
    anzahl_versendet: int
    anzahl_ausgelassen: int
    anzahl_fehler: int
    ki_status: Literal["ok", "fehler", "aus"]
    ki_adapter: str | None = Field(description="Adapter beim Erstellen: test, ollama, anthropic; null = aus oder unbekannt")


class Hinweis(BaseModel):
    text: str


class Empfaenger(BaseModel):
    benutzer: BenutzerKurz
    status: Literal["versendet", "fehler", "ausgelassen"]
    grund: str | None
    zeitpunkt: datetime


class BerichtAusgabe(BerichtKurz):
    ist_basis: Literal["auftragseingang", "rechnung"]
    ek_sichtbar: bool
    inhalt: dict[str, Any] = Field(description="Zeilen der Auswertungen (W3 bis W7); ohne preise.ek_sehen ohne EK-/Margenschlüssel")
    ki_hinweise: list[Hinweis]
    empfaenger: list[Empfaenger]


def berichtsberechtigt(angemeldet: Angemeldet = Depends(angemeldeter_benutzer)) -> Angemeldet:
    dienst.berechtigung_pruefen(angemeldet)
    return angemeldet


# ---------------------------------------------------------------- Ausgabe


def _personen(sitzung: Session, berichte: list[Bericht]) -> dict[int, BenutzerKurz]:
    ids = {b.erstellt_von for b in berichte if b.erstellt_von} | {e["benutzer_id"] for b in berichte for e in b.empfaenger}
    return {p.id: BenutzerKurz(id=p.id, kuerzel=p.kuerzel, name=p.name) for p in sitzung.scalars(select(Benutzer).where(Benutzer.id.in_(ids)))}


def _kurz(b: Bericht, personen: dict[int, BenutzerKurz]) -> dict:
    status = [e["status"] for e in b.empfaenger]
    return {
        "id": b.id, "monat": ad.monat_text(b.zeitraum_von), "zeitraum": {"von": b.zeitraum_von, "bis": b.zeitraum_bis},
        "erstellt_am": b.erstellt_am, "erstellt_von": personen.get(b.erstellt_von), "versendet_am": b.versendet_am,
        "anzahl_versendet": status.count("versendet"), "anzahl_ausgelassen": status.count("ausgelassen"),
        "anzahl_fehler": status.count("fehler"), "ki_status": b.ki_status,
        "ki_adapter": dienst.ki_adapter_von(b),
    }


def _ausgeben(sitzung: Session, angemeldet: Angemeldet, b: Bericht) -> BerichtAusgabe:
    darf_ek = ad.ek_recht(angemeldet)
    personen = _personen(sitzung, [b])
    empfaenger = [{**e, "benutzer": personen[e["benutzer_id"]]} for e in b.empfaenger if e["benutzer_id"] in personen]
    return BerichtAusgabe(
        **_kurz(b, personen), ist_basis=b.inhalt["ist_basis"], ek_sichtbar=darf_ek, inhalt=dienst.inhalt_ausgeben(sitzung, b, darf_ek),
        ki_hinweise=[Hinweis(text=t) for t in dienst.hinweise_fuer(b, darf_ek)],
        empfaenger=sorted((Empfaenger(**{k: v for k, v in e.items() if k != "benutzer_id"}) for e in empfaenger), key=lambda e: e.benutzer.kuerzel),
    )


def _holen(sitzung: Session, bericht_id: int) -> Bericht:
    b = sitzung.scalars(select(Bericht).where(Bericht.id == bericht_id).execution_options(populate_existing=True)).first()
    if b is None:
        raise ApiFehler(404, "nicht_gefunden", "Der Bericht wurde nicht gefunden.", {"bericht_id": bericht_id})
    return b


# ---------------------------------------------------------------- Endpunkte


@router.get("/berichte", response_model=Seite[BerichtKurz], summary="Monatsberichte", responses=FEHLER)
def get_berichte(
    seite: int = Query(default=1, ge=1), pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(berichtsberechtigt), sitzung: Session = Depends(db_sitzung),
):
    """[W-05] Neueste zuerst, ohne Inhalt."""
    gesamt = sitzung.scalar(select(func.count()).select_from(Bericht))
    berichte = list(sitzung.scalars(select(Bericht).order_by(Bericht.zeitraum_von.desc(), Bericht.id.desc())
                                    .limit(pro_seite).offset((seite - 1) * pro_seite)))
    personen = _personen(sitzung, berichte)
    return {"eintraege": [_kurz(b, personen) for b in berichte], "gesamt": gesamt, "seite": seite, "pro_seite": pro_seite}


@router.get("/berichte/{bericht_id}", response_model=BerichtAusgabe, summary="Ein Monatsbericht", responses={**FEHLER, **FEHLER_404})
def get_bericht(bericht_id: int, angemeldet: Angemeldet = Depends(berichtsberechtigt), sitzung: Session = Depends(db_sitzung)):
    """[W-05] [R-02] [T-06] Inhalt und Hinweise für den Leser gefiltert, Namen nach heutigem Stand."""
    return _ausgeben(sitzung, angemeldet, _holen(sitzung, bericht_id))


@router.post(
    "/berichte/monatsbericht", response_model=BerichtAusgabe, status_code=201, summary="Monatsbericht von Hand erstellen",
    responses={**FEHLER, 200: {"model": BerichtAusgabe, "description": "neu berechnet"},
               409: {"model": Fehler, "description": "bericht_vorhanden, bericht_versendet"},
               422: {"model": Fehler, "description": "monat_nicht_abgeschlossen, validierung"}},
)
def post_monatsbericht(
    antwort: Response, daten: MonatsberichtEingabe = Body(default=MonatsberichtEingabe()),
    angemeldet: Angemeldet = Depends(berichtsberechtigt), sitzung: Session = Depends(db_sitzung),
):
    """[W-05] Bericht eines abgeschlossenen Monats erstellen und (Standard) versenden."""
    b, neu = dienst.von_hand(sitzung, angemeldet.benutzer.id, daten.monat, daten.neu_berechnen)
    if daten.versenden:
        dienst.versenden(sitzung, b.id)
    if not neu:
        antwort.status_code = 200
    return _ausgeben(sitzung, angemeldet, _holen(sitzung, b.id))


@router.post("/berichte/{bericht_id}/versenden", response_model=BerichtAusgabe, summary="Fehlende Empfänger nachholen",
             responses={**FEHLER, **FEHLER_404})
def post_versenden(bericht_id: int, angemeldet: Angemeldet = Depends(berichtsberechtigt), sitzung: Session = Depends(db_sitzung)):
    """[W-05] Versendet nur an Personen, die den Bericht noch nicht bekommen haben."""
    _holen(sitzung, bericht_id)
    dienst.versenden(sitzung, bericht_id)
    return _ausgeben(sitzung, angemeldet, _holen(sitzung, bericht_id))

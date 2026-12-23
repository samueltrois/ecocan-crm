"""Eigene Felder verwalten [R-03] [R-02] [T-04] (docs/architektur.md 14.3, Vertrag Block R, R2).

Lesen dürfen alle Angemeldeten (die Oberfläche braucht die Definitionen in jedem Formular). Anlegen, Ändern
und Löschen nur mit felder.verwalten. objekt, code, datentyp und auswahlliste sind nach der Anlage fest.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler, trigger_fehler
from app.modelle import Auswahlliste, Benutzer, FeldDefinition
from app.rechte import RECHT_FELDER_VERWALTEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import BenutzerKurz
from app.zusatzfelder import AUSWAHL_TYPEN, anzahl_ohne_wert, anzahl_werte, code_reserviert

router = APIRouter(tags=["Eigene Felder"])
verwalten = recht_erforderlich(RECHT_FELDER_VERWALTEN)

Objekt = Literal["firma", "person", "beschaeftigung", "projekt", "angebot", "bestellung", "lead"]
Datentyp = Literal["text", "zahl", "datum", "ja_nein", "auswahl", "mehrfachauswahl"]
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_SCHREIBEN = {**FEHLER, 403: {"model": Fehler, "description": "felder.verwalten fehlt"}}


class FeldDefinitionNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objekt: Objekt
    code: str = Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=40, description="nicht ek_/marge/materialmarge/faktor, kein Spaltenname")
    bezeichnung: str = Field(min_length=1, max_length=100)
    uebersetzungen: dict[str, str] = Field(default_factory=dict, description="[T-04] z. B. {\"it\": \"Regione\"}")
    datentyp: Datentyp
    auswahlliste: str | None = Field(default=None, description="Pflicht genau bei auswahl/mehrfachauswahl")
    pflicht: bool = False
    sortierung: int = 100


class FeldDefinitionAenderung(BaseModel):
    """Nur bezeichnung, uebersetzungen, pflicht, aktiv, sortierung; objekt, code, datentyp, auswahlliste -> 409."""

    model_config = ConfigDict(extra="forbid")
    bezeichnung: str | None = Field(default=None, min_length=1, max_length=100)
    uebersetzungen: dict[str, str] | None = None
    pflicht: bool | None = None
    aktiv: bool | None = None
    sortierung: int | None = None
    objekt: str | None = None
    code: str | None = None
    datentyp: str | None = None
    auswahlliste: str | None = None


class FeldDefinitionAusgabe(BaseModel):
    id: int
    objekt: str
    code: str
    bezeichnung: str
    uebersetzungen: dict
    datentyp: str
    auswahlliste: str | None
    pflicht: bool
    aktiv: bool
    sortierung: int
    erstellt_am: datetime
    erstellt_von: BenutzerKurz | None
    anzahl_werte: int = Field(description="Datensätze mit einem Wert (für „Löschen“ vs. „Deaktivieren“)")
    anzahl_ohne_wert: int | None = Field(description="nur bei pflicht = true: Datensätze ohne Wert; sonst null")


def _ausgabe(sitzung: Session, d: FeldDefinition) -> FeldDefinitionAusgabe:
    b = sitzung.get(Benutzer, d.erstellt_von) if d.erstellt_von else None
    return FeldDefinitionAusgabe(
        id=d.id, objekt=d.objekt, code=d.code, bezeichnung=d.bezeichnung, uebersetzungen=d.uebersetzungen or {},
        datentyp=d.datentyp, auswahlliste=d.auswahlliste, pflicht=d.pflicht, aktiv=d.aktiv, sortierung=d.sortierung,
        erstellt_am=d.erstellt_am, erstellt_von=BenutzerKurz(id=b.id, kuerzel=b.kuerzel, name=b.name) if b else None,
        anzahl_werte=anzahl_werte(sitzung, d.objekt, d.code),
        anzahl_ohne_wert=anzahl_ohne_wert(sitzung, d.objekt, d.code) if d.pflicht else None,
    )


def _holen(sitzung: Session, feld_id: int) -> FeldDefinition:
    d = sitzung.get(FeldDefinition, feld_id)
    if d is None:
        raise ApiFehler(404, "nicht_gefunden", "Das Feld wurde nicht gefunden.", {"feld_id": feld_id})
    return d


def _speichern(sitzung: Session) -> None:
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        raise (trigger_fehler(e) or e) from e


@router.get("/felddefinitionen", response_model=list[FeldDefinitionAusgabe], summary="Eigene Felder", responses=FEHLER)
def get_felddefinitionen(
    objekt: Objekt | None = Query(default=None),
    nur_aktive: bool = Query(default=True),
    _: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-03] [T-04] Sortiert nach objekt, sortierung, code."""
    q = select(FeldDefinition).order_by(FeldDefinition.objekt, FeldDefinition.sortierung, FeldDefinition.code)
    if objekt is not None:
        q = q.where(FeldDefinition.objekt == objekt)
    if nur_aktive:
        q = q.where(FeldDefinition.aktiv.is_(True))
    return [_ausgabe(sitzung, d) for d in sitzung.scalars(q)]


@router.post(
    "/felddefinitionen",
    response_model=FeldDefinitionAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Eigenes Feld anlegen",
    responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "feld_vorhanden"},
               422: {"model": Fehler, "description": "feldcode_reserviert, auswahlliste_unbekannt, validierung"}},
)
def post_felddefinition(eingabe: FeldDefinitionNeu, angemeldet: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-03] [R-02] Nur mit felder.verwalten. Codes mit ek_, marge, materialmarge, faktor und Spaltennamen des Objekts sind
    reserviert (422 feldcode_reserviert)."""
    if code_reserviert(sitzung, eingabe.objekt, eingabe.code):
        raise ApiFehler(422, "feldcode_reserviert", "Dieser Code ist reserviert (Einkaufspreis, Marge, Faktor oder vorhandene Spalte).",
                        {"feld": "code", "code": eingabe.code})
    if (eingabe.datentyp in AUSWAHL_TYPEN) != (eingabe.auswahlliste is not None):
        raise ApiFehler(422, "validierung", "Eine Auswahlliste gehört genau zu den Datentypen Auswahl und Mehrfachauswahl.",
                        [{"feld": "auswahlliste", "fehler": "auswahlliste", "hinweis": "Nur bei Auswahl/Mehrfachauswahl, dort Pflicht."}])
    if eingabe.auswahlliste is not None and sitzung.get(Auswahlliste, eingabe.auswahlliste) is None:
        raise ApiFehler(422, "auswahlliste_unbekannt", "Diese Auswahlliste gibt es nicht.", {"feld": "auswahlliste", "liste": eingabe.auswahlliste})
    vorhanden = sitzung.scalar(select(FeldDefinition.id).where(FeldDefinition.objekt == eingabe.objekt, FeldDefinition.code == eingabe.code))
    if vorhanden is not None:
        raise ApiFehler(409, "feld_vorhanden", "Dieses Feld gibt es an diesem Objekt schon.", {"feld_id": vorhanden, "code": eingabe.code})
    daten = eingabe.model_dump()
    daten["bezeichnung"] = daten["bezeichnung"].strip()
    if not daten["bezeichnung"]:
        raise ApiFehler(422, "validierung", "Die Bezeichnung darf nicht leer sein.", [{"feld": "bezeichnung", "fehler": "missing", "hinweis": "Pflichtfeld fehlt."}])
    d = FeldDefinition(**daten, erstellt_von=angemeldet.benutzer.id)
    sitzung.add(d)
    _speichern(sitzung)
    sitzung.refresh(d)
    return _ausgabe(sitzung, d)


@router.patch(
    "/felddefinitionen/{feld_id}",
    response_model=FeldDefinitionAusgabe,
    summary="Eigenes Feld ändern",
    responses={**FEHLER_SCHREIBEN, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "feld_unveraenderlich"}},
)
def patch_felddefinition(
    feld_id: int, eingabe: FeldDefinitionAenderung, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)
):
    """[R-03] [T-04] Bezeichnung, Übersetzungen, Pflicht, aktiv, Sortierung. Kern-Angaben bleiben (409 feld_unveraenderlich);
    Korrektur: neues Feld anlegen, altes deaktivieren."""
    d = _holen(sitzung, feld_id)
    daten = eingabe.model_dump(exclude_unset=True)
    for kern in ("objekt", "code", "datentyp", "auswahlliste"):
        if kern in daten and daten.pop(kern) != getattr(d, kern):
            raise ApiFehler(409, "feld_unveraenderlich", "Objekt, Code, Datentyp und Auswahlliste bleiben nach der Anlage gleich. "
                            "Bitte ein neues Feld anlegen und das alte deaktivieren.", {"feld": kern})
    for feld in ("bezeichnung", "uebersetzungen", "pflicht", "aktiv", "sortierung"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", [{"feld": feld, "fehler": "missing", "hinweis": "Pflichtfeld fehlt."}])
    if "bezeichnung" in daten:
        daten["bezeichnung"] = daten["bezeichnung"].strip()
        if not daten["bezeichnung"]:
            raise ApiFehler(422, "validierung", "Die Bezeichnung darf nicht leer sein.", [{"feld": "bezeichnung", "fehler": "missing", "hinweis": "Pflichtfeld fehlt."}])
    for feld, wert in daten.items():
        setattr(d, feld, wert)
    _speichern(sitzung)
    sitzung.refresh(d)
    return _ausgabe(sitzung, d)


@router.delete(
    "/felddefinitionen/{feld_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eigenes Feld löschen (nur ohne Werte)",
    responses={**FEHLER_SCHREIBEN, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "feld_in_verwendung (details.anzahl)"}},
)
def delete_felddefinition(feld_id: int, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-03] Nur, solange kein Datensatz einen Wert hat (Tippfehler bei der Anlage). Sonst deaktivieren."""
    d = _holen(sitzung, feld_id)
    anzahl = anzahl_werte(sitzung, d.objekt, d.code)
    if anzahl:
        raise ApiFehler(409, "feld_in_verwendung", "Das Feld hat Werte und kann nur deaktiviert werden.", {"anzahl": anzahl})
    sitzung.delete(d)
    try:
        _speichern(sitzung)
    except ApiFehler as f:
        if f.code == "feld_in_verwendung":
            f.details = {"anzahl": anzahl_werte(sitzung, d.objekt, d.code)}
        raise
    return Response(status_code=status.HTTP_204_NO_CONTENT)

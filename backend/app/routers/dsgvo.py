"""DSGVO: Auskunft, Anonymisieren, DSGVO-Vorgänge, Löschfristen [T-06] [R-01] [R-02] (docs/architektur.md 14.11,
Vertrag Block R, R6).

* Alle Endpunkte nur mit dsgvo.ausfuehren (403 sonst).
* Person muss sichtbar sein (R-02), sonst 404.
* Über ein MCP-Token: schreibende Endpunkte 403 mcp_nur_ueber_entwurf (app.auth); die Auskunft legt einen
  dsgvo_vorgang an und liefert ein Dossier, darum ebenfalls 403 mcp_nur_ueber_entwurf. Kein MCP-Werkzeug.
"""

import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import dsgvo_dienst as dd
from app.db import db_sitzung
from app.fehler import ApiFehler, trigger_fehler
from app.rechte import Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import BenutzerKurz, Seite
from app.sichtbarkeit import person_holen

router = APIRouter(tags=["Datenschutz (DSGVO)"])
RECHT_DSGVO = "dsgvo.ausfuehren"
dsgvo = recht_erforderlich(RECHT_DSGVO)

FEHLER = {
    401: {"model": Fehler, "description": "nicht angemeldet"},
    403: {"model": Fehler, "description": "keine_berechtigung (dsgvo.ausfuehren), mcp_nur_ueber_entwurf"},
    404: {"model": Fehler, "description": "nicht_gefunden: Person nicht vorhanden oder nicht sichtbar (R-02)"},
}


class DsgvoVorgang(BaseModel):
    id: int
    person_id: int | None = Field(description="null bei Sammeleinträgen der Löschfristen")
    person_name: str | None = Field(description="aktueller Name (nach dem Anonymisieren „Gelöschte Person“)")
    art: Literal["auskunft", "loeschung", "berichtigung", "widerspruch"]
    angefordert_am: datetime
    erledigt_am: datetime | None
    erledigt_von: BenutzerKurz | None = Field(description="null beim Worker (Löschfristen)")
    ergebnis: str | None = Field(description="Zusammenfassung (Anzahlen), nie gelöschte Werte")
    notiz: str | None


class FreitextTreffer(BaseModel):
    tabelle: str
    id: int
    feld: str
    ausschnitt: str = Field(description="Textstelle, Treffer in eckigen Klammern")
    treffer: Literal["nachname", "email", "telefon"]
    schwaerzbar: bool = Field(description="false bei email_nachricht: Betreff und Inhalt bleiben (Frage 44), nur Hinweis")


class AnonymisierungVorschau(BaseModel):
    aenderungen: dict[str, int]
    freitext_treffer: list[FreitextTreffer]
    bleibt_unveraendert: list[str]


class FreitextAuswahl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tabelle: str = Field(max_length=63)
    id: int
    feld: str = Field(max_length=63)


class AnonymisierenEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bestaetigung: str = Field(max_length=500, description="bisheriger Nachname (gegen Fehlklicks)")
    freitext_schwaerzen: list[FreitextAuswahl] = Field(default_factory=list, max_length=1000,
                                                       description="Auswahl aus freitext_treffer der Vorschau")
    notiz: str | None = Field(default=None, max_length=2000)


class Loeschregel(BaseModel):
    objekt: str
    frist_monate: int | None = Field(description="null = noch nicht festgelegt, der Worker löscht nichts (Frage 7)")
    bezugsdatum: str
    aktion: Literal["loeschen", "anonymisieren"]
    aktiv: bool


class LoeschregelAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    frist_monate: int | None = Field(default=None, gt=0, le=1200)
    aktiv: bool | None = None

    @model_validator(mode="after")
    def _etwas(self):
        if not self.model_fields_set:
            raise ValueError("frist_monate oder aktiv angeben")
        if "aktiv" in self.model_fields_set and self.aktiv is None:
            raise ValueError("aktiv ist true oder false")
        return self


def _kein_mcp(angemeldet: Angemeldet) -> None:
    if angemeldet.kanal == "mcp":
        raise ApiFehler(403, "mcp_nur_ueber_entwurf",
                        "Auskunft und Anonymisieren gibt es nicht über MCP [T-08].", {"kanal": "mcp"})


def _backup_tage(sitzung: Session) -> int | None:
    wert = sitzung.execute(text("SELECT wert FROM einstellung WHERE schluessel = 'backup_aufbewahrung_tage'")).scalar()
    try:
        tage = int(wert) if wert is not None else None
    except (TypeError, ValueError):
        return None
    return tage if tage and tage > 0 else None


@router.get("/personen/{person_id}/auskunft", summary="Auskunft zu einer Person (DSGVO)", responses={
    **FEHLER, 200: {"description": "Auskunft (JSON); mit ?download=true als Datei"}})
def get_auskunft(
    person_id: int,
    download: bool = Query(default=False, description="true = Content-Disposition: attachment"),
    angemeldet: Angemeldet = Depends(dsgvo),
    sitzung: Session = Depends(db_sitzung),
):
    """[T-06] [R-02] Alles zur Person; legt einen dsgvo_vorgang (auskunft) an. Ohne firma.lesen_alle fehlen Daten nicht
    sichtbarer Firmen und Projekte (`vollstaendig: false`)."""
    _kein_mcp(angemeldet)
    person_holen(sitzung, angemeldet, person_id)
    vorab = dd.auskunft(sitzung, angemeldet, person_id, _backup_tage(sitzung))
    teile = ("beschaeftigungen", "verlauf", "aufgaben", "projekte_als_ansprechpartner", "angebote_als_ansprechpartner",
             "emails", "anrufe", "mailings", "freigaben", "leads_als_tippgeber", "veranstaltungen")
    ergebnis = "Auskunft erstellt: " + ", ".join(k + " " + str(len(vorab[k])) for k in teile) + (
        "" if vorab["vollstaendig"] else " (unvollständig: nicht sichtbare Firmen ausgelassen)")
    dd.vorgang_anlegen(sitzung, person_id, "auskunft", angemeldet.benutzer.id, ergebnis)
    sitzung.flush()
    daten = dd.auskunft(sitzung, angemeldet, person_id, _backup_tage(sitzung))  # mit dem neuen Vorgang
    sitzung.commit()
    headers = {}
    if download:
        headers["Content-Disposition"] = 'attachment; filename="auskunft_person_' + str(person_id) + '.json"'
    return JSONResponse(content=json.loads(json.dumps(daten, ensure_ascii=False, default=str)), headers=headers)


@router.get("/personen/{person_id}/anonymisieren/vorschau", response_model=AnonymisierungVorschau,
            summary="Vorschau: was das Anonymisieren ändert", responses={**FEHLER, 409: {"model": Fehler}})
def get_vorschau(person_id: int, angemeldet: Angemeldet = Depends(dsgvo), sitzung: Session = Depends(db_sitzung)):
    """[T-06] Anzahlen je Bereich und Trefferliste in Freitexten. 409 bereits_anonymisiert."""
    _kein_mcp(angemeldet)
    person_holen(sitzung, angemeldet, person_id)
    return dd.vorschau(sitzung, person_id)


@router.post("/personen/{person_id}/anonymisieren", response_model=DsgvoVorgang, summary="Person anonymisieren (DSGVO)",
             responses={**FEHLER, 409: {"model": Fehler}, 422: {"model": Fehler}})
def post_anonymisieren(
    person_id: int, eingabe: AnonymisierenEingabe, angemeldet: Angemeldet = Depends(dsgvo),
    sitzung: Session = Depends(db_sitzung),
):
    """[T-06] Eine Transaktion: Person anonymisieren, ausgewählte Freitexte und zuletzt das Änderungsprotokoll schwärzen,
    dsgvo_vorgang (loeschung). Reihenfolge der Prüfungen: 403, 404, 409 bereits_anonymisiert, 422 bestaetigung_falsch,
    422 validierung (Freitext-Auswahl)."""
    _kein_mcp(angemeldet)
    person_holen(sitzung, angemeldet, person_id)
    auswahl = [a.model_dump() for a in eingabe.freitext_schwaerzen]
    for i, a in enumerate(auswahl):
        if a["tabelle"] not in dd.FREITEXT_FELDER or a["feld"] not in dd.FREITEXT_FELDER[a["tabelle"]] \
                or a["tabelle"] in dd.NICHT_SCHWAERZBAR:
            dd.bereits_anonymisiert_pruefen(sitzung, person_id)
            raise ApiFehler(422, "validierung", "Dieser Freitext lässt sich nicht schwärzen.",
                            {"feld": "freitext_schwaerzen[" + str(i) + "]"})
    try:
        vid = dd.anonymisieren(sitzung, person_id, eingabe.bestaetigung, auswahl, eingabe.notiz, angemeldet.benutzer.id)
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        fehler = trigger_fehler(e)
        raise (fehler or e) from e
    except ApiFehler:
        sitzung.rollback()
        raise
    return dd.vorgang_ausgeben(sitzung, vid)


@router.get("/dsgvo-vorgaenge", response_model=Seite[DsgvoVorgang], summary="DSGVO-Vorgänge", responses=FEHLER)
def get_vorgaenge(
    person_id: int | None = None,
    art: Literal["auskunft", "loeschung", "berichtigung", "widerspruch"] | None = None,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(dsgvo),
    sitzung: Session = Depends(db_sitzung),
):
    """[T-06] [R-02] Neueste zuerst. Ohne firma.lesen_alle nur Vorgänge sichtbarer Personen und Sammeleinträge."""
    eintraege, gesamt = dd.vorgaenge_liste(sitzung, angemeldet, person_id, art, seite, pro_seite)
    return {"eintraege": eintraege, "gesamt": gesamt, "seite": seite, "pro_seite": pro_seite}


_SQL_REGELN = "SELECT objekt, frist_monate, bezugsdatum, aktion, aktiv FROM loeschregel"


@router.get("/loeschregeln", response_model=list[Loeschregel], summary="Löschfristen", responses=FEHLER)
def get_loeschregeln(_: Angemeldet = Depends(dsgvo), sitzung: Session = Depends(db_sitzung)):
    """[T-06] Startwerte leer und inaktiv, bis Frage 7 beantwortet ist."""
    return [dict(z._mapping) for z in sitzung.execute(text(_SQL_REGELN + " ORDER BY objekt"))]


@router.patch("/loeschregeln/{objekt}", response_model=Loeschregel, summary="Löschfrist ändern",
              responses={**FEHLER, 422: {"model": Fehler}})
def patch_loeschregel(
    objekt: str, eingabe: LoeschregelAenderung, angemeldet: Angemeldet = Depends(dsgvo),
    sitzung: Session = Depends(db_sitzung),
):
    """[T-06] frist_monate > 0 oder null; aktiv: true nur mit Frist (auch wenn die Frist gleichzeitig geleert wird)."""
    regel = sitzung.execute(text(_SQL_REGELN + " WHERE objekt = :o FOR UPDATE"), {"o": objekt}).first()
    if regel is None:
        raise ApiFehler(404, "nicht_gefunden", "Diese Löschregel gibt es nicht.", {"objekt": objekt})
    frist = eingabe.frist_monate if "frist_monate" in eingabe.model_fields_set else regel.frist_monate
    aktiv = eingabe.aktiv if "aktiv" in eingabe.model_fields_set else regel.aktiv
    if aktiv and frist is None:
        raise ApiFehler(422, "validierung", "Eine Löschregel ist nur mit Frist aktiv.",
                        {"feld": "aktiv" if "aktiv" in eingabe.model_fields_set else "frist_monate"})
    sitzung.execute(text("UPDATE loeschregel SET frist_monate = :f, aktiv = :a WHERE objekt = :o"),
                    {"f": frist, "a": aktiv, "o": objekt})
    sitzung.commit()
    return dict(sitzung.execute(text(_SQL_REGELN + " WHERE objekt = :o"), {"o": objekt}).one()._mapping)


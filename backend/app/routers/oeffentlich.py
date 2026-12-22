"""Öffentliche Routen ohne Login [A-08] [T-06]: Öffnungspixel und digitale Angebotsannahme (Architektur 12.12).

* GET /t/{token}.gif: immer dasselbe 1×1-GIF mit Cache-Control: no-store, auch bei unbekanntem Token und bei
  jedem Fehler. Zählt nur, wenn angebot_oeffnung_verfolgen an ist. Keine IP, kein User-Agent.
* GET/POST /annahme/{token}: JSON für die öffentliche Seite /annahme/:token der Oberfläche. Nie EK, Faktor,
  Marge, Artikel-Ids, interne Notizen oder Projektdaten.
"""

import logging
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.angebot_annahme import PIXEL_GIF, annehmen, oeffnung_zaehlen, seite_holen
from app.db import db_sitzung
from app.schemas import Fehler

router = APIRouter(tags=["Öffentlich (ohne Login)"])
log = logging.getLogger("ecocan.oeffentlich")


class AnnahmeFirma(BaseModel):
    name: str


class AnnahmeAngebot(BaseModel):
    nummer: str
    lexware_nummer: str | None
    datum: date
    gueltig_bis: date | None


class AnnahmePosition(BaseModel):
    pos_nr: int
    text: str
    menge: float
    einheit: str
    vk_einzel: float
    rabatt_pct: float
    vk_gesamt: float
    ist_optional: bool


class AnnahmeKontakt(BaseModel):
    name: str
    email: str | None


class AnnahmeSeite(BaseModel):
    """[A-08] Öffentliche Sicht auf ein versendetes Angebot."""
    firma: AnnahmeFirma
    angebot: AnnahmeAngebot
    einleitung: str | None
    schlusstext: str | None
    positionen: list[AnnahmePosition]
    summe_netto: float
    hinweis_preise: str
    kontakt: AnnahmeKontakt
    status: Literal["offen", "angenommen", "abgelaufen", "nicht_mehr_gueltig"]
    angenommen_am: datetime | None
    angenommen_name: str | None


class AnnahmeEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200, description="Name der Person, die annimmt (Pflicht)")
    bestaetigt: Literal[True] = Field(description="Muss true sein (ausdrückliche Bestätigung)")
    bemerkung: str | None = Field(default=None, max_length=2000, description="z. B. Wünsche zu optionalen Positionen")

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Bitte Ihren Namen angeben.")
        return v

    @field_validator("bemerkung")
    @classmethod
    def _bemerkung(cls, v: str | None) -> str | None:
        return (v or "").strip() or None


@router.get("/t/{token}.gif", summary="Öffnungspixel (ohne Login)", response_class=Response,
            responses={200: {"content": {"image/gif": {}}, "description": "immer dasselbe 1×1-GIF"}})
def get_pixel(token: str, sitzung: Session = Depends(db_sitzung)):
    """[A-08] Zählt die Öffnung einer Angebots- bzw. Nachfass-Mail (nur Zeitpunkt und Zähler). Die Antwort verrät
    nicht, ob das Token existiert."""
    try:
        oeffnung_zaehlen(sitzung, token)
    except Exception:  # noqa: BLE001 – die Antwort bleibt immer gleich
        sitzung.rollback()
        log.exception("Öffnungspixel: Fehler beim Zählen")
    return Response(content=PIXEL_GIF, media_type="image/gif",
                    headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache"})


@router.get("/annahme/{token}", response_model=AnnahmeSeite, summary="Annahmeseite eines Angebots (ohne Login)",
            responses={404: {"model": Fehler, "description": "nicht_gefunden (Link ungültig)"}})
def get_annahme(token: str, sitzung: Session = Depends(db_sitzung)):
    """[A-08] Firma, Angebot, Texte (Platzhalter ersetzt), Positionen mit VK, Summe netto, Kontakt und Status."""
    return seite_holen(sitzung, token)


@router.post("/annahme/{token}", response_model=AnnahmeSeite, summary="Angebot digital annehmen (ohne Login)",
             responses={404: {"model": Fehler, "description": "nicht_gefunden"},
                        409: {"model": Fehler, "description": "bereits_angenommen, nicht_annehmbar, abgelaufen"},
                        422: {"model": Fehler, "description": "validierung (Name leer, bestaetigt nicht true)"}})
def post_annahme(token: str, eingabe: AnnahmeEingabe, sitzung: Session = Depends(db_sitzung)):
    """[A-08] Nimmt das Angebot als Ganzes an (genau einmal, nur aus versendet und bis einschließlich gueltig_bis).
    Wirkung: Status angenommen, Nachfass stoppt, Verlaufseintrag (Quelle kunde), Benachrichtigung an Ersteller
    und Projektverantwortlichen. Die Projektphase ändert sich nicht (Frage 32)."""
    return annehmen(sitzung, token, eingabe.name, eingabe.bemerkung)

"""Ein- und Ausgaben Block P, Scheibe C [P-17] [P-18] [P-15].

Vertrag: backend/API-VERTRAG.md, Abschnitt „Block P, Scheibe C“. Beträge in Antworten als JSON-Zahl.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas_firmen import BenutzerKurz, WertKurz
from app.schemas_personen import FirmaKurz
from app.schemas_projekte import Betrag, Zahl
from app.schemas_projekte_b import ProjektKurz

FoerderStatus = Literal["geplant", "beantragt", "bewilligt", "abgelehnt", "ausbezahlt"]
ReklamationsStatus = Literal["offen", "in_bearbeitung", "erledigt", "abgelehnt"]


# ---------------------------------------------------------------- Förderungen [P-17]


class FoerderungNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    projekt_id: int
    programm: str = Field(description="Code der Liste foerderprogramm")
    status: FoerderStatus = "geplant"
    frist_antrag: date | None = None
    frist_nachweis: date | None = None
    betrag_beantragt: Betrag | None = None
    betrag_bewilligt: Betrag | None = None
    notiz: str | None = None


class FoerderungAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    programm: str | None = None
    status: FoerderStatus | None = None
    frist_antrag: date | None = None
    frist_nachweis: date | None = None
    betrag_beantragt: Betrag | None = None
    betrag_bewilligt: Betrag | None = None
    notiz: str | None = None


class NaechsteFrist(BaseModel):
    art: Literal["antrag", "nachweis"]
    datum: date
    tage: int


class FoerderungAusgabe(BaseModel):
    id: int
    projekt: ProjektKurz
    programm: WertKurz
    status: FoerderStatus
    frist_antrag: date | None
    frist_nachweis: date | None
    betrag_beantragt: Zahl | None
    betrag_bewilligt: Zahl | None
    notiz: str | None
    naechste_frist: NaechsteFrist | None
    erstellt_am: datetime
    geaendert_am: datetime


# ---------------------------------------------------------------- Reklamationen [P-18]


class ReklamationNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    art: Literal["reklamation", "garantiefall"]
    firma_id: int
    projekt_id: int | None = None
    lieferung_id: int | None = None
    lieferant_firma_id: int | None = None
    gemeldet_am: date | None = None
    beschreibung: str = Field(min_length=1)
    status: ReklamationsStatus = "offen"
    verantwortlich_id: int | None = None


class ReklamationAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    art: Literal["reklamation", "garantiefall"] | None = None
    firma_id: int | None = None
    projekt_id: int | None = None
    lieferung_id: int | None = None
    lieferant_firma_id: int | None = None
    gemeldet_am: date | None = None
    beschreibung: str | None = None
    status: ReklamationsStatus | None = None
    erledigt_am: date | None = None
    verantwortlich_id: int | None = None


class LieferungBestellung(BaseModel):
    id: int
    nummer: str


class ReklamationLieferung(BaseModel):
    """[P-18] [B-02] Lieferung einer Reklamation (13.9)."""

    id: int
    lieferdatum: date
    lieferschein_nr: str | None
    bestellung: LieferungBestellung
    garantie_bis: date


class ReklamationAusgabe(BaseModel):
    id: int
    art: Literal["reklamation", "garantiefall"]
    firma: FirmaKurz
    projekt: ProjektKurz | None
    lieferung_id: int | None
    lieferant: FirmaKurz | None
    aus_lieferung: bool = Field(default=False, description="[P-18] projekt und lieferant kommen aus der Lieferung (13.9)")
    lieferung: ReklamationLieferung | None = None
    in_garantie: bool | None = Field(default=None, description="[P-18] garantie_monate > 0 und gemeldet_am <= garantie_bis; null ohne Lieferung")
    gemeldet_am: date
    beschreibung: str
    status: ReklamationsStatus
    offen: bool
    erledigt_am: date | None
    verantwortlich: BenutzerKurz | None
    dokumente: int
    erstellt_am: datetime
    geaendert_am: datetime


# ---------------------------------------------------------------- Outlook-Kalender [P-15]


class KalenderAbgleich(BaseModel):
    angelegt: int = 0
    aktualisiert: int = 0
    uebernommen: int = 0
    konflikte: int = 0
    in_outlook_geloescht: int = 0
    geloescht_nachgeholt: int = 0

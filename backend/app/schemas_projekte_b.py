"""Ein- und Ausgaben Block P, Scheibe B [P-08] [P-09] [P-10] [P-12] [P-14].

Vertrag: backend/API-VERTRAG.md, Abschnitt „Block P, Scheibe B“. Beträge in Antworten als JSON-Zahl.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas_firmen import BenutzerKurz, WertKurz
from app.schemas_personen import FirmaKurz, PersonKurz
from app.schemas_projekte import Zahl


class ProjektKurz(BaseModel):
    id: int
    nummer: str
    name: str


# ---------------------------------------------------------------- Wiedervorlagen [P-08]


class WiedervorlageEintrag(BaseModel):
    projekt_id: int
    nummer: str
    name: str
    phase: WertKurz
    verantwortlich: BenutzerKurz | None
    auftraggeber: FirmaKurz | None
    wiedervorlage_am: date | None
    wiedervorlage_notiz: str | None
    ueberfaellig: bool
    ueberfaellig_tage: int | None
    budgetpreis: Zahl | None


# ---------------------------------------------------------------- Ampel [P-09]


class AmpelZeile(BaseModel):
    benutzer: BenutzerKurz
    anzahl_pipeline: int
    volumen_pipeline: Zahl
    volumen_pipeline_gewichtet: Zahl
    anzahl_offen: int
    volumen: Zahl
    volumen_gewichtet: Zahl
    anzahl_ueberfaellig: int
    rot: bool


class PipelineAmpel(BaseModel):
    schwelle_rot: int | None
    verkaeufer: list[AmpelZeile]


# ---------------------------------------------------------------- Einstellungen


class EinstellungAusgabe(BaseModel):
    schluessel: str
    wert: Any
    beschreibung: str
    kennungen: str
    geaendert_am: datetime
    geaendert_von: BenutzerKurz | None
    startwert_unbestaetigt: bool
    typ: Literal["ganzzahl", "dezimal", "bool", "liste_ganzzahl", "auswahl", "text"] = Field(default="text", description="für das Eingabefeld der Oberfläche")
    min: float | None = None
    max: float | None = None
    werte: list[str] | None = Field(default=None, description="[W-01] erlaubte Werte bei typ auswahl, sonst null")


class EinstellungAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wert: Any = Field(description="neuer Wert; null = nicht festgelegt")


# ---------------------------------------------------------------- Rechnungen [P-10]

BetragRechnung = Annotated[Decimal, Field(max_digits=14, decimal_places=2)]


class RechnungNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    art: Literal["ausgang", "eingang"]
    nummer: str = Field(min_length=1)
    firma_id: int
    projekt_id: int | None = None
    bestellung_id: int | None = Field(default=None, description="[B-01] [P-10] Bestellung (ausgang: Kunde, eingang: Lieferant der Bestellung)")
    rechnungsdatum: date
    betrag_netto: BetragRechnung = Field(description="negativ = Gutschrift, 0 nicht erlaubt")


class RechnungAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nummer: str | None = Field(default=None, min_length=1)
    firma_id: int | None = None
    projekt_id: int | None = None
    bestellung_id: int | None = None
    rechnungsdatum: date | None = None
    betrag_netto: BetragRechnung | None = None


class BestellungNummer(BaseModel):
    id: int
    nummer: str


class RechnungAusgabe(BaseModel):
    id: int
    art: str
    nummer: str
    firma: FirmaKurz
    projekt: ProjektKurz | None
    bestellung: BestellungNummer | None = None
    rechnungsdatum: date
    betrag_netto: Zahl
    ist_gutschrift: bool
    geschaeftsjahr: int
    quelle: str
    erstellt_am: datetime
    geaendert_am: datetime


class AufteilungZeile(BaseModel):
    benutzer: BenutzerKurz | None
    partner_firma: FirmaKurz | None
    anteil_pct: Zahl
    materialmarge_anteil: Zahl | None = Field(default=None, description="[R-02] fehlt ohne preise.ek_sehen (§14.13 E1)")
    zuordnung: Literal["provision", "verantwortlich"]


class Nachkalkulation(BaseModel):
    projekt_id: int
    nummer: str
    kundenrechnungen: Zahl
    lieferantenrechnungen: Zahl | None = Field(default=None, description="[R-02] fehlt ohne preise.ek_sehen (§14.13 E1)")
    materialmarge: Zahl | None = Field(default=None, description="[R-02] fehlt ohne preise.ek_sehen (§14.13 E1)")
    ek_sichtbar: bool
    aufteilung: list[AufteilungZeile]
    rechnungen: list[RechnungAusgabe]


# ---------------------------------------------------------------- Ausschreibungen [P-12]

Erinnerung = Annotated[int, Field(ge=0, le=365)]


class AusschreibungNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    projekt_id: int
    bezeichnung: str = Field(min_length=1)
    ausschreibende_firma_id: int | None = None
    abgabefrist: datetime
    erinnerung_tage_vorher: list[Erinnerung] = Field(default_factory=lambda: [7, 2], max_length=10)
    notiz: str | None = None


class AusschreibungAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bezeichnung: str | None = Field(default=None, min_length=1)
    ausschreibende_firma_id: int | None = None
    abgabefrist: datetime | None = None
    erinnerung_tage_vorher: list[Erinnerung] | None = Field(default=None, max_length=10)
    abgegeben_am: datetime | None = None
    notiz: str | None = None


class AusschreibungAusgabe(BaseModel):
    id: int
    projekt: ProjektKurz
    bezeichnung: str
    ausschreibende_firma: FirmaKurz | None
    abgabefrist: datetime
    erinnerung_tage_vorher: list[int]
    abgegeben_am: datetime | None
    notiz: str | None
    tage_bis_frist: int
    status: Literal["offen", "abgegeben", "frist_abgelaufen"]
    erstellt_am: datetime
    geaendert_am: datetime


# ---------------------------------------------------------------- Aufgaben [P-14]


class _AufgabeFelder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    beschreibung: str | None = None
    faellig_am: date | None = None
    beginn: datetime | None = None
    ende: datetime | None = None
    ort: str | None = None
    verantwortlich_id: int | None = None
    projekt_id: int | None = None
    firma_id: int | None = None
    person_id: int | None = None


class AufgabeNeu(_AufgabeFelder):
    art: Literal["aufgabe", "termin"] = "aufgabe"
    titel: str = Field(min_length=1)


class AufgabeAenderung(_AufgabeFelder):
    art: Literal["aufgabe", "termin"] | None = None
    titel: str | None = Field(default=None, min_length=1)
    erledigt: bool | None = None


class AufgabeAusgabe(BaseModel):
    id: int
    art: str
    titel: str
    beschreibung: str | None
    faellig_am: date | None
    beginn: datetime | None
    ende: datetime | None
    ort: str | None
    faellig: date | None
    ueberfaellig: bool
    verantwortlich: BenutzerKurz | None
    projekt: ProjektKurz | None
    firma: FirmaKurz | None
    person: PersonKurz | None
    erledigt_am: datetime | None
    erledigt: bool
    outlook_event_id: str | None
    outlook_sync_am: datetime | None
    erstellt_am: datetime
    erstellt_von: BenutzerKurz | None
    geaendert_am: datetime

"""Ein- und Ausgaben der Projekt-Endpunkte [P-01] [P-02] [P-03] [P-04] [P-05] [P-06] [P-07] [P-11] [K-12] [K-21].

Vertrag: backend/API-VERTRAG.md, Abschnitt „Block P, Scheibe A“. Auswahlwerte als Code,
Beträge/Prozente in Antworten als JSON-Zahl, Eingaben mit höchstens 2 Nachkommastellen.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from app.schemas_firmen import BenutzerKurz, WertKurz
from app.schemas_personen import FirmaKurz, PersonKurz

# Ausgabe: Decimal als JSON-Zahl
Zahl = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]

Betrag = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Prozent = Annotated[Decimal, Field(ge=-100, le=100, max_digits=5, decimal_places=2)]


class _ProjektFelder(BaseModel):
    """Gemeinsame, optionale Felder von Neuanlage und Änderung. `nummer` gibt es bewusst nicht (Z-01)."""

    model_config = ConfigDict(extra="forbid")

    beschreibung: str | None = None
    fremdreferenz: str | None = None
    verantwortlich_id: int | None = Field(default=None, description="[P-08] Pflicht bei offener Phase")
    wiedervorlage_am: date | None = Field(default=None, description="[P-08] Pflicht bei offener Phase")
    wiedervorlage_notiz: str | None = None
    vertriebsweg: str | None = Field(default=None, description="[P-04] Liste vertriebsweg: direkt, elektriker")
    lead_quelle: str | None = Field(default=None, description="[K-12] Liste lead_quelle")
    tippgeber_firma_id: int | None = Field(default=None, description="[K-21]")
    tippgeber_person_id: int | None = Field(default=None, description="[K-21]")
    budgetpreis: Betrag | None = Field(default=None, description="[P-05]")
    wahrscheinlichkeit_pct: int | None = Field(default=None, ge=0, le=100, description="[P-05]")
    marge_pct: Prozent | None = Field(default=None, description="[P-05]")
    vergabemonat: date | None = Field(default=None, description="[P-05] wird auf den 1. des Monats gesetzt")
    umsetzung_von: date | None = Field(default=None, description="[P-05]")
    umsetzung_bis: date | None = Field(default=None, description="[P-05]")
    verlustgrund: str | None = Field(default=None, description="[P-07] Liste verlustgrund, Pflicht bei Phase verloren")
    mitbewerber: str | None = Field(default=None, description="[P-07] Code der Liste mitbewerber")
    mitbewerber_vorschlag: str | None = Field(
        default=None, max_length=200, description="[P-07] [R-03] neuer Mitbewerber als Name (Freigabe ohne felder.verwalten)"
    )
    vergabepreis: Betrag | None = Field(default=None, description="[P-07]")
    verlust_bemerkung: str | None = Field(default=None, description="[P-07] wird Verlaufseintrag am Projekt")
    zusatzfelder: dict | None = Field(
        default=None, description="[R-03] eigene Felder; Neuanlage vollständig, Änderung je Schlüssel (null entfernt einen Schlüssel)"
    )

    @model_validator(mode="after")
    def _mitbewerber_eindeutig(self):
        if self.mitbewerber is not None and self.mitbewerber_vorschlag is not None:
            raise ValueError("mitbewerber und mitbewerber_vorschlag nicht gleichzeitig angeben")
        return self


class ProjektLeadNeu(_ProjektFelder):
    """Projekt bei der Lead-Umwandlung (ohne firma_id: die Firma des Leads wird Auftraggeber)."""

    name: str = Field(min_length=1, max_length=300)
    phase: str = Field(description="[P-03] Liste projektphase")


Verbrauch = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


class _EnergieFelder(BaseModel):
    """[P-16] Energie und CO₂ (nicht bei der Lead-Umwandlung)."""

    verbrauch_alt_kwh_jahr: Verbrauch | None = Field(default=None, description="[P-16] Verbrauch vorher, kWh/Jahr")
    verbrauch_neu_kwh_jahr: Verbrauch | None = Field(default=None, description="[P-16] Verbrauch nachher, kWh/Jahr")
    co2_faktor_g_kwh: Annotated[Decimal, Field(ge=0, max_digits=8, decimal_places=2)] | None = Field(
        default=None, description="[P-16] g CO₂ je kWh; bei Neuanlage Standard aus einstellung, wenn festgelegt"
    )
    als_referenz_freigegeben: bool | None = Field(default=None, description="[P-16] darf in der Referenzliste stehen")


class ProjektNeu(ProjektLeadNeu, _EnergieFelder):
    firma_id: int | None = Field(default=None, description="optional: diese Firma gleich als Beteiligte eintragen")
    firma_rolle: str = Field(default="auftraggeber", description="[P-01] Rolle zu firma_id, Liste projektrolle")


class ProjektAenderung(_ProjektFelder, _EnergieFelder):
    name: str | None = Field(default=None, min_length=1, max_length=300)
    phase: str | None = Field(default=None, description="[P-03] Phasenwechsel")


class BeteiligungEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    firma_id: int
    rolle: str = Field(description="[P-01] Liste projektrolle (erweiterbar)")
    ansprechpartner_id: int | None = Field(default=None, description="beschaeftigung.id bei dieser Firma")
    ist_rechnungsempfaenger: bool = Field(default=False, description="[P-04] höchstens einer je Projekt")
    notiz: str | None = None


class BeteiligteEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    beteiligte: list[BeteiligungEingabe]


class ProvisionEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    benutzer_id: int | None = None
    partner_firma_id: int | None = None
    anteil_pct: Annotated[Decimal, Field(gt=0, le=100, max_digits=5, decimal_places=2)]

    @model_validator(mode="after")
    def _genau_eines(self):
        if (self.benutzer_id is None) == (self.partner_firma_id is None):
            raise ValueError("genau eines von benutzer_id oder partner_firma_id angeben")
        return self


class ProvisionenEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provisionen: list[ProvisionEingabe]


class AnsprechpartnerKurz(BaseModel):
    id: int = Field(description="beschaeftigung.id")
    person_id: int
    name: str


class BeteiligungAusgabe(BaseModel):
    id: int
    firma: FirmaKurz
    rolle: WertKurz
    ansprechpartner: AnsprechpartnerKurz | None
    ist_rechnungsempfaenger: bool
    notiz: str | None


class ProvisionAusgabe(BaseModel):
    id: int
    benutzer: BenutzerKurz | None
    partner_firma: FirmaKurz | None
    anteil_pct: Zahl


class MitbewerberVorschlag(BaseModel):
    freigabe_id: int
    bezeichnung: str


class ProjektAusgabe(BaseModel):
    id: int
    nummer: str
    fremdreferenz: str | None
    name: str
    beschreibung: str | None
    phase: WertKurz
    phase_seit: date
    ist_offen: bool
    ist_pipeline: bool
    verantwortlich: BenutzerKurz | None
    vertriebsweg: WertKurz | None
    rechnungsempfaenger: FirmaKurz | None
    lead_quelle: WertKurz | None
    tippgeber_firma: FirmaKurz | None
    tippgeber_person: PersonKurz | None
    budgetpreis: Zahl | None
    wahrscheinlichkeit_pct: int | None
    marge_pct: Zahl | None
    vergabemonat: date | None
    umsetzung_von: date | None
    umsetzung_bis: date | None
    gewichteter_umsatz: Zahl | None = Field(description="[P-06] Gewichteter Umsatz (Budget × Wahrscheinlichkeit)")
    erwartete_marge: Zahl | None = Field(description="[P-06] Erwartete Marge (Budget × Marge %), ungewichtet")
    erwartete_marge_gewichtet: Zahl | None = Field(description="[P-06] Erwartete Marge gewichtet (× Wahrscheinlichkeit)")
    verbrauch_alt_kwh_jahr: Zahl | None = None
    verbrauch_neu_kwh_jahr: Zahl | None = None
    co2_faktor_g_kwh: Zahl | None = None
    einsparung_kwh_jahr: Zahl | None = Field(default=None, description="[P-16] alt − neu (berechnet)")
    einsparung_co2_kg_jahr: Zahl | None = Field(default=None, description="[P-16] nur mit CO₂-Faktor, sonst null")
    als_referenz_freigegeben: bool = False
    ki_wahrscheinlichkeit_pct: int | None = Field(description="[P-19] KI-Schätzung, zusätzlich zur Schätzung des Verkäufers")
    ki_begruendung: str | None
    ki_bewertet_am: datetime | None
    wiedervorlage_am: date | None
    wiedervorlage_notiz: str | None
    wiedervorlage_ueberfaellig: bool
    verlustgrund: WertKurz | None
    mitbewerber: WertKurz | None
    mitbewerber_vorschlag: MitbewerberVorschlag | None
    vergabepreis: Zahl | None
    beteiligte: list[BeteiligungAusgabe]
    provisionen: list[ProvisionAusgabe]
    erstellt_am: datetime
    erstellt_von: BenutzerKurz | None
    geaendert_am: datetime
    zusatzfelder: dict = Field(default_factory=dict, description="[R-03] nur aktive Felder")
    zusatzfelder_inaktiv: dict = Field(default_factory=dict, description="[R-03] Werte deaktivierter Felder, nur lesend")
    zusatzfelder_fehlend: list[str] = Field(default_factory=list, description="[R-03] aktive Pflichtfelder ohne Wert")


class FirmaProjekt(BaseModel):
    """[P-02] Projekt einer Firma mit Rolle."""

    projekt_id: int
    nummer: str
    name: str
    rolle: WertKurz
    phase: WertKurz
    ist_rechnungsempfaenger: bool


class AehnlicherWert(BaseModel):
    id: int
    code: str
    bezeichnung: str
    aehnlichkeit: float

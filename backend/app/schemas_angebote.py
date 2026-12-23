"""Ein- und Ausgaben Block A, Scheibe A: Angebote, Positionen, Faktoren, Mindestmarge, ähnliche Positionen,
Duplizieren [A-01] [A-02] [A-03] [A-04] [A-05] [R-02].

Vertrag: backend/API-VERTRAG.md, Abschnitt „# Block A“. Beträge als JSON-Zahl.

R-02: Ohne preise.ek_sehen FEHLEN EK, Faktor, Marge und Margengründe in den Antworten (nicht null).
Die Router geben deshalb Wörterbücher ohne diese Schlüssel zurück und nutzen
response_model_exclude_unset=True; alle übrigen Felder werden immer gesetzt (auch wenn null).
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas_firmen import BenutzerKurz, WertKurz
from app.schemas_personen import FirmaKurz
from app.schemas_projekte import Zahl

# Eingaben: Nachkommastellen nach Vertrag (sonst 422 validierung)
EkVk = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)]
FaktorEingabe = Annotated[Decimal, Field(gt=0, max_digits=6, decimal_places=3)]
Menge = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)]
Rabatt = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]
VERTRIEBSWEG_BESCHR = "[A-02] Code der Liste vertriebsweg (direkt, elektriker)"


class _Streng(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- Angebot [A-01] [A-05]


class AngebotNeu(_Streng):
    """Keine `nummer`: die vergibt der Server (A-JJJJ-NNN) [A-01]."""

    firma_id: int
    ansprechpartner_id: int | None = Field(default=None, description="beschaeftigung.id bei dieser Firma")
    projekt_id: int | None = None
    vertriebsweg: str | None = Field(default=None, description=VERTRIEBSWEG_BESCHR + "; null = Vertriebsweg des Projekts")
    datum: date | None = Field(default=None, description="Standard heute; bestimmt das Geschäftsjahr der Nummer")
    gueltig_bis: date | None = Field(default=None, description="Standard datum + angebot_gueltig_tage")
    einleitung: str | None = None
    schlusstext: str | None = None
    zusatzfelder: dict = Field(default_factory=dict, description="[R-03] eigene Felder (Formular-Weg, Pflicht wird geprüft)")


class AngebotAenderung(_Streng):
    ansprechpartner_id: int | None = None
    projekt_id: int | None = None
    vertriebsweg: str | None = None
    gueltig_bis: date | None = None
    einleitung: str | None = None
    schlusstext: str | None = None
    lexware_nummer: str | None = Field(default=None, max_length=50)
    zusatzfelder: dict | None = Field(default=None, description="[R-03] je Schlüssel zusammenführen; null entfernt einen Schlüssel")
    status: Literal["abgelehnt", "storniert", "angenommen"] | None = Field(
        default=None, description="[A-03] [A-08] nur diese von Hand; andere Übergänge über Aktionen"
    )
    angenommen_name: str | None = Field(default=None, max_length=200, description="[A-08] Pflicht bei status=angenommen")


class AnsprechpartnerKurz(BaseModel):
    id: int
    person_id: int
    name: str
    email: str | None


class ProjektKurz(BaseModel):
    id: int
    nummer: str
    name: str


class AngebotNummer(BaseModel):
    id: int
    nummer: str


class Nachfass(BaseModel):
    stufe: int
    naechstes_am: date | None
    stufen_gesamt: int
    gestoppt_grund: Literal["angenommen", "abgelehnt", "storniert", "alle_stufen", "abgelaufen", "von_hand", "keine_email"] | None = Field(
        default=None, description="[A-08] Warum kein Nachfass geplant ist; null, solange einer geplant ist oder vor dem Versand")


class Annahme(BaseModel):
    link: str | None
    angenommen_am: datetime | None
    angenommen_name: str | None
    bemerkung: str | None


class Oeffnung(BaseModel):
    erste_oeffnung_am: datetime | None
    oeffnungen: int


class ArtikelKurz(BaseModel):
    id: int
    artikelnummer: str | None
    hersteller: str | None
    bezeichnung: str


class ProduktgruppeKurz(BaseModel):
    code: str
    name: str


class PositionAusgabe(BaseModel):
    id: int
    pos_nr: int
    artikel: ArtikelKurz | None
    produktgruppe: ProduktgruppeKurz | None
    text: str
    menge: Zahl
    einheit: str
    vk_einzel: Zahl
    rabatt_pct: Zahl
    vk_gesamt: Zahl
    ist_optional: bool
    # nur mit preise.ek_sehen (R-02), sonst fehlen die Schlüssel
    ek_einzel: Zahl | None = None
    ek_gesamt: Zahl | None = None
    faktor: Zahl | None = None
    faktor_quelle: Literal["standard", "projekt", "manuell"] | None = None
    marge_pct: Zahl | None = None


class Kalkulation(BaseModel):
    """Aus v_angebot_kalkulation [A-03]; anzahl_ohne_ek und die Felder ab ek_netto fehlen ohne preise.ek_sehen
    [R-02] (§14.13 E2)."""

    vk_netto: Zahl
    vk_optional: Zahl
    anzahl_pflicht: int
    anzahl_ohne_ek: int | None = None
    ek_netto: Zahl | None = None
    marge_eur: Zahl | None = None
    marge_pct: Zahl | None = None
    min_marge_pct_optional: Zahl | None = None
    mindestmarge_pct: Zahl | None = None
    unter_mindestmarge: bool | None = None
    gruende: list[str] | None = None


class FreigabeKurz(BaseModel):
    id: int
    status: str
    beantragt_von: BenutzerKurz | None
    beantragt_am: datetime
    entschieden_von: BenutzerKurz | None
    entschieden_am: datetime | None
    kommentar: str | None
    begruendung: str | None = None   # [A-03] Begründung des Antragstellers (aus freigabe.daten, kein EK)
    gilt_fuer_aktuellen_stand: bool


class MailKurz(BaseModel):
    id: int
    betreff: str | None
    gesendet_am: datetime
    empfaenger: list
    erste_oeffnung_am: datetime | None
    oeffnungen: int


class AngebotAusgabe(BaseModel):
    id: int
    nummer: str
    lexware_nummer: str | None
    version: int
    firma: FirmaKurz
    ansprechpartner: AnsprechpartnerKurz | None
    projekt: ProjektKurz | None
    vorlage_angebot: AngebotNummer | None
    vertriebsweg: WertKurz
    datum: date
    gueltig_bis: date | None
    status: str
    abgelaufen: bool
    einleitung: str | None
    schlusstext: str | None
    ersteller: BenutzerKurz | None
    exportiert_am: datetime | None
    versendet_am: datetime | None
    bearbeitbar: bool
    nachfass: Nachfass
    annahme: Annahme
    oeffnung: Oeffnung
    positionen: list[PositionAusgabe]
    kalkulation: Kalkulation
    freigabe: FreigabeKurz | None
    mails: list[MailKurz]
    zusatzfelder: dict = Field(description="[R-03] nur aktive Felder")
    zusatzfelder_inaktiv: dict = Field(default_factory=dict, description="[R-03] Werte deaktivierter Felder, nur lesend")
    zusatzfelder_fehlend: list[str] = Field(default_factory=list, description="[R-03] aktive Pflichtfelder ohne Wert")
    erstellt_am: datetime
    geaendert_am: datetime
    geaendert: list[int] | None = Field(default=None, description="nur bei faktoren-anwenden: neu gerechnete pos_nr")
    bestellungen: list["AngebotBestellung"] = Field(default_factory=list, description="[B-01] Bestellungen zu diesem Angebot (13.11)")


class AngebotBestellung(BaseModel):
    """[B-01] [A-01] Bestellung zu einem Angebot (13.11)."""

    id: int
    nummer: str
    lieferant: FirmaKurz
    lieferstatus: str


AngebotAusgabe.model_rebuild()


class NachfassKurz(BaseModel):
    naechstes_am: date | None


class AngebotKurz(BaseModel):
    id: int
    nummer: str
    lexware_nummer: str | None
    firma: FirmaKurz
    projekt: ProjektKurz | None
    datum: date
    gueltig_bis: date | None
    status: str
    abgelaufen: bool
    summe_netto: Zahl
    ersteller: BenutzerKurz | None
    versendet_am: datetime | None
    nachfass: NachfassKurz


# ---------------------------------------------------------------- Positionen [A-02] [A-04] [R-02]


class PositionEingabe(_Streng):
    id: int | None = Field(default=None, description="vorhandene Position ändern; ohne id = neu")
    artikel_id: int | None = None
    produktgruppe: str | None = Field(default=None, description="Code; null = vom Artikel")
    text: str = Field(min_length=1, max_length=2000)
    menge: Menge
    einheit: str | None = Field(default=None, max_length=20, description="null = vom Artikel bzw. Stk")
    ek_einzel: EkVk | None = Field(default=None, description="nur mit preise.ek_sehen (sonst 403 ek_recht_noetig)")
    faktor: FaktorEingabe | None = Field(default=None, description="nur mit preise.ek_sehen; gesetzt = manuell")
    vk_einzel: EkVk | None = Field(default=None, description="direkt eingegebener VK (VK direkt)")
    rabatt_pct: Rabatt = Decimal("0")
    ist_optional: bool = False


class PositionenEingabe(_Streng):
    positionen: list[PositionEingabe] = Field(max_length=500)


# ---------------------------------------------------------------- Ähnliche Positionen [A-04]


class AngebotBezug(BaseModel):
    id: int
    nummer: str
    datum: date
    status: str


class AehnlichePosition(BaseModel):
    angebot: AngebotBezug
    firma: FirmaKurz
    gleicher_artikel: bool
    artikel_id: int | None = Field(description="zum Verknüpfen beim Übernehmen")
    produktgruppe: ProduktgruppeKurz | None
    aehnlichkeit: Zahl
    text: str
    menge: Zahl
    einheit: str
    vk_einzel: Zahl
    rabatt_pct: Zahl
    vk_einzel_netto: Zahl
    ek_einzel: Zahl | None = None
    faktor: Zahl | None = None
    marge_pct: Zahl | None = None


# ---------------------------------------------------------------- Duplizieren [A-05]


class DuplizierenEingabe(_Streng):
    firma_id: int | None = None
    ansprechpartner_id: int | None = None
    projekt_id: int | None = None
    vertriebsweg: str | None = Field(default=None, description=VERTRIEBSWEG_BESCHR + "; null = wie Vorlage")
    mengenfaktor: Annotated[Decimal, Field(gt=0, max_digits=9, decimal_places=3)] = Decimal("1")
    mengen: dict[int, Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=3)]] = Field(
        default_factory=dict, description="position_id -> Menge; 0 = weglassen; gewinnt gegen mengenfaktor"
    )
    preise: Literal["uebernehmen", "neu_berechnen"] = "uebernehmen"


# ---------------------------------------------------------------- Mindestmarge-Freigabe [A-03]


class FreigabeAnfordern(_Streng):
    kommentar: str | None = Field(default=None, max_length=2000)


# ---------------------------------------------------------------- Produktgruppen und Faktoren [A-02]


class ProduktgruppeAusgabe(BaseModel):
    id: int
    code: str
    name: str
    aktiv: bool


class ProduktgruppeNeu(_Streng):
    code: str = Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=50)
    name: str = Field(min_length=1, max_length=200)
    aktiv: bool = True


class ProduktgruppeAenderung(_Streng):
    code: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]*$", max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    aktiv: bool | None = None


class FaktorEintrag(_Streng):
    vertriebsweg: str
    faktor: FaktorEingabe


class FaktorAusgabe(BaseModel):
    vertriebsweg: WertKurz
    faktor: Zahl


class FaktorMatrixEintrag(BaseModel):
    produktgruppe: ProduktgruppeKurz
    vertriebsweg: WertKurz
    faktor: Zahl


class ProjektFaktorEintrag(_Streng):
    produktgruppe: str
    faktor: FaktorEingabe


class ProjektFaktorAusgabe(BaseModel):
    produktgruppe: ProduktgruppeKurz
    faktor: Zahl | None = None


# ---------------------------------------------------------------- Versand [A-07] [A-08] (12.12)


class VersandEingabe(_Streng):
    textvorlage_id: int | None = Field(default=None, description="null = Standardvorlage art=email; betreff/inhalt überschreiben die Vorlage")
    betreff: str | None = None
    inhalt: str | None = None
    an_beschaeftigung_id: int | None = Field(default=None, description="null = Ansprechpartner des Angebots")
    anhaenge: list[int] = Field(default_factory=list, description="dokument_ids dieses Angebots (z. B. Kategorie angebot_pdf)")
    erneut: bool = Field(default=False, description="aus versendet nur mit true; Token und Nachfass-Plan bleiben")


class VersandVorschau(BaseModel):
    an: str
    betreff: str
    text: str
    html: str

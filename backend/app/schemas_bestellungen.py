"""Ein- und Ausgaben für Bestellungen, Lieferungen, Vorjahresvergleich und Bestellvorschlag
[B-01] [B-02] [B-03] [P-18] [A-01] [R-02] (Vertrag „# Block B“, Architektur §13).

Beträge als JSON-Zahl, Eingaben ≥ 0 mit höchstens 2 Nachkommastellen. Unbekannte Felder (z. B. `nummer`,
`status` beim Anlegen, `garantie_bis`) ergeben 422 `validierung`.

R-02: EK- und Margenfelder sind in den Ausgaben optional und fehlen ganz, wenn die Person `preise.ek_sehen`
nicht hat (die Endpunkte geben mit `response_model_exclude_unset=True` aus und setzen sie dann nicht).
"""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas_firmen import BenutzerKurz
from app.schemas_personen import FirmaKurz
from app.schemas_projekte import Betrag, Zahl
from app.schemas_projekte_b import ProjektKurz

Lieferstatus = Literal["offen", "teilgeliefert", "geliefert", "storniert"]

# [B-01] [B-02] [B-03] [P-18] Befunde B-B1/B-B2: Die Bestellnummer trägt das Geschäftsjahr zweistellig
# (B-JJJJ, z. B. B-2627), eindeutig nur innerhalb eines Jahrhunderts. Lieferdatum und Stichtag daher nur
# 2000-01-01 bis 2099-12-31, Geschäftsjahre 2000 bis 2098. Das Bestelldatum bestimmt die Nummer und muss deshalb
# in einem dieser Geschäftsjahre liegen (2000-07-01 bis 2099-06-30): Januar–Juni 2000 gehört zu GJ 1999 und
# hätte dieselbe Kurzform „9900“ wie GJ 2099. Außerhalb 422 `validierung` (nie 500).
DATUM_MIN = date(2000, 1, 1)
DATUM_MAX = date(2099, 12, 31)
GJ_MIN = 2000
GJ_MAX = 2098
BESTELLDATUM_MIN = date(GJ_MIN, 7, 1)
BESTELLDATUM_MAX = date(GJ_MAX + 1, 6, 30)
Datum = Annotated[date, Field(ge=DATUM_MIN, le=DATUM_MAX)]
Bestelldatum = Annotated[date, Field(ge=BESTELLDATUM_MIN, le=BESTELLDATUM_MAX)]

# ---------------------------------------------------------------- Eingaben


class KundeBeteiligen(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rolle: str = Field(min_length=1, description="Code der Liste projektrolle")


class AusAngebot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    angebot_id: int
    gruppe_lieferant_id: int | None = Field(default=None, description="Gruppe aus dem Bestellvorschlag; null = ohne Lieferant")
    optionen: list[int] = Field(default_factory=list, description="Positions-Ids optionaler Positionen dieser Gruppe")


class BestellungNeu(BaseModel):
    """POST /bestellungen [B-01] [B-02]. Keine `nummer` (vergibt das System), kein `status` (neu = offen)."""

    model_config = ConfigDict(extra="forbid")
    kunde_firma_id: int | None = Field(default=None, description="Pflicht (bei aus_angebot Vorschlag = Firma des Angebots)")
    lieferant_firma_id: int | None = Field(default=None, description="Pflicht; Firma mit Typ lieferant")
    projekt_id: int | None = None
    kunde_beteiligen: KundeBeteiligen | None = Field(default=None, description="legt die fehlende Beteiligung an (+ projekt.bearbeiten)")
    verkaeufer_id: int | None = Field(default=None, description="null = Vorschlag (Projekt → Angebot → man selbst)")
    bestelldatum: Bestelldatum | None = Field(default=None, description="Standard heute; bestimmt Geschäftsjahr und Nummer; 2000-07-01 bis 2099-06-30")
    liefertermin: date | None = None
    konditionen: str | None = None
    vk_netto: Betrag | None = Field(default=None, description="Pflicht (bei aus_angebot Vorschlag)")
    ek_netto: Betrag | None = Field(default=None, description="nur mit preise.ek_sehen (sonst 403 ek_recht_noetig)")
    angebot_id: int | None = None
    aus_angebot: AusAngebot | None = None
    trotzdem: bool = Field(default=False, description="bei aus_angebot: zweite Bestellung gleicher Lieferant trotzdem anlegen")
    notiz: str | None = None
    zusatzfelder: dict = Field(default_factory=dict, description="[R-03] eigene Felder (Formular-Weg, Pflicht wird geprüft)")


class BestellungAenderung(BaseModel):
    """PATCH /bestellungen/{id} [B-01] [B-02] [B-03]. Nur gesendete Felder; storniert nur über /stornieren."""

    model_config = ConfigDict(extra="forbid")
    kunde_firma_id: int | None = None
    lieferant_firma_id: int | None = None
    projekt_id: int | None = None
    kunde_beteiligen: KundeBeteiligen | None = None
    verkaeufer_id: int | None = None
    bestelldatum: Bestelldatum | None = None
    liefertermin: date | None = None
    konditionen: str | None = None
    vk_netto: Betrag | None = None
    ek_netto: Betrag | None = None
    angebot_id: int | None = None
    notiz: str | None = None
    zusatzfelder: dict | None = Field(default=None, description="[R-03] je Schlüssel zusammenführen; null entfernt einen Schlüssel")
    status: Literal["offen", "geliefert"] | None = None


class Stornieren(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grund: str = Field(description="Pflicht, nicht leer")


class LieferungNeu(BaseModel):
    """POST /bestellungen/{id}/lieferungen [B-02] [P-18]. Kein `garantie_bis` (rechnet die Datenbank)."""

    model_config = ConfigDict(extra="forbid")
    lieferdatum: Datum
    lieferschein_nr: str | None = None
    umfang: str | None = None
    projekt_id: int | None = Field(default=None, description="null = Projekt der Bestellung")
    vk_netto: Betrag | None = Field(default=None, description="Anteil am VK der Bestellung")
    ek_netto: Betrag | None = Field(default=None, description="Anteil am EK; nur mit preise.ek_sehen")
    garantie_monate: int | None = Field(default=None, ge=0, le=1200, description="null = Einstellung garantie_monate_standard")
    letzte_lieferung: bool = Field(default=False, description="true: Bestellung danach auf geliefert")


class LieferungAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lieferdatum: Datum | None = None
    lieferschein_nr: str | None = None
    umfang: str | None = None
    projekt_id: int | None = None
    vk_netto: Betrag | None = None
    ek_netto: Betrag | None = None
    garantie_monate: int | None = Field(default=None, ge=0, le=1200)


# ---------------------------------------------------------------- Ausgaben


class LieferantKurz(BaseModel):
    id: int
    name: str
    sichtbar: bool | None = None


class AngebotVerweis(BaseModel):
    id: int
    nummer: str
    lexware_nummer: str | None = None


class BestellungVerweis(BaseModel):
    id: int
    nummer: str
    kunde: FirmaKurz | None = None
    lieferant: FirmaKurz | None = None


class LieferungAusgabe(BaseModel):
    id: int
    bestellung: BestellungVerweis
    lieferdatum: date
    lieferschein_nr: str | None
    umfang: str | None
    projekt: ProjektKurz | None
    projekt_abweichend: bool
    vk_netto: Zahl | None
    ek_netto: Zahl | None = None
    garantie_monate: int
    garantie_bis: date
    in_garantie: bool
    reklamationen: int
    erstellt_am: datetime
    geaendert_am: datetime


class Projektwert(BaseModel):
    projekt: ProjektKurz | None
    vk_netto: Zahl | None
    herkunft: Literal["anteil", "rest"]
    ek_netto: Zahl | None = None


class RechnungKurz(BaseModel):
    id: int
    art: str
    nummer: str
    rechnungsdatum: date
    betrag_netto: Zahl


class ProjektwertKurz(BaseModel):
    """[B-02] Wert einer Bestellung für das gefilterte Projekt (v_bestellung_projekt: Anteile + Rest)."""

    vk_netto: Zahl | None
    ek_netto: Zahl | None = None


class BestellungKurz(BaseModel):
    id: int
    nummer: str
    geschaeftsjahr: int
    bestelldatum: date
    kunde: FirmaKurz
    lieferant: LieferantKurz
    projekt: ProjektKurz | None
    verkaeufer: BenutzerKurz | None
    konditionen: str | None
    vk_netto: Zahl | None
    status: str
    lieferstatus: Lieferstatus
    anzahl_lieferungen: int
    rolle: Literal["kunde", "lieferant"] | None = None
    projektwert: ProjektwertKurz | None = None
    ek_netto: Zahl | None = None
    marge_eur: Zahl | None = None
    marge_pct: Zahl | None = None


class BestellungAusgabe(BaseModel):
    id: int
    nummer: str
    geschaeftsjahr: int
    kunde: FirmaKurz
    lieferant: LieferantKurz
    projekt: ProjektKurz | None
    angebot: AngebotVerweis | None
    verkaeufer: BenutzerKurz | None
    bestelldatum: date
    liefertermin: date | None
    konditionen: str | None
    vk_netto: Zahl | None
    status: str
    lieferstatus: Lieferstatus
    storno_grund: str | None
    anzahl_lieferungen: int
    letzte_lieferung: date | None
    vk_aufgeteilt: Zahl
    ek_netto: Zahl | None = None
    marge_eur: Zahl | None = None
    marge_pct: Zahl | None = None
    ek_aufgeteilt: Zahl | None = None
    lieferungen: list[LieferungAusgabe]
    projektwerte: list[Projektwert]
    rechnungen: list[RechnungKurz]
    dokumente: int
    hinweise: list[str] | None = None
    notiz: str | None
    zusatzfelder: dict = Field(description="[R-03] nur aktive Felder")
    zusatzfelder_inaktiv: dict = Field(default_factory=dict, description="[R-03] Werte deaktivierter Felder, nur lesend")
    zusatzfelder_fehlend: list[str] = Field(default_factory=list, description="[R-03] aktive Pflichtfelder ohne Wert")
    erstellt_am: datetime
    geaendert_am: datetime


class Lieferant(BaseModel):
    id: int
    name: str
    ort: str | None


class Zeitraum(BaseModel):
    von: date
    bis: date


class Kennzahlen(BaseModel):
    anzahl: int
    vk_netto: Zahl
    ek_netto: Zahl | None = None
    marge_eur: Zahl | None = None
    marge_pct: Zahl | None = None
    anzahl_ohne_ek: int | None = None


class Veraenderung(BaseModel):
    anzahl: int
    anzahl_pct: Zahl | None
    vk_netto: Zahl
    vk_pct: Zahl | None
    ek_netto: Zahl | None = None
    ek_pct: Zahl | None = None
    marge_eur: Zahl | None = None
    marge_eur_pct: Zahl | None = None
    marge_pct_punkte: Zahl | None = None
    anzahl_ohne_ek: int | None = None


class MonatsWerte(BaseModel):
    anzahl: int
    vk_netto: Zahl
    marge_eur: Zahl | None = None


class Monat(BaseModel):
    monat: str
    aktuell: MonatsWerte
    vorjahr_werte: MonatsWerte


class Vergleich(BaseModel):
    gj: int
    vorjahr: int
    vergleich: Literal["zeitraum", "ganzes_jahr"]
    stichtag: date
    zeitraum: Zeitraum
    vorjahr_zeitraum: Zeitraum
    aktuell: Kennzahlen
    vorjahr_werte: Kennzahlen
    veraenderung: Veraenderung
    monate: list[Monat]


class VorschlagKopf(BaseModel):
    kunde_firma_id: int
    projekt_id: int | None
    verkaeufer_id: int | None


class VorschlagLieferant(BaseModel):
    id: int
    name: str
    ist_lieferant: bool


class VorschlagOption(BaseModel):
    position_id: int
    pos_nr: int
    text: str
    vk_gesamt: Zahl
    ek_gesamt: Zahl | None = None


class VorschlagGruppe(BaseModel):
    lieferant: VorschlagLieferant | None
    vk_netto: Zahl
    anzahl_positionen: int
    ek_netto: Zahl | None = None
    anzahl_ohne_ek: int | None = None
    optionen: list[VorschlagOption]


class VorschlagAngebot(BaseModel):
    id: int
    nummer: str
    firma: FirmaKurz
    projekt: ProjektKurz | None
    annahme_bemerkung: str | None


class BestehendeBestellung(BaseModel):
    id: int
    nummer: str
    lieferant: FirmaKurz
    vk_netto: Zahl | None
    lieferstatus: Lieferstatus


class Bestellvorschlag(BaseModel):
    angebot: VorschlagAngebot
    vorschlag: VorschlagKopf
    gruppen: list[VorschlagGruppe]
    bestehende_bestellungen: list[BestehendeBestellung]

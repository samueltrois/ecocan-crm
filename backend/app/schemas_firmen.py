"""Pydantic-Schemas für Firmen, Konzerne, Freigaben und Auswahllisten [K-01] bis [K-04] [K-06] [K-08] [K-11] [K-12] [R-02] [R-03]."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

E164 = r"^\+[1-9][0-9]{4,14}$"
T = TypeVar("T")


class Seite(BaseModel, Generic[T]):
    """Einheitlicher Umschlag für Listen mit Seitenblättern (?seite=&pro_seite=)."""

    eintraege: list[T]
    gesamt: int = Field(description="Anzahl aller Treffer über alle Seiten")
    seite: int
    pro_seite: int


class WertKurz(BaseModel):
    code: str
    bezeichnung: str


class BenutzerKurz(BaseModel):
    id: int
    kuerzel: str
    name: str


class KonzernKurz(BaseModel):
    id: int
    name: str


# ---------------------------------------------------------------- Auswahllisten [R-03] [T-04]


class AuswahlwertAusgabe(BaseModel):
    id: int
    code: str
    bezeichnung: str
    uebersetzungen: dict
    sortierung: int
    aktiv: bool
    system: bool
    merkmale: dict


class AuswahllisteAusgabe(BaseModel):
    code: str
    bezeichnung: str
    erweiterbar: bool
    system: bool
    werte: list[AuswahlwertAusgabe]


# ---------------------------------------------------------------- Firmen


class _FirmaFelder(BaseModel):
    ist_gemeinde: bool | None = Field(default=None, description="[K-02] Gemeinde: ohne Nummer gilt Name + PLZ als eindeutig")
    uid: str | None = Field(default=None, description="[K-02] UID, z. B. 'ATU 123 45678'; wird normalisiert (ATU12345678)")
    firmenbuchnummer: str | None = Field(default=None, description="[K-02] z. B. 'FN 123456 a'; wird normalisiert (123456A)")
    konzern_id: int | None = Field(default=None, description="[K-06] gehört zu Konzern")
    strasse: str | None = None
    plz: str | None = None
    ort: str | None = None
    land: str | None = Field(default=None, pattern=r"^[A-Za-z]{2}$", description="ISO-Code, Standard AT")
    telefon: str | None = Field(default=None, pattern=E164, description="E.164, z. B. +43123456789")
    email: str | None = None
    website: str | None = None
    geo_breite: Decimal | None = Field(default=None, ge=-90, le=90)
    geo_laenge: Decimal | None = Field(default=None, ge=-180, le=180)
    klassifizierung: str | None = Field(default=None, description="[K-11] Code der Liste klassifizierung: a, b, c")
    lead_quelle: str | None = Field(default=None, description="[K-12] Code der Liste lead_quelle")
    tippgeber_firma_id: int | None = None
    tippgeber_person_id: int | None = None
    betreuer_id: int | None = Field(default=None, description="[R-02] betreuender Benutzer")
    besuchsintervall_tage: int | None = Field(default=None, gt=0)
    aktiv: bool | None = None


class FirmaNeu(_FirmaFelder):
    """Neue Firma bzw. Firmenvorschlag [K-01] [K-02] [K-03] [K-04] [K-08] [K-11] [K-12]."""

    name: str = Field(min_length=1)
    status: str = Field(description="[K-08] Pflicht, Code der Liste kundenstatus (angebot, chance, interesse, kontakt_halten, kein_bedarf)")
    naechster_kontakt: date = Field(description="[K-08] Pflichtdatum nächster Kontakt")
    typen: list[str] = Field(default_factory=list, description="[K-01] Codes der Liste firmentyp, mehrere möglich")
    aehnliche_bestaetigt: bool = Field(
        default=False, description="[K-03] true = Neuanlage trotz ähnlicher Firmen ausdrücklich bestätigt"
    )
    uid_pruefung_id: int | None = Field(
        default=None, description="[K-16] Nachweis der VIES-Prüfung (GET /uid/{uid}/pruefung bzw. /firmen/recherche); muss zur UID passen"
    )
    zusatzfelder: dict = Field(default_factory=dict, description="[R-03] eigene Felder (Schlüssel = code aus /felddefinitionen?objekt=firma)")

    @model_validator(mode="after")
    def _geo(self):
        if (self.geo_breite is None) != (self.geo_laenge is None):
            raise ValueError("geo_breite und geo_laenge nur gemeinsam angeben")
        return self


class FirmaAenderung(_FirmaFelder):
    """Teiländerung: nur gesendete Felder werden geändert. `typen` ersetzt alle Typen."""

    name: str | None = Field(default=None, min_length=1)
    status: str | None = None
    naechster_kontakt: date | None = None
    typen: list[str] | None = None
    zusatzfelder: dict | None = Field(default=None, description="[R-03] je Schlüssel zusammenführen; null entfernt einen Schlüssel")


class FirmaAusgabe(BaseModel):
    id: int
    name: str
    name_normalisiert: str
    ist_gemeinde: bool
    uid: str | None
    firmenbuchnummer: str | None
    konzern: KonzernKurz | None
    strasse: str | None
    plz: str | None
    ort: str | None
    land: str
    telefon: str | None
    email: str | None
    website: str | None
    geo_breite: Decimal | None
    geo_laenge: Decimal | None
    status: WertKurz
    naechster_kontakt: date
    klassifizierung: WertKurz | None
    lead_quelle: WertKurz | None
    typen: list[WertKurz]
    tippgeber_firma_id: int | None
    tippgeber_person_id: int | None
    betreuer: BenutzerKurz | None
    besuchsintervall_tage: int | None
    aktiv: bool
    aehnliche_bestaetigt_von: int | None
    aehnliche_bestaetigt_am: datetime | None
    zusatzfelder: dict = Field(description="[R-03] nur aktive Felder")
    zusatzfelder_inaktiv: dict = Field(default_factory=dict, description="[R-03] Werte deaktivierter Felder, nur lesend")
    zusatzfelder_fehlend: list[str] = Field(default_factory=list, description="[R-03] aktive Pflichtfelder ohne Wert")
    erstellt_am: datetime
    erstellt_von: int | None
    geaendert_am: datetime


class AehnlicheFirma(BaseModel):
    id: int | None = Field(description="null, wenn die Firma für Sie nicht sichtbar ist [R-02]")
    name: str
    plz: str | None
    ort: str | None
    aehnlichkeit: float = Field(description="0–1 (Trigramm auf dem normalisierten Namen)")
    sichtbar: bool


class AehnlicheAntwort(BaseModel):
    suchbegriff_normalisiert: str
    treffer: list[AehnlicheFirma]


# ---------------------------------------------------------------- Freigaben [K-04]


class FreigabeAusgabe(BaseModel):
    id: int
    typ: str
    status: str
    erforderliches_recht: str
    daten: dict
    bezug_tabelle: str | None
    bezug_id: int | None
    ergebnis_tabelle: str | None
    ergebnis_id: int | None
    beantragt_von: BenutzerKurz
    beantragt_am: datetime
    entschieden_von: BenutzerKurz | None
    entschieden_am: datetime | None
    kommentar: str | None
    entwurf_id: int | None = Field(default=None, description="[K-21] Herkunft: bestätigter Entwurf (Sprachnotiz/MCP)")
    bezug: dict | None = Field(
        default=None, description='[A-03] [A-06] bei Bezug angebot: {"tabelle": "angebot", "id", "nummer", "firma": {"id", "name"}}'
    )
    hinweise: list[str] = Field(default_factory=list, description="[R-03] nur in der Antwort auf das Entscheiden, z. B. zusatzfeld_verworfen:<code>")


class KiPositionKorrektur(BaseModel):
    """[A-06] Korrektur einer vorgeschlagenen Zeile (Typ ki_angebot). Nicht gesendete Felder = Vorschlag;
    nicht aufgeführte Zeilen werden wie vorgeschlagen übernommen. Unbekannte Felder (z. B. die ganze Vorschlagszeile
    mit artikel_kandidaten, hinweise, text_original, faktor_quelle) werden ignoriert."""

    model_config = ConfigDict(extra="ignore")
    zeile: int = Field(ge=1, description="Nummer der Zeile im Vorschlag (daten.positionen[].zeile)")
    weglassen: bool = False
    text: str | None = Field(default=None, min_length=1, max_length=2000)
    menge: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)] | None = None
    einheit: str | None = Field(default=None, max_length=20)
    ek_einzel: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)] | None = None
    faktor: Annotated[Decimal, Field(gt=0, max_digits=6, decimal_places=3)] | None = Field(default=None, description="geändert = manuell")
    vk_einzel: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)] | None = Field(default=None, description="VK direkt")
    produktgruppe: str | None = Field(default=None, description="Code")
    rabatt_pct: Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)] | None = None
    ist_optional: bool | None = None
    artikel_aktion: Literal["verknuepfen", "neu", "keiner"] | None = None
    artikel_id: int | None = Field(default=None, description="bei verknuepfen: gewählter Artikel (z. B. ein Kandidat)")
    artikel_preis_aktualisieren: bool = Field(default=False, description="ek_listenpreis des Artikels auf diesen EK setzen")


class FreigabeEntscheidung(BaseModel):
    entscheidung: Literal["freigeben", "ablehnen"]
    kommentar: str | None = None
    aehnliche_bestaetigt: bool = Field(
        default=False, description="[K-03] bei Freigabe: Anlage trotz ähnlicher Firmen ausdrücklich bestätigt"
    )
    person_id: int | None = Field(
        default=None,
        description="[K-21] nur bei person_anlage: vorhandene Person verwenden (z. B. Firmenwechsel), statt eine neue "
        "anzulegen – vermeidet Doppeleinträge",
    )
    auswahlwert_id: int | None = Field(
        default=None, description="[R-03] nur bei auswahlwert_anlage: vorhandenen Wert der Liste zuordnen statt neu anlegen"
    )
    bezeichnung: str | None = Field(
        default=None, max_length=200, description="[R-03] nur bei auswahlwert_anlage: Name beim Neuanlegen korrigieren"
    )
    positionen: list[KiPositionKorrektur] | None = Field(
        default=None, max_length=500, description="[A-06] nur bei ki_angebot: Korrekturen je Zeile (Text, Menge, Faktor, VK, "
        "Artikel-Aktion, weglassen)"
    )
    lieferant_firma_id: int | None = Field(default=None, description="[A-06] nur bei ki_angebot: bestätigter Lieferant für neue Artikel")


# ---------------------------------------------------------------- Konzerne [K-06]


class KonzernNeu(BaseModel):
    name: str = Field(min_length=1)
    notiz: str | None = None


class KonzernAenderung(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    notiz: str | None = None


class KonzernAusgabe(BaseModel):
    id: int
    name: str
    name_normalisiert: str
    notiz: str | None
    anzahl_firmen: int = Field(description="Anzahl der für Sie sichtbaren Gesellschaften [R-02]")
    erstellt_am: datetime
    geaendert_am: datetime

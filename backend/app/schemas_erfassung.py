"""Pydantic-Schemas für Sprachnotizen, Entwürfe und Leads [K-21] [K-12] [T-08]."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas_firmen import E164, BenutzerKurz, WertKurz
from app.schemas_personen import FirmaKurz, PersonKurz

# ---------------------------------------------------------------- Aktionen eines Entwurfs [K-21]


class _Aktion(BaseModel):
    model_config = ConfigDict(extra="ignore")


class NotizAktion(_Aktion):
    """Notiz in den Verlauf der Firma (quelle sprachnotiz bzw. mcp)."""

    typ: Literal["notiz"] = "notiz"
    firma_id: int | None = Field(default=None, description="leer = erkannte Firma des Entwurfs")
    person_id: int | None = None
    art: str = Field(default="notiz", description="Liste verlaufsart, z. B. notiz, besuch, sprachnotiz, telefon")
    betreff: str | None = None
    text: str = Field(min_length=1)


class NaechsterKontaktAktion(_Aktion):
    """firma.naechster_kontakt setzen [K-08]."""

    typ: Literal["naechster_kontakt"] = "naechster_kontakt"
    firma_id: int | None = None
    datum: date


class PersonVorschlagAktion(_Aktion):
    """Neuer Ansprechpartner – wird nur als Freigabe (person_anlage) gespeichert [K-21] [K-04]."""

    typ: Literal["person_vorschlag"] = "person_vorschlag"
    firma_id: int | None = None
    anrede: str | None = None
    titel: str | None = None
    vorname: str | None = None
    nachname: str = Field(min_length=1)
    funktion: str | None = None
    abteilung: str | None = None
    telefon: str | None = Field(default=None, pattern=E164)
    mobil: str | None = Field(default=None, pattern=E164)
    email: str | None = None
    notiz: str | None = Field(default=None, description="nur geschäftlich relevant (z. B. Nachfolgerin von …)")


class PersonAenderungen(BaseModel):
    model_config = ConfigDict(extra="forbid")
    funktion: str | None = None
    abteilung: str | None = None
    telefon: str | None = Field(default=None, pattern=E164)
    email: str | None = None
    ist_hauptkontakt: bool | None = None
    bis: date | None = Field(default=None, description="Beschäftigung endet (ausgeschieden)")
    notiz: str | None = Field(default=None, description="wird an person.notiz angehängt (z. B. Pensionierung)")


class PersonAenderungAktion(_Aktion):
    """Geänderter Ansprechpartner – wird nur als Freigabe (person_aenderung) gespeichert [K-21]."""

    typ: Literal["person_aenderung_vorschlag"] = "person_aenderung_vorschlag"
    firma_id: int | None = None
    person_id: int
    beschaeftigung_id: int | None = None
    aenderungen: PersonAenderungen


class LeadAktion(_Aktion):
    """Tipp auf eine andere Firma -> Lead (Quelle kundentipp, Tippgeber) [K-21] [K-12]."""

    typ: Literal["lead"] = "lead"
    quelle: str = Field(default="kundentipp", description="Liste lead_quelle")
    firmenname: str | None = None
    firma_id: int | None = Field(default=None, description="getippte Firma, falls schon im CRM")
    kontaktname: str | None = None
    telefon: str | None = None
    email: str | None = None
    nachricht: str | None = None
    tippgeber_firma_id: int | None = Field(default=None, description="leer = erkannte Firma des Entwurfs (bei kundentipp)")
    tippgeber_person_id: int | None = None


Aktion = Annotated[
    NotizAktion | NaechsterKontaktAktion | PersonVorschlagAktion | PersonAenderungAktion | LeadAktion,
    Field(discriminator="typ"),
]


class EntwurfNeu(BaseModel):
    """[T-08] Einzelaktion(en) als Entwurf, z. B. aus einem MCP-Werkzeug."""

    model_config = ConfigDict(extra="forbid")
    werkzeug: str | None = Field(default=None, description="z. B. notiz_anlegen")
    firma_id: int | None = Field(default=None, description="Firma für Aktionen ohne eigene firma_id")
    aktionen: list[Aktion] = Field(min_length=1)


class EntwurfKorrektur(BaseModel):
    """[K-21] Korrektur vor der Bestätigung. `text` wertet neu aus (ersetzt alle Aktionen);
    `aktionen` ersetzt die Aktionen; `firma_id` setzt die Firma (auch für die Aktionen ohne eigene)."""

    model_config = ConfigDict(extra="forbid")
    text: str | None = Field(default=None, min_length=1)
    firma_id: int | None = None
    aktionen: list[Aktion] | None = None


class EntferntHinweis(BaseModel):
    kategorie: str = Field(description="gesundheit, religion, politik, gewerkschaft, sexualleben, herkunft, …")
    hinweis: str
    anzahl: int


class EntwurfAusgabe(BaseModel):
    id: int
    status: Literal["entwurf", "bestaetigt", "verworfen", "ausgefuehrt", "fehler", "abgelaufen"]
    kanal: str
    werkzeug: str | None
    eingabe_text: str | None = Field(description="Transkript ohne sensible Angaben (Audio wird nie gespeichert)")
    erkannte_firma: FirmaKurz | None
    zusammenfassung: str = Field(description="zum Vorlesen bzw. Anzeigen vor der Bestätigung")
    aktionen: list[dict] = Field(description="geplante Schritte; je Eintrag zusätzlich `beschreibung`")
    entfernt: list[EntferntHinweis] = Field(description="[K-21] nicht übernommene sensible Angaben (nur Kategorie)")
    hinweise: list[str]
    erstellt_am: datetime
    ablauf_am: datetime
    bestaetigt_am: datetime | None
    ausgefuehrt_am: datetime | None
    ergebnis: list[dict] | None = Field(description="nach Ausführung: angelegte Datensätze {typ, tabelle, id}")
    ausgeblendet: bool = Field(default=False, description="[R-02] true: der Entwurf nennt Nicht-Sichtbares, Inhalte fehlen")


# ---------------------------------------------------------------- Leads [K-12] [K-21]

LEAD_STATUS = Literal["neu", "in_bearbeitung", "umgewandelt", "verworfen"]


class LeadNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quelle: str = Field(description="Liste lead_quelle, z. B. kundentipp, messe, website")
    firmenname: str | None = None
    kontaktname: str | None = None
    email: str | None = None
    telefon: str | None = None
    nachricht: str | None = None
    firma_id: int | None = None
    tippgeber_firma_id: int | None = None
    tippgeber_person_id: int | None = None
    zugewiesen_an: int | None = None
    zusatzfelder: dict = Field(default_factory=dict, description="[R-03] eigene Felder (Formular-Weg, Pflicht wird geprüft)")


class LeadAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quelle: str | None = None
    firmenname: str | None = None
    kontaktname: str | None = None
    email: str | None = None
    telefon: str | None = None
    nachricht: str | None = None
    firma_id: int | None = None
    tippgeber_firma_id: int | None = None
    tippgeber_person_id: int | None = None
    zugewiesen_an: int | None = None
    status: Literal["neu", "in_bearbeitung", "verworfen"] | None = Field(
        default=None, description="umgewandelt nur über die Umwandlung (folgt)"
    )
    zusatzfelder: dict | None = Field(default=None, description="[R-03] je Schlüssel zusammenführen; null entfernt einen Schlüssel")


class LeadAusgabe(BaseModel):
    id: int
    eingang_am: datetime
    kanal: str
    quelle: WertKurz
    tippgeber_firma: FirmaKurz | None
    tippgeber_person: PersonKurz | None
    firmenname: str | None
    kontaktname: str | None
    email: str | None
    telefon: str | None
    nachricht: str | None
    firma: FirmaKurz | None
    projekt_id: int | None
    zugewiesen_an: BenutzerKurz | None
    status: LEAD_STATUS
    erstellt_von: BenutzerKurz | None
    erstellt_am: datetime
    geaendert_am: datetime
    zusatzfelder: dict = Field(default_factory=dict, description="[R-03] nur aktive Felder")
    zusatzfelder_inaktiv: dict = Field(default_factory=dict, description="[R-03] Werte deaktivierter Felder, nur lesend")
    zusatzfelder_fehlend: list[str] = Field(default_factory=list, description="[R-03] aktive Pflichtfelder ohne Wert")
    dubletten_hinweis: list[dict] = Field(
        default_factory=list,
        description="[K-20] [K-03] mögliche bestehende Firmen (nur solange keine Firma zugeordnet ist): "
        "{id|null, name, plz, ort, grund: email_ansprechpartner|email_firma|email_domain|name, aehnlichkeit, sichtbar}",
    )

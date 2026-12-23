"""Pydantic-Schemas für Personen, Beschäftigungen, Verlauf, Dokumente und „Heute anrufen“
[K-05] [K-07] [K-09] [K-10] [K-13]."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas_firmen import E164, BenutzerKurz, WertKurz


class FirmaKurz(BaseModel):
    id: int
    name: str


class PersonKurz(BaseModel):
    id: int
    name: str


# ---------------------------------------------------------------- Beschäftigung [K-05] [K-07]


class _BeschaeftigungFelder(BaseModel):
    funktion: str | None = None
    abteilung: str | None = None
    telefon: str | None = Field(default=None, pattern=E164, description="Durchwahl, E.164")
    email: str | None = None
    ist_hauptkontakt: bool | None = None
    zusatzfelder: dict | None = Field(
        default=None, description="[R-03] eigene Felder der Beschäftigung; Neuanlage vollständig, Änderung je Schlüssel (null entfernt)"
    )


class BeschaeftigungNeu(_BeschaeftigungFelder):
    firma_id: int
    von: date | None = None


class BeschaeftigungAenderung(_BeschaeftigungFelder):
    model_config = ConfigDict(extra="forbid")
    von: date | None = None
    bis: date | None = Field(default=None, description="gesetzt = Beschäftigung beendet")


class BeschaeftigungAusgabe(BaseModel):
    id: int
    person_id: int
    firma: FirmaKurz
    funktion: str | None
    abteilung: str | None
    telefon: str | None
    email: str | None
    ist_hauptkontakt: bool
    von: date | None
    bis: date | None
    aktuell: bool = Field(description="true, solange bis leer ist")
    zusatzfelder: dict = Field(default_factory=dict, description="[R-03] nur aktive Felder")
    zusatzfelder_inaktiv: dict = Field(default_factory=dict, description="[R-03] Werte deaktivierter Felder, nur lesend")
    zusatzfelder_fehlend: list[str] = Field(default_factory=list, description="[R-03] aktive Pflichtfelder ohne Wert")


class FirmenwechselEingabe(_BeschaeftigungFelder):
    """[K-07] Alte Beschäftigung endet (bis = datum), neue beginnt (von = datum)."""

    neue_firma_id: int
    beschaeftigung_id: int | None = Field(
        default=None, description="zu beendende Beschäftigung; nur nötig, wenn es mehrere aktuelle gibt"
    )
    datum: date | None = Field(default=None, description="Wechseldatum, Standard heute")


# ---------------------------------------------------------------- Person [K-05]


class PersonNeu(BaseModel):
    anrede: str | None = None
    titel: str | None = None
    vorname: str | None = None
    nachname: str = Field(min_length=1)
    mobil: str | None = Field(default=None, pattern=E164, description="E.164, wandert mit der Person (K-07)")
    notiz: str | None = Field(default=None, description="nur geschäftlich relevante Angaben")
    beschaeftigung: BeschaeftigungNeu | None = Field(default=None, description="optional gleich als Ansprechpartner einer Firma")
    zusatzfelder: dict = Field(default_factory=dict, description="[R-03] eigene Felder der Person")


class PersonAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    anrede: str | None = None
    titel: str | None = None
    vorname: str | None = None
    nachname: str | None = Field(default=None, min_length=1)
    mobil: str | None = Field(default=None, pattern=E164)
    notiz: str | None = None
    werbung_erlaubt: bool | None = Field(
        default=None,
        description="[K-19] true = Einwilligung erteilt (setzt werbung_einwilligung_am, hebt einen Widerspruch auf); "
        "false = Widerspruch (setzt werbung_widerspruch_am)",
    )
    zusatzfelder: dict | None = Field(default=None, description="[R-03] je Schlüssel zusammenführen; null entfernt einen Schlüssel")


class PersonAusgabe(BaseModel):
    id: int
    anrede: str | None
    titel: str | None
    vorname: str | None
    nachname: str
    name: str
    mobil: str | None
    notiz: str | None
    werbung_erlaubt: bool
    werbung_einwilligung_am: datetime | None = None
    werbung_widerspruch_am: datetime | None = None
    anonymisiert_am: datetime | None
    beschaeftigungen: list[BeschaeftigungAusgabe] = Field(description="aktuelle zuerst; nur bei sichtbaren Firmen (R-02)")
    erstellt_am: datetime
    geaendert_am: datetime
    zusatzfelder: dict = Field(default_factory=dict, description="[R-03] nur aktive Felder")
    zusatzfelder_inaktiv: dict = Field(default_factory=dict, description="[R-03] Werte deaktivierter Felder, nur lesend")
    zusatzfelder_fehlend: list[str] = Field(default_factory=list, description="[R-03] aktive Pflichtfelder ohne Wert")


class AnsprechpartnerAusgabe(BaseModel):
    """Eine Beschäftigung mit Personendaten (Ansprechpartner einer Firma)."""

    beschaeftigung_id: int
    person: PersonKurz
    anrede: str | None
    titel: str | None
    vorname: str | None
    nachname: str
    mobil: str | None
    funktion: str | None
    abteilung: str | None
    telefon: str | None
    email: str | None
    ist_hauptkontakt: bool
    von: date | None
    bis: date | None
    aktuell: bool
    zusatzfelder: dict = Field(default_factory=dict, description="[R-03] eigene Felder der Beschäftigung (nur aktive)")


# ---------------------------------------------------------------- Verlauf [K-10] [K-07]


class VerlaufNeu(BaseModel):
    firma_id: int | None = Field(default=None, description="firma_id und/oder projekt_id ist Pflicht")
    projekt_id: int | None = None
    person_id: int | None = None
    art: str = Field(default="notiz", description="Code der Liste verlaufsart (notiz, telefon, email, besuch, …)")
    zeitpunkt: datetime | None = Field(default=None, description="Standard: jetzt")
    betreff: str | None = None
    text: str | None = Field(default=None, description="[K-10] manuelle Notiz; text oder betreff ist Pflicht")


class VerlaufAenderung(BaseModel):
    """firma_id und projekt_id sind nicht änderbar (K-07: der Eintrag bleibt bei seiner Firma)."""

    model_config = ConfigDict(extra="forbid")
    person_id: int | None = None
    art: str | None = None
    zeitpunkt: datetime | None = None
    betreff: str | None = None
    text: str | None = None


class VerlaufAusgabe(BaseModel):
    id: int
    firma: FirmaKurz | None
    projekt_id: int | None
    person: PersonKurz | None
    art: WertKurz
    zeitpunkt: datetime
    betreff: str | None
    text: str | None
    ki_zusammenfassung: str | None
    quelle: str
    email_nachricht_id: int | None
    anruf_id: int | None
    erfasst_von: BenutzerKurz | None
    erstellt_am: datetime
    geaendert_am: datetime


# ---------------------------------------------------------------- Heute anrufen [K-09]



class VerlaufZusammenfassung(VerlaufAusgabe):
    """[K-15] Eintrag mit neuer ki_zusammenfassung; `entfernt` = Kategorien, die der Datenschutz-Filter
    entfernt hat (ohne Text)."""

    entfernt: list[dict] = Field(default_factory=list)

class HeuteAnrufenEintrag(BaseModel):
    firma_id: int
    name: str
    naechster_kontakt: date
    ueberfaellig_tage: int = Field(description="0 = heute fällig; negativ = erst in so vielen Tagen fällig (nur mit `bis`)")
    status: WertKurz
    status_sortierung: int
    klassifizierung: WertKurz | None = Field(description="[K-11] {code, bezeichnung} wie überall")
    klassifizierung_code: str | None = Field(description="veraltet: nur der Code (a, b, c), wie bis Scheibe C in `klassifizierung`")
    telefon: str | None
    betreuer_id: int | None


# ---------------------------------------------------------------- Dokumente [K-13]


class DokumentAusgabe(BaseModel):
    id: int
    dateiname: str
    mime_typ: str
    groesse_bytes: int
    sha256: str
    kategorie: WertKurz | None
    beschreibung: str | None
    firma_id: int | None
    projekt_id: int | None
    reklamation_id: int | None = None  # [P-18]
    angebot_id: int | None = None  # [A-07] z. B. Kategorie angebot_pdf (Anhang beim Versand)
    bestellung_id: int | None = None  # [B-01] Dokument einer Bestellung (sichtbar wie die Bestellung)
    hochgeladen_von: BenutzerKurz | None
    hochgeladen_am: datetime

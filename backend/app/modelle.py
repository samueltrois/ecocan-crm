"""ORM-Abbildung der genutzten Tabellen aus backend/schema.sql [R-01] [T-05] [T-08] [K-01] bis [K-13].

Das Schema selbst kommt aus Alembic-Revision 0001 (schema.sql). Diese Klassen bilden
nur ab, sie erzeugen keine Tabellen. Spalten, die ein Trigger setzt (name_normalisiert,
geaendert_*), tragen FetchedValue; nach dem Schreiben sitzung.refresh() aufrufen.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, Computed, Date, DateTime, FetchedValue, ForeignKey, Integer, LargeBinary, Numeric, SmallInteger, Text
from sqlalchemy import text as sa_text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Basis


class Recht(Basis):
    __tablename__ = "recht"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    bezeichnung: Mapped[str] = mapped_column(Text)
    kennungen: Mapped[str] = mapped_column(Text)


class Rollenvorlage(Basis):
    __tablename__ = "rollenvorlage"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True)
    bezeichnung: Mapped[str] = mapped_column(Text)


class RollenvorlageRecht(Basis):
    __tablename__ = "rollenvorlage_recht"
    rollenvorlage_id: Mapped[int] = mapped_column(ForeignKey("rollenvorlage.id"), primary_key=True)
    recht_code: Mapped[str] = mapped_column(ForeignKey("recht.code"), primary_key=True)


class Team(Basis):
    __tablename__ = "team"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text)


class Benutzer(Basis):
    __tablename__ = "benutzer"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kuerzel: Mapped[str] = mapped_column(Text)
    vorname: Mapped[str] = mapped_column(Text)
    nachname: Mapped[str] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    passwort_hash: Mapped[str | None] = mapped_column(Text)
    rollenvorlage_id: Mapped[int] = mapped_column(ForeignKey("rollenvorlage.id"))
    team_id: Mapped[int | None] = mapped_column(ForeignKey("team.id"))
    ist_verkaeufer: Mapped[bool] = mapped_column(Boolean, default=False)
    nebenstelle: Mapped[str | None] = mapped_column(Text)
    sprache: Mapped[str] = mapped_column(Text, default="de")
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger)

    rollenvorlage: Mapped[Rollenvorlage] = relationship(lazy="joined")

    @property
    def name(self) -> str:
        return " ".join(t for t in (self.vorname, self.nachname) if t).strip()


class BenutzerRecht(Basis):
    __tablename__ = "benutzer_recht"
    benutzer_id: Mapped[int] = mapped_column(ForeignKey("benutzer.id"), primary_key=True)
    recht_code: Mapped[str] = mapped_column(ForeignKey("recht.code"), primary_key=True)
    erlaubt: Mapped[bool] = mapped_column(Boolean)


class Zugangstoken(Basis):
    __tablename__ = "zugangstoken"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    benutzer_id: Mapped[int] = mapped_column(ForeignKey("benutzer.id"))
    art: Mapped[str] = mapped_column(Text)
    name: Mapped[str | None] = mapped_column(Text)
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    gueltig_bis: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    zuletzt_genutzt_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    widerrufen_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ------------------------------------------------------------ Auswahllisten [R-03] [K-01] [K-08] [K-11] [K-12]


class Auswahlliste(Basis):
    __tablename__ = "auswahlliste"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    bezeichnung: Mapped[str] = mapped_column(Text)
    erweiterbar: Mapped[bool] = mapped_column(Boolean)
    system: Mapped[bool] = mapped_column(Boolean)


class Auswahlwert(Basis):
    __tablename__ = "auswahlwert"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    liste: Mapped[str] = mapped_column(ForeignKey("auswahlliste.code"))
    code: Mapped[str] = mapped_column(Text)
    bezeichnung: Mapped[str] = mapped_column(Text)
    uebersetzungen: Mapped[dict] = mapped_column(JSONB, server_default=sa_text("'{}'"))
    sortierung: Mapped[int] = mapped_column(Integer, server_default=sa_text("100"))
    aktiv: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("true"))
    system: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    merkmale: Mapped[dict] = mapped_column(JSONB, server_default=sa_text("'{}'"))


class FeldDefinition(Basis):
    """Eigenes Feld eines der sieben Objekte; Werte in <objekt>.zusatzfelder[code] [R-03] (14.3)."""

    __tablename__ = "feld_definition"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    objekt: Mapped[str] = mapped_column(Text)
    code: Mapped[str] = mapped_column(Text)
    bezeichnung: Mapped[str] = mapped_column(Text)
    uebersetzungen: Mapped[dict] = mapped_column(JSONB, server_default=sa_text("'{}'"))
    datentyp: Mapped[str] = mapped_column(Text)
    auswahlliste: Mapped[str | None] = mapped_column(ForeignKey("auswahlliste.code"))
    pflicht: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    aktiv: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("true"))
    sortierung: Mapped[int] = mapped_column(Integer, server_default=sa_text("100"))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    erstellt_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))


# ------------------------------------------------------------ Firmen, Konzerne, Personen [K-01] bis [K-08]


class Konzern(Basis):
    __tablename__ = "konzern"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    name_normalisiert: Mapped[str] = mapped_column(Text, server_default=FetchedValue(), server_onupdate=FetchedValue())
    notiz: Mapped[str | None] = mapped_column(Text)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger)


class Firma(Basis):
    __tablename__ = "firma"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    name_normalisiert: Mapped[str] = mapped_column(Text, server_default=FetchedValue(), server_onupdate=FetchedValue())
    ist_gemeinde: Mapped[bool] = mapped_column(Boolean, default=False)
    uid: Mapped[str | None] = mapped_column(Text)
    firmenbuchnummer: Mapped[str | None] = mapped_column(Text)
    konzern_id: Mapped[int | None] = mapped_column(ForeignKey("konzern.id"))
    strasse: Mapped[str | None] = mapped_column(Text)
    plz: Mapped[str | None] = mapped_column(Text)
    ort: Mapped[str | None] = mapped_column(Text)
    land: Mapped[str] = mapped_column(Text, default="AT")
    telefon: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(Text)
    geo_breite: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    geo_laenge: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    status_id: Mapped[int] = mapped_column(ForeignKey("auswahlwert.id"))
    naechster_kontakt: Mapped[date] = mapped_column(Date)
    klassifizierung_id: Mapped[int | None] = mapped_column(ForeignKey("auswahlwert.id"))
    lead_quelle_id: Mapped[int | None] = mapped_column(ForeignKey("auswahlwert.id"))
    tippgeber_firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    tippgeber_person_id: Mapped[int | None] = mapped_column(BigInteger)
    betreuer_id: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    besuchsintervall_tage: Mapped[int | None] = mapped_column(Integer)
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True)
    aehnliche_bestaetigt_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    aehnliche_bestaetigt_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    zusatzfelder: Mapped[dict] = mapped_column(JSONB, default=dict)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    erstellt_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger)


class FirmaTyp(Basis):
    __tablename__ = "firma_typ"
    firma_id: Mapped[int] = mapped_column(ForeignKey("firma.id"), primary_key=True)
    typ_id: Mapped[int] = mapped_column(ForeignKey("auswahlwert.id"), primary_key=True)


class Person(Basis):
    __tablename__ = "person"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    anrede: Mapped[str | None] = mapped_column(Text)
    titel: Mapped[str | None] = mapped_column(Text)
    vorname: Mapped[str | None] = mapped_column(Text)
    nachname: Mapped[str] = mapped_column(Text)
    name_normalisiert: Mapped[str] = mapped_column(Text, server_default=FetchedValue(), server_onupdate=FetchedValue())
    mobil: Mapped[str | None] = mapped_column(Text)
    notiz: Mapped[str | None] = mapped_column(Text)
    werbung_erlaubt: Mapped[bool] = mapped_column(Boolean, default=False)
    werbung_einwilligung_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    werbung_widerspruch_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    abmelde_token: Mapped[str] = mapped_column(UUID(as_uuid=False), server_default=FetchedValue())
    anonymisiert_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    zusatzfelder: Mapped[dict] = mapped_column(JSONB, default=dict)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    erstellt_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger)


class Beschaeftigung(Basis):
    __tablename__ = "beschaeftigung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id"))
    firma_id: Mapped[int] = mapped_column(ForeignKey("firma.id"))
    funktion: Mapped[str | None] = mapped_column(Text)
    abteilung: Mapped[str | None] = mapped_column(Text)
    telefon: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    ist_hauptkontakt: Mapped[bool] = mapped_column(Boolean, default=False)
    von: Mapped[date | None] = mapped_column(Date)
    bis: Mapped[date | None] = mapped_column(Date)
    zusatzfelder: Mapped[dict] = mapped_column(JSONB, default=dict)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger)


# ------------------------------------------------------------ Verlauf, Dokumente [K-10] [K-13]


class Verlaufseintrag(Basis):
    __tablename__ = "verlaufseintrag"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    projekt_id: Mapped[int | None] = mapped_column(BigInteger)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    art_id: Mapped[int] = mapped_column(ForeignKey("auswahlwert.id"))
    zeitpunkt: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    betreff: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str | None] = mapped_column(Text)
    ki_zusammenfassung: Mapped[str | None] = mapped_column(Text)
    quelle: Mapped[str] = mapped_column(Text, default="manuell")
    email_nachricht_id: Mapped[int | None] = mapped_column(BigInteger)
    anruf_id: Mapped[int | None] = mapped_column(BigInteger)
    erfasst_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger)


class Dokument(Basis):
    __tablename__ = "dokument"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dateiname: Mapped[str] = mapped_column(Text)
    mime_typ: Mapped[str] = mapped_column(Text)
    groesse_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(Text)
    speicherpfad: Mapped[str] = mapped_column(Text, unique=True)
    kategorie_id: Mapped[int | None] = mapped_column(ForeignKey("auswahlwert.id"))
    beschreibung: Mapped[str | None] = mapped_column(Text)
    firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    projekt_id: Mapped[int | None] = mapped_column(BigInteger)
    angebot_id: Mapped[int | None] = mapped_column(BigInteger)
    bestellung_id: Mapped[int | None] = mapped_column(BigInteger)
    reklamation_id: Mapped[int | None] = mapped_column(BigInteger)
    hochgeladen_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    hochgeladen_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))


# ------------------------------------------------------------ Freigaben, Benachrichtigungen [K-04]


class Freigabe(Basis):
    __tablename__ = "freigabe"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # firma_anlage, person_anlage, person_aenderung, mindestmarge, ki_angebot, ab 0003 auswahlwert_anlage [R-03]
    typ: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="offen")
    erforderliches_recht: Mapped[str] = mapped_column(ForeignKey("recht.code"))
    daten: Mapped[dict] = mapped_column(JSONB)
    bezug_tabelle: Mapped[str | None] = mapped_column(Text)
    bezug_id: Mapped[int | None] = mapped_column(BigInteger)
    ergebnis_tabelle: Mapped[str | None] = mapped_column(Text)
    ergebnis_id: Mapped[int | None] = mapped_column(BigInteger)
    entwurf_id: Mapped[int | None] = mapped_column(BigInteger)
    beantragt_von: Mapped[int] = mapped_column(ForeignKey("benutzer.id"))
    beantragt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    entschieden_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    entschieden_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    kommentar: Mapped[str | None] = mapped_column(Text)


class Benachrichtigung(Basis):
    __tablename__ = "benachrichtigung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    benutzer_id: Mapped[int] = mapped_column(ForeignKey("benutzer.id"))
    art: Mapped[str] = mapped_column(Text)
    titel: Mapped[str] = mapped_column(Text)
    text: Mapped[str | None] = mapped_column(Text)
    bezug_tabelle: Mapped[str | None] = mapped_column(Text)
    bezug_id: Mapped[int | None] = mapped_column(BigInteger)
    schluessel: Mapped[str] = mapped_column(Text, unique=True)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    gelesen_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ------------------------------------------------------------ Leads, Entwürfe [K-12] [K-21] [T-08]


class Lead(Basis):
    __tablename__ = "lead"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    eingang_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    kanal: Mapped[str] = mapped_column(Text)
    quelle_id: Mapped[int] = mapped_column(ForeignKey("auswahlwert.id"))
    tippgeber_firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    tippgeber_person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    veranstaltung_id: Mapped[int | None] = mapped_column(BigInteger)
    firmenname: Mapped[str | None] = mapped_column(Text)
    kontaktname: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    telefon: Mapped[str | None] = mapped_column(Text)
    nachricht: Mapped[str | None] = mapped_column(Text)
    rohdaten: Mapped[dict | None] = mapped_column(JSONB)
    extern_ref: Mapped[str | None] = mapped_column(Text)  # [K-20] Migration 0002, UNIQUE (kanal, extern_ref)
    firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    projekt_id: Mapped[int | None] = mapped_column(BigInteger)
    zugewiesen_an: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    status: Mapped[str] = mapped_column(Text, default="neu")
    zusatzfelder: Mapped[dict] = mapped_column(JSONB, default=dict)
    erstellt_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger)


class ErfassungEntwurf(Basis):
    __tablename__ = "erfassung_entwurf"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    benutzer_id: Mapped[int] = mapped_column(ForeignKey("benutzer.id"))
    kanal: Mapped[str] = mapped_column(Text)
    werkzeug: Mapped[str | None] = mapped_column(Text)
    eingabe_text: Mapped[str | None] = mapped_column(Text)
    erkannt_firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    zusammenfassung: Mapped[str] = mapped_column(Text)
    aktionen: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(Text, default="entwurf")
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    ablauf_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now() + interval '30 minutes'"))
    bestaetigt_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ausgefuehrt_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ergebnis: Mapped[dict | list | None] = mapped_column(JSONB)


# ------------------------------------------------------------ Prio 2: E-Mail, Telefonie, Mailings, Recherche, Touren
# [K-14] [K-16] [K-17] [K-18] [K-19]


class BenutzerVerbindung(Basis):
    __tablename__ = "benutzer_verbindung"
    benutzer_id: Mapped[int] = mapped_column(ForeignKey("benutzer.id"), primary_key=True)
    dienst: Mapped[str] = mapped_column(Text, primary_key=True)
    konto: Mapped[str] = mapped_column(Text)
    token_verschluesselt: Mapped[bytes | None] = mapped_column(LargeBinary)
    delta_mail: Mapped[str | None] = mapped_column(Text)
    delta_kalender: Mapped[str | None] = mapped_column(Text)
    kalender_nachgeholt_bis: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # [P-15] ab 0004
    verbunden_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))


class Textvorlage(Basis):
    __tablename__ = "textvorlage"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    art: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    betreff: Mapped[str | None] = mapped_column(Text)
    inhalt: Mapped[str] = mapped_column(Text)
    sprache: Mapped[str] = mapped_column(Text, default="de")
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True)
    ist_standard: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))  # ab 0005 [A-07]


class EmailNachricht(Basis):
    __tablename__ = "email_nachricht"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    internet_message_id: Mapped[str | None] = mapped_column(Text, unique=True)
    graph_id: Mapped[str | None] = mapped_column(Text)
    postfach_benutzer_id: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    richtung: Mapped[str] = mapped_column(Text)
    herkunft: Mapped[str] = mapped_column(Text)
    absender: Mapped[str] = mapped_column(Text)
    empfaenger: Mapped[list] = mapped_column(JSONB, default=list)
    betreff: Mapped[str | None] = mapped_column(Text)
    inhalt_text: Mapped[str | None] = mapped_column(Text)
    gesendet_am: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    angebot_id: Mapped[int | None] = mapped_column(BigInteger)
    textvorlage_id: Mapped[int | None] = mapped_column(ForeignKey("textvorlage.id"))
    tracking_token: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    erste_oeffnung_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    oeffnungen: Mapped[int] = mapped_column(Integer, default=0)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))


class Anruf(Basis):
    __tablename__ = "anruf"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    anlage_ref: Mapped[str | None] = mapped_column(Text, unique=True)
    richtung: Mapped[str] = mapped_column(Text)
    rufnummer: Mapped[str] = mapped_column(Text)
    benutzer_id: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    beginn: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    dauer_sekunden: Mapped[int | None] = mapped_column(Integer)
    angenommen: Mapped[bool | None] = mapped_column(Boolean)
    erkannt_firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    erkannt_person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    herkunft: Mapped[str] = mapped_column(Text)  # [K-17] Migration 0002: ereignis | waehlen | testanruf
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))


class Mailing(Basis):
    __tablename__ = "mailing"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    textvorlage_id: Mapped[int | None] = mapped_column(ForeignKey("textvorlage.id"))
    betreff: Mapped[str] = mapped_column(Text)
    inhalt: Mapped[str] = mapped_column(Text)
    zielgruppe: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text, default="entwurf")
    geplant_fuer: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    versendet_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erstellt_von: Mapped[int] = mapped_column(ForeignKey("benutzer.id"))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger)


class MailingEmpfaenger(Basis):
    __tablename__ = "mailing_empfaenger"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    mailing_id: Mapped[int] = mapped_column(ForeignKey("mailing.id"))
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id"))
    beschaeftigung_id: Mapped[int | None] = mapped_column(ForeignKey("beschaeftigung.id"))
    status: Mapped[str] = mapped_column(Text, default="offen")
    email_nachricht_id: Mapped[int | None] = mapped_column(ForeignKey("email_nachricht.id"))


class UidPruefung(Basis):
    __tablename__ = "uid_pruefung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    uid: Mapped[str] = mapped_column(Text)
    geprueft_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    gueltig: Mapped[bool | None] = mapped_column(Boolean)
    name: Mapped[str | None] = mapped_column(Text)
    adresse: Mapped[str | None] = mapped_column(Text)
    antwort: Mapped[dict | None] = mapped_column(JSONB)
    geprueft_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))


class Tour(Basis):
    __tablename__ = "tour"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    benutzer_id: Mapped[int] = mapped_column(ForeignKey("benutzer.id"))
    datum: Mapped[date] = mapped_column(Date)
    start_adresse: Mapped[str | None] = mapped_column(Text)
    route: Mapped[dict | None] = mapped_column(JSONB)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))


class TourStopp(Basis):
    __tablename__ = "tour_stopp"
    tour_id: Mapped[int] = mapped_column(ForeignKey("tour.id"), primary_key=True)
    reihenfolge: Mapped[int] = mapped_column(Integer, primary_key=True)
    firma_id: Mapped[int] = mapped_column(ForeignKey("firma.id"))


# ------------------------------------------------------------ Projekte [P-01] bis [P-11] [K-12] [K-21] [Z-01]


class Projekt(Basis):
    """Projekt. `nummer` vergibt ab 0003 der Trigger projekt_nummer_trg (P-JJJJ-NNN) [Z-01];
    einsparung_* sind generierte Spalten [P-16]."""

    __tablename__ = "projekt"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    nummer: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    fremdreferenz: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    beschreibung: Mapped[str | None] = mapped_column(Text)
    phase_id: Mapped[int] = mapped_column(ForeignKey("auswahlwert.id"))
    phase_seit: Mapped[date] = mapped_column(Date, server_default=FetchedValue(), server_onupdate=FetchedValue())
    verantwortlich_id: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    vertriebsweg_id: Mapped[int | None] = mapped_column(ForeignKey("auswahlwert.id"))
    lead_quelle_id: Mapped[int | None] = mapped_column(ForeignKey("auswahlwert.id"))
    tippgeber_firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    tippgeber_person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    veranstaltung_id: Mapped[int | None] = mapped_column(BigInteger)
    budgetpreis: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    wahrscheinlichkeit_pct: Mapped[int | None] = mapped_column(Integer)
    marge_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    vergabemonat: Mapped[date | None] = mapped_column(Date)
    umsetzung_von: Mapped[date | None] = mapped_column(Date)
    umsetzung_bis: Mapped[date | None] = mapped_column(Date)
    wiedervorlage_am: Mapped[date | None] = mapped_column(Date)
    wiedervorlage_notiz: Mapped[str | None] = mapped_column(Text)
    verlustgrund_id: Mapped[int | None] = mapped_column(ForeignKey("auswahlwert.id"))
    mitbewerber_id: Mapped[int | None] = mapped_column(ForeignKey("auswahlwert.id"))
    vergabepreis: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    verbrauch_alt_kwh_jahr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    verbrauch_neu_kwh_jahr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    co2_faktor_g_kwh: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    einsparung_kwh_jahr: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), Computed("verbrauch_alt_kwh_jahr - verbrauch_neu_kwh_jahr", persisted=True)
    )
    einsparung_co2_kg_jahr: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), Computed("round((verbrauch_alt_kwh_jahr - verbrauch_neu_kwh_jahr) * co2_faktor_g_kwh / 1000, 2)", persisted=True)
    )
    als_referenz_freigegeben: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    ki_wahrscheinlichkeit_pct: Mapped[int | None] = mapped_column(Integer)
    ki_begruendung: Mapped[str | None] = mapped_column(Text)
    ki_bewertet_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    zusatzfelder: Mapped[dict] = mapped_column(JSONB, default=dict)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    erstellt_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


class ProjektBeteiligung(Basis):
    __tablename__ = "projekt_beteiligung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    projekt_id: Mapped[int] = mapped_column(ForeignKey("projekt.id"))
    firma_id: Mapped[int] = mapped_column(ForeignKey("firma.id"))
    rolle_id: Mapped[int] = mapped_column(ForeignKey("auswahlwert.id"))
    ansprechpartner_id: Mapped[int | None] = mapped_column(ForeignKey("beschaeftigung.id"))
    ist_rechnungsempfaenger: Mapped[bool] = mapped_column(Boolean, default=False)
    notiz: Mapped[str | None] = mapped_column(Text)


class ProjektProvision(Basis):
    __tablename__ = "projekt_provision"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    projekt_id: Mapped[int] = mapped_column(ForeignKey("projekt.id"))
    benutzer_id: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    partner_firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    anteil_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))


# ------------------------------------------------------------ Block P, Scheibe B [P-10] [P-12] [P-14]


class Rechnung(Basis):
    """Kunden- (ausgang) und Lieferantenrechnung (eingang); negativ = Gutschrift [P-10] [W-01] [W-02].
    geschaeftsjahr ist eine generierte Spalte."""

    __tablename__ = "rechnung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    art: Mapped[str] = mapped_column(Text)
    nummer: Mapped[str] = mapped_column(Text)
    firma_id: Mapped[int] = mapped_column(ForeignKey("firma.id"))
    projekt_id: Mapped[int | None] = mapped_column(ForeignKey("projekt.id"))
    bestellung_id: Mapped[int | None] = mapped_column(ForeignKey("bestellung.id"))
    rechnungsdatum: Mapped[date] = mapped_column(Date)
    betrag_netto: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    geschaeftsjahr: Mapped[int] = mapped_column(Integer, server_default=FetchedValue(), server_onupdate=FetchedValue())
    quelle: Mapped[str] = mapped_column(Text, default="manuell")
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


class Bestellung(Basis):
    """Eigene Bestellung [B-01] [B-02] [B-03] (ab 0007, Architektur 13). `nummer` vergibt der Trigger
    bestellung_nummer_trg (B-JJJJ-NNN, unveränderlich); `geschaeftsjahr` ist generiert. Status offen | geliefert |
    storniert (teilgeliefert wird abgeleitet, v_bestellung_kennzahlen). Regeln prüft bestellung_regeln_trg."""

    __tablename__ = "bestellung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    nummer: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    kunde_firma_id: Mapped[int] = mapped_column(ForeignKey("firma.id"))
    lieferant_firma_id: Mapped[int] = mapped_column(ForeignKey("firma.id"))
    projekt_id: Mapped[int | None] = mapped_column(ForeignKey("projekt.id"))
    angebot_id: Mapped[int | None] = mapped_column(ForeignKey("angebot.id"))
    verkaeufer_id: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    bestelldatum: Mapped[date] = mapped_column(Date)
    konditionen: Mapped[str | None] = mapped_column(Text)
    ek_netto: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    vk_netto: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    geschaeftsjahr: Mapped[int] = mapped_column(SmallInteger, Computed("geschaeftsjahr(bestelldatum)", persisted=True))
    liefertermin: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, server_default=sa_text("'offen'"))
    storno_grund: Mapped[str | None] = mapped_column(Text)
    notiz: Mapped[str | None] = mapped_column(Text)
    zusatzfelder: Mapped[dict] = mapped_column(JSONB, default=dict)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    erstellt_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


class Lieferung(Basis):
    """(Teil-)Lieferung einer Bestellung [B-02] [P-18] (ab 0007). `projekt_id` NULL = Projekt der Bestellung (Erben,
    13.1); ek_netto/vk_netto = Anteil am Bestellwert; `garantie_bis` generiert aus lieferdatum + garantie_monate."""

    __tablename__ = "lieferung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    bestellung_id: Mapped[int] = mapped_column(ForeignKey("bestellung.id"))
    projekt_id: Mapped[int | None] = mapped_column(ForeignKey("projekt.id"), server_onupdate=FetchedValue())
    lieferdatum: Mapped[date] = mapped_column(Date)
    lieferschein_nr: Mapped[str | None] = mapped_column(Text)
    umfang: Mapped[str | None] = mapped_column(Text)
    ek_netto: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    vk_netto: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    garantie_monate: Mapped[int] = mapped_column(SmallInteger)
    garantie_bis: Mapped[date] = mapped_column(
        Date, Computed("((lieferdatum + make_interval(months => garantie_monate::int))::date)", persisted=True)
    )
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


class Ausschreibung(Basis):
    """Ausschreibung je Projekt mit Abgabefrist und Erinnerung n Tage vorher [P-12]."""

    __tablename__ = "ausschreibung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    projekt_id: Mapped[int] = mapped_column(ForeignKey("projekt.id"))
    bezeichnung: Mapped[str] = mapped_column(Text)
    ausschreibende_firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    abgabefrist: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    erinnerung_tage_vorher: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    abgegeben_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notiz: Mapped[str | None] = mapped_column(Text)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


class Aufgabe(Basis):
    """Aufgabe oder Termin je Projekt und/oder Firma [P-14]; outlook_* für den Abgleich [P-15]."""

    __tablename__ = "aufgabe"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    art: Mapped[str] = mapped_column(Text)
    titel: Mapped[str] = mapped_column(Text)
    beschreibung: Mapped[str | None] = mapped_column(Text)
    faellig_am: Mapped[date | None] = mapped_column(Date)
    beginn: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ende: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ort: Mapped[str | None] = mapped_column(Text)
    verantwortlich_id: Mapped[int] = mapped_column(ForeignKey("benutzer.id"))
    firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    projekt_id: Mapped[int | None] = mapped_column(ForeignKey("projekt.id"))
    person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    erledigt_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outlook_event_id: Mapped[str | None] = mapped_column(Text, unique=True)
    outlook_aenderung: Mapped[str | None] = mapped_column(Text)
    outlook_sync_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    erstellt_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


# ------------------------------------------------------------ Block P, Scheibe C [P-17] [P-18]


class Foerderung(Basis):
    """Förderung je Projekt mit Fristen für Antrag und Nachweis [P-17]."""

    __tablename__ = "foerderung"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    projekt_id: Mapped[int] = mapped_column(ForeignKey("projekt.id"))
    programm_id: Mapped[int] = mapped_column(ForeignKey("auswahlwert.id"))
    status: Mapped[str] = mapped_column(Text, default="geplant")
    frist_antrag: Mapped[date | None] = mapped_column(Date)
    frist_nachweis: Mapped[date | None] = mapped_column(Date)
    betrag_beantragt: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    betrag_bewilligt: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    notiz: Mapped[str | None] = mapped_column(Text)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


class Reklamation(Basis):
    """Reklamation oder Garantiefall [P-18]; mit lieferung_id erben projekt_id und lieferant_firma_id (NULL, CHECK
    reklamation_lieferung_ck aus 0007, Architektur 13.9)."""

    __tablename__ = "reklamation"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    art: Mapped[str] = mapped_column(Text)
    firma_id: Mapped[int] = mapped_column(ForeignKey("firma.id"))
    projekt_id: Mapped[int | None] = mapped_column(ForeignKey("projekt.id"))
    lieferung_id: Mapped[int | None] = mapped_column(ForeignKey("lieferung.id"))
    lieferant_firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    gemeldet_am: Mapped[date] = mapped_column(Date, server_default=sa_text("current_date"))
    beschreibung: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="offen")
    erledigt_am: Mapped[date | None] = mapped_column(Date)
    verantwortlich_id: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


# ------------------------------------------------------------ Angebote, Faktoren, Artikel [A-01] bis [A-08] (ab 0005)


class Produktgruppe(Basis):
    __tablename__ = "produktgruppe"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    aktiv: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("true"))


class Aufschlagsfaktor(Basis):
    """Standardfaktor je Produktgruppe und Vertriebsweg [A-02]."""

    __tablename__ = "aufschlagsfaktor"
    produktgruppe_id: Mapped[int] = mapped_column(ForeignKey("produktgruppe.id"), primary_key=True)
    vertriebsweg_id: Mapped[int] = mapped_column(ForeignKey("auswahlwert.id"), primary_key=True)
    faktor: Mapped[Decimal] = mapped_column(Numeric(6, 3))


class ProjektFaktor(Basis):
    """Im Projekt angepasster Faktor [A-02]; gilt nur für den Vertriebsweg des Projekts (12.3)."""

    __tablename__ = "projekt_faktor"
    projekt_id: Mapped[int] = mapped_column(ForeignKey("projekt.id"), primary_key=True)
    produktgruppe_id: Mapped[int] = mapped_column(ForeignKey("produktgruppe.id"), primary_key=True)
    faktor: Mapped[Decimal] = mapped_column(Numeric(6, 3))


class Artikel(Basis):
    """Artikelstamm [A-04] [A-06]; ek_listenpreis nur mit preise.ek_sehen (R-02)."""

    __tablename__ = "artikel"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    lieferant_firma_id: Mapped[int | None] = mapped_column(ForeignKey("firma.id"))
    artikelnummer: Mapped[str | None] = mapped_column(Text)
    hersteller: Mapped[str | None] = mapped_column(Text)
    bezeichnung: Mapped[str] = mapped_column(Text)
    produktgruppe_id: Mapped[int | None] = mapped_column(ForeignKey("produktgruppe.id"))
    einheit: Mapped[str] = mapped_column(Text, server_default=sa_text("'Stk'"))
    ek_listenpreis: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    aktiv: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("true"))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


class Angebot(Basis):
    """Angebot (Kopf). `nummer` vergibt ab 0005 der Trigger angebot_nummer_trg (A-JJJJ-NNN) [A-01];
    Status, Sperren und Mindestmarge prüft der Trigger angebot_regeln_trg (12.5, 12.6)."""

    __tablename__ = "angebot"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    nummer: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    lexware_nummer: Mapped[str | None] = mapped_column(Text)
    firma_id: Mapped[int] = mapped_column(ForeignKey("firma.id"))
    ansprechpartner_id: Mapped[int | None] = mapped_column(ForeignKey("beschaeftigung.id"))
    projekt_id: Mapped[int | None] = mapped_column(ForeignKey("projekt.id"))
    vorlage_angebot_id: Mapped[int | None] = mapped_column(BigInteger)
    version: Mapped[int] = mapped_column(SmallInteger, server_default=sa_text("1"))
    vertriebsweg_id: Mapped[int] = mapped_column(ForeignKey("auswahlwert.id"))
    datum: Mapped[date] = mapped_column(Date, server_default=sa_text("current_date"))
    gueltig_bis: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, server_default=sa_text("'entwurf'"), server_onupdate=FetchedValue())
    einleitung: Mapped[str | None] = mapped_column(Text)
    schlusstext: Mapped[str | None] = mapped_column(Text)
    ersteller_id: Mapped[int] = mapped_column(ForeignKey("benutzer.id"))
    exportiert_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    nachfass_stufe: Mapped[int] = mapped_column(SmallInteger, server_default=sa_text("0"))
    naechstes_nachfassen_am: Mapped[date | None] = mapped_column(Date, server_onupdate=FetchedValue())
    annahme_token: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    angenommen_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    angenommen_name: Mapped[str | None] = mapped_column(Text)
    annahme_bemerkung: Mapped[str | None] = mapped_column(Text)
    zusatzfelder: Mapped[dict] = mapped_column(JSONB, default=dict)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


class AngebotPosition(Basis):
    """Angebotsposition [A-02] [A-03] [A-04]; vk_gesamt/ek_gesamt generiert, CHECK vk = round(ek × faktor, 2)."""

    __tablename__ = "angebot_position"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    angebot_id: Mapped[int] = mapped_column(ForeignKey("angebot.id"))
    pos_nr: Mapped[int] = mapped_column(Integer)
    artikel_id: Mapped[int | None] = mapped_column(ForeignKey("artikel.id"))
    produktgruppe_id: Mapped[int | None] = mapped_column(ForeignKey("produktgruppe.id"))
    text: Mapped[str] = mapped_column(Text)
    menge: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    einheit: Mapped[str] = mapped_column(Text, server_default=sa_text("'Stk'"))
    ek_einzel: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    faktor: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))
    faktor_quelle: Mapped[str | None] = mapped_column(Text)
    vk_einzel: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    rabatt_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), server_default=sa_text("0"))
    ist_optional: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    vk_gesamt: Mapped[Decimal] = mapped_column(Numeric(14, 2), Computed("round(menge * vk_einzel * (1 - rabatt_pct / 100), 2)", persisted=True))
    ek_gesamt: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), Computed("round(menge * ek_einzel, 2)", persisted=True))


class LexwareExportprofil(Basis):
    """Exportprofil für Lexware [A-01] (Tabelle aus 0001, Beispielprofil aus 0005, Architektur 12.11)."""

    __tablename__ = "lexware_exportprofil"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    format: Mapped[str] = mapped_column(Text)
    trennzeichen: Mapped[str] = mapped_column(Text, server_default=sa_text("';'"))
    dezimaltrenner: Mapped[str] = mapped_column(Text, server_default=sa_text("','"))
    zeichensatz: Mapped[str] = mapped_column(Text, server_default=sa_text("'windows-1252'"))
    kopfzeile: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("true"))
    spalten: Mapped[list] = mapped_column(JSONB)
    ist_standard: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue(), server_onupdate=FetchedValue())
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue(), server_onupdate=FetchedValue())


class LexwareExport(Basis):
    """Protokoll der Exporte [A-01] (ohne Protokoll-Trigger, die Tabelle ist selbst das Protokoll, 10.1)."""

    __tablename__ = "lexware_export"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    angebot_id: Mapped[int] = mapped_column(ForeignKey("angebot.id"))
    profil_id: Mapped[int] = mapped_column(ForeignKey("lexware_exportprofil.id"))
    dateiname: Mapped[str] = mapped_column(Text)
    zeilen: Mapped[int] = mapped_column(Integer)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    erstellt_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))


class SollWert(Basis):
    """Soll je Geschäftsjahr und Kalendermonat: gesamt, Team oder Verkäufer [W-01] (Tabelle aus 0001, CHECK GJ ab 0010)."""

    __tablename__ = "soll_wert"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    geschaeftsjahr: Mapped[int] = mapped_column(SmallInteger)
    monat: Mapped[int] = mapped_column(SmallInteger)       # Kalendermonat (GJ 2026 + 1 = Januar 2027)
    benutzer_id: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    team_id: Mapped[int | None] = mapped_column(ForeignKey("team.id"))
    betrag: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class Bericht(Basis):
    """Monatsbericht [W-05] (ohne Protokoll-Trigger, erzeugter Inhalt, 10.1); ki_hinweise [{text, ek}] ab 0010."""

    __tablename__ = "bericht"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    art: Mapped[str] = mapped_column(Text, default="monatsbericht")
    zeitraum_von: Mapped[date] = mapped_column(Date)
    zeitraum_bis: Mapped[date] = mapped_column(Date)
    inhalt: Mapped[dict] = mapped_column(JSONB)
    ki_hinweise: Mapped[list] = mapped_column(JSONB, default=list)
    ki_status: Mapped[str] = mapped_column(Text, default="ok")
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sa_text("now()"))
    erstellt_von: Mapped[int | None] = mapped_column(ForeignKey("benutzer.id"))
    versendet_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    empfaenger: Mapped[list] = mapped_column(JSONB, default=list)

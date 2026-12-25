"""KI-Adapter: Auswertung einer Sprachnotiz (Text -> strukturierte Angaben) [K-21] [K-15] [T-08].

Auswahl per Umgebungsvariable KI_ADAPTER:
* `test` (Standard): regelbasiert und deterministisch, ohne Netz (app/integrationen/ki/test.py)
* `ollama`: lokale KI (KI_URL, KI_MODELL) – Anbindung folgt in Phase 6
* `anthropic` bzw. `claude`: Claude-API (KI_API_KEY, KI_MODELL) – Anbindung folgt in Phase 6

Der Adapter liefert nur Texte und Daten (Firmenname, Personenname, Funktion, Datum). Die API
ordnet sie mit den Rechten des Nutzers (R-02) Firmen und Personen zu. Die Datenschutz-Prüfung
(app/datenschutz.py) läuft vor und nach dem Adapter in der API, unabhängig vom Adapter.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Protocol

from app.config import einstellungen
from app.integrationen import AdapterNichtKonfiguriert

# Anweisung an echte KI-Dienste (Phase 6); der Test-Adapter hält sie durch Regeln ein.
ANWEISUNG_DATENSCHUTZ = (
    "Übernimm private Angaben nur, wenn sie geschäftlich relevant sind (z. B. Pensionierung, Nachfolger, "
    "Elternkarenz als Abwesenheit). Übernimm keine Angaben zu Gesundheit, Religion, politischer Meinung, "
    "Gewerkschaft, sexueller Orientierung, ethnischer Herkunft oder Straftaten (Art. 9/10 DSGVO)."
)


@dataclass
class PersonAngabe:
    nachname: str
    anrede: str | None = None  # Herr / Frau
    titel: str | None = None
    vorname: str | None = None
    funktion: str | None = None
    firmenname: str | None = None  # None = besuchte Firma
    hinweis: str | None = None  # geschäftlich relevant, z. B. „geht im Juni in Pension“
    ausgeschieden: bool = False
    telefon: str | None = None
    email: str | None = None


@dataclass
class TippAngabe:
    firmenname: str | None
    beschreibung: str
    tippgeber_name: str | None = None


@dataclass
class Auswertung:
    firmenname: str | None = None
    besuch: bool = False
    notiz: str | None = None
    personen: list[PersonAngabe] = field(default_factory=list)
    tipps: list[TippAngabe] = field(default_factory=list)
    naechster_kontakt: date | None = None
    hinweise: list[str] = field(default_factory=list)


@dataclass
class KiKontext:
    heute: date


@dataclass
class ProjektKennzahlen:
    """[P-19] Kennzahlen eines Projekts für die Abschlusschance, bewusst ohne Namen (Datenschutz, 11.8)."""

    phase: str                                  # Code der Projektphase
    tage_in_phase: int
    tage_seit_letztem_kontakt: int | None       # None = noch kein Verlaufseintrag
    kontakte_90_tage: int
    wiedervorlage_ueberfaellig_tage: int        # 0 = nicht überfällig
    budget_vorhanden: bool
    offene_ausschreibung: bool


@dataclass
class Abschlusschance:
    pct: int
    begruendung: str


@dataclass
class PdfZeile:
    """[A-06] Eine Position aus einem Lieferanten-PDF (12.13)."""

    bezeichnung: str
    menge: Decimal
    einheit: str = "Stk"
    ek_einzel: Decimal | None = None     # Einkaufspreis netto je Einheit (nach Lieferantenrabatt)
    artikelnummer: str | None = None
    hersteller: str | None = None


@dataclass
class PdfAuswertung:
    """[A-06] Ergebnis von pdf_auslesen: Zeilen und der erkannte Lieferant."""

    zeilen: list[PdfZeile]
    lieferant_name: str | None = None
    lieferant_uid: str | None = None
    hinweise: list[str] = field(default_factory=list)   # z. B. "Seite 3 nicht lesbar"


@dataclass
class GruppeAuswahl:
    """[A-06] (12.16) Eine aktive Produktgruppe für produktgruppe_vorschlagen: nur Code und Name."""

    code: str
    name: str


DATENSCHUTZ_DOKUMENTE = (
    "Lieferanten-PDFs werden nur an einen externen KI-Dienst geschickt, wenn KI_DOKUMENTE_EXTERN=true gesetzt ist "
    "(Datenschutz)."
)
EXTERNE_ADAPTER = {"anthropic", "claude"}


def dokumente_an_adapter_erlaubt(adapter_name: str) -> None:
    """[A-06] (12.8) Datenschutz-Sperre: Ein externer KI-Dienst bekommt keine Dokumente (Lieferanten-PDF mit
    Einkaufspreisen und Kontaktdaten), solange KI_DOKUMENTE_EXTERN nicht true ist. test und ollama (lokal) sind frei."""
    if adapter_name in EXTERNE_ADAPTER and not einstellungen().ki_dokumente_extern:
        raise AdapterNichtKonfiguriert("ki", adapter_name, DATENSCHUTZ_DOKUMENTE)


class KiAdapter(Protocol):
    name: str

    def sprachnotiz_auswerten(self, text: str, kontext: KiKontext) -> Auswertung: ...

    def zusammenfassen(self, text: str, kontext: KiKontext) -> str:
        """[K-15] Kurzfassung eines Gesprächs bzw. einer Notiz (Text ohne sensible Angaben)."""
        ...

    def abschlusschance(self, kennzahlen: ProjektKennzahlen, kontext: KiKontext) -> Abschlusschance:
        """[P-19] Abschlusschance in Prozent mit kurzer Begründung (zusätzlich zur Schätzung des Verkäufers)."""
        ...

    def pdf_auslesen(self, pdf: bytes, kontext: KiKontext) -> PdfAuswertung:
        """[A-06] Positionen (Artikelnummer, Bezeichnung roh, Menge, Einheit, EK) und Lieferant aus einem PDF."""
        ...

    def texte_glaetten(self, texte: list[str], kontext: KiKontext) -> list[str]:
        """[A-06] Bezeichnungen lesbar machen; gleiche Länge und Reihenfolge, Zahlen und Maße unverändert."""
        ...

    def produktgruppe_vorschlagen(self, texte: list[str], gruppen: list[GruppeAuswahl], kontext: KiKontext) -> list[str | None]:
        """[A-06] (12.16) Je Text der Code einer der übergebenen Gruppen oder None; gleiche Länge und Reihenfolge.
        Der Adapter bekommt nur die geglätteten Positionstexte und Code/Name der aktiven Gruppen."""
        ...

    def bericht_hinweise(self, kennzahlen: dict, kontext: KiKontext) -> list[str]:
        """[W-05] (15.8) Auffälligkeiten zum Monatsbericht. `kennzahlen["teil"]` ist „allgemein“ (ohne EK-Werte) oder „margen“
        (nur EK-/Margenwerte). Enthält nie Firmen-, Konzern- oder Personennamen, Verkäufer nur als Kürzel.
        Ein echter Dienst muss im Prompt erfahren: `marge_rechnung_*` umfasst nur Rechnungen mit Gegenstück (15.14)."""
        ...


class _NichtKonfiguriert:
    name = "?"
    bezeichnung = "?"

    def sprachnotiz_auswerten(self, text: str, kontext: KiKontext) -> Auswertung:
        self._fehlt()

    def zusammenfassen(self, text: str, kontext: KiKontext) -> str:
        self._fehlt()

    def abschlusschance(self, kennzahlen: ProjektKennzahlen, kontext: KiKontext) -> Abschlusschance:
        self._fehlt()

    def pdf_auslesen(self, pdf: bytes, kontext: KiKontext) -> PdfAuswertung:
        dokumente_an_adapter_erlaubt(self.name)   # [A-06] Datenschutz vor jedem Versand eines Dokuments
        self._fehlt()

    def texte_glaetten(self, texte: list[str], kontext: KiKontext) -> list[str]:
        dokumente_an_adapter_erlaubt(self.name)
        self._fehlt()

    def produktgruppe_vorschlagen(self, texte: list[str], gruppen: list[GruppeAuswahl], kontext: KiKontext) -> list[str | None]:
        dokumente_an_adapter_erlaubt(self.name)   # [A-06] Positionstexte aus dem Dokument: gleiche Sperre (12.16)
        self._fehlt()

    def bericht_hinweise(self, kennzahlen: dict, kontext: KiKontext) -> list[str]:
        self._fehlt()

    def _fehlt(self):
        raise AdapterNichtKonfiguriert(
            "ki",
            self.name,
            f"Der KI-Dienst „{self.bezeichnung}“ ist nicht konfiguriert. Die Anbindung folgt, sobald der "
            "KI-Dienst festgelegt ist (Phase 6). Bis dahin KI_ADAPTER=test verwenden.",
        )


class OllamaAdapter(_NichtKonfiguriert):
    """Lokale KI über Ollama (KI_URL, KI_MODELL). Anbindung in Phase 6."""

    name = "ollama"
    bezeichnung = "Ollama"


class ClaudeAdapter(_NichtKonfiguriert):
    """Claude über die Anthropic-API (KI_API_KEY, KI_MODELL). Anbindung in Phase 6."""

    name = "anthropic"
    bezeichnung = "Claude (Anthropic)"


def ki_adapter() -> KiAdapter:
    wahl = (einstellungen().ki_adapter or "test").strip().lower()
    if wahl == "test":
        from app.integrationen.ki.test import TestAdapter

        return TestAdapter()
    if wahl == "ollama":
        return OllamaAdapter()
    if wahl in ("anthropic", "claude"):
        return ClaudeAdapter()
    raise AdapterNichtKonfiguriert("ki", wahl, f"Unbekannter KI-Adapter „{wahl}“ (erlaubt: test, ollama, anthropic).")

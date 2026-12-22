"""Lieferanten-PDF regelbasiert auslesen und Texte glätten (KI-Adapter `test`) [A-06] (Architektur 12.13).

* Text-Extraktion lokal mit pypdf (reines Python, keine Systempakete, kein Netz).
* Positionszeilen der Form `ArtNr  Bezeichnung  Menge Einheit  Preis` (Spalten durch mindestens zwei
  Leerzeichen getrennt, Preis im deutschen Format, z. B. 1.250,00).
* Lieferant: erste Textzeile; UID aus „UID: ATU12345678“.
* Glätten deterministisch: Mehrfach-Leerzeichen entfernen, Großschrift in normale Schreibung, Abkürzungen aus
  einer festen Liste ausschreiben. Zahlen, Maße und Artikelnummern bleiben unverändert.
"""

import io
import logging
import re
from decimal import Decimal, InvalidOperation

from app.integrationen.ki import PdfAuswertung, PdfZeile

log = logging.getLogger("ecocan.ki.pdf")

_PREIS = r"\d{1,3}(?:\.\d{3})+,\d{2,4}|\d+,\d{2,4}|\d+"
ZEILE = re.compile(
    rf"^(?P<nr>[A-Za-z0-9][\w./-]*)\s{{2,}}(?P<text>\S.*?)\s{{2,}}(?P<menge>\d+(?:,\d{{1,3}})?)\s+"
    rf"(?P<einheit>[A-Za-zÄÖÜäöü²³]{{1,6}}\.?)\s{{2,}}(?P<preis>{_PREIS})\s*(?:EUR|€)?$"
)
UID = re.compile(r"\bUID(?:-Nr\.?)?\s*:?\s*(?P<uid>[A-Z]{2}[A-Z0-9]{8,12})\b")

# feste Abkürzungsliste (Großschrift, wie in Lieferanten-PDFs üblich)
ABKUERZUNGEN = {
    "LED-PL.": "LED-Panel",
    "PL.": "Panel",
    "HALLENSTR.": "Hallenstrahler",
    "DECKENMONT.": "Deckenmontage",
    "TLN.": "Teilnehmer",
    "ALU": "Aluminium",
    "BEL.": "Beleuchtung",
    "LST.": "Leuchte",
    "ANSCHL.": "Anschluss",
    "STK.": "Stück",
    "INKL.": "inkl.",
    "ZUB.": "Zubehör",
}
GROSS_BLEIBT = {"LED", "DALI", "UGR", "IP", "CRI", "RGB", "DMX", "KNX", "PIR", "USB", "EVG", "KVG", "NOT", "DIN", "EN"}


def zahl_de(wert: str) -> Decimal | None:
    try:
        return Decimal(wert.replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None


def pdf_seiten_texte(pdf: bytes) -> list[str]:
    from pypdf import PdfReader

    leser = PdfReader(io.BytesIO(pdf))
    return [(seite.extract_text() or "") for seite in leser.pages]


def pdf_auslesen_regeln(pdf: bytes) -> PdfAuswertung:
    """Zeilen und Lieferant aus der Textebene des PDFs (deterministisch)."""
    try:
        seiten = pdf_seiten_texte(pdf)
    except Exception:  # noqa: BLE001 – kaputtes PDF: keine Zeilen, Hinweis
        log.info("PDF konnte nicht gelesen werden")
        return PdfAuswertung(zeilen=[], hinweise=["PDF nicht lesbar"])
    a = PdfAuswertung(zeilen=[])
    for nr, text in enumerate(seiten, start=1):
        if not text.strip():
            a.hinweise.append(f"Seite {nr} nicht lesbar")
            continue
        for zeile in text.splitlines():
            z = zeile.strip()
            if not z:
                continue
            if a.lieferant_name is None:
                a.lieferant_name = re.sub(r"\s{2,}", " ", z)
            if a.lieferant_uid is None and (m := UID.search(z)):
                a.lieferant_uid = m.group("uid")
            m = ZEILE.match(z)
            if m is None:
                continue
            menge = zahl_de(m.group("menge"))
            if menge is None or menge <= 0:
                continue
            a.zeilen.append(PdfZeile(bezeichnung=m.group("text").strip(), menge=menge, einheit=m.group("einheit").rstrip("."),
                                     ek_einzel=zahl_de(m.group("preis")), artikelnummer=m.group("nr")))
    return a


def _wort(w: str) -> str:
    if w in ABKUERZUNGEN:
        return ABKUERZUNGEN[w]
    if re.search(r"\d", w):
        return re.sub(r"(?<=\d)X(?=\d)", "×", w)          # 60X60 -> 60×60, Ziffern bleiben
    if "-" in w.strip("-"):
        return "-".join(_wort(t) if t else t for t in w.split("-"))   # LED-HALLENSTR. -> LED-Hallenstrahler
    kern = w.strip(".,;:()")
    if kern.upper() in GROSS_BLEIBT or len(kern) <= 2 or not kern.isalpha() or not kern.isupper():
        return w
    return w.replace(kern, kern.capitalize())


def text_glaetten(text: str) -> str:
    """Mehrfach-Leerzeichen weg, Großschrift -> normale Schreibung, Abkürzungen ausschreiben."""
    worte = re.sub(r"\s+", " ", text).strip().split(" ")
    return " ".join(_wort(w) for w in worte if w)

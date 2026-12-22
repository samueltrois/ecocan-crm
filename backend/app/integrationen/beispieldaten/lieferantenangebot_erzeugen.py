"""Erzeugt das synthetische Beispiel-PDF eines fiktiven Lieferanten [A-06] (Architektur 12.13).

Keine echten Daten: Firma, Adresse, UID und Artikel sind erfunden. Aufruf (im Ordner backend):

    uv run python -m app.integrationen.beispieldaten.lieferantenangebot_erzeugen

Jede Positionszeile steht als ein Text in Courier, Spalten durch mindestens zwei Leerzeichen getrennt:
`ArtNr  Bezeichnung  Menge Einheit  Preis` (Preis = EK netto je Einheit, deutsches Zahlenformat).
"""

from pathlib import Path

from fpdf import FPDF

ZIEL = Path(__file__).with_name("lieferantenangebot_beispiel.pdf")

KOPF = [
    "Leuchten Muster GmbH",
    "Beispielgasse 12, 1234 Musterstadt",
    "UID: ATU12345678",
    "",
    "ANGEBOT Nr. LM-2026-0815 vom 01.12.2026",
    "",
]
ZEILEN = [
    ("P6060-40", "LED-PL. 60X60 4000K UGR<19", "12 Stk", "84,50"),
    ("HB-150-840", "LED-HALLENSTR. 150W 840 IP65", "8 Stk", "189,00"),
    ("BM-360", "BEWEGUNGSMELDER  360 GRAD DECKENMONT.", "6 Stk", "32,90"),
    ("MS-ALU-3", "MONTAGESCHIENE ALU 3M", "20 m", "7,45"),
    ("LS-DALI-64", "LICHTSTEUERUNG DALI 64 TLN.", "1 Stk", "1.250,00"),
]
FUSS = ["", "Alle Preise netto in EUR zzgl. USt., gueltig 30 Tage.", "Zahlungsziel 30 Tage netto."]


def pdf_bytes(zeilen=ZEILEN, kopf=KOPF, fuss=FUSS) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_creator("EcoCan CRM Testdaten")
    pdf.add_page()
    pdf.set_font("Courier", size=10)
    for z in kopf:
        pdf.cell(0, 6, z, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"{'Art.-Nr.':<12}  {'Bezeichnung':<38}  {'Menge':>9}  {'EK netto':>10}", new_x="LMARGIN", new_y="NEXT")
    for nr, text, menge, preis in zeilen:
        pdf.cell(0, 6, f"{nr:<12}  {text:<38}  {menge:>9}  {preis:>10}", new_x="LMARGIN", new_y="NEXT")
    for z in fuss:
        pdf.cell(0, 6, z, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


if __name__ == "__main__":
    ZIEL.write_bytes(pdf_bytes())
    print(f"geschrieben: {ZIEL}")

"""Referenzliste auf Knopfdruck [P-16] (docs/architektur.md 11.2).

Nur Projekte mit Phase „abgeschlossen“ und als_referenz_freigegeben, sichtbar nach R-02. Je Eintrag
Auftraggeber (erste beteiligte Firma mit Rolle auftraggeber), dessen Ort (Projekte haben keine
eigene Adresse), Einsparung in kWh/Jahr und – nur mit Faktor – in kg CO2/Jahr.
Ausgabe als JSON, Excel (openpyxl) oder PDF (fpdf2, Kernschrift Helvetica, daher Text in Latin-1).
"""

import io
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.modelle import Auswahlwert, Projekt
from app.rechte import Angemeldet
from app.sichtbarkeit import projekt_sichtbar

SPALTEN = ("Nummer", "Projekt", "Auftraggeber", "Ort", "Umsetzung bis", "Einsparung kWh/Jahr", "Einsparung kg CO2/Jahr")
FAKTOR_FEHLT = "Faktor fehlt"


def referenzliste(sitzung: Session, angemeldet: Angemeldet) -> dict:
    q = (
        select(Projekt)
        .where(
            Projekt.als_referenz_freigegeben.is_(True),
            Projekt.phase_id == select(Auswahlwert.id).where(Auswahlwert.liste == "projektphase", Auswahlwert.code == "abgeschlossen").scalar_subquery(),
            projekt_sichtbar(angemeldet, Projekt.id),
        )
        .order_by(Projekt.umsetzung_bis.desc().nulls_last(), Projekt.nummer)
    )
    projekte = list(sitzung.scalars(q))
    auftraggeber: dict[int, tuple[int, str, str | None]] = {}
    if projekte:
        for pid, fid, name, ort in sitzung.execute(
            text(
                "SELECT DISTINCT ON (b.projekt_id) b.projekt_id, f.id, f.name, f.ort FROM projekt_beteiligung b "
                "JOIN firma f ON f.id = b.firma_id JOIN auswahlwert r ON r.id = b.rolle_id AND r.code = 'auftraggeber' "
                "WHERE b.projekt_id = ANY(:ids) ORDER BY b.projekt_id, b.id"
            ),
            {"ids": [p.id for p in projekte]},
        ):
            auftraggeber[pid] = (fid, name, ort)
    eintraege = []
    summe_kwh, summe_co2, mit_co2 = Decimal(0), Decimal(0), 0
    for p in projekte:
        a = auftraggeber.get(p.id)
        if p.einsparung_kwh_jahr is not None:
            summe_kwh += p.einsparung_kwh_jahr
        if p.einsparung_co2_kg_jahr is not None:
            summe_co2 += p.einsparung_co2_kg_jahr
            mit_co2 += 1
        eintraege.append(
            {
                "projekt_id": p.id, "nummer": p.nummer, "name": p.name,
                "auftraggeber": {"id": a[0], "name": a[1]} if a else None, "ort": a[2] if a else None,
                "umsetzung_bis": p.umsetzung_bis,
                "einsparung_kwh_jahr": p.einsparung_kwh_jahr, "einsparung_co2_kg_jahr": p.einsparung_co2_kg_jahr,
                "co2_faktor_fehlt": p.co2_faktor_g_kwh is None,
            }
        )
    return {
        "erstellt_am": datetime.now().astimezone(),
        "eintraege": eintraege,
        "summe": {"einsparung_kwh_jahr": summe_kwh, "einsparung_co2_kg_jahr": summe_co2, "projekte": len(eintraege), "projekte_mit_co2": mit_co2},
    }


def _zahl(wert: Decimal | None) -> str:
    if wert is None:
        return "–"
    return f"{wert:,.0f}".replace(",", ".")


def _zeilen(liste: dict) -> list[list]:
    zeilen = []
    for e in liste["eintraege"]:
        zeilen.append([
            e["nummer"], e["name"], (e["auftraggeber"] or {}).get("name") or "–", e["ort"] or "–",
            e["umsetzung_bis"].strftime("%d.%m.%Y") if e["umsetzung_bis"] else "–",
            e["einsparung_kwh_jahr"], FAKTOR_FEHLT if e["co2_faktor_fehlt"] else e["einsparung_co2_kg_jahr"],
        ])
    return zeilen


def _summe_text(liste: dict) -> str:
    s = liste["summe"]
    return f"CO2: {s['projekte_mit_co2']} von {s['projekte']} Projekten"


def als_xlsx(liste: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Referenzen"
    ws.append(list(SPALTEN))
    for zelle in ws[1]:
        zelle.font = Font(bold=True)
    for z in _zeilen(liste):
        ws.append([float(x) if isinstance(x, Decimal) else x for x in z])
    s = liste["summe"]
    ws.append(["Summe", f"{s['projekte']} Projekte", None, None, None, float(s["einsparung_kwh_jahr"]), float(s["einsparung_co2_kg_jahr"])])
    ws.append([None, _summe_text(liste)])
    for zelle in ws[ws.max_row - 1]:
        zelle.font = Font(bold=True)
    for spalte, breite in zip("ABCDEFG", (14, 40, 32, 18, 14, 20, 22)):
        ws.column_dimensions[spalte].width = breite
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


ERSATZ = {"„": '"', "“": '"', "”": '"', "‚": "'", "‘": "'", "’": "'", "–": "-", "—": "-", "…": "...", "₂": "2", "€": "EUR", "\u00a0": " "}


def latin1(wert) -> str:
    """Kernschriften der PDF können nur Latin-1; typografische Zeichen ersetzen, Rest als '?'."""
    s = "" if wert is None else str(wert)
    for alt, neu in ERSATZ.items():
        s = s.replace(alt, neu)
    return s.encode("latin-1", "replace").decode("latin-1")


def als_pdf(liste: dict) -> bytes:
    from fpdf import FPDF

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, latin1("EcoCan – Referenzliste"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 6, latin1(f"Stand {liste['erstellt_am']:%d.%m.%Y} · {_summe_text(liste)}"), new_x="LMARGIN", new_y="NEXT")
    breiten = (24, 70, 55, 30, 24, 36, 38)
    pdf.set_font("Helvetica", "B", 9)
    for titel, b in zip(SPALTEN, breiten):
        pdf.cell(b, 7, latin1(titel), border=1)
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for z in _zeilen(liste):
        werte = [z[0], z[1], z[2], z[3], z[4], _zahl(z[5]), z[6] if isinstance(z[6], str) else _zahl(z[6])]
        for w, b in zip(werte, breiten):
            text_ = latin1(w)
            while pdf.get_string_width(text_) > b - 2 and len(text_) > 1:
                text_ = text_[:-2] + "."
            pdf.cell(b, 6, text_, border=1)
        pdf.ln()
    s = liste["summe"]
    pdf.set_font("Helvetica", "B", 9)
    for w, b in zip(["Summe", f"{s['projekte']} Projekte", "", "", "", _zahl(s["einsparung_kwh_jahr"]), _zahl(s["einsparung_co2_kg_jahr"])], breiten):
        pdf.cell(b, 7, latin1(w), border=1)
    pdf.ln()
    return bytes(pdf.output())

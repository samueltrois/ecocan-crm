"""Exporte der Auswertungen als csv und xlsx [W-01] [W-02] [W-03] [W-04] [R-02] (docs/architektur.md 15.10, Vertrag W0).

* Eingabe ist immer die Antwort der Auswertung (gleiche Zeilen, ohne Blättern). Hier wird nichts gerechnet.
* csv: Überschrift = Schlüssel (`kunde.name`), Semikolon, Dezimalkomma, UTF-8 mit BOM. xlsx: deutsche Überschriften.
* Die Spalten hängen am Recht, nicht an der ersten Zeile: ohne preise.ek_sehen fehlen die Spalten aus EK_SCHLUESSEL, auch in
  einer leeren Datei. Interne Ids und `lieferant.sichtbar` stehen nicht in der Datei.
* Text ist gegen Formelinjektion geschützt wie im Lexware-Export (12.11).
"""

import csv
import io
import re
from typing import Any

from fastapi.responses import Response

from app.auswertung_dienst import EK_SCHLUESSEL
from app.auswertung_projekte import PLANMARGEN, ZAEHLER
from app.fehler import ApiFehler
from app.lexware_export import MIME, formelschutz

MAX_ZEILEN = 10_000

UEBERSCHRIFT = {
    "art_tabelle": "Tabelle", "art": "Art", "monat": "Monat", "abgeschlossen": "Abgeschlossen",
    "verkaeufer.kuerzel": "Kürzel", "verkaeufer.name": "Verkäufer", "benutzer.kuerzel": "Kürzel", "benutzer.name": "Verkäufer",
    "team.name": "Team", "kunde.name": "Kunde", "konzern.name": "Konzern", "lieferant.name": "Lieferant",
    "soll": "Soll", "soll_bis_stichtag": "Soll bis Stichtag", "ist": "Ist", "auftragseingang": "Auftragseingang",
    "umsatz_rechnung": "Umsatz laut Rechnungen", "vorjahr_ist": "Vorjahr Ist", "vorjahr_auftragseingang": "Vorjahr Auftragseingang",
    "vorjahr_umsatz_rechnung": "Vorjahr Umsatz laut Rechnungen", "erreichung_pct": "Erreichung %", "veraenderung_pct": "Veränderung %",
    "anzahl_bestellungen": "Anzahl Bestellungen", "anzahl_rechnungen": "Anzahl Rechnungen", "ek_bestellung": "Einkauf Bestellungen (EUR)",
    "marge_bestellung_eur": "Marge Bestellungen (EUR)", "marge_bestellung_pct": "Marge Bestellungen %",
    "anzahl_ohne_ek": "Bestellungen ohne EK", "ek_rechnung": "Einkauf Rechnungen (EUR)", "marge_rechnung_eur": "Marge Rechnungen (EUR)",
    "marge_rechnung_pct": "Marge Rechnungen %", "marge_rechnung_anzahl_ohne_ek": "Kundenrechnungen ohne Lieferantenrechnung",
    "marge_rechnung_anzahl_ohne_umsatz": "Lieferantenrechnungen ohne Kundenrechnung", "anzahl": "Anzahl", "budget": "Budget", "gewichteter_umsatz": "Gewichteter Umsatz",
    "erwartete_marge": "Erwartete Marge (Planwert)", "erwartete_marge_gewichtet": "Erwartete Marge gewichtet (Planwert)",
    "quelle.code": "Code", "quelle.bezeichnung": "Lead-Quelle", "leads": "Leads", "leads_umgewandelt": "Leads umgewandelt",
    "leads_verworfen": "Leads verworfen", "leads_offen": "Leads offen", "firmen_neu": "Neue Firmen", "projekte_neu": "Neue Projekte",
    "projekte_gewonnen": "Projekte gewonnen", "projekte_verloren": "Projekte verloren", "projekte_offen": "Projekte offen",
    "gewinnquote_pct": "Gewinnquote %", "grund.code": "Code", "grund.bezeichnung": "Verlustgrund", "mitbewerber.code": "Code",
    "mitbewerber.bezeichnung": "Mitbewerber", "vergabepreis_summe": "Summe Vergabepreise", "anzahl_mit_vergabepreis": "Anzahl mit Vergabepreis",
    "anteil_pct": "Anteil %",
}
ART_TEXT = {
    "eintrag": "Eintrag", "partneranteile": "Partneranteile", "nicht_zugeordnet": "Nicht zugeordnet", "ohne_team": "Ohne Team",
    "ohne_konzern": "Ohne Konzern", "ohne_kunde": "Ohne Kunde", "ohne_lieferant": "Ohne Lieferant", "ueberfaellig": "Überfällig",
    "spaeter": "Später", "ohne_monat": "Ohne Vergabemonat", "ohne_quelle": "Ohne Quelle", "ohne_grund": "Ohne Grund", "unbekannt": "Unbekannt",
}

_IST = ["ist", "auftragseingang", "umsatz_rechnung"]
_VORJAHR = ["vorjahr_ist", "vorjahr_auftragseingang", "vorjahr_umsatz_rechnung"]
_UMSATZ = [
    "ist", "auftragseingang", "anzahl_bestellungen", "umsatz_rechnung", "anzahl_rechnungen", "ek_bestellung", "marge_bestellung_eur",
    "marge_bestellung_pct", "anzahl_ohne_ek", "ek_rechnung", "marge_rechnung_eur", "marge_rechnung_pct",
    "marge_rechnung_anzahl_ohne_ek", "marge_rechnung_anzahl_ohne_umsatz",
]
_VERLUST = ["anzahl", "budget", "vergabepreis_summe", "anzahl_mit_vergabepreis"]
_NAMEN = {
    "verkaeufer": ["verkaeufer.kuerzel", "verkaeufer.name"], "team": ["team.name"], "kunde": ["kunde.name"], "konzern": ["konzern.name"],
    "lieferant": ["lieferant.name"], "monat": ["monat"], "gesamt": [],
}
GRUND_SPALTEN = ["grund.code", "grund.bezeichnung"]
MITBEWERBER_SPALTEN = ["mitbewerber.code", "mitbewerber.bezeichnung"]

Blatt = tuple[str, list[str], list[dict]]   # Titel, Spalten, Zeilen


# ---------------------------------------------------------------- Spalten je Auswertung


def _blaetter(art: str, d: dict) -> list[Blatt]:
    if art == "ist-soll":
        if d["monate"] is not None:
            return [("Ist-Soll", ["monat", "abgeschlossen", "soll", *_IST, *_VORJAHR, "erreichung_pct"], d["monate"])]
        kopf = ["benutzer.kuerzel", "benutzer.name"] if d["ebene"] == "verkaeufer" else ["team.name"]
        zeilen = [{**z, **z["summe"]} for z in d["zeilen"]]
        return [("Ist-Soll", [*kopf, "soll", "soll_bis_stichtag", *_IST, *_VORJAHR, "erreichung_pct", "veraenderung_pct"], zeilen)]
    if art == "umsatz-marge":
        werte = _UMSATZ if d["ek_sichtbar"] else [s for s in _UMSATZ if s not in EK_SCHLUESSEL]
        return [("Umsatz und Marge" if d["ek_sichtbar"] else "Umsatz", ["art", *_NAMEN[d["gruppe"]], *werte], d["eintraege"])]
    if art == "forecast":
        plan = [k for k in PLANMARGEN if k in d["summe"]]   # Frage 41: hängt an planwerte_sichtbar()
        return [("Forecast", ["art", *_NAMEN[d["gruppe"]], "anzahl", "budget", "gewichteter_umsatz", *plan], d["zeilen"])]
    if art == "lead-quellen":
        return [("Lead-Quellen", ["art", "quelle.code", "quelle.bezeichnung", *ZAEHLER, "gewinnquote_pct", *_IST], d["zeilen"])]
    return [
        ("Gründe", ["art", *GRUND_SPALTEN, *_VERLUST, "anteil_pct"], d["je_grund"]),
        ("Mitbewerber", ["art", *MITBEWERBER_SPALTEN, *_VERLUST], d["je_mitbewerber"]),
    ]


def _wert(zeile: dict, spalte: str) -> Any:
    if "." in spalte:
        objekt, feld = spalte.split(".")
        return (zeile.get(objekt) or {}).get(feld)
    return zeile.get(spalte)


# ---------------------------------------------------------------- Dateien


def _csv_text(wert: Any) -> str:
    if wert is None:
        return ""
    if isinstance(wert, bool):
        return "ja" if wert else "nein"
    if isinstance(wert, float):
        return f"{wert:.2f}".replace(".", ",")
    if isinstance(wert, int):
        return str(wert)
    return formelschutz(re.sub(r"[\r\n]+", " ", str(wert)))


def _als_csv(blaetter: list[Blatt]) -> bytes:
    if len(blaetter) > 1:   # Verlust: beide Tabellen untereinander mit Spalte art_tabelle
        spalten = ["art_tabelle", "art", *GRUND_SPALTEN, *MITBEWERBER_SPALTEN, *_VERLUST, "anteil_pct"]
        zeilen = [{"art_tabelle": n, **z} for n, (_, _, zz) in zip(("je_grund", "je_mitbewerber"), blaetter) for z in zz]
    else:
        _, spalten, zeilen = blaetter[0]
    puffer = io.StringIO()
    w = csv.writer(puffer, delimiter=";", lineterminator="\r\n")
    w.writerow(spalten)
    for z in zeilen:
        w.writerow([_csv_text(_wert(z, s)) for s in spalten])
    return puffer.getvalue().encode("utf-8-sig")


def _als_xlsx(blaetter: list[Blatt]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Font

    def zelle(z: dict, spalte: str):
        wert = _wert(z, spalte)
        if spalte == "art":
            return ART_TEXT.get(wert, wert)
        if isinstance(wert, bool):
            return "ja" if wert else "nein"
        if isinstance(wert, str):
            return formelschutz(ILLEGAL_CHARACTERS_RE.sub("", wert))
        return wert

    wb = Workbook()
    wb.remove(wb.active)
    for titel, spalten, zeilen in blaetter:
        ws = wb.create_sheet(titel)
        ws.append([UEBERSCHRIFT[s] for s in spalten])
        for c in ws[1]:
            c.font = Font(bold=True)
        for z in zeilen:
            ws.append([zelle(z, s) for s in spalten])
            for c in ws[ws.max_row]:
                if isinstance(c.value, float):
                    c.number_format = "#,##0.00"
        for c in ws[1]:
            ws.column_dimensions[c.column_letter].width = max(12, len(str(c.value)) + 2)
        ws.freeze_panes = "A2"
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


def _zeitraum_text(art: str, d: dict) -> str:
    if art == "ist-soll":
        return str(d["gj"])
    if art == "forecast":
        if d["von"] is None and d["bis"] is None:
            return f"{d['stichtag']:%Y-%m-%d}"
        return "_".join(x for x in (d["von"], d["bis"]) if x)
    von, bis = d["zeitraum"]["von"], d["zeitraum"]["bis"]
    if (von.month, von.day, bis.month, bis.day, bis.year) == (7, 1, 6, 30, von.year + 1):
        return str(von.year)   # ganzes Geschäftsjahr
    return f"{von:%Y-%m-%d}_{bis:%Y-%m-%d}"


def datei(art: str, daten: dict, fmt: str) -> Response:
    """Datei-Antwort `auswertung-<art>-<gj oder von_bis>.<format>`; mehr als MAX_ZEILEN -> 422 zu_viele_zeilen."""
    blaetter = _blaetter(art, daten)
    n = sum(len(z) for _, _, z in blaetter)
    if n > MAX_ZEILEN:
        raise ApiFehler(422, "zu_viele_zeilen", f"Der Export hat {n} Zeilen, erlaubt sind {MAX_ZEILEN}. Bitte den Zeitraum oder Filter eingrenzen.",
                        {"zeilen": n, "maximal": MAX_ZEILEN})
    inhalt = _als_csv(blaetter) if fmt == "csv" else _als_xlsx(blaetter)
    typ = "text/csv; charset=utf-8" if fmt == "csv" else MIME["xlsx"]
    name = f"auswertung-{art}-{_zeitraum_text(art, daten)}.{fmt}"
    return Response(content=inhalt, media_type=typ, headers={"Content-Disposition": f'attachment; filename="{name}"'})

"""Lexware-Export [A-01] [R-02] [T-06] (Architektur 12.11, Vertrag „# Block A“ / Lexware-Export).

* Profil = geordnete Spalten {ueberschrift, quelle, format}; erlaubte Quellen in QUELLEN.
* Formate: text (Standard), zahl:N (N = 0..4, Dezimaltrenner aus dem Profil, kein Tausendertrennzeichen),
  datum (TT.MM.JJJJ), ja_nein (ja/nein).
* Formelschutz: Zellen mit Format text, die mit = + - @ Tab oder CR beginnen, bekommen ein vorangestelltes '.
  Zahlen-, Datums- und Ja/Nein-Zellen bleiben unverändert.
* Zeichensatz: Ein Zeichen, das im Zeichensatz des Profils fehlt, ergibt 422 zeichen_nicht_darstellbar – keine
  stille Ersetzung. Die Prüfung gilt auch für XLSX (das Profil nennt immer einen Zeichensatz).
* CSV: Zeilenumbrüche im Text werden ein Leerzeichen; gequotet wird bei Trennzeichen, " oder Zeilenumbruch.
* XLSX: Textzellen ausdrücklich als Text (data_type 's'), Zahlen als Zahl mit Zahlenformat.
"""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.fehler import ApiFehler
from app.modelle import Angebot, AngebotPosition, Artikel, Firma, LexwareExportprofil, Produktgruppe


@dataclass(frozen=True)
class Quelle:
    bezeichnung: str
    ek: bool = False


# 12.11: erlaubte Quellen (GET /lexware-exportprofile/quellen)
QUELLEN: dict[str, Quelle] = {
    "position.pos_nr": Quelle("Positionsnummer"),
    "position.text": Quelle("Positionstext"),
    "position.menge": Quelle("Menge"),
    "position.einheit": Quelle("Einheit"),
    "position.vk_einzel": Quelle("Einzelpreis netto (VK)"),
    "position.rabatt_pct": Quelle("Rabatt in %"),
    "position.vk_gesamt": Quelle("Gesamtpreis netto (VK)"),
    "position.ist_optional": Quelle("Optionale Position"),
    "artikel.artikelnummer": Quelle("Artikelnummer"),
    "artikel.hersteller": Quelle("Hersteller"),
    "produktgruppe.name": Quelle("Produktgruppe"),
    "angebot.nummer": Quelle("Angebotsnummer (CRM)"),
    "angebot.lexware_nummer": Quelle("Lexware-Nummer"),
    "angebot.datum": Quelle("Angebotsdatum"),
    "angebot.gueltig_bis": Quelle("Gültig bis"),
    "firma.name": Quelle("Firmenname"),
    "firma.uid": Quelle("UID-Nummer"),
    "position.ek_einzel": Quelle("Einkaufspreis je Einheit", ek=True),
    "position.ek_gesamt": Quelle("Einkaufspreis gesamt", ek=True),
    "position.faktor": Quelle("Aufschlagsfaktor", ek=True),
}
FORMAT_RE = re.compile(r"^(text|datum|ja_nein|zahl:[0-4])$")
DATEIFORMATE = ("csv", "xlsx")
TRENNZEICHEN = (";", ",", "|", "\t")
ZEICHENSAETZE = ("windows-1252", "utf-8", "iso-8859-15")
FORMEL_ANFANG = ("=", "+", "-", "@", "\t", "\r")
MIME = {"csv": "text/csv", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def enthaelt_ek(spalten: list[dict]) -> bool:
    return any(QUELLEN.get(s.get("quelle"), Quelle("")).ek for s in spalten)


def profil_pruefen(daten: dict[str, Any]) -> None:
    """[A-01] Profil beim Speichern prüfen: Quelle (422 quelle_unbekannt), Format (422 format_unbekannt)."""
    if "format" in daten and daten["format"] not in DATEIFORMATE:
        raise ApiFehler(422, "format_unbekannt", "Dieses Dateiformat gibt es nicht (erlaubt: csv, xlsx).",
                        {"feld": "format", "wert": daten["format"], "erlaubt": list(DATEIFORMATE)})
    if "trennzeichen" in daten and daten["trennzeichen"] not in TRENNZEICHEN:
        raise ApiFehler(422, "validierung", "Dieses Trennzeichen ist nicht erlaubt.",
                        [{"feld": "trennzeichen", "fehler": "unbekannt", "hinweis": "Erlaubt: ; , | Tab"}])
    if "zeichensatz" in daten and daten["zeichensatz"] not in ZEICHENSAETZE:
        raise ApiFehler(422, "validierung", "Dieser Zeichensatz ist nicht erlaubt.",
                        [{"feld": "zeichensatz", "fehler": "unbekannt", "hinweis": "Erlaubt: " + ", ".join(ZEICHENSAETZE)}])
    for i, s in enumerate(daten.get("spalten") or []):
        if s["quelle"] not in QUELLEN:
            raise ApiFehler(422, "quelle_unbekannt", "Diese Quelle gibt es nicht.",
                            {"spalte": i + 1, "quelle": s["quelle"], "erlaubt": list(QUELLEN)})
        if not FORMAT_RE.match(s.get("format") or "text"):
            raise ApiFehler(422, "format_unbekannt", "Dieses Spaltenformat gibt es nicht (text, zahl:0 bis zahl:4, datum, ja_nein).",
                            {"spalte": i + 1, "format": s.get("format")})


def dateiname(nummer: str, profilname: str, fmt: str) -> str:
    """<nummer>_<profilname-slug>.<csv|xlsx> (nur ASCII)."""
    s = profilname.lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "export"
    return f"{nummer}_{s}.{fmt}"


# ---------------------------------------------------------------- Werte


def _zeilen_daten(sitzung: Session, a: Angebot) -> list[dict[str, Any]]:
    firma = sitzung.get(Firma, a.firma_id)
    positionen = list(sitzung.scalars(select(AngebotPosition).where(AngebotPosition.angebot_id == a.id).order_by(AngebotPosition.pos_nr)))
    art_ids = {p.artikel_id for p in positionen if p.artikel_id}
    pg_ids = {p.produktgruppe_id for p in positionen if p.produktgruppe_id}
    artikel = {x.id: x for x in sitzung.scalars(select(Artikel).where(Artikel.id.in_(art_ids)))} if art_ids else {}
    gruppen = {g.id: g for g in sitzung.scalars(select(Produktgruppe).where(Produktgruppe.id.in_(pg_ids)))} if pg_ids else {}
    zeilen = []
    for p in positionen:
        art = artikel.get(p.artikel_id)
        pg = gruppen.get(p.produktgruppe_id)
        zeilen.append({
            "position.pos_nr": p.pos_nr, "position.text": p.text, "position.menge": p.menge, "position.einheit": p.einheit,
            "position.vk_einzel": p.vk_einzel, "position.rabatt_pct": p.rabatt_pct, "position.vk_gesamt": p.vk_gesamt,
            "position.ist_optional": p.ist_optional,
            "position.ek_einzel": p.ek_einzel, "position.ek_gesamt": p.ek_gesamt, "position.faktor": p.faktor,
            "artikel.artikelnummer": art.artikelnummer if art else None, "artikel.hersteller": art.hersteller if art else None,
            "produktgruppe.name": pg.name if pg else None,
            "angebot.nummer": a.nummer, "angebot.lexware_nummer": a.lexware_nummer, "angebot.datum": a.datum,
            "angebot.gueltig_bis": a.gueltig_bis, "firma.name": firma.name if firma else None, "firma.uid": firma.uid if firma else None,
        })
    return zeilen


def _zahl_text(wert: Decimal, stellen: int, dezimaltrenner: str) -> str:
    q = Decimal(1).scaleb(-stellen)
    s = f"{Decimal(wert).quantize(q, rounding=ROUND_HALF_UP):f}"
    return s.replace(".", dezimaltrenner)


def _als_text(wert: Any, dezimaltrenner: str) -> str:
    if wert is None:
        return ""
    if isinstance(wert, bool):
        return "ja" if wert else "nein"
    if isinstance(wert, Decimal):
        return f"{wert.normalize():f}".replace(".", dezimaltrenner)
    if isinstance(wert, date):
        return wert.strftime("%d.%m.%Y")
    return str(wert)


def formelschutz(s: str) -> str:
    """[A-01] (12.11) Formelinjektion: Text, der mit = + - @ Tab oder CR beginnt, bekommt ein vorangestelltes '."""
    return "'" + s if s.startswith(FORMEL_ANFANG) else s


@dataclass
class Zelle:
    text: str            # Darstellung (CSV) und Prüfung des Zeichensatzes
    wert: Any            # für XLSX (Zahl, Datum oder Text)
    zahlenformat: str | None = None


def zelle(wert: Any, fmt: str, dezimaltrenner: str) -> Zelle:
    fmt = fmt or "text"
    if fmt.startswith("zahl:"):
        stellen = int(fmt.split(":")[1])
        if wert is None:
            return Zelle("", None)
        d = Decimal(wert).quantize(Decimal(1).scaleb(-stellen), rounding=ROUND_HALF_UP)
        return Zelle(_zahl_text(d, stellen, dezimaltrenner), d, "0" if stellen == 0 else "0." + "0" * stellen)
    if fmt == "datum":
        if wert is None:
            return Zelle("", None)
        return Zelle(wert.strftime("%d.%m.%Y"), wert, "DD.MM.YYYY")
    if fmt == "ja_nein":
        if wert is None:
            return Zelle("", None)
        t = "ja" if wert else "nein"
        return Zelle(t, t)
    t = formelschutz(_als_text(wert, dezimaltrenner))
    return Zelle(t, t)


# ---------------------------------------------------------------- Zeichensatz


def _xlsx_verbotene_zeichen():
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    return ILLEGAL_CHARACTERS_RE


def zeichen_pruefen(tabelle: list[tuple[int | None, list[Zelle]]], ueberschriften: list[str], zeichensatz: str, fmt: str) -> None:
    """422 zeichen_nicht_darstellbar mit [{pos_nr, spalte, zeichen}] – je Zelle und Zeichen einmal, ohne stille Ersetzung."""
    verboten = _xlsx_verbotene_zeichen() if fmt == "xlsx" else None
    fehler: list[dict[str, Any]] = []
    for pos_nr, zellen in tabelle:
        for i, z in enumerate(zellen):
            gesehen = set()
            for ch in z.text:
                if ch in gesehen:
                    continue
                ok = True
                try:
                    ch.encode(zeichensatz)
                except UnicodeEncodeError:
                    ok = False
                if ok and verboten is not None and verboten.match(ch):
                    ok = False
                if not ok:
                    gesehen.add(ch)
                    fehler.append({"pos_nr": pos_nr, "spalte": ueberschriften[i], "zeichen": ch})
    if fehler:
        raise ApiFehler(
            422, "zeichen_nicht_darstellbar",
            f"Einige Zeichen lassen sich im Zeichensatz {zeichensatz} nicht darstellen. Bitte den Text ändern.",
            fehler,
        )


# ---------------------------------------------------------------- Datei


def datei_erzeugen(sitzung: Session, a: Angebot, profil: LexwareExportprofil) -> tuple[bytes, str, int]:
    """Datei (Bytes), Content-Type, Anzahl Datenzeilen. Prüft vorher den Zeichensatz (422)."""
    spalten = profil.spalten or []
    ueberschriften = [s["ueberschrift"] for s in spalten]
    daten = _zeilen_daten(sitzung, a)
    tabelle: list[tuple[int | None, list[Zelle]]] = []
    if profil.kopfzeile:
        tabelle.append((None, [Zelle(formelschutz(u), formelschutz(u)) for u in ueberschriften]))
    for z in daten:
        tabelle.append((z["position.pos_nr"], [zelle(z[s["quelle"]], s.get("format") or "text", profil.dezimaltrenner) for s in spalten]))
    zeichen_pruefen(tabelle, ueberschriften, profil.zeichensatz, profil.format)
    if profil.format == "csv":
        puffer = io.StringIO()
        w = csv.writer(puffer, delimiter=profil.trennzeichen, quotechar='"', quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
        for _, zellen in tabelle:
            w.writerow([re.sub(r"\r\n|\r|\n", " ", z.text) for z in zellen])
        return puffer.getvalue().encode(profil.zeichensatz), f"{MIME['csv']}; charset={profil.zeichensatz}", len(daten)
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Positionen"
    for r, (_, zellen) in enumerate(tabelle, start=1):
        for c, z in enumerate(zellen, start=1):
            if z.wert is None:
                continue
            zelle_x = ws.cell(row=r, column=c)
            if isinstance(z.wert, str):
                zelle_x.value = z.wert
                zelle_x.data_type = "s"   # ausdrücklich Text, nie Formel (12.11)
            else:
                zelle_x.value = z.wert
                if z.zahlenformat:
                    zelle_x.number_format = z.zahlenformat
    aus = io.BytesIO()
    wb.save(aus)
    return aus.getvalue(), MIME["xlsx"], len(daten)

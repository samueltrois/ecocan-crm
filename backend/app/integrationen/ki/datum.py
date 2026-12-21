"""Deutsche Datumsangaben aus gesprochenem Text erkennen [K-21].

Deterministisch, relativ zu `heute` (Kalendertag in Österreich). Beispiele:
„15.3.“, „15.3.2027“, „15. März“, „Anfang/Mitte/Ende März“, „im März“, „im Frühjahr“,
„morgen“, „übermorgen“, „nächste Woche“, „in zwei Wochen“, „nächsten Monat“, „am Montag“.
Ein Datum ohne Jahr, das schon vorbei ist, gilt fürs nächste Jahr.
"""

import calendar
import re
from datetime import date, timedelta

MONATE = {
    "januar": 1, "jänner": 1, "jaenner": 1, "februar": 2, "feber": 2, "märz": 3, "maerz": 3, "april": 4,
    "mai": 5, "juni": 6, "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12,
}
JAHRESZEITEN = {"frühjahr": 3, "frühling": 3, "sommer": 6, "herbst": 9, "winter": 12}
WOCHENTAGE = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonntag": 6}
ZAHLWOERTER = {
    "einem": 1, "einer": 1, "ein": 1, "eine": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6,
    "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12,
}
_MONAT = "|".join(sorted(MONATE, key=len, reverse=True))
_ZAHL = r"\d{1,2}|" + "|".join(sorted(ZAHLWOERTER, key=len, reverse=True))


def _jahr(j: str | None) -> int | None:
    if not j:
        return None
    j = int(j)
    return j + 2000 if j < 100 else j


def _gueltig(jahr: int, monat: int, tag: int) -> date | None:
    try:
        return date(jahr, monat, tag)
    except ValueError:
        return None


def _ohne_jahr(heute: date, monat: int, tag: int) -> date | None:
    d = _gueltig(heute.year, monat, tag)
    if d is not None and d < heute:
        d = _gueltig(heute.year + 1, monat, tag)
    return d


def _monatsbeginn(heute: date, monat: int, jahr: int | None) -> date:
    """„im März“: 1. März des nächsten März; im laufenden Monat heute."""
    if jahr is not None:
        return date(jahr, monat, 1)
    if monat == heute.month:
        return heute
    return date(heute.year if monat > heute.month else heute.year + 1, monat, 1)


def _zahl(wort: str) -> int:
    return int(wort) if wort.isdigit() else ZAHLWOERTER[wort]


def _plus_monate(d: date, n: int) -> date:
    m = d.month - 1 + n
    jahr, monat = d.year + m // 12, m % 12 + 1
    return date(jahr, monat, min(d.day, calendar.monthrange(jahr, monat)[1]))


def datum_finden(text: str, heute: date) -> date | None:
    """Erstes erkanntes Datum im Text oder None."""
    t = text.lower()

    m = re.search(r"\b(\d{1,2})\.\s?(\d{1,2})\.(?:\s?(\d{4}|\d{2})\b)?", t)
    if m:
        tag, monat, jahr = int(m.group(1)), int(m.group(2)), _jahr(m.group(3))
        d = _gueltig(jahr, monat, tag) if jahr else _ohne_jahr(heute, monat, tag)
        if d:
            return d

    m = re.search(rf"\b(\d{{1,2}})\.?\s+({_MONAT})\b(?:\s+(\d{{4}}))?", t)
    if m:
        tag, monat, jahr = int(m.group(1)), MONATE[m.group(2)], _jahr(m.group(3))
        d = _gueltig(jahr, monat, tag) if jahr else _ohne_jahr(heute, monat, tag)
        if d:
            return d

    m = re.search(rf"\b(anfang|mitte|ende)\s+({_MONAT})\b(?:\s+(\d{{4}}))?", t)
    if m:
        monat, jahr = MONATE[m.group(2)], _jahr(m.group(3))
        basis = _monatsbeginn(heute, monat, jahr)
        letzter = calendar.monthrange(basis.year, monat)[1]
        tag = {"anfang": 1, "mitte": 15, "ende": letzter}[m.group(1)]
        return max(date(basis.year, monat, tag), heute) if jahr is None else date(basis.year, monat, tag)

    m = re.search(rf"\b(?:im|in|ab|bis)\s+({_MONAT})\b(?:\s+(\d{{4}}))?", t)
    if m:
        return _monatsbeginn(heute, MONATE[m.group(1)], _jahr(m.group(2)))

    m = re.search(r"\b(?:im|ab)\s+(frühjahr|frühling|sommer|herbst|winter)\b", t)
    if m:
        return _monatsbeginn(heute, JAHRESZEITEN[m.group(1)], None)

    if re.search(r"\bübermorgen\b", t):
        return heute + timedelta(days=2)
    if re.search(r"\bmorgen\b", t):
        return heute + timedelta(days=1)
    if re.search(r"\bübernächste[nr]?\s+woche\b", t):
        return heute - timedelta(days=heute.weekday()) + timedelta(weeks=2)
    if re.search(r"\bnächste[nr]?\s+woche\b", t):
        return heute - timedelta(days=heute.weekday()) + timedelta(weeks=1)
    if re.search(r"\bnächste[nr]?\s+monat\b", t):
        return _plus_monate(heute.replace(day=1), 1)
    if re.search(r"\bnächste[sn]?\s+jahr\b", t):
        return date(heute.year + 1, 1, 1)

    m = re.search(rf"\bin\s+({_ZAHL})\s+(tag|tagen|woche|wochen|monat|monaten)\b", t)
    if m:
        n = _zahl(m.group(1))
        einheit = m.group(2)
        if einheit.startswith("tag"):
            return heute + timedelta(days=n)
        if einheit.startswith("woche"):
            return heute + timedelta(weeks=n)
        return _plus_monate(heute, n)

    m = re.search(r"\b(?:am|nächsten|kommenden)\s+(montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)\b", t)
    if m:
        abstand = (WOCHENTAGE[m.group(1)] - heute.weekday()) % 7 or 7
        return heute + timedelta(days=abstand)
    return None

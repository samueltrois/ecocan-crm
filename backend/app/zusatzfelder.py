"""Eigene Felder: eine Prüfung und Zusammenführung für alle sieben Objekte [R-03] [R-02] (docs/architektur.md 14.3).

Ein Feld gibt es nur, wenn es in feld_definition steht. Jeder Endpunkt, der firma, person, beschaeftigung,
projekt, angebot, bestellung oder lead anlegt oder ändert, ruft `pruefen` auf. Die Datenbank prüft dasselbe
grob noch einmal (Trigger zusatzfelder_pruefen aus 0008).

* POST: `zusatzfelder` vollständig (bisher=None).
* PATCH: je Schlüssel zusammenführen; `null` entfernt einen Schlüssel, nicht gesendete bleiben.
* Gespeichert wird nie `null`; `""` (Text) und `[]` (Mehrfachauswahl) entfernen ebenfalls.
* Pflicht nur in den Formular-Wegen (formular=True), dann für den zusammengeführten Stand.
* Inaktive Felder und inaktive Auswahlwerte: nur ein neuer oder geänderter Wert wird abgelehnt; unverändert
  mitgeschickte Werte bleiben (die Oberfläche schickt alle Werte zurück).
"""

import math
import re
from datetime import date

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.fehler import ApiFehler
from app.modelle import Auswahlwert, FeldDefinition

OBJEKTE = ("firma", "person", "beschaeftigung", "projekt", "angebot", "bestellung", "lead")
DATENTYPEN = ("text", "zahl", "datum", "ja_nein", "auswahl", "mehrfachauswahl")
AUSWAHL_TYPEN = ("auswahl", "mehrfachauswahl")
RESERVIERT = re.compile(r"^(ek_|marge|materialmarge|faktor)")  # [R-02] EK-Filter erkennen Felder am Namen
TEXT_MAX = 2000
DATUM_MIN, DATUM_MAX = date(1900, 1, 1), date(2099, 12, 31)


def _objekt_pruefen(objekt: str) -> None:
    """Nur die sieben festen Tabellennamen (werden in SQL eingesetzt)."""
    if objekt not in OBJEKTE:
        raise ValueError(f"unbekanntes Objekt: {objekt}")


def definitionen(sitzung: Session, objekt: str) -> dict[str, FeldDefinition]:
    """Alle Felddefinitionen des Objekts (auch inaktive), sortiert nach sortierung, code."""
    q = select(FeldDefinition).where(FeldDefinition.objekt == objekt).order_by(FeldDefinition.sortierung, FeldDefinition.code)
    return {d.code: d for d in sitzung.scalars(q)}


def _feld(code: str) -> str:
    return f"zusatzfelder.{code}"


def _typfehler(d: FeldDefinition, hinweis: str) -> ApiFehler:
    return ApiFehler(422, "zusatzfeld_typ", f"„{d.bezeichnung}“: {hinweis}", {"feld": _feld(d.code), "datentyp": d.datentyp})


def _normalisieren(d: FeldDefinition, wert):
    """Wert prüfen und in Speicherform bringen; None = Schlüssel entfernen."""
    t = d.datentyp
    if t == "text":
        if not isinstance(wert, str):
            raise _typfehler(d, "Hier wird ein Text erwartet.")
        wert = wert.strip()
        if len(wert) > TEXT_MAX:
            raise _typfehler(d, f"Der Text ist zu lang (höchstens {TEXT_MAX} Zeichen).")
        return wert or None
    if t == "zahl":
        if isinstance(wert, bool) or not isinstance(wert, (int, float)) or (isinstance(wert, float) and not math.isfinite(wert)):
            raise _typfehler(d, "Hier wird eine Zahl erwartet.")
        return wert
    if t == "ja_nein":
        if not isinstance(wert, bool):
            raise _typfehler(d, "Hier wird ja/nein erwartet.")
        return wert
    if t == "datum":
        if not isinstance(wert, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", wert):
            raise _typfehler(d, "Hier wird ein Datum erwartet (JJJJ-MM-TT).")
        try:
            tag = date.fromisoformat(wert)
        except ValueError:
            raise _typfehler(d, "Dieses Datum gibt es nicht.") from None
        if not DATUM_MIN <= tag <= DATUM_MAX:
            raise _typfehler(d, "Das Datum muss zwischen 01.01.1900 und 31.12.2099 liegen.")
        return wert
    if t == "auswahl":
        if not isinstance(wert, str) or not wert:
            raise _typfehler(d, "Hier wird der Code eines Auswahlwerts erwartet.")
        return wert
    if t == "mehrfachauswahl":
        if not isinstance(wert, list) or not all(isinstance(c, str) and c for c in wert):
            raise _typfehler(d, "Hier wird eine Liste von Codes erwartet.")
        if len(set(wert)) != len(wert):
            raise _typfehler(d, "Ein Wert darf nur einmal vorkommen.")
        return wert or None
    raise _typfehler(d, "Unbekannter Datentyp.")


def _aktive_codes(sitzung: Session, liste: str) -> set[str]:
    return set(sitzung.scalars(select(Auswahlwert.code).where(Auswahlwert.liste == liste, Auswahlwert.aktiv.is_(True))))


def _auswahl_pruefen(sitzung: Session, d: FeldDefinition, wert, bisher) -> None:
    """Neue Codes müssen aktive Werte der Liste des Feldes sein; schon gespeicherte dürfen bleiben."""
    if d.datentyp not in AUSWAHL_TYPEN:
        return
    neu = [wert] if d.datentyp == "auswahl" else list(wert)
    alt = set([bisher] if isinstance(bisher, str) else bisher if isinstance(bisher, list) else [])
    pruefen_ = [c for c in neu if c not in alt]
    if not pruefen_:
        return
    aktiv = _aktive_codes(sitzung, d.auswahlliste)
    for code in pruefen_:
        if code not in aktiv:
            raise ApiFehler(
                422, "auswahlwert_unbekannt", "Dieser Wert ist in der Auswahlliste nicht vorhanden.",
                {"feld": _feld(d.code), "liste": d.auswahlliste, "wert": code},
            )


def pruefen(sitzung: Session, objekt: str, eingabe: dict | None, bisher: dict | None, formular: bool, praefix: str = "") -> dict:
    """[R-03] Eingabe prüfen und den neuen Stand liefern (ohne zu speichern).

    bisher=None: Neuanlage, `eingabe` ist vollständig. Sonst PATCH: je Schlüssel zusammenführen.
    formular=True: aktive Pflichtfelder müssen im Ergebnis stehen (422 zusatzfeld_pflicht).
    praefix: vor details.feld, z. B. "beschaeftigung." bei POST /personen mit verschachtelter Beschäftigung.
    """
    try:
        return _pruefen(sitzung, objekt, eingabe, bisher, formular)
    except ApiFehler as f:
        if praefix and isinstance(f.details, dict):
            for k in ("feld",):
                if isinstance(f.details.get(k), str):
                    f.details[k] = praefix + f.details[k]
            if isinstance(f.details.get("felder"), list):
                f.details["felder"] = [praefix + x for x in f.details["felder"]]
        raise


def _pruefen(sitzung: Session, objekt: str, eingabe: dict | None, bisher: dict | None, formular: bool) -> dict:
    _objekt_pruefen(objekt)
    eingabe = eingabe or {}
    if not isinstance(eingabe, dict):
        raise ApiFehler(422, "validierung", "zusatzfelder muss ein Objekt sein.", {"feld": "zusatzfelder"})
    defs = definitionen(sitzung, objekt)
    alt = dict(bisher or {})
    stand = dict(alt)
    for code, wert in eingabe.items():
        d = defs.get(code)
        if d is None:
            raise ApiFehler(422, "zusatzfeld_unbekannt", "Dieses Feld gibt es nicht. Neue Felder legt an, wer das Recht dazu hat.",
                            {"feld": _feld(code)})
        if wert is None:
            stand.pop(code, None)
            continue
        norm = _normalisieren(d, wert)
        if norm is None:
            stand.pop(code, None)
            continue
        if norm != alt.get(code):
            if not d.aktiv:
                raise ApiFehler(422, "zusatzfeld_inaktiv", f"Das Feld „{d.bezeichnung}“ ist deaktiviert und kann nur entfernt werden.",
                                {"feld": _feld(code)})
            _auswahl_pruefen(sitzung, d, norm, alt.get(code))
        stand[code] = norm
    if formular:
        fehlend = [c for c, d in defs.items() if d.aktiv and d.pflicht and c not in stand]
        if fehlend:
            d = defs[fehlend[0]]
            raise ApiFehler(422, "zusatzfeld_pflicht", f"Pflichtangabe fehlt: {d.bezeichnung}.",
                            {"feld": _feld(fehlend[0]), "felder": [_feld(c) for c in fehlend]})
    return stand


def ausgeben(sitzung: Session, objekt: str, werte: dict | None, defs: dict[str, FeldDefinition] | None = None) -> dict:
    """[R-03] Ausgabe: {"zusatzfelder": nur aktive Felder, "zusatzfelder_inaktiv": gespeicherte Werte deaktivierter
    Felder (nur lesend), "zusatzfelder_fehlend": aktive Pflichtfelder ohne Wert}. Reihenfolge nach sortierung."""
    defs = definitionen(sitzung, objekt) if defs is None else defs
    werte = werte or {}
    aktiv, inaktiv = {}, {}
    for code, d in defs.items():
        if code in werte:
            (aktiv if d.aktiv else inaktiv)[code] = werte[code]
    fehlend = [c for c, d in defs.items() if d.aktiv and d.pflicht and c not in werte]
    return {"zusatzfelder": aktiv, "zusatzfelder_inaktiv": inaktiv, "zusatzfelder_fehlend": fehlend}


def nur_aktive(sitzung: Session, objekt: str, werte: dict | None) -> dict:
    """[R-03] [A-05] Beim Duplizieren: nur Werte aktiver Felder übernehmen."""
    defs = definitionen(sitzung, objekt)
    return {c: v for c, v in (werte or {}).items() if c in defs and defs[c].aktiv}


def verwerfen(sitzung: Session, objekt: str, werte: dict | None) -> tuple[dict, list[str]]:
    """[R-03] [K-04] Ausführung einer Freigabe: Werte gegen den dann gültigen Stand prüfen. Unbekannte, inaktive oder
    ungültige Felder und inaktive Auswahlwerte werden verworfen (Hinweis zusatzfeld_verworfen:<code>). Keine Pflicht."""
    defs = definitionen(sitzung, objekt)
    stand, hinweise = {}, []
    for code, wert in (werte or {}).items() if isinstance(werte, dict) else []:
        d = defs.get(code)
        try:
            if d is None or not d.aktiv or wert is None:
                raise ValueError
            norm = _normalisieren(d, wert)
            if norm is not None:
                _auswahl_pruefen(sitzung, d, norm, None)
                stand[code] = norm
        except (ApiFehler, ValueError):
            hinweise.append(f"zusatzfeld_verworfen:{code}")
    return stand, hinweise


# ---------------------------------------------------------------- Felddefinitionen [R-03]


def code_reserviert(sitzung: Session, objekt: str, code: str) -> bool:
    """[R-02] [R-03] EK/Marge/Faktor-Präfixe und Spaltennamen der Tabelle des Objekts sind reserviert."""
    if RESERVIERT.match(code):
        return True
    return bool(sitzung.execute(
        text("SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = :t AND column_name = :c"),
        {"t": objekt, "c": code},
    ).first())


def anzahl_werte(sitzung: Session, objekt: str, code: str) -> int:
    """Datensätze des Objekts mit einem Wert für das Feld."""
    _objekt_pruefen(objekt)
    return sitzung.execute(text("SELECT count(*) FROM " + objekt + " WHERE zusatzfelder ? :c"), {"c": code}).scalar_one()


def anzahl_ohne_wert(sitzung: Session, objekt: str, code: str) -> int:
    _objekt_pruefen(objekt)
    return sitzung.execute(text("SELECT count(*) FROM " + objekt + " WHERE NOT zusatzfelder ? :c"), {"c": code}).scalar_one()


def anzahl_mit_code(sitzung: Session, liste: str, code: str) -> int:
    """[R-03] Datensätze, die den Auswahlwert in einem eigenen Feld nutzen (auswahl oder mehrfachauswahl)."""
    gesamt = 0
    for d in sitzung.scalars(select(FeldDefinition).where(FeldDefinition.auswahlliste == liste)):
        _objekt_pruefen(d.objekt)
        gesamt += sitzung.execute(
            text("SELECT count(*) FROM " + d.objekt + " WHERE zusatzfelder -> :f = to_jsonb(CAST(:w AS text)) "
                 "OR zusatzfelder -> :f @> jsonb_build_array(CAST(:w AS text))"),
            {"f": d.code, "w": code},
        ).scalar_one()
    return gesamt

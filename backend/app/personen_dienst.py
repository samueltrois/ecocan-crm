"""Ansprechpartner-Freigaben aus Sprachnotiz/MCP ausführen [K-21] [K-05] [K-04].

Ein neuer oder geänderter Ansprechpartner wird nie direkt gespeichert, sondern als `freigabe`
(person_anlage / person_aenderung) vorgeschlagen. Erst die Freigabe durch eine Person mit
`person.freigeben` legt Person und Beschäftigung an bzw. ändert sie.
"""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.fehler import ApiFehler
from app.modelle import Beschaeftigung, Freigabe, Person
from app.rechte import Angemeldet
from app.sichtbarkeit import firma_holen, person_holen


def _norm(sitzung: Session, vorname: str | None, nachname: str) -> str:
    return sitzung.scalar(select(func.personenname_normalisieren(vorname or "", nachname))) or ""


def _text(wert) -> str | None:
    if wert is None:
        return None
    wert = str(wert).strip()
    return wert or None


def person_anlage_ausfuehren(sitzung: Session, angemeldet: Angemeldet, f: Freigabe, person_id: int | None) -> int:
    """Person (oder vorhandene Person) + Beschäftigung bei der Firma anlegen. Liefert beschaeftigung.id."""
    d = f.daten
    firma = firma_holen(sitzung, angemeldet, d["firma_id"])
    nachname = _text(d.get("nachname"))
    if not nachname:
        raise ApiFehler(422, "vorschlag_ungueltig", "Der Vorschlag hat keinen Nachnamen.", {"feld": "nachname"})
    # keine Doppeleinträge: gleicher Name ist bei dieser Firma schon aktueller Ansprechpartner
    aktuelle = sitzung.execute(
        select(Person, Beschaeftigung)
        .join(Beschaeftigung, Beschaeftigung.person_id == Person.id)
        .where(Beschaeftigung.firma_id == firma.id, Beschaeftigung.bis.is_(None))
    ).all()
    gesucht_nach = _norm(sitzung, None, nachname)
    gesucht_voll = _norm(sitzung, d.get("vorname"), nachname)
    for p, b in aktuelle:
        gleich = (
            _norm(sitzung, p.vorname, p.nachname) == gesucht_voll
            if d.get("vorname") and p.vorname
            else _norm(sitzung, None, p.nachname) == gesucht_nach
        )
        if gleich or p.id == person_id:
            raise ApiFehler(
                409,
                "ansprechpartner_vorhanden",
                "Diese Person ist bei der Firma bereits als Ansprechpartner eingetragen.",
                {"person_id": p.id, "beschaeftigung_id": b.id},
            )
    if person_id is not None:
        person = person_holen(sitzung, angemeldet, person_id)
        if not person.mobil and d.get("mobil"):
            person.mobil = d["mobil"]
    else:
        person = Person(
            anrede=_text(d.get("anrede")),
            titel=_text(d.get("titel")),
            vorname=_text(d.get("vorname")),
            nachname=nachname,
            mobil=d.get("mobil"),
            notiz=_text(d.get("notiz")),
            erstellt_von=angemeldet.benutzer.id,
            zusatzfelder={},
        )
        sitzung.add(person)
        sitzung.flush()
    b = Beschaeftigung(
        person_id=person.id,
        firma_id=firma.id,
        funktion=_text(d.get("funktion")),
        abteilung=_text(d.get("abteilung")),
        telefon=d.get("telefon"),
        email=_text(d.get("email")),
        ist_hauptkontakt=False,
        zusatzfelder={},
    )
    sitzung.add(b)
    sitzung.flush()
    return b.id


def person_aenderung_ausfuehren(sitzung: Session, angemeldet: Angemeldet, f: Freigabe) -> int:
    """Vorgeschlagene Änderungen an Beschäftigung (und Notiz der Person) übernehmen. Liefert beschaeftigung.id."""
    d = f.daten
    firma_holen(sitzung, angemeldet, d["firma_id"])
    person = person_holen(sitzung, angemeldet, d["person_id"])
    b = sitzung.get(Beschaeftigung, d["beschaeftigung_id"])
    if b is None or b.person_id != person.id or b.firma_id != d["firma_id"] or b.bis is not None:
        raise ApiFehler(
            409,
            "beschaeftigung_beendet",
            "Die Beschäftigung besteht nicht mehr. Bitte den Vorschlag ablehnen und neu erfassen.",
            {"beschaeftigung_id": d.get("beschaeftigung_id")},
        )
    aend = d.get("aenderungen") or {}
    for feld in ("funktion", "abteilung", "email"):
        if aend.get(feld) is not None:
            setattr(b, feld, _text(aend[feld]))
    if aend.get("telefon") is not None:
        b.telefon = aend["telefon"]
    if aend.get("ist_hauptkontakt") is not None:
        b.ist_hauptkontakt = bool(aend["ist_hauptkontakt"])
    if aend.get("notiz"):
        eintrag = f"{date.today().strftime('%d.%m.%Y')}: {aend['notiz']}"
        person.notiz = f"{person.notiz}\n{eintrag}" if person.notiz else eintrag
    if aend.get("bis"):
        bis = date.fromisoformat(aend["bis"])
        b.bis = max(bis, b.von) if b.von else bis
    sitzung.flush()
    return b.id

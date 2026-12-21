"""Telefonie: Rufnummern normalisieren und Anrufer erkennen [K-17] [R-02].

Alle Nummern stehen in der Datenbank im Format E.164 (`+43…`). Die Sicht v_telefonverzeichnis
enthält Firmennummern, Durchwahlen (aktuelle Beschäftigungen) und Mobilnummern der Personen.
"""

import re
from dataclasses import dataclass

from sqlalchemy import BigInteger, Column, MetaData, Table, Text, and_, func, literal, or_, select
from sqlalchemy.orm import Session

from app.ausgabe import personenname
from app.config import einstellungen
from app.fehler import ApiFehler
from app.modelle import Firma, Person
from app.rechte import Angemeldet
from app.sichtbarkeit import firma_sichtbar, person_sichtbar

E164 = re.compile(r"^\+[1-9][0-9]{4,14}$")
MIN_ZENTRALE = 8  # Firmennummern ab dieser Länge (mit +) gelten als Zentrale für Durchwahlen

telefonverzeichnis = Table(
    "v_telefonverzeichnis",
    MetaData(),
    Column("rufnummer", Text),
    Column("firma_id", BigInteger),
    Column("person_id", BigInteger),
)


def nummer_normalisieren(roh: str | None, landesvorwahl: str | None = None) -> str | None:
    """'0664 / 123 45 67' -> '+436641234567'; '0043 1 234' -> '+431234'; '+43 (0) 1 234 56' -> '+43123456'.
    Ohne Präfix mit Landesvorwahl am Anfang (Telefonanlagen liefern oft '43…') -> '+43…'.
    Nicht erkennbar -> None."""
    if not roh:
        return None
    lv = landesvorwahl or einstellungen().telefon_landesvorwahl
    s = roh.strip().replace("(0)", "")
    plus = s.startswith("+")
    ziffern = re.sub(r"\D", "", s)
    if not ziffern:
        return None
    if plus:
        pass
    elif ziffern.startswith("00"):
        ziffern = ziffern[2:]
    elif ziffern.startswith("0"):
        ziffern = lv + ziffern[1:]
    elif ziffern.startswith(lv) and len(ziffern) >= 10:
        pass
    else:
        return None
    nummer = "+" + ziffern
    return nummer if E164.match(nummer) else None


def nummer_pruefen(roh: str, feld: str = "nummer") -> str:
    nummer = nummer_normalisieren(roh)
    if nummer is None:
        raise ApiFehler(422, "nummer_ungueltig", "Die Telefonnummer ist ungültig (z. B. +43 664 1234567).", {"feld": feld, "wert": roh})
    return nummer


@dataclass
class Treffer:
    firma_id: int | None
    person_id: int | None
    art: str  # person | firma | zentrale


def erkennen(sitzung: Session, nummer: str, angemeldet: Angemeldet | None = None) -> list[Treffer]:
    """Treffer zu einer E.164-Nummer: zuerst Personen (Durchwahl, Mobil), dann Firmennummer, dann
    Zentrale (Firmennummer ist Anfang der Nummer = Durchwahl). Mit `angemeldet` nur sichtbare
    Firmen/Personen (R-02); ohne (Telefonanlage) alle."""
    tv = telefonverzeichnis
    q = select(tv.c.firma_id, tv.c.person_id).where(tv.c.rufnummer == nummer)
    if angemeldet is not None:
        q = q.where(
            or_(
                and_(tv.c.firma_id.is_not(None), firma_sichtbar(angemeldet, tv.c.firma_id)),
                and_(tv.c.firma_id.is_(None), tv.c.person_id.in_(select(Person.id).where(person_sichtbar(angemeldet)))),
            )
        )
    zeilen = sitzung.execute(q).all()
    treffer: list[Treffer] = []
    gesehen: set[tuple] = set()
    for fid, pid in sorted(zeilen, key=lambda z: (z.person_id is None, z.firma_id or 0, z.person_id or 0)):
        if (fid, pid) in gesehen:
            continue
        gesehen.add((fid, pid))
        treffer.append(Treffer(fid, pid, "person" if pid else "firma"))
    if not treffer:
        zq = select(Firma.id).where(
            Firma.telefon.is_not(None),
            func.length(Firma.telefon) >= MIN_ZENTRALE,
            Firma.telefon != nummer,
            literal(nummer).like(Firma.telefon + "%"),
        )
        if angemeldet is not None:
            zq = zq.where(firma_sichtbar(angemeldet))
        for fid in sitzung.scalars(zq.order_by(func.length(Firma.telefon).desc(), Firma.id)):
            treffer.append(Treffer(fid, None, "zentrale"))
    return treffer


def treffer_ausgeben(sitzung: Session, treffer: list[Treffer]) -> list[dict]:
    aus = []
    for t in treffer:
        f = sitzung.get(Firma, t.firma_id) if t.firma_id else None
        p = sitzung.get(Person, t.person_id) if t.person_id else None
        aus.append(
            {
                "art": t.art,
                "firma": {"id": f.id, "name": f.name} if f else None,
                "person": {"id": p.id, "name": personenname((p.titel, p.vorname, p.nachname))} if p else None,
            }
        )
    return aus

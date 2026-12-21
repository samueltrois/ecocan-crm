"""E-Mail-Adressen Firmen und Personen zuordnen [K-14] [K-20].

Reihenfolge:
1. Adresse eines Ansprechpartners (beschaeftigung.email, aktuelle Beschäftigung) -> Firma + Person
2. Adresse der Firma (firma.email) -> Firma
3. Domain (Teil nach @) -> Firma, deren E-Mail, Website oder Ansprechpartner-Adressen dieselbe Domain haben,
   aber nur, wenn genau eine Firma passt. Freemail-Domains (gmail.com, gmx.at, aon.at, …) und die eigenen
   Domains (EIGENE_DOMAINS, Absender-Domain) werden nie über die Domain zugeordnet.
"""

from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import einstellungen
from app.modelle import Beschaeftigung, Firma

FREEMAIL = {
    "gmail.com", "googlemail.com", "gmx.at", "gmx.de", "gmx.net", "gmx.com", "web.de", "aon.at", "a1.net", "chello.at",
    "outlook.com", "hotmail.com", "hotmail.de", "live.com", "live.at", "msn.com", "yahoo.com", "yahoo.de", "icloud.com",
    "me.com", "mac.com", "t-online.de", "freenet.de", "posteo.de", "posteo.at", "mail.com", "proton.me", "protonmail.com",
    "kabsi.at", "drei.at", "tele2.at", "utanet.at", "inode.at", "libero.it", "virgilio.it", "tin.it", "alice.it",
}


def adresse_normalisieren(adresse: str | None) -> str | None:
    """'Anna Beispiel <Anna@Beispiel.EXAMPLE>' -> 'anna@beispiel.example'."""
    if not adresse:
        return None
    a = adresse.strip()
    if "<" in a and ">" in a:
        a = a[a.index("<") + 1 : a.index(">")]
    a = a.strip().strip("'\"").lower()
    return a if "@" in a and "." in a.rsplit("@", 1)[1] else None


def domain_von(adresse: str | None) -> str | None:
    a = adresse_normalisieren(adresse)
    return a.rsplit("@", 1)[1] if a else None


def eigene_domains() -> set[str]:
    e = einstellungen()
    d = {x.strip().lower() for x in (e.eigene_domains or "").split(",") if x.strip()}
    if (absender := domain_von(e.smtp_absender)) is not None:
        d.add(absender)
    return d


def _website_domain(spalte):
    """SQL: Host einer Website ohne Schema und www."""
    return func.regexp_replace(func.lower(spalte), r"^([a-z]+://)?(www\.)?([^/:?#]+).*$", r"\3")


@dataclass(frozen=True)
class Zuordnung:
    firma_id: int
    person_id: int | None
    grund: str  # ansprechpartner | firma | domain


def zuordnen(sitzung: Session, adresse: str | None) -> list[Zuordnung]:
    """Alle Firmen (ohne R-02, der Aufrufer filtert) zu einer Adresse, beste Übereinstimmung zuerst."""
    a = adresse_normalisieren(adresse)
    if a is None:
        return []
    treffer: list[Zuordnung] = []
    gesehen: set[int] = set()
    for fid, pid in sitzung.execute(
        select(Beschaeftigung.firma_id, Beschaeftigung.person_id)
        .where(func.lower(Beschaeftigung.email) == a, Beschaeftigung.bis.is_(None))
        .order_by(Beschaeftigung.firma_id, Beschaeftigung.id)
    ):
        if fid not in gesehen:
            gesehen.add(fid)
            treffer.append(Zuordnung(fid, pid, "ansprechpartner"))
    for fid in sitzung.scalars(select(Firma.id).where(func.lower(Firma.email) == a).order_by(Firma.id)):
        if fid not in gesehen:
            gesehen.add(fid)
            treffer.append(Zuordnung(fid, None, "firma"))
    if treffer:
        return treffer
    d = a.rsplit("@", 1)[1]
    if d in FREEMAIL or d in eigene_domains():
        return []
    ueber_firma = select(Firma.id).where(
        or_(func.split_part(func.lower(Firma.email), "@", 2) == d, _website_domain(Firma.website) == d)
    )
    ueber_person = select(Beschaeftigung.firma_id).where(
        Beschaeftigung.bis.is_(None), func.split_part(func.lower(Beschaeftigung.email), "@", 2) == d
    )
    firmen = set(sitzung.scalars(ueber_firma)) | set(sitzung.scalars(ueber_person))
    if len(firmen) == 1:
        return [Zuordnung(firmen.pop(), None, "domain")]
    return []

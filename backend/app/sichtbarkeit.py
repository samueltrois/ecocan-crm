"""Zeilenfilter für R-02: welche Firmen (und davon abhängige Daten) jemand sehen darf.

Mit dem Recht firma.lesen_alle sieht die Person alle Firmen. Ohne dieses Recht nur Firmen,
deren betreuer_id sie ist oder die an einem Projekt beteiligt sind, für das sie verantwortlich
ist oder an dem sie eine Provision hat (docs/architektur.md, Abschnitt 4.1).

Alle Firmen-, Personen-, Verlaufs- und Dokument-Endpunkte nutzen diese Bedingungen.
Ausnahme: Dublettenprüfungen (K-02, K-03) laufen immer über alle Firmen.
"""

from sqlalchemy import BigInteger, Column, ColumnElement, MetaData, Table, exists, or_, select, true
from sqlalchemy.orm import Session, aliased

from app.fehler import ApiFehler
from app.modelle import Beschaeftigung, Firma, Lead, Person
from app.rechte import RECHT_FIRMA_LESEN_ALLE, Angemeldet

# Leichte Tabellenabbildungen für Projekte (Projekt-Endpunkte folgen in Block P)
_meta = MetaData()
projekt_t = Table("projekt", _meta, Column("id", BigInteger, primary_key=True), Column("verantwortlich_id", BigInteger))
beteiligung_t = Table(
    "projekt_beteiligung",
    _meta,
    Column("id", BigInteger, primary_key=True),
    Column("projekt_id", BigInteger),
    Column("firma_id", BigInteger),
)
provision_t = Table(
    "projekt_provision",
    _meta,
    Column("id", BigInteger, primary_key=True),
    Column("projekt_id", BigInteger),
    Column("benutzer_id", BigInteger),
)


def sieht_alle(angemeldet: Angemeldet) -> bool:
    return angemeldet.hat(RECHT_FIRMA_LESEN_ALLE)


def eigene_firmen_ids(benutzer_id: int):
    """Subquery der Firmen-IDs, die eine Person ohne firma.lesen_alle sieht [R-02]."""
    f = aliased(Firma)  # eigener Alias, damit die Unterabfrage nicht mit der äußeren korreliert
    an_projekt_beteiligt = exists(
        select(beteiligung_t.c.id)
        .select_from(beteiligung_t.join(projekt_t, projekt_t.c.id == beteiligung_t.c.projekt_id))
        .where(
            beteiligung_t.c.firma_id == f.id,
            or_(
                projekt_t.c.verantwortlich_id == benutzer_id,
                exists(
                    select(provision_t.c.id).where(
                        provision_t.c.projekt_id == projekt_t.c.id, provision_t.c.benutzer_id == benutzer_id
                    )
                ),
            ),
        )
    )
    return select(f.id).where(or_(f.betreuer_id == benutzer_id, an_projekt_beteiligt)).scalar_subquery()


def firma_sichtbar(angemeldet: Angemeldet, firma_id_spalte=None) -> ColumnElement[bool]:
    """SQL-Bedingung [R-02] für eine Spalte mit Firmen-ID (Standard: firma.id)."""
    if sieht_alle(angemeldet):
        return true()
    spalte = Firma.id if firma_id_spalte is None else firma_id_spalte
    return spalte.in_(eigene_firmen_ids(angemeldet.benutzer.id))


def firma_ist_sichtbar(sitzung: Session, angemeldet: Angemeldet, firma_id: int) -> bool:
    return sitzung.scalar(select(Firma.id).where(Firma.id == firma_id, firma_sichtbar(angemeldet))) is not None


def firma_holen(sitzung: Session, angemeldet: Angemeldet, firma_id: int) -> Firma:
    """Firma laden; 404, wenn es sie nicht gibt oder sie für die Person nicht sichtbar ist [R-02]."""
    firma = sitzung.scalars(select(Firma).where(Firma.id == firma_id, firma_sichtbar(angemeldet))).first()
    if firma is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Firma wurde nicht gefunden.", {"firma_id": firma_id})
    return firma


def person_sichtbar(angemeldet: Angemeldet) -> ColumnElement[bool]:
    """Personen [R-02]: sichtbar, wenn sie bei einer sichtbaren Firma beschäftigt sind oder waren,
    oder wenn die Person sie selbst angelegt hat."""
    if sieht_alle(angemeldet):
        return true()
    bei_sichtbarer_firma = exists(
        select(Beschaeftigung.id).where(
            Beschaeftigung.person_id == Person.id, firma_sichtbar(angemeldet, Beschaeftigung.firma_id)
        )
    )
    return or_(bei_sichtbarer_firma, Person.erstellt_von == angemeldet.benutzer.id)


def person_holen(sitzung: Session, angemeldet: Angemeldet, person_id: int) -> Person:
    """Person laden; 404, wenn es sie nicht gibt oder sie nicht sichtbar ist [R-02]."""
    person = sitzung.scalars(select(Person).where(Person.id == person_id, person_sichtbar(angemeldet))).first()
    if person is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Person wurde nicht gefunden.", {"person_id": person_id})
    return person


def projekt_sichtbar(angemeldet: Angemeldet, projekt_id_spalte) -> ColumnElement[bool]:
    """Projekte [R-02]: sichtbar, wenn die Person verantwortlich ist, eine Provision hat oder eine
    beteiligte Firma sehen darf."""
    if sieht_alle(angemeldet):
        return true()
    me = angemeldet.benutzer.id
    p = projekt_t.alias("p_sicht")
    eigene = select(p.c.id).where(
        or_(
            p.c.verantwortlich_id == me,
            exists(select(provision_t.c.id).where(provision_t.c.projekt_id == p.c.id, provision_t.c.benutzer_id == me)),
            exists(
                select(beteiligung_t.c.id).where(
                    beteiligung_t.c.projekt_id == p.c.id, beteiligung_t.c.firma_id.in_(eigene_firmen_ids(me))
                )
            ),
        )
    )
    return projekt_id_spalte.in_(eigene.scalar_subquery())


def projekt_pruefen(sitzung: Session, angemeldet: Angemeldet, projekt_id: int) -> None:
    """404, wenn es das Projekt nicht gibt oder es nicht sichtbar ist [R-02]."""
    gefunden = sitzung.scalar(
        select(projekt_t.c.id).where(projekt_t.c.id == projekt_id, projekt_sichtbar(angemeldet, projekt_t.c.id))
    )
    if gefunden is None:
        raise ApiFehler(404, "nicht_gefunden", "Das Projekt wurde nicht gefunden.", {"projekt_id": projekt_id})


def rechnung_sichtbar(angemeldet: Angemeldet, art, firma_id, projekt_id) -> ColumnElement[bool]:
    """Rechnungen [R-02] [P-10] [W-02] (11.6, 15.2): Firma sichtbar oder Projekt sichtbar; Eingangsrechnungen nur mit
    preise.ek_sehen. Auf Spalten parametrisiert, damit dieselbe Regel auf `rechnung` und auf `v_rechnung_zuordnung` gilt."""
    from app.rechte import RECHT_PREISE_EK_SEHEN

    bedingung = or_(firma_sichtbar(angemeldet, firma_id), projekt_id.is_not(None) & projekt_sichtbar(angemeldet, projekt_id))
    if not angemeldet.hat(RECHT_PREISE_EK_SEHEN):
        bedingung = bedingung & (art == "ausgang")
    return bedingung


def lead_sichtbar(angemeldet: Angemeldet) -> ColumnElement[bool]:
    """Leads [R-02] [K-12] [W-04]: selbst angelegt, mir zugewiesen, oder Firma bzw. Tippgeber-Firma sichtbar."""
    if sieht_alle(angemeldet):
        return true()
    me = angemeldet.benutzer.id
    return or_(
        Lead.erstellt_von == me,
        Lead.zugewiesen_an == me,
        Lead.firma_id.is_not(None) & firma_sichtbar(angemeldet, Lead.firma_id),
        Lead.tippgeber_firma_id.is_not(None) & firma_sichtbar(angemeldet, Lead.tippgeber_firma_id),
    )

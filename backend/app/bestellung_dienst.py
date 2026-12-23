"""Bestellungen und Lieferungen: Prüfungen, Vorschläge, Kennzahlen, Ausgabe [B-01] [B-02] [B-03] [P-18] [R-02]
(docs/architektur.md §13, Vertrag „# Block B“).

* Die Datenbank prüft Nummer, Status, Storno, Anteile, Garantieende und die Bindung der Reklamation (Trigger aus
  0007). Die API prüft dasselbe vorher, um gute Fehlermeldungen zu liefern; was trotzdem in der Datenbank scheitert,
  bildet `db_fehler` auf die vertraglichen 409/422-Codes ab (nie 500). `speichern` umschließt `commit()`, weil
  `anteil_zu_hoch` aus einem verzögerten Constraint-Trigger erst beim COMMIT kommt.
* `kennzahlen()` ist die einzige Stelle, die Summen über Bestellungen rechnet (13.7): Liste, Vergleich und MCP.
* R-02: Ohne preise.ek_sehen fehlen EK- und Margenfelder ganz (die Ausgabe-Funktionen setzen sie dann nicht).
"""

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, Column, ColumnElement, Date, MetaData, Numeric, Table, Text, and_, case, exists, func, or_, select, text, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app import zusatzfelder as zf
from app.fehler import ApiFehler, trigger_fehler
from app.modelle import (
    Angebot,
    Auswahlwert,
    Benutzer,
    Bestellung,
    Dokument,
    Firma,
    FirmaTyp,
    Lieferung,
    Projekt,
    ProjektBeteiligung,
    Rechnung,
    Reklamation,
)
from app.rechte import RECHT_PREISE_EK_SEHEN, Angemeldet
from app.sichtbarkeit import firma_ist_sichtbar, firma_sichtbar, projekt_sichtbar, sieht_alle

_meta = MetaData()
# Sicht aus 0007 (13.14): Marge, Lieferstatus, aufgeteilte Anteile je Bestellung
kz = Table(
    "v_bestellung_kennzahlen",
    _meta,
    Column("bestellung_id", BigInteger),
    Column("status", Text),
    Column("bestelldatum", Date),
    Column("vk_netto", Numeric),
    Column("ek_netto", Numeric),
    Column("marge_eur", Numeric),
    Column("marge_pct", Numeric),
    Column("anzahl_lieferungen", BigInteger),
    Column("letzte_lieferung", Date),
    Column("lieferstatus", Text),
    Column("vk_aufgeteilt", Numeric),
    Column("ek_aufgeteilt", Numeric),
)

LIEFERSTATUS = ("offen", "teilgeliefert", "geliefert", "storniert")


def ek_recht(angemeldet: Angemeldet) -> bool:
    return angemeldet.hat(RECHT_PREISE_EK_SEHEN)


def zahl(wert) -> float | None:
    return None if wert is None else float(wert)


def heute(sitzung: Session) -> date:
    return sitzung.scalar(select(func.current_date()))


def einstellung(sitzung: Session, schluessel: str):
    return sitzung.execute(text("SELECT wert FROM einstellung WHERE schluessel = :s"), {"s": schluessel}).scalar()


# ---------------------------------------------------------------- Datenbankfehler -> Vertragscodes


MELDUNGEN = {
    "bestellung_storniert": (409, "Die Bestellung ist storniert. Änderbar sind nur Notiz und Zusatzfelder."),
    "bestellung_hat_lieferungen": (409, "Zur Bestellung gibt es schon Lieferungen."),
    "keine_lieferung": (409, "„Geliefert“ setzt mindestens eine Lieferung voraus."),
    "status_wechsel_unzulaessig": (409, "Dieser Statuswechsel ist nicht erlaubt."),
    "bestellung_geliefert": (409, "Das ist die letzte Lieferung einer gelieferten Bestellung. Setzen Sie die Bestellung zuerst auf „offen“."),
    "anteil_zu_hoch": (422, "Die Anteile der Lieferungen sind höher als der Bestellwert."),
    "geschaeftsjahr_wechsel": (422, "Das Bestelldatum ist nur innerhalb des Geschäftsjahres änderbar (die Nummer trägt das Geschäftsjahr)."),
}


def fehler(code: str, details: Any = None, meldung: str | None = None) -> ApiFehler:
    status, text_ = MELDUNGEN[code]
    return ApiFehler(status, code, meldung or text_, details)


def db_fehler(e: IntegrityError) -> ApiFehler:
    """Trigger-, CHECK- und Fremdschlüsselfehler aus 0007 auf die Codes des Vertrags abbilden (nie 500)."""
    bekannt = trigger_fehler(e)  # [R-03] Block-R-Trigger (zusatzfeld_*)
    if bekannt is not None:
        return bekannt
    orig = getattr(e, "orig", None)
    diag = getattr(orig, "diag", None)
    meldung = getattr(diag, "message_primary", None) or str(orig)
    constraint = getattr(diag, "constraint_name", None)
    sqlstate = getattr(orig, "sqlstate", None)
    praefix = re.match(r"^([a-z_]+):", meldung or "")
    if praefix and praefix.group(1) in MELDUNGEN:
        return fehler(praefix.group(1))
    if sqlstate == "23505" and constraint == "lieferung_lieferschein_uk":
        return ApiFehler(409, "lieferschein_doppelt", "Diese Lieferscheinnummer ist bei dieser Bestellung schon erfasst.", {"feld": "lieferschein_nr"})
    if sqlstate == "23503":
        if constraint == "reklamation_lieferung_id_fkey":
            return ApiFehler(409, "lieferung_in_reklamation", "Zu dieser Lieferung gibt es eine Reklamation; sie kann nicht gelöscht werden.", None)
        if constraint == "lieferung_bestellung_id_fkey":
            return fehler("bestellung_hat_lieferungen")
        return ApiFehler(409, "konflikt", "Der Eintrag verletzt eine Regel der Datenbank.", {"constraint": constraint})
    if sqlstate == "23514":
        if constraint == "reklamation_lieferung_ck":
            return ApiFehler(422, "lieferung_passt_nicht", "Mit Lieferung kommen Projekt und Lieferant aus der Lieferung.", {"feld": "lieferung_id"})
        return ApiFehler(422, "validierung", "Die Eingaben verletzen eine Regel der Datenbank.", {"constraint": constraint, "meldung": meldung})
    return ApiFehler(409, "konflikt", "Der Eintrag verletzt eine Regel der Datenbank (z. B. doppelter Wert).", {"constraint": constraint})


def speichern(sitzung: Session) -> None:
    """commit() mit Übersetzung der Datenbankregeln (auch verzögerter Constraint-Trigger)."""
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        raise db_fehler(e) from e


def flush(sitzung: Session) -> None:
    try:
        sitzung.flush()
    except IntegrityError as e:
        sitzung.rollback()
        raise db_fehler(e) from e


# ---------------------------------------------------------------- Sichtbarkeit [R-02] (13.10)


def bestellung_sichtbar(angemeldet: Angemeldet) -> ColumnElement[bool]:
    """Kunde sichtbar, Projekt der Bestellung sichtbar, wirksames Projekt einer Lieferung sichtbar oder selbst Verkäufer."""
    if sieht_alle(angemeldet):
        return true()
    l2 = aliased(Lieferung)   # eigener Alias: die Bedingung steht auch in Abfragen über lieferung (keine Auto-Korrelation)
    lieferung_projekt = exists(
        select(l2.id).where(l2.bestellung_id == Bestellung.id, l2.projekt_id.is_not(None), projekt_sichtbar(angemeldet, l2.projekt_id))
    )
    return or_(
        Bestellung.verkaeufer_id == angemeldet.benutzer.id,
        firma_sichtbar(angemeldet, Bestellung.kunde_firma_id),
        Bestellung.projekt_id.is_not(None) & projekt_sichtbar(angemeldet, Bestellung.projekt_id),
        lieferung_projekt,
    )


def bestellung_holen(sitzung: Session, angemeldet: Angemeldet, bestellung_id: int, sperren: bool = False) -> Bestellung:
    q = select(Bestellung).where(Bestellung.id == bestellung_id, bestellung_sichtbar(angemeldet))
    if sperren:
        q = q.with_for_update(of=Bestellung)
    b = sitzung.scalars(q).first()
    if b is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Bestellung wurde nicht gefunden.", {"bestellung_id": bestellung_id})
    return b


def lieferung_holen(sitzung: Session, angemeldet: Angemeldet, lieferung_id: int) -> tuple[Lieferung, Bestellung]:
    zeile = sitzung.execute(
        select(Lieferung, Bestellung).join(Bestellung, Bestellung.id == Lieferung.bestellung_id)
        .where(Lieferung.id == lieferung_id, bestellung_sichtbar(angemeldet))
    ).first()
    if zeile is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Lieferung wurde nicht gefunden.", {"lieferung_id": lieferung_id})
    return zeile[0], zeile[1]


def lieferung_sichtbar_bedingung(angemeldet: Angemeldet) -> ColumnElement[bool]:
    """Lieferungen folgen ihrer Bestellung (für Abfragen mit join auf Bestellung)."""
    return bestellung_sichtbar(angemeldet)


# ---------------------------------------------------------------- Prüfungen (13.6, 13.8)


def typ_codes(sitzung: Session, firma_id: int) -> set[str]:
    return set(
        sitzung.scalars(select(Auswahlwert.code).join(FirmaTyp, FirmaTyp.typ_id == Auswahlwert.id).where(FirmaTyp.firma_id == firma_id))
    )


def ist_lieferant(sitzung: Session, firma_id: int) -> bool:
    return "lieferant" in typ_codes(sitzung, firma_id)


def kunde_pruefen(sitzung: Session, angemeldet: Angemeldet, firma_id: int | None) -> Firma:
    if firma_id is None:
        raise ApiFehler(422, "validierung", "Bitte den Kunden angeben.", {"feld": "kunde_firma_id"})
    f = sitzung.get(Firma, firma_id)
    if f is None or not firma_ist_sichtbar(sitzung, angemeldet, firma_id):
        raise ApiFehler(422, "firma_unbekannt", "Diese Firma gibt es nicht.", {"feld": "kunde_firma_id", "wert": firma_id})
    return f


def lieferant_pruefen(sitzung: Session, firma_id: int | None, kunde_id: int | None) -> Firma:
    """Lieferant muss existieren und den Typ lieferant haben; Sichtbarkeit ist nicht nötig (13.6)."""
    if firma_id is None:
        raise ApiFehler(422, "validierung", "Bitte den Lieferanten angeben.", {"feld": "lieferant_firma_id"})
    f = sitzung.get(Firma, firma_id)
    if f is None:
        raise ApiFehler(422, "firma_unbekannt", "Diese Firma gibt es nicht.", {"feld": "lieferant_firma_id", "wert": firma_id})
    if not ist_lieferant(sitzung, firma_id):
        raise ApiFehler(422, "kein_lieferant", "Diese Firma ist nicht als Lieferant gekennzeichnet.", {"feld": "lieferant_firma_id", "firma_id": firma_id})
    if kunde_id is not None and kunde_id == firma_id:
        raise ApiFehler(422, "validierung", "Kunde und Lieferant dürfen nicht dieselbe Firma sein.",
                        [{"feld": "lieferant_firma_id", "fehler": "gleich_kunde", "hinweis": "Kunde und Lieferant müssen verschieden sein."}])
    return f


def typ_kunde_ergaenzen(sitzung: Session, firma_id: int) -> bool:
    """Startwert Frage 33: Hat die Firma weder Typ kunde noch einen Partner-Typ, wird kunde ergänzt (13.6)."""
    werte = sitzung.execute(
        select(Auswahlwert.code, Auswahlwert.merkmale).join(FirmaTyp, FirmaTyp.typ_id == Auswahlwert.id).where(FirmaTyp.firma_id == firma_id)
    ).all()
    if any(code == "kunde" or (merkmale or {}).get("partner") or code.startswith("partner_") for code, merkmale in werte):
        return False
    kunde_id = sitzung.scalar(select(Auswahlwert.id).where(Auswahlwert.liste == "firmentyp", Auswahlwert.code == "kunde"))
    sitzung.add(FirmaTyp(firma_id=firma_id, typ_id=kunde_id))
    return True


def _phase(sitzung: Session, projekt: Projekt) -> tuple[str, bool]:
    w = sitzung.get(Auswahlwert, projekt.phase_id)
    return w.code, bool((w.merkmale or {}).get("pipeline"))


def projekt_fuer_bestellung(sitzung: Session, angemeldet: Angemeldet, projekt_id: int, feld: str = "projekt_id") -> Projekt:
    p = sitzung.scalars(select(Projekt).where(Projekt.id == projekt_id, projekt_sichtbar(angemeldet, Projekt.id))).first()
    if p is None:
        raise ApiFehler(422, "projekt_unbekannt", "Dieses Projekt gibt es nicht.", {"feld": feld, "wert": projekt_id})
    if _phase(sitzung, p)[0] == "verloren":
        raise ApiFehler(422, "projekt_verloren", "Das Projekt ist verloren; dafür wird nichts bestellt.", {"feld": feld, "projekt_id": projekt_id})
    return p


def ist_beteiligt(sitzung: Session, projekt_id: int, firma_id: int) -> bool:
    return sitzung.scalar(
        select(ProjektBeteiligung.id).where(ProjektBeteiligung.projekt_id == projekt_id, ProjektBeteiligung.firma_id == firma_id).limit(1)
    ) is not None


def beteiligung_sichern(
    sitzung: Session, angemeldet: Angemeldet, projekt: Projekt, kunde_id: int, kunde_beteiligen: dict | None, feld: str = "projekt_id"
) -> None:
    """Kunde muss am Projekt beteiligt sein (in irgendeiner Rolle); mit kunde_beteiligen wird die Beteiligung angelegt."""
    if ist_beteiligt(sitzung, projekt.id, kunde_id):
        return
    if kunde_beteiligen is None:
        raise ApiFehler(422, "kunde_nicht_beteiligt", "Der Kunde ist an diesem Projekt nicht beteiligt.",
                        {"feld": feld, "projekt_id": projekt.id, "kunde_firma_id": kunde_id})
    from app.auswahl import wert_id
    from app.rechte import RECHT_PROJEKT_BEARBEITEN

    if not angemeldet.hat(RECHT_PROJEKT_BEARBEITEN):
        raise ApiFehler(403, "keine_berechtigung", "Beteiligte eines Projekts ändern darf nur, wer Projekte bearbeiten darf.",
                        {"recht": RECHT_PROJEKT_BEARBEITEN})
    rolle_id = wert_id(sitzung, "projektrolle", kunde_beteiligen["rolle"], "kunde_beteiligen.rolle")
    sitzung.add(ProjektBeteiligung(projekt_id=projekt.id, firma_id=kunde_id, rolle_id=rolle_id))


def benutzer_pruefen(sitzung: Session, benutzer_id: int) -> None:
    b = sitzung.get(Benutzer, benutzer_id)
    if b is None or not b.aktiv:
        raise ApiFehler(422, "benutzer_unbekannt", "Diesen Benutzer gibt es nicht.", {"feld": "verkaeufer_id", "wert": benutzer_id})


def verkaeufer_vorschlag(sitzung: Session, angemeldet: Angemeldet, projekt: Projekt | None, angebot: Angebot | None) -> int | None:
    """Verantwortlicher des Projekts → Ersteller des Angebots → die anlegende Person, wenn ist_verkaeufer (13.6)."""
    for kandidat in (projekt.verantwortlich_id if projekt else None, angebot.ersteller_id if angebot else None):
        if kandidat is not None:
            b = sitzung.get(Benutzer, kandidat)
            if b is not None and b.aktiv:
                return kandidat
    if angemeldet.benutzer.ist_verkaeufer:
        return angemeldet.benutzer.id
    return None


def angebot_verknuepfung_pruefen(sitzung: Session, angemeldet: Angemeldet, angebot_id: int, kunde_id: int) -> Angebot:
    """Angebot sichtbar (sonst 404); Kunde = Firma des Angebots oder am Projekt des Angebots beteiligt (13.11)."""
    from app.angebot_dienst import angebot_holen

    a = angebot_holen(sitzung, angemeldet, angebot_id)
    if a.firma_id != kunde_id and not (a.projekt_id is not None and ist_beteiligt(sitzung, a.projekt_id, kunde_id)):
        raise ApiFehler(422, "angebot_passt_nicht", "Das Angebot gehört zu einem anderen Kunden.", {"feld": "angebot_id", "angebot_id": angebot_id})
    return a


def projekt_hinweis(sitzung: Session, projekt_id: int | None) -> list[str]:
    if projekt_id is None:
        return []
    p = sitzung.get(Projekt, projekt_id)
    return ["projekt_phase_pruefen"] if p is not None and _phase(sitzung, p)[1] else []


def anteile_pruefen(
    sitzung: Session,
    angemeldet: Angemeldet,
    b: Bestellung,
    vk_bestellung,
    ek_bestellung,
    ersetzen: dict[str, Any] | None = None,
    ausser_lieferung_id: int | None = None,
) -> None:
    """Σ Anteile ≤ Bestellwert, getrennt für VK und EK; ein Anteil nur bei gesetztem Bestellwert (13.2).
    `ersetzen` = Anteile der neuen bzw. geänderten Lieferung."""
    q = select(func.sum(Lieferung.vk_netto), func.sum(Lieferung.ek_netto), func.count()).where(Lieferung.bestellung_id == b.id)
    if ausser_lieferung_id is not None:
        q = q.where(Lieferung.id != ausser_lieferung_id)
    vk_summe, ek_summe, _ = sitzung.execute(q).one()
    ersetzen = ersetzen or {}
    for feld, summe, wert in (("vk_netto", vk_summe, vk_bestellung), ("ek_netto", ek_summe, ek_bestellung)):
        neu = ersetzen.get(feld)
        if neu is not None:
            summe = (summe or Decimal(0)) + Decimal(neu)
        if summe is None:
            continue
        if wert is None or summe > Decimal(wert):
            if feld == "ek_netto" and not ek_recht(angemeldet):
                raise fehler("anteil_zu_hoch", {"feld": feld})
            raise fehler("anteil_zu_hoch", {"feld": feld, "summe": zahl(summe), "bestellwert": zahl(wert)})


def garantie_standard(sitzung: Session) -> int:
    wert = einstellung(sitzung, "garantie_monate_standard")
    if isinstance(wert, bool) or not isinstance(wert, (int, float)) or wert < 0:
        raise ApiFehler(422, "garantie_monate_fehlt",
                        "Bitte die Garantie in Monaten angeben (die Einstellung garantie_monate_standard ist leer).", {"feld": "garantie_monate"})
    return int(wert)


def lieferung_projekt_pruefen(sitzung: Session, angemeldet: Angemeldet, b: Bestellung, projekt_id: int | None) -> int | None:
    """Erben (13.1): Projekt der Bestellung wird als NULL gespeichert; ein abweichendes Projekt muss sichtbar, nicht
    verloren und ein Projekt sein, an dem der Kunde der Bestellung beteiligt ist (13.8)."""
    if projekt_id is None or projekt_id == b.projekt_id:
        return None
    p = projekt_fuer_bestellung(sitzung, angemeldet, projekt_id)
    beteiligung_sichern(sitzung, angemeldet, p, b.kunde_firma_id, None)
    return projekt_id


# ---------------------------------------------------------------- Filter und Kennzahlen [B-03] (13.7)


@dataclass
class BestellFilter:
    gj: int | None = None
    kunde_id: int | None = None
    lieferant_id: int | None = None
    firma_id: int | None = None
    projekt_id: int | None = None
    ohne_projekt: bool | None = None
    verkaeufer_id: int | None = None
    konzern_id: int | None = None
    lieferstatus: list[str] = field(default_factory=list)
    suche: str | None = None
    datum_von: date | None = None
    datum_bis: date | None = None


def lieferstatus_ausdruck():
    l2 = aliased(Lieferung)
    hat_lieferung = exists(select(l2.id).where(l2.bestellung_id == Bestellung.id))
    return case(
        (Bestellung.status.in_(("storniert", "geliefert")), Bestellung.status),
        (hat_lieferung, "teilgeliefert"),
        else_="offen",
    )


def filter_bedingungen(angemeldet: Angemeldet, f: BestellFilter) -> list[ColumnElement[bool]]:
    """Zeilenfilter R-02 und die Filter aus 13.7 als Bedingungen auf `bestellung` (Liste, Vergleich, MCP)."""
    b = [bestellung_sichtbar(angemeldet)]
    if f.gj is not None:
        b.append(Bestellung.geschaeftsjahr == f.gj)
    if f.kunde_id is not None:
        b.append(Bestellung.kunde_firma_id == f.kunde_id)
    if f.lieferant_id is not None:
        b.append(Bestellung.lieferant_firma_id == f.lieferant_id)
    if f.firma_id is not None:
        b.append(or_(Bestellung.kunde_firma_id == f.firma_id, Bestellung.lieferant_firma_id == f.firma_id))
    if f.projekt_id is not None:
        b.append(or_(
            Bestellung.projekt_id == f.projekt_id,
            exists(select(Lieferung.id).where(Lieferung.bestellung_id == Bestellung.id, Lieferung.projekt_id == f.projekt_id)),
        ))
    if f.ohne_projekt:
        b.append(Bestellung.projekt_id.is_(None))
    if f.verkaeufer_id is not None:
        b.append(Bestellung.verkaeufer_id == f.verkaeufer_id)
    if f.konzern_id is not None:
        b.append(exists(select(Firma.id).where(Firma.id == Bestellung.kunde_firma_id, Firma.konzern_id == f.konzern_id)))
    if f.lieferstatus:
        b.append(lieferstatus_ausdruck().in_(f.lieferstatus))
    if f.suche and f.suche.strip():
        muster = f"%{f.suche.strip()}%"
        b.append(or_(
            Bestellung.nummer.ilike(muster),
            Bestellung.konditionen.ilike(muster),
            exists(select(Firma.id).where(
                or_(Firma.id == Bestellung.kunde_firma_id, Firma.id == Bestellung.lieferant_firma_id), Firma.name.ilike(muster)
            )),
        ))
    if f.datum_von is not None:
        b.append(Bestellung.bestelldatum >= f.datum_von)
    if f.datum_bis is not None:
        b.append(Bestellung.bestelldatum <= f.datum_bis)
    return b


def kennzahlen(sitzung: Session, bedingungen: list, von: date, bis: date, je_monat: bool = False, gruppe=None) -> dict | dict[Any, dict]:
    """Die eine Kennzahlen-Funktion (13.7) auf v_bestellung_kennzahlen: Anzahl, Σ VK, Σ EK, Marge € und % (nur über
    Bestellungen mit EK), Anzahl ohne EK. Stornierte zählen nie. Mit `je_monat` je Monat ('JJJJ-MM').
    [W-01] [W-02] (15.4) Mit `gruppe` (Spaltenausdruck auf bestellung, z. B. Bestellung.verkaeufer_id oder eine korrelierte
    Unterabfrage) je Gruppenwert; zusammen mit `je_monat` ist der Schlüssel (monat, gruppenwert)."""
    mit_ek = kz.c.marge_eur.is_not(None)
    spalten = [
        func.count().label("anzahl"),
        func.coalesce(func.sum(kz.c.vk_netto), 0).label("vk_netto"),
        func.coalesce(func.sum(kz.c.ek_netto).filter(mit_ek), 0).label("ek_netto"),
        func.sum(kz.c.marge_eur).label("marge_eur"),
        func.sum(kz.c.vk_netto).filter(mit_ek).label("vk_mit_ek"),
        func.count().filter(kz.c.ek_netto.is_(None)).label("anzahl_ohne_ek"),
    ]
    monat = func.to_char(Bestellung.bestelldatum, "YYYY-MM")
    gruppen = ([monat.label("monat")] if je_monat else []) + ([gruppe.label("gruppe")] if gruppe is not None else [])
    q = (
        select(*gruppen, *spalten)
        .select_from(Bestellung)
        .join(kz, kz.c.bestellung_id == Bestellung.id)
        .where(*bedingungen, Bestellung.status != "storniert", Bestellung.bestelldatum >= von, Bestellung.bestelldatum <= bis)
    )
    if gruppen:
        q = q.group_by(*[g.element for g in gruppen])

    def werte(z) -> dict:
        marge = z.marge_eur
        pct = None
        if marge is not None and z.vk_mit_ek:
            pct = (Decimal(marge) / Decimal(z.vk_mit_ek) * 100).quantize(Decimal("0.01"))
        return {
            "anzahl": int(z.anzahl), "vk_netto": Decimal(z.vk_netto), "ek_netto": Decimal(z.ek_netto),
            "marge_eur": Decimal(marge) if marge is not None else Decimal(0), "marge_pct": pct, "anzahl_ohne_ek": int(z.anzahl_ohne_ek),
        }

    if je_monat and gruppe is not None:
        return {(z.monat, z.gruppe): werte(z) for z in sitzung.execute(q)}
    if gruppe is not None:
        return {z.gruppe: werte(z) for z in sitzung.execute(q)}
    if je_monat:
        return {z.monat: werte(z) for z in sitzung.execute(q)}
    return werte(sitzung.execute(q).one())


def tag_im_gj(stichtag: date, gj: int) -> date:
    """Derselbe Kalendertag wie `stichtag`, verschoben in das Geschäftsjahr `gj` (1.7.–30.6.); 29.2. → 28.2."""
    jahr = gj if stichtag.month >= 7 else gj + 1
    tag = stichtag.day
    if stichtag.month == 2 and tag == 29 and not (jahr % 4 == 0 and (jahr % 100 != 0 or jahr % 400 == 0)):
        tag = 28
    return date(jahr, stichtag.month, tag)


def geschaeftsjahr_von(d: date) -> int:
    return d.year if d.month >= 7 else d.year - 1


def zeitraeume(gj: int, stichtag: date, vergleich: str | None) -> tuple[str, tuple[date, date], tuple[date, date]]:
    """Startwert Frage 34: laufendes GJ → gleicher Zeitraum (1.7. bis Stichtag gegen 1.7. bis zum selben Tag im
    Vorjahr), abgeschlossenes GJ → ganzes Jahr gegen ganzes Vorjahr. `vergleich` schaltet um."""
    if vergleich is None:
        vergleich = "zeitraum" if gj == geschaeftsjahr_von(stichtag) else "ganzes_jahr"
    if vergleich == "ganzes_jahr":
        return vergleich, (date(gj, 7, 1), date(gj + 1, 6, 30)), (date(gj - 1, 7, 1), date(gj, 6, 30))
    return vergleich, (date(gj, 7, 1), tag_im_gj(stichtag, gj)), (date(gj - 1, 7, 1), tag_im_gj(stichtag, gj - 1))


def _rund(wert) -> Decimal | None:
    return None if wert is None else Decimal(wert).quantize(Decimal("0.01"))


def _pct(neu, alt) -> Decimal | None:
    if alt is None or neu is None or Decimal(alt) == 0:
        return None
    return _rund((Decimal(neu) - Decimal(alt)) / abs(Decimal(alt)) * 100)


def kennzahlen_ausgeben(k: dict, darf_ek: bool) -> dict:
    aus = {"anzahl": k["anzahl"], "vk_netto": _rund(k["vk_netto"])}
    if darf_ek:
        aus.update(ek_netto=_rund(k["ek_netto"]), marge_eur=_rund(k["marge_eur"]), marge_pct=k["marge_pct"], anzahl_ohne_ek=k["anzahl_ohne_ek"])
    return aus


def veraenderung(akt: dict, vor: dict, darf_ek: bool) -> dict:
    aus = {
        "anzahl": akt["anzahl"] - vor["anzahl"], "anzahl_pct": _pct(akt["anzahl"], vor["anzahl"]),
        "vk_netto": _rund(akt["vk_netto"] - vor["vk_netto"]), "vk_pct": _pct(akt["vk_netto"], vor["vk_netto"]),
    }
    if darf_ek:
        aus.update(
            ek_netto=_rund(akt["ek_netto"] - vor["ek_netto"]), ek_pct=_pct(akt["ek_netto"], vor["ek_netto"]),
            marge_eur=_rund(akt["marge_eur"] - vor["marge_eur"]), marge_eur_pct=_pct(akt["marge_eur"], vor["marge_eur"]),
            marge_pct_punkte=_rund(akt["marge_pct"] - vor["marge_pct"]) if akt["marge_pct"] is not None and vor["marge_pct"] is not None else None,
            anzahl_ohne_ek=akt["anzahl_ohne_ek"] - vor["anzahl_ohne_ek"],
        )
    return aus


def vergleich_berechnen(sitzung: Session, angemeldet: Angemeldet, f: BestellFilter, gj: int | None, vergleich: str | None, stichtag: date) -> dict:
    """GET /bestellungen/vergleich [B-03]: Kennzahlen aktuell und Vorjahr, Veränderung, Monatsreihe Juli–Juni."""
    darf_ek = ek_recht(angemeldet)
    gj = geschaeftsjahr_von(stichtag) if gj is None else gj
    modus, (von, bis), (vvon, vbis) = zeitraeume(gj, stichtag, vergleich)
    ohne_gj = BestellFilter(**{**f.__dict__, "gj": None})   # der Zeitraum ersetzt den Filter gj
    bed = filter_bedingungen(angemeldet, ohne_gj)
    akt = kennzahlen(sitzung, bed, von, bis)
    vor = kennzahlen(sitzung, bed, vvon, vbis)
    akt_m = kennzahlen(sitzung, bed, von, bis, je_monat=True)
    vor_m = kennzahlen(sitzung, bed, vvon, vbis, je_monat=True)
    leer = {"anzahl": 0, "vk_netto": Decimal(0), "marge_eur": Decimal(0)}
    monate = []
    for i in range(12):
        m = (6 + i) % 12 + 1
        jahr = gj if m >= 7 else gj + 1
        if date(jahr, m, 1) > bis:
            break
        a = akt_m.get(f"{jahr:04d}-{m:02d}", leer)
        v = vor_m.get(f"{jahr - 1:04d}-{m:02d}", leer)

        def mw(x):
            d = {"anzahl": x["anzahl"], "vk_netto": _rund(x["vk_netto"])}
            if darf_ek:
                d["marge_eur"] = _rund(x["marge_eur"])
            return d

        monate.append({"monat": f"{jahr:04d}-{m:02d}", "aktuell": mw(a), "vorjahr_werte": mw(v)})
    return {
        "gj": gj, "vorjahr": gj - 1, "vergleich": modus, "stichtag": stichtag,
        "zeitraum": {"von": von, "bis": bis}, "vorjahr_zeitraum": {"von": vvon, "bis": vbis},
        "aktuell": kennzahlen_ausgeben(akt, darf_ek), "vorjahr_werte": kennzahlen_ausgeben(vor, darf_ek),
        "veraenderung": veraenderung(akt, vor, darf_ek), "monate": monate,
    }


# ---------------------------------------------------------------- Ausgabe


def _projekte(sitzung: Session, ids) -> dict[int, dict]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {p.id: {"id": p.id, "nummer": p.nummer, "name": p.name} for p in sitzung.scalars(select(Projekt).where(Projekt.id.in_(ids)))}


def _firmen(sitzung: Session, ids) -> dict[int, Firma]:
    ids = {i for i in ids if i}
    return {f.id: f for f in sitzung.scalars(select(Firma).where(Firma.id.in_(ids)))} if ids else {}


def _benutzer(sitzung: Session, ids) -> dict[int, dict]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {b.id: {"id": b.id, "kuerzel": b.kuerzel, "name": b.name} for b in sitzung.scalars(select(Benutzer).where(Benutzer.id.in_(ids)))}


def _sichtbare_firmen(sitzung: Session, angemeldet: Angemeldet, ids) -> set[int]:
    ids = {i for i in ids if i}
    if not ids:
        return set()
    return set(sitzung.scalars(select(Firma.id).where(Firma.id.in_(ids), firma_sichtbar(angemeldet))))


def lieferungen_ausgeben(sitzung: Session, angemeldet: Angemeldet, liste: list[Lieferung]) -> list[dict]:
    """Lieferung mit wirksamem Projekt, Garantieende, in_garantie (garantie_bis ≥ heute, bei 0 Monaten false) [B-02] [P-18]."""
    if not liste:
        return []
    darf_ek = ek_recht(angemeldet)
    bestellungen = {b.id: b for b in sitzung.scalars(select(Bestellung).where(Bestellung.id.in_({l.bestellung_id for l in liste})))}
    firmen = _firmen(sitzung, [x for b in bestellungen.values() for x in (b.kunde_firma_id, b.lieferant_firma_id)])
    projekte = _projekte(sitzung, [l.projekt_id or bestellungen[l.bestellung_id].projekt_id for l in liste])
    reklamationen = dict(sitzung.execute(
        select(Reklamation.lieferung_id, func.count()).where(Reklamation.lieferung_id.in_([l.id for l in liste])).group_by(Reklamation.lieferung_id)
    ).all())
    h = heute(sitzung)
    aus = []
    for l in liste:
        b = bestellungen[l.bestellung_id]
        k, lf = firmen[b.kunde_firma_id], firmen[b.lieferant_firma_id]
        d = {
            "id": l.id,
            "bestellung": {"id": b.id, "nummer": b.nummer, "kunde": {"id": k.id, "name": k.name}, "lieferant": {"id": lf.id, "name": lf.name}},
            "lieferdatum": l.lieferdatum, "lieferschein_nr": l.lieferschein_nr, "umfang": l.umfang,
            "projekt": projekte.get(l.projekt_id or b.projekt_id), "projekt_abweichend": l.projekt_id is not None,
            "vk_netto": l.vk_netto, "garantie_monate": l.garantie_monate, "garantie_bis": l.garantie_bis,
            "in_garantie": l.garantie_monate > 0 and l.garantie_bis >= h,
            "reklamationen": reklamationen.get(l.id, 0), "erstellt_am": l.erstellt_am, "geaendert_am": l.geaendert_am,
        }
        if darf_ek:
            d["ek_netto"] = l.ek_netto
        aus.append(d)
    return aus


def bestellungen_kurz_ausgeben(
    sitzung: Session, angemeldet: Angemeldet, zeilen: list, firma_id: int | None = None, projekt_id: int | None = None
) -> list[dict]:
    """Zeilen (Bestellung, Kennzahlen-Zeile) für die Liste; `rolle` nur bei Filter firma_id; `projektwert` (Wert für
    dieses Projekt aus v_bestellung_projekt, 13.2) nur bei Filter projekt_id."""
    if not zeilen:
        return []
    darf_ek = ek_recht(angemeldet)
    bs = [z[0] for z in zeilen]
    projektwerte: dict[int, tuple] = {}
    if projekt_id is not None:
        projektwerte = {
            z.bestellung_id: (z.vk, z.ek, z.zeilen)
            for z in sitzung.execute(
                text("SELECT bestellung_id, sum(vk_netto) AS vk, sum(ek_netto) AS ek, count(*) AS zeilen FROM v_bestellung_projekt "
                     "WHERE projekt_id = :p AND bestellung_id = ANY(:b) GROUP BY bestellung_id"),
                {"p": projekt_id, "b": [b.id for b in bs]},
            )
        }
    firmen = _firmen(sitzung, [x for b in bs for x in (b.kunde_firma_id, b.lieferant_firma_id)])
    sichtbar = _sichtbare_firmen(sitzung, angemeldet, [b.lieferant_firma_id for b in bs])
    projekte = _projekte(sitzung, [b.projekt_id for b in bs])
    benutzer = _benutzer(sitzung, [b.verkaeufer_id for b in bs])
    aus = []
    for b, k in zeilen:
        d = {
            "id": b.id, "nummer": b.nummer, "geschaeftsjahr": b.geschaeftsjahr, "bestelldatum": b.bestelldatum,
            "kunde": {"id": b.kunde_firma_id, "name": firmen[b.kunde_firma_id].name},
            "lieferant": {"id": b.lieferant_firma_id, "name": firmen[b.lieferant_firma_id].name, "sichtbar": b.lieferant_firma_id in sichtbar},
            "projekt": projekte.get(b.projekt_id), "verkaeufer": benutzer.get(b.verkaeufer_id), "konditionen": b.konditionen,
            "vk_netto": b.vk_netto, "status": b.status, "lieferstatus": k.lieferstatus, "anzahl_lieferungen": int(k.anzahl_lieferungen),
        }
        if firma_id is not None:
            d["rolle"] = "kunde" if b.kunde_firma_id == firma_id else "lieferant"
        if projekt_id is not None:
            vk, ek, _ = projektwerte.get(b.id, (None, None, 0))
            d["projektwert"] = {"vk_netto": vk, **({"ek_netto": ek} if darf_ek else {})}
        if darf_ek:
            d.update(ek_netto=b.ek_netto, marge_eur=k.marge_eur, marge_pct=k.marge_pct)
        aus.append(d)
    return aus


def bestellung_ausgeben(sitzung: Session, angemeldet: Angemeldet, b: Bestellung, hinweise: list[str] | None = None) -> dict:
    darf_ek = ek_recht(angemeldet)
    k = sitzung.execute(select(kz).where(kz.c.bestellung_id == b.id)).one()
    firmen = _firmen(sitzung, [b.kunde_firma_id, b.lieferant_firma_id])
    lieferungen = list(sitzung.scalars(select(Lieferung).where(Lieferung.bestellung_id == b.id).order_by(Lieferung.lieferdatum, Lieferung.id)))
    werte = sitzung.execute(
        text("SELECT projekt_id, vk_netto, ek_netto, herkunft FROM v_bestellung_projekt WHERE bestellung_id = :b "
             "ORDER BY herkunft, projekt_id NULLS LAST"), {"b": b.id}
    ).all()
    projekte = _projekte(sitzung, [b.projekt_id, *(w.projekt_id for w in werte)])
    angebot = sitzung.get(Angebot, b.angebot_id) if b.angebot_id else None
    rq = select(Rechnung).where(Rechnung.bestellung_id == b.id)
    if not darf_ek:
        rq = rq.where(Rechnung.art == "ausgang")
    rechnungen = sitzung.scalars(rq.order_by(Rechnung.rechnungsdatum, Rechnung.id)).all()
    dokumente = sitzung.scalar(select(func.count()).select_from(Dokument).where(Dokument.bestellung_id == b.id))
    projektwerte = []
    for w in werte:
        pw = {"projekt": projekte.get(w.projekt_id), "vk_netto": w.vk_netto, "herkunft": w.herkunft}
        if darf_ek:
            pw["ek_netto"] = w.ek_netto
        projektwerte.append(pw)
    d = {
        "id": b.id, "nummer": b.nummer, "geschaeftsjahr": b.geschaeftsjahr,
        "kunde": {"id": b.kunde_firma_id, "name": firmen[b.kunde_firma_id].name},
        "lieferant": {"id": b.lieferant_firma_id, "name": firmen[b.lieferant_firma_id].name,
                      "sichtbar": firma_ist_sichtbar(sitzung, angemeldet, b.lieferant_firma_id)},
        "projekt": projekte.get(b.projekt_id),
        "angebot": {"id": angebot.id, "nummer": angebot.nummer, "lexware_nummer": angebot.lexware_nummer} if angebot else None,
        "verkaeufer": _benutzer(sitzung, [b.verkaeufer_id]).get(b.verkaeufer_id),
        "bestelldatum": b.bestelldatum, "liefertermin": b.liefertermin, "konditionen": b.konditionen, "vk_netto": b.vk_netto,
        "status": b.status, "lieferstatus": k.lieferstatus, "storno_grund": b.storno_grund,
        "anzahl_lieferungen": int(k.anzahl_lieferungen), "letzte_lieferung": k.letzte_lieferung, "vk_aufgeteilt": k.vk_aufgeteilt,
        "lieferungen": lieferungen_ausgeben(sitzung, angemeldet, lieferungen),
        "projektwerte": projektwerte,
        "rechnungen": [{"id": r.id, "art": r.art, "nummer": r.nummer, "rechnungsdatum": r.rechnungsdatum, "betrag_netto": r.betrag_netto}
                       for r in rechnungen],
        "dokumente": dokumente or 0,
        "notiz": b.notiz, **zf.ausgeben(sitzung, "bestellung", b.zusatzfelder), "erstellt_am": b.erstellt_am, "geaendert_am": b.geaendert_am,
    }
    if hinweise is not None:
        d["hinweise"] = hinweise
    if darf_ek:
        d.update(ek_netto=b.ek_netto, marge_eur=k.marge_eur, marge_pct=k.marge_pct, ek_aufgeteilt=k.ek_aufgeteilt)
    return d


def bestellungen_zum_angebot(sitzung: Session, angemeldet: Angemeldet, angebot_id: int) -> list[dict]:
    """Für die Angebotsseite und den Bestellvorschlag (13.11): sichtbare Bestellungen mit diesem Angebot."""
    zeilen = sitzung.execute(
        select(Bestellung, kz.c.lieferstatus).join(kz, kz.c.bestellung_id == Bestellung.id)
        .where(Bestellung.angebot_id == angebot_id, bestellung_sichtbar(angemeldet)).order_by(Bestellung.id)
    ).all()
    firmen = _firmen(sitzung, [b.lieferant_firma_id for b, _ in zeilen])
    return [
        {"id": b.id, "nummer": b.nummer, "lieferant": {"id": b.lieferant_firma_id, "name": firmen[b.lieferant_firma_id].name},
         "vk_netto": b.vk_netto, "lieferstatus": ls}
        for b, ls in zeilen
    ]


def lieferungs_filter(angemeldet: Angemeldet, firma_id: int | None, projekt_id: int | None, bestellung_id: int | None) -> list:
    """GET /lieferungen: firma_id = Kunde der Bestellung oder am wirksamen Projekt beteiligt; projekt_id = wirksames Projekt."""
    wirksam = func.coalesce(Lieferung.projekt_id, Bestellung.projekt_id)
    bed = [bestellung_sichtbar(angemeldet)]
    if firma_id is not None:
        bed.append(or_(
            Bestellung.kunde_firma_id == firma_id,
            exists(select(ProjektBeteiligung.id).where(ProjektBeteiligung.projekt_id == wirksam, ProjektBeteiligung.firma_id == firma_id)),
        ))
    if projekt_id is not None:
        bed.append(wirksam == projekt_id)
    if bestellung_id is not None:
        bed.append(Lieferung.bestellung_id == bestellung_id)
    return bed


def in_garantie_bedingung(stichtag: date, ja: bool):
    drin = and_(Lieferung.garantie_monate > 0, Lieferung.garantie_bis >= stichtag)
    return drin if ja else ~drin

"""Auswertungen: Basisfilter, Zuordnung, Ist-Soll, Umsatz und Marge [W-01] [W-02] [K-06] [R-02]
(docs/architektur.md §15, Vertrag „# Block W“ W0–W4).

* Basisfilter (15.2): eine Auswertung summiert nur Zeilen, die die Person einzeln lesen dürfte – Bestellung
  `bestellung_sichtbar` und Kunde sichtbar; Rechnung (über `v_rechnung_zuordnung`) `rechnung_sichtbar` und, wenn es einen
  Kunden gibt, Kunde sichtbar. Der Filter steht in der SQL-Abfrage. Keine Restzeile über Verborgenes.
* Zuordnung (15.3): Bestellung → `verkaeufer_id`, Kunde, Lieferant der Bestellung; Rechnung → Zeilen der Sicht
  `v_rechnung_zuordnung` (Anteile ungerundet). Team = aktuelles `team_id`, Konzern = aktuelles `konzern_id` des Kunden.
* Summen über Bestellungen rechnet nur `bestellung_dienst.kennzahlen()` (13.7), hier mit `gruppe`.
* Gerundet wird erst die Summe; die Zeilen werden mit größtem Rest auf Cent verteilt, damit Σ Zeilen = `summe` bleibt.
* Rechnungsmarge (15.14): zählt nur Rechnungen mit Gegenstück, also nicht `umsatz_rechnung − ek_rechnung` (siehe `_mit_gegenstueck`).
* R-02: Ohne preise.ek_sehen entfernt `ohne_ek()` die Schlüssel aus `EK_SCHLUESSEL` überall (API, Export, Bericht).
"""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import BigInteger, Column, Date, MetaData, Numeric, String, Table, Text, case, cast, func, not_, or_, select
from sqlalchemy.orm import Session

from app import bestellung_dienst as bd
from app.fehler import ApiFehler
from app.modelle import Benutzer, Bestellung, Firma, Konzern, SollWert, Team
from app.rechte import RECHT_FIRMA_LESEN_ALLE, RECHT_PREISE_EK_SEHEN, Angemeldet
from app.sichtbarkeit import firma_sichtbar, rechnung_sichtbar

RECHT_ALLE = "auswertung.alle"
RECHT_EIGENE = "auswertung.eigene"

# Die eine Liste der EK-/Margenschlüssel (15.2); ohne preise.ek_sehen fehlen sie überall.
EK_SCHLUESSEL = (
    "ek_bestellung", "marge_bestellung_eur", "marge_bestellung_pct", "anzahl_ohne_ek",
    "ek_rechnung", "marge_rechnung_eur", "marge_rechnung_pct", "marge_rechnung_anzahl_ohne_ek", "marge_rechnung_anzahl_ohne_umsatz",
)
IST_BASEN = ("auftragseingang", "rechnung")
CENT = Decimal("0.01")

_meta = MetaData()
rz = Table(
    "v_rechnung_zuordnung", _meta,
    Column("rechnung_id", BigInteger), Column("art", Text), Column("firma_id", BigInteger), Column("projekt_id", BigInteger),
    Column("bestellung_id", BigInteger), Column("rechnungsdatum", Date), Column("geschaeftsjahr", BigInteger),
    Column("betrag_netto", Numeric), Column("kunde_firma_id", BigInteger), Column("lieferant_firma_id", BigInteger),
    Column("benutzer_id", BigInteger), Column("partner_firma_id", BigInteger), Column("anteil_pct", Numeric),
    Column("betrag_anteil", Numeric), Column("zuordnung", Text),
)


# ---------------------------------------------------------------- Hilfen


def ohne_ek(daten: Any) -> Any:
    """[R-02] Entfernt alle Schlüssel aus EK_SCHLUESSEL (rekursiv, neue Objekte)."""
    if isinstance(daten, dict):
        return {k: ohne_ek(v) for k, v in daten.items() if k not in EK_SCHLUESSEL}
    if isinstance(daten, list):
        return [ohne_ek(v) for v in daten]
    return daten


def planwerte_sichtbar(angemeldet: Angemeldet) -> bool:
    """Frage 41 (Startwert): Planmargen im Forecast für alle sichtbar. Entscheidet Samuel „verbergen“, nur hier ändern."""
    return True


def ek_recht(angemeldet: Angemeldet) -> bool:
    return angemeldet.hat(RECHT_PREISE_EK_SEHEN)


def rund(wert) -> float | None:
    return None if wert is None else float(Decimal(wert).quantize(CENT, ROUND_HALF_UP))


def pct(zaehler, nenner) -> float | None:
    if zaehler is None or nenner is None or Decimal(nenner) == 0:
        return None
    return rund(Decimal(zaehler) / Decimal(nenner) * 100)


def verteilt_runden(werte: list[Decimal]) -> list[Decimal]:
    """Auf Cent runden, sodass Σ gerundete Werte = gerundete Σ (größter Rest)."""
    werte = [Decimal(w) for w in werte]
    ziel = sum(werte, Decimal(0)).quantize(CENT, ROUND_HALF_UP)
    gerundet = [w.quantize(CENT, ROUND_HALF_UP) for w in werte]
    diff = int(((ziel - sum(gerundet, Decimal(0))) / CENT).to_integral_value())
    if diff:
        reihenfolge = sorted(range(len(werte)), key=lambda i: werte[i] - gerundet[i], reverse=diff > 0)
        for i in reihenfolge[: abs(diff)]:
            gerundet[i] += CENT if diff > 0 else -CENT
    return gerundet


def monat_text(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def gj_monate(gj: int) -> list[tuple[int, int]]:
    """Juli bis Juni als (Jahr, Monat)."""
    return [(gj if m >= 7 else gj + 1, m) for m in (7, 8, 9, 10, 11, 12, 1, 2, 3, 4, 5, 6)]


def monatsende(jahr: int, monat: int) -> date:
    return date(jahr, monat, monthrange(jahr, monat)[1])


def ist_basis(sitzung: Session) -> str:
    wert = bd.einstellung(sitzung, "auswertung_ist_basis")
    return wert if wert in IST_BASEN else "auftragseingang"


def kopf(sitzung: Session, angemeldet: Angemeldet, stichtag: date) -> dict:
    """Kopf jeder Antwort (W0)."""
    return {
        "ist_basis": ist_basis(sitzung),
        "nur_sichtbare_firmen": not angemeldet.hat(RECHT_FIRMA_LESEN_ALLE),
        "ek_sichtbar": ek_recht(angemeldet),
        "nur_eigene": not angemeldet.hat(RECHT_ALLE),
        "stichtag": stichtag,
    }


def zugriff(angemeldet: Angemeldet, nur_alle: bool = False) -> bool:
    """True = auswertung.alle, False = nur eigene; ohne Recht 403."""
    if angemeldet.hat(RECHT_ALLE):
        return True
    if not nur_alle and angemeldet.hat(RECHT_EIGENE):
        return False
    raise keine_berechtigung(RECHT_ALLE if nur_alle else RECHT_EIGENE)


def keine_berechtigung(recht: str) -> ApiFehler:
    return ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": recht})


def validierung(meldung: str, details: dict | None = None) -> ApiFehler:
    return ApiFehler(422, "validierung", meldung, details)


def zeitraum(gj: int | None, von: date | None, bis: date | None, stichtag: date) -> tuple[date, date]:
    """`gj` oder `von`/`bis` (inklusiv); Standard laufendes Geschäftsjahr. Fehlt eine Grenze, gilt die des Geschäftsjahres."""
    if gj is not None and (von is not None or bis is not None):
        raise validierung("Bitte entweder ein Geschäftsjahr oder einen Zeitraum angeben.", {"feld": "gj"})
    if von is None and bis is None:
        g = bd.geschaeftsjahr_von(stichtag) if gj is None else gj
        return date(g, 7, 1), date(g + 1, 6, 30)
    if von is None:
        von = date(bd.geschaeftsjahr_von(bis), 7, 1)
    if bis is None:
        bis = date(bd.geschaeftsjahr_von(von) + 1, 6, 30)
    if von > bis:
        raise validierung("„von“ liegt nach „bis“.", {"feld": "von"})
    return von, bis


def benutzer_pruefen(sitzung: Session, benutzer_id: int) -> Benutzer:
    b = sitzung.get(Benutzer, benutzer_id)
    if b is None:
        raise ApiFehler(422, "benutzer_unbekannt", "Diesen Benutzer gibt es nicht.", {"benutzer_id": benutzer_id})
    return b


def team_pruefen(sitzung: Session, team_id: int) -> Team:
    t = sitzung.get(Team, team_id)
    if t is None:
        raise ApiFehler(422, "team_unbekannt", "Dieses Team gibt es nicht.", {"team_id": team_id})
    return t


# ---------------------------------------------------------------- Basisfilter und Filter [R-02] (15.2)


@dataclass
class Filter:
    benutzer_id: int | None = None   # Anteile dieses Verkäufers (bei nur eigene: ich)
    team_id: int | None = None
    kunde_id: int | None = None
    konzern_id: int | None = None
    lieferant_id: int | None = None


def _team_mitglieder(team_id: int):
    return select(Benutzer.id).where(Benutzer.team_id == team_id).scalar_subquery()


def _konzern_firmen(konzern_id: int):
    return select(Firma.id).where(Firma.konzern_id == konzern_id).scalar_subquery()


def bestellung_bedingungen(angemeldet: Angemeldet, f: Filter) -> list:
    b = [bd.bestellung_sichtbar(angemeldet), firma_sichtbar(angemeldet, Bestellung.kunde_firma_id)]
    if f.benutzer_id is not None:
        b.append(Bestellung.verkaeufer_id == f.benutzer_id)
    if f.team_id is not None:
        b.append(Bestellung.verkaeufer_id.in_(_team_mitglieder(f.team_id)))
    if f.kunde_id is not None:
        b.append(Bestellung.kunde_firma_id == f.kunde_id)
    if f.konzern_id is not None:
        b.append(Bestellung.kunde_firma_id.in_(_konzern_firmen(f.konzern_id)))
    if f.lieferant_id is not None:
        b.append(Bestellung.lieferant_firma_id == f.lieferant_id)
    return b


def _rechnung_basisfilter(angemeldet: Angemeldet, t) -> list:
    """Basisfilter (15.2) auf der Sicht v_rechnung_zuordnung oder einem Alias davon."""
    return [
        rechnung_sichtbar(angemeldet, t.c.art, t.c.firma_id, t.c.projekt_id),
        or_(t.c.kunde_firma_id.is_(None), firma_sichtbar(angemeldet, t.c.kunde_firma_id)),
    ]


def rechnung_bedingungen(angemeldet: Angemeldet, f: Filter) -> list:
    b = _rechnung_basisfilter(angemeldet, rz)
    if f.benutzer_id is not None:
        b.append(rz.c.benutzer_id == f.benutzer_id)
    if f.team_id is not None:
        b.append(rz.c.benutzer_id.in_(_team_mitglieder(f.team_id)))
    if f.kunde_id is not None:
        b.append(rz.c.kunde_firma_id == f.kunde_id)
    if f.konzern_id is not None:
        b.append(rz.c.kunde_firma_id.in_(_konzern_firmen(f.konzern_id)))
    if f.lieferant_id is not None:
        b.append(rz.c.lieferant_firma_id == f.lieferant_id)
    return b


# ---------------------------------------------------------------- Gruppen (15.3)

GRUPPEN = ("verkaeufer", "team", "kunde", "konzern", "lieferant", "monat")
SONDER = {"verkaeufer": "nicht_zugeordnet", "team": "ohne_team", "kunde": "ohne_kunde", "konzern": "ohne_konzern",
          "lieferant": "ohne_lieferant"}


def bestellung_gruppe(gruppe: str):
    return {
        "verkaeufer": Bestellung.verkaeufer_id,
        "team": select(Benutzer.team_id).where(Benutzer.id == Bestellung.verkaeufer_id).scalar_subquery(),
        "kunde": Bestellung.kunde_firma_id,
        "konzern": select(Firma.konzern_id).where(Firma.id == Bestellung.kunde_firma_id).scalar_subquery(),
        "lieferant": Bestellung.lieferant_firma_id,
        "monat": func.to_char(Bestellung.bestelldatum, "YYYY-MM"),
    }[gruppe]


def rechnung_gruppe(gruppe: str):
    if gruppe == "verkaeufer":
        return case((rz.c.partner_firma_id.is_not(None), "partneranteile"), (rz.c.benutzer_id.is_(None), "nicht_zugeordnet"),
                    else_=cast(rz.c.benutzer_id, String))
    return {
        "team": select(Benutzer.team_id).where(Benutzer.id == rz.c.benutzer_id).scalar_subquery(),
        "kunde": rz.c.kunde_firma_id,
        "konzern": select(Firma.konzern_id).where(Firma.id == rz.c.kunde_firma_id).scalar_subquery(),
        "lieferant": rz.c.lieferant_firma_id,
        "monat": func.to_char(rz.c.rechnungsdatum, "YYYY-MM"),
    }[gruppe]


def _schluessel(gruppe: str, wert) -> Any:
    """Gruppenwert → int-Id, Monat oder Name der Sonderzeile."""
    if gruppe == "monat":
        return wert
    if wert is None:
        return SONDER[gruppe]
    if isinstance(wert, str):
        return int(wert) if wert.isdigit() else wert
    return int(wert)


def _mit_gegenstueck(angemeldet: Angemeldet, von: date, bis: date):
    """[W-02] [R-02] (15.14) Bedingung: Projekt oder Bestellung der Rechnung hat im Zeitraum der ganzen Abfrage je mindestens eine sichtbare
    Ausgangs- und Eingangsrechnung mit positivem Betrag. Bewusst ohne die Filter der Zeilen (Verkäufer, Team, Kunde, Konzern, Lieferant)
    und ohne Beschränkung auf eigene Anteile. Kein Bezug über bestellung.projekt_id: es zählen nur die Angaben an der Rechnung."""

    def vollstaendig(spalte: str):
        t = rz.alias(f"gegenstueck_{spalte}")   # eigener Alias, sonst bezöge sich die Unterabfrage auf die äußere Zeile
        return select(t.c[spalte]).where(
            *_rechnung_basisfilter(angemeldet, t), t.c[spalte].is_not(None), t.c.betrag_netto > 0,
            t.c.rechnungsdatum >= von, t.c.rechnungsdatum <= bis,
        ).group_by(t.c[spalte]).having(func.count(func.distinct(t.c.art)) == 2)

    # coalesce: ohne Projekt bzw. Bestellung ist IN unbekannt (NULL), gemeint ist „kein Gegenstück“
    return or_(*(func.coalesce(rz.c[s].in_(vollstaendig(s)), False) for s in ("projekt_id", "bestellung_id")))


def rechnung_summen(
    sitzung: Session, bedingungen: list, von: date, bis: date, je_monat: bool = False, gruppe=None, marge_fuer: Angemeldet | None = None,
) -> dict:
    """Σ Anteile der Ausgangsrechnungen (umsatz), Anzahl verschiedener Ausgangsrechnungen, Σ Eingangsrechnungen (ek),
    ungerundet, nach Rechnungsdatum. Schlüssel wie bei kennzahlen(). Mit `marge_fuer` (Person mit preise.ek_sehen) dazu die Werte
    der Rechnungsmarge (15.14): umsatz_mit und ek_mit Gegenstück, Anzahl verschiedener Rechnungen ohne_ek und ohne_umsatz."""
    ausgang, eingang = rz.c.art == "ausgang", rz.c.art == "eingang"
    spalten = [
        func.coalesce(func.sum(rz.c.betrag_anteil).filter(ausgang), 0).label("umsatz"),
        func.count(func.distinct(rz.c.rechnung_id)).filter(ausgang).label("anzahl"),
        func.coalesce(func.sum(rz.c.betrag_anteil).filter(eingang), 0).label("ek"),
    ]
    if marge_fuer is not None:
        mit = _mit_gegenstueck(marge_fuer, von, bis)
        spalten += [
            func.coalesce(func.sum(rz.c.betrag_anteil).filter(ausgang, mit), 0).label("umsatz_mit"),
            func.coalesce(func.sum(rz.c.betrag_anteil).filter(eingang, mit), 0).label("ek_mit"),
            func.count(func.distinct(rz.c.rechnung_id)).filter(ausgang, not_(mit)).label("ohne_ek"),
            func.count(func.distinct(rz.c.rechnung_id)).filter(eingang, not_(mit)).label("ohne_umsatz"),
        ]
    monat = func.to_char(rz.c.rechnungsdatum, "YYYY-MM")
    gruppen = ([monat.label("monat")] if je_monat else []) + ([gruppe.label("gruppe")] if gruppe is not None else [])
    q = select(*gruppen, *spalten).select_from(rz).where(*bedingungen, rz.c.rechnungsdatum >= von, rz.c.rechnungsdatum <= bis)
    if gruppen:
        q = q.group_by(*[g.element for g in gruppen])

    def werte(z) -> dict:
        d = {**LEER_R, "umsatz": Decimal(z.umsatz), "anzahl": int(z.anzahl), "ek": Decimal(z.ek)}
        if marge_fuer is not None:
            d |= {"umsatz_mit": Decimal(z.umsatz_mit), "ek_mit": Decimal(z.ek_mit), "ohne_ek": z.ohne_ek, "ohne_umsatz": z.ohne_umsatz}
        return d

    zeilen = sitzung.execute(q).all()
    if je_monat and gruppe is not None:
        return {(z.monat, z.gruppe): werte(z) for z in zeilen}
    if gruppe is not None:
        return {z.gruppe: werte(z) for z in zeilen}
    if je_monat:
        return {z.monat: werte(z) for z in zeilen}
    return werte(zeilen[0])


LEER_B = {"anzahl": 0, "vk_netto": Decimal(0), "ek_netto": Decimal(0), "marge_eur": Decimal(0), "marge_pct": None, "anzahl_ohne_ek": 0}
LEER_R = {"umsatz": Decimal(0), "anzahl": 0, "ek": Decimal(0), "umsatz_mit": Decimal(0), "ek_mit": Decimal(0), "ohne_ek": 0, "ohne_umsatz": 0}


# ---------------------------------------------------------------- Werte je Zeile (W4)


def _roh(b: dict, r: dict) -> dict:
    return {"b": b, "r": r}


def werte_ausgeben(rohe: list[dict], basis: str, darf_ek: bool) -> list[dict]:
    """Rohwerte aller Zeilen einer Auswertung → Werte-Objekte (W4), Rechnungsbeträge mit größtem Rest verteilt. Die Summe gehört
    nicht in dieselbe Liste (Befund B-W1): sie wird mit einem eigenen Aufruf für sich gerundet, dann gilt Σ Zeilen = Summe. Die
    Rechnungsmarge (15.14) ist die Differenz der Beträge mit Gegenstück, jeder für sich verteilt; ohne Umsatz oder EK kein Prozentwert."""
    umsatz, ek_r, umsatz_mit, ek_mit = (verteilt_runden([x["r"][k] for x in rohe]) for k in ("umsatz", "ek", "umsatz_mit", "ek_mit"))
    aus = []
    for i, x in enumerate(rohe):
        b, r = x["b"], x["r"]
        d = {
            "ist": None,
            "auftragseingang": rund(b["vk_netto"]), "anzahl_bestellungen": b["anzahl"],
            "umsatz_rechnung": float(umsatz[i]), "anzahl_rechnungen": r["anzahl"],
        }
        d["ist"] = d["auftragseingang"] if basis == "auftragseingang" else d["umsatz_rechnung"]
        if darf_ek:
            marge = umsatz_mit[i] - ek_mit[i]
            d.update(
                ek_bestellung=rund(b["ek_netto"]), marge_bestellung_eur=rund(b["marge_eur"]), marge_bestellung_pct=rund(b["marge_pct"]),
                anzahl_ohne_ek=b["anzahl_ohne_ek"], ek_rechnung=float(ek_r[i]),
                marge_rechnung_eur=float(marge), marge_rechnung_pct=pct(marge, umsatz_mit[i]) if umsatz_mit[i] > 0 and ek_mit[i] > 0 else None,
                marge_rechnung_anzahl_ohne_ek=r["ohne_ek"], marge_rechnung_anzahl_ohne_umsatz=r["ohne_umsatz"],
            )
        aus.append(d)
    return aus


def _ist_null(x: dict) -> bool:
    b, r = x["b"], x["r"]
    # r vollständig: EK kann sich zu 0 aufheben, während die Marge (nur mit Gegenstück) nicht 0 ist (15.14)
    return b["anzahl"] == 0 and b["vk_netto"] == 0 and not any(r.values())


# ---------------------------------------------------------------- Umsatz und Marge (W4) [W-02] [K-06]

SORTIERUNGEN = ("ist", "name", "auftragseingang", "umsatz_rechnung", "marge_bestellung_eur", "marge_rechnung_eur")


def _namen(sitzung: Session, angemeldet: Angemeldet, gruppe: str, ids: set[int]) -> dict[int, dict]:
    if not ids:
        return {}
    if gruppe == "verkaeufer":
        return {b.id: {"id": b.id, "kuerzel": b.kuerzel, "name": b.name} for b in sitzung.scalars(select(Benutzer).where(Benutzer.id.in_(ids)))}
    if gruppe == "team":
        return {t.id: {"id": t.id, "name": t.name} for t in sitzung.scalars(select(Team).where(Team.id.in_(ids)))}
    if gruppe == "konzern":
        return {k.id: {"id": k.id, "name": k.name} for k in sitzung.scalars(select(Konzern).where(Konzern.id.in_(ids)))}
    firmen = list(sitzung.scalars(select(Firma).where(Firma.id.in_(ids))))
    if gruppe == "lieferant":
        sichtbar = set(sitzung.scalars(select(Firma.id).where(Firma.id.in_(ids), firma_sichtbar(angemeldet))))
        return {f.id: {"id": f.id, "name": f.name, "sichtbar": f.id in sichtbar} for f in firmen}
    return {f.id: {"id": f.id, "name": f.name} for f in firmen}


def umsatz_marge(
    sitzung: Session, angemeldet: Angemeldet, *, gruppe: str = "verkaeufer", gj: int | None = None, von: date | None = None,
    bis: date | None = None, f: Filter | None = None, sortierung: str | None = None, seite: int = 1, pro_seite: int | None = 50,
    stichtag: date, volle_sicht: bool = False,
) -> dict:
    """GET /auswertungen/umsatz-marge (W4). `pro_seite=None` = alle Zeilen (Export, Bericht). `volle_sicht` nur für den
    Monatsbericht (Job, 15.8): Rechteprüfung entfällt, `angemeldet` muss dann volle Rechte tragen."""
    f = f or Filter()
    alle = True if volle_sicht else zugriff(angemeldet)
    if gruppe not in GRUPPEN:
        raise validierung("Unbekannte Gruppe.", {"feld": "gruppe"})
    me = angemeldet.benutzer.id if angemeldet.benutzer is not None else None
    if not alle:
        if gruppe == "team" or f.team_id is not None:
            raise keine_berechtigung(RECHT_ALLE)
        if f.benutzer_id is not None and f.benutzer_id != me:
            raise keine_berechtigung(RECHT_ALLE)
        f = Filter(**{**f.__dict__, "benutzer_id": me})
    darf_ek = ek_recht(angemeldet)
    sort = sortierung or "-ist"
    sort_feld = sort.lstrip("-")
    if sort_feld not in SORTIERUNGEN or sort.count("-") > 1:
        raise validierung("Unbekannte Sortierung.", {"feld": "sortierung", "erlaubt": list(SORTIERUNGEN)})
    if sort_feld.startswith("marge") and not darf_ek:
        raise ApiFehler(403, "ek_recht_noetig", "Sortieren nach Marge setzt das Recht „Einkaufspreise sehen“ voraus.", {"feld": "sortierung"})
    von_, bis_ = zeitraum(gj, von, bis, stichtag)
    basis = ist_basis(sitzung)
    bb = bestellung_bedingungen(angemeldet, f)
    rb = rechnung_bedingungen(angemeldet, f)

    summe_b = bd.kennzahlen(sitzung, bb, von_, bis_)
    marge_fuer = angemeldet if darf_ek else None
    summe_r = rechnung_summen(sitzung, rb, von_, bis_, marge_fuer=marge_fuer)
    gb = {_schluessel(gruppe, k): v for k, v in bd.kennzahlen(sitzung, bb, von_, bis_, gruppe=bestellung_gruppe(gruppe)).items()}
    gr = {_schluessel(gruppe, k): v for k, v in rechnung_summen(sitzung, rb, von_, bis_, gruppe=rechnung_gruppe(gruppe), marge_fuer=marge_fuer).items()}

    if gruppe == "monat":
        schluessel = []
        j, m = von_.year, von_.month
        while date(j, m, 1) <= bis_:
            schluessel.append(f"{j:04d}-{m:02d}")
            j, m = (j + 1, 1) if m == 12 else (j, m + 1)
    else:
        schluessel = sorted({k for k in (gb.keys() | gr.keys())}, key=str)
        if not alle and gruppe == "verkaeufer" and me not in schluessel:
            schluessel.append(me)
    rohe = [_roh(gb.get(k, LEER_B), gr.get(k, LEER_R)) for k in schluessel]
    werte = werte_ausgeben(rohe, basis, darf_ek)
    summe = werte_ausgeben([_roh(summe_b, summe_r)], basis, darf_ek)[0]
    ids = {k for k in schluessel if isinstance(k, int)}
    namen = _namen(sitzung, angemeldet, gruppe, ids) if gruppe != "monat" else {}

    eintraege, sonder = [], []
    for k, x, w in zip(schluessel, rohe, werte):
        if gruppe == "monat":
            eintraege.append({"art": "eintrag", "monat": k, **w})
        elif isinstance(k, int):
            eintraege.append({"art": "eintrag", gruppe: namen.get(k, {"id": k, "name": "?"}), **w})
        elif not _ist_null(x):
            sonder.append({"art": k, **w})

    if gruppe != "monat":
        def name_von(z):
            o = z[gruppe]
            return (o.get("kuerzel") or o.get("name") or "").lower()

        absteigend = sort.startswith("-")
        eintraege.sort(key=name_von, reverse=absteigend and sort_feld == "name")
        if sort_feld != "name":
            # stabil: bei gleichem Wert bleibt der Name aufsteigend
            eintraege.sort(key=lambda z: z[sort_feld] if z.get(sort_feld) is not None else float("-inf"), reverse=absteigend)
        sonder.sort(key=lambda z: z["art"])
    alle_zeilen = eintraege + sonder
    gesamt = len(alle_zeilen)
    if pro_seite is None or gruppe == "monat":
        seite_, pro, teil = 1, max(gesamt, 1), alle_zeilen
    else:
        seite_, pro = seite, pro_seite
        teil = alle_zeilen[(seite - 1) * pro_seite: seite * pro_seite]
    return {
        **kopf(sitzung, angemeldet, stichtag), "gruppe": gruppe, "zeitraum": {"von": von_, "bis": bis_},
        "summe": summe, "eintraege": teil, "gesamt": gesamt, "seite": seite_, "pro_seite": pro,
    }


# ---------------------------------------------------------------- Ist-Soll (W3) [W-01]


def soll_monate(sitzung: Session, gj: int, benutzer_id: int | None = None, team_id: int | None = None) -> dict[str, Decimal]:
    """Soll je 'JJJJ-MM' einer Ebene (gesamt: beide leer)."""
    q = select(SollWert).where(SollWert.geschaeftsjahr == gj)
    q = q.where(SollWert.benutzer_id == benutzer_id if benutzer_id is not None else SollWert.benutzer_id.is_(None))
    q = q.where(SollWert.team_id == team_id if team_id is not None else SollWert.team_id.is_(None))
    aus = {}
    for s in sitzung.scalars(q):
        jahr = gj if s.monat >= 7 else gj + 1
        aus[f"{jahr:04d}-{s.monat:02d}"] = Decimal(s.betrag)
    return aus


def soll_bis_stichtag(soll: dict[str, Decimal], gj: int, stichtag: date) -> Decimal | None:
    """Vergangene Monate + laufender anteilig (Tag / Monatstage); abgeschlossenes GJ = ganzes Soll (15.4)."""
    if not soll:
        return None
    if stichtag > date(gj + 1, 6, 30):
        return sum(soll.values(), Decimal(0))
    summe = Decimal(0)
    for jahr, m in gj_monate(gj):
        betrag = soll.get(f"{jahr:04d}-{m:02d}", Decimal(0))
        ende = monatsende(jahr, m)
        if ende < stichtag:
            summe += betrag
        elif date(jahr, m, 1) <= stichtag:
            summe += betrag * Decimal(stichtag.day) / Decimal(ende.day)
    return summe


def _summe_objekt(soll: dict, gj: int, stichtag: date, akt_b, akt_r, vor_b, vor_r, basis: str) -> dict:
    s = sum(soll.values(), Decimal(0)) if soll else None
    sbs = soll_bis_stichtag(soll, gj, stichtag)
    ist_ae, ist_ur = rund(akt_b["vk_netto"]), rund(akt_r["umsatz"])
    vor_ae, vor_ur = rund(vor_b["vk_netto"]), rund(vor_r["umsatz"])
    ist = ist_ae if basis == "auftragseingang" else ist_ur
    vor = vor_ae if basis == "auftragseingang" else vor_ur
    return {
        "soll": rund(s), "soll_bis_stichtag": rund(sbs), "ist": ist, "auftragseingang": ist_ae, "umsatz_rechnung": ist_ur,
        "vorjahr_ist": vor, "vorjahr_auftragseingang": vor_ae, "vorjahr_umsatz_rechnung": vor_ur,
        "erreichung_pct": pct(Decimal(str(ist)), sbs) if sbs else None,
        "veraenderung_pct": pct(Decimal(str(ist)) - Decimal(str(vor)), abs(Decimal(str(vor)))) if vor else None,
    }


def _umsatz_verteilt(je_gruppe: dict) -> dict:
    """[W-01] (15.15) Umsatz aller Gruppen samt Sonderzeilen mit größtem Rest auf Cent verteilt. Reihenfolge der Schlüssel wie in
    umsatz_marge(), damit beide Auswertungen bei gleichem Zeitraum je Person und Team denselben Betrag nennen (Befund B-W2)."""
    schluessel = sorted(je_gruppe, key=str)
    betraege = verteilt_runden([je_gruppe[k]["umsatz"] for k in schluessel])
    return {k: {**je_gruppe[k], "umsatz": b} for k, b in zip(schluessel, betraege)}


def ist_soll(
    sitzung: Session, angemeldet: Angemeldet, *, gj: int | None = None, ebene: str | None = None, benutzer_id: int | None = None,
    team_id: int | None = None, vergleich: str | None = None, stichtag: date, volle_sicht: bool = False,
) -> dict:
    """GET /auswertungen/ist-soll (W3). Kein EK-Schlüssel in der Antwort."""
    alle = True if volle_sicht else zugriff(angemeldet)
    me = angemeldet.benutzer.id if angemeldet.benutzer is not None else None
    if benutzer_id is not None and team_id is not None:
        raise validierung("Bitte entweder benutzer_id oder team_id angeben.", {"feld": "team_id"})
    if benutzer_id is not None:
        if ebene not in (None, "verkaeufer"):
            raise validierung("benutzer_id passt nur zur Ebene verkaeufer.", {"feld": "ebene"})
        ebene = "verkaeufer"
    if team_id is not None:
        if ebene not in (None, "team"):
            raise validierung("team_id passt nur zur Ebene team.", {"feld": "ebene"})
        ebene = "team"
    if ebene is None:
        ebene = "gesamt" if alle else "verkaeufer"
    if not alle:
        if ebene != "verkaeufer" or (benutzer_id is not None and benutzer_id != me):
            raise keine_berechtigung(RECHT_ALLE)
        benutzer_id = me
    gj = bd.geschaeftsjahr_von(stichtag) if gj is None else gj
    modus, (von, bis), (vvon, vbis) = bd.zeitraeume(gj, stichtag, vergleich)
    basis = ist_basis(sitzung)
    aus = {
        **kopf(sitzung, angemeldet, stichtag), "gj": gj, "vorjahr": gj - 1, "vergleich": modus,
        "zeitraum": {"von": von, "bis": bis}, "vorjahr_zeitraum": {"von": vvon, "bis": vbis},
        "ebene": ebene, "benutzer": None, "team": None, "summe": None, "monate": None, "zeilen": None,
    }

    if ebene in ("verkaeufer", "team") and benutzer_id is None and team_id is None:
        # Ebene ohne Id: je Verkäufer bzw. Team nur die Summe
        gruppe = "verkaeufer" if ebene == "verkaeufer" else "team"
        f = Filter()
        bb, rb = bestellung_bedingungen(angemeldet, f), rechnung_bedingungen(angemeldet, f)
        rg = rechnung_gruppe(gruppe)
        ab = {_schluessel(gruppe, k): v for k, v in bd.kennzahlen(sitzung, bb, von, bis, gruppe=bestellung_gruppe(gruppe)).items()}
        ar = {_schluessel(gruppe, k): v for k, v in rechnung_summen(sitzung, rb, von, bis, gruppe=rg).items()}
        vb = {_schluessel(gruppe, k): v for k, v in bd.kennzahlen(sitzung, bb, vvon, vbis, gruppe=bestellung_gruppe(gruppe)).items()}
        vr = {_schluessel(gruppe, k): v for k, v in rechnung_summen(sitzung, rb, vvon, vbis, gruppe=rg).items()}
        ar, vr = _umsatz_verteilt(ar), _umsatz_verteilt(vr)   # vor der Auswahl der Zeilen, das Vorjahr für sich
        if gruppe == "verkaeufer":
            mit_soll = set(sitzung.scalars(select(SollWert.benutzer_id).where(SollWert.geschaeftsjahr == gj, SollWert.benutzer_id.is_not(None))))
            ids = {k for k in (ab.keys() | ar.keys() | vb.keys() | vr.keys()) if isinstance(k, int)} | mit_soll
            ids |= set(sitzung.scalars(select(Benutzer.id).where(Benutzer.ist_verkaeufer, Benutzer.aktiv)))
            einheiten = sorted(sitzung.scalars(select(Benutzer).where(Benutzer.id.in_(ids))), key=lambda b: b.kuerzel) if ids else []
        else:
            einheiten = sorted(sitzung.scalars(select(Team)), key=lambda t: t.name.lower())
        zeilen = []
        for e in einheiten:
            soll = soll_monate(sitzung, gj, benutzer_id=e.id) if gruppe == "verkaeufer" else soll_monate(sitzung, gj, team_id=e.id)
            objekt = {"id": e.id, "kuerzel": e.kuerzel, "name": e.name} if gruppe == "verkaeufer" else {"id": e.id, "name": e.name}
            zeilen.append({"benutzer" if gruppe == "verkaeufer" else "team": objekt,
                           "summe": _summe_objekt(soll, gj, stichtag, ab.get(e.id, LEER_B), ar.get(e.id, LEER_R),
                                                  vb.get(e.id, LEER_B), vr.get(e.id, LEER_R), basis)})
        aus["zeilen"] = zeilen
        return aus

    # Eine Einheit
    if ebene == "verkaeufer":
        b = benutzer_pruefen(sitzung, benutzer_id)
        aus["benutzer"] = {"id": b.id, "kuerzel": b.kuerzel, "name": b.name}
        f = Filter(benutzer_id=benutzer_id)
        soll = soll_monate(sitzung, gj, benutzer_id=benutzer_id)
    elif ebene == "team":
        t = team_pruefen(sitzung, team_id)
        aus["team"] = {"id": t.id, "name": t.name}
        f = Filter(team_id=team_id)
        soll = soll_monate(sitzung, gj, team_id=team_id)
    else:
        f = Filter()
        soll = soll_monate(sitzung, gj)
    bb, rb = bestellung_bedingungen(angemeldet, f), rechnung_bedingungen(angemeldet, f)
    akt_b, vor_b = bd.kennzahlen(sitzung, bb, von, bis), bd.kennzahlen(sitzung, bb, vvon, vbis)
    akt_r, vor_r = rechnung_summen(sitzung, rb, von, bis), rechnung_summen(sitzung, rb, vvon, vbis)
    akt_bm, vor_bm = bd.kennzahlen(sitzung, bb, von, bis, je_monat=True), bd.kennzahlen(sitzung, bb, vvon, vbis, je_monat=True)
    akt_rm, vor_rm = rechnung_summen(sitzung, rb, von, bis, je_monat=True), rechnung_summen(sitzung, rb, vvon, vbis, je_monat=True)
    aus["summe"] = _summe_objekt(soll, gj, stichtag, akt_b, akt_r, vor_b, vor_r, basis)

    monate_keys = [(f"{j:04d}-{m:02d}", f"{j - 1:04d}-{m:02d}", j, m) for j, m in gj_monate(gj)]
    ur = verteilt_runden([akt_rm.get(k, LEER_R)["umsatz"] for k, _, _, _ in monate_keys])
    vur = verteilt_runden([vor_rm.get(vk, LEER_R)["umsatz"] for _, vk, _, _ in monate_keys])
    monate = []
    for i, (k, vk, j, m) in enumerate(monate_keys):
        ae = rund(akt_bm.get(k, LEER_B)["vk_netto"])
        vae = rund(vor_bm.get(vk, LEER_B)["vk_netto"])
        ist = ae if basis == "auftragseingang" else float(ur[i])
        s = soll.get(k)
        monate.append({
            "monat": k, "abgeschlossen": monatsende(j, m) < stichtag, "soll": rund(s),
            "ist": ist, "auftragseingang": ae, "umsatz_rechnung": float(ur[i]),
            "vorjahr_ist": vae if basis == "auftragseingang" else float(vur[i]),
            "vorjahr_auftragseingang": vae, "vorjahr_umsatz_rechnung": float(vur[i]),
            "erreichung_pct": pct(Decimal(str(ist)), s) if s else None,
        })
    aus["monate"] = monate
    return aus

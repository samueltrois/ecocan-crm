"""Auswertungen über Projekte: Forecast, Pipeline je Phase, Ampel, Lead-Quellen, Verlust [W-03] [W-04] [P-06] [P-09] [K-12]
[P-07] [R-02] (docs/architektur.md 15.6, 15.7, Vertrag „# Block W“ W5–W7).

* Basisfilter 15.2: Projekte `projekt_sichtbar`, Leads `lead_sichtbar`, Firmen `firma_sichtbar`; Umsatz wie in
  auswertung_dienst (Bestellung und Kunde bzw. Rechnung und Kunde sichtbar), zusätzlich muss das Projekt sichtbar sein.
* Forecast-Werte kommen nur aus `v_projekt_forecast` (P-06). `gewichtete_marge` heißt in der Ausgabe `erwartete_marge_gewichtet`.
* Jedes Projekt des Forecasts steht in genau einer Zeile, damit Σ Zeilen = `summe`.
* `volle_sicht` nur für den Monatsbericht (Job, 15.8): Rechteprüfung entfällt, `angemeldet` trägt dann volle Rechte.
"""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, Column, Date, MetaData, Numeric, Table, Text, and_, case, func, select
from sqlalchemy.orm import Session, lazyload

from app import auswertung_dienst as ad
from app import bestellung_dienst as bd
from app.modelle import Auswahlwert, Benutzer, Bestellung, Firma, Lead, Projekt, Team
from app.rechte import Angemeldet
from app.sichtbarkeit import firma_sichtbar, lead_sichtbar, projekt_sichtbar

_meta = MetaData()
fc = Table(
    "v_projekt_forecast", _meta,
    Column("projekt_id", BigInteger), Column("verantwortlich_id", BigInteger), Column("team_id", BigInteger), Column("phase_code", Text),
    Column("ist_offen", Boolean), Column("ist_pipeline", Boolean), Column("budgetpreis", Numeric), Column("vergabemonat", Date),
    Column("gewichteter_umsatz", Numeric), Column("erwartete_marge", Numeric), Column("gewichtete_marge", Numeric),
)
wv = Table("v_wiedervorlage", _meta, Column("projekt_id", BigInteger), Column("wiedervorlage_am", Date))
bp = Table("v_bestellung_projekt", _meta, Column("bestellung_id", BigInteger), Column("projekt_id", BigInteger), Column("vk_netto", Numeric))

MAX_MONATE = 120
PLANMARGEN = ("erwartete_marge", "erwartete_marge_gewichtet")
GEWONNEN = ("auftrag", "lieferung", "abgeschlossen")   # Startwert Frage 50
FORECAST_GRUPPEN = ("monat", "verkaeufer", "team", "gesamt")


# ---------------------------------------------------------------- Hilfen


def _ich(angemeldet: Angemeldet) -> int | None:
    return angemeldet.benutzer.id if angemeldet.benutzer is not None else None


def _filter(angemeldet: Angemeldet, benutzer_id: int | None, team_id: int | None, volle_sicht: bool, gruppe: str | None = None) -> list:
    """Rechte (W0) und Zeilenfilter auf v_projekt_forecast: sichtbar, Verantwortlicher, Team."""
    alle = True if volle_sicht else ad.zugriff(angemeldet)
    if not alle:
        me = _ich(angemeldet)
        if gruppe == "team" or team_id is not None or (benutzer_id is not None and benutzer_id != me):
            raise ad.keine_berechtigung(ad.RECHT_ALLE)
        benutzer_id = me
    b = [projekt_sichtbar(angemeldet, fc.c.projekt_id)]
    if benutzer_id is not None:
        b.append(fc.c.verantwortlich_id == benutzer_id)
    if team_id is not None:
        b.append(fc.c.team_id == team_id)
    return b


def _werte_spalten() -> list:
    return [
        func.count(fc.c.projekt_id).label("anzahl"),
        func.coalesce(func.sum(fc.c.budgetpreis), 0).label("budget"),
        func.coalesce(func.sum(fc.c.gewichteter_umsatz), 0).label("gewichteter_umsatz"),
        func.coalesce(func.sum(fc.c.erwartete_marge), 0).label("erwartete_marge"),
        func.coalesce(func.sum(fc.c.gewichtete_marge), 0).label("erwartete_marge_gewichtet"),
    ]


WERTE = ("budget", "gewichteter_umsatz", "erwartete_marge", "erwartete_marge_gewichtet")
LEER = {"anzahl": 0, **{k: Decimal(0) for k in WERTE}}


def _roh(z) -> dict:
    return {"anzahl": int(z.anzahl), **{k: Decimal(getattr(z, k)) for k in WERTE}}


def _addieren(zeilen: list[dict]) -> dict:
    return {k: sum((z[k] for z in zeilen), LEER[k]) for k in LEER}


def _ausgeben(roh: dict, angemeldet: Angemeldet) -> dict:
    """Planwerte (Frage 41, Startwert): für alle sichtbar; umgeschaltet wird nur in ad.planwerte_sichtbar()."""
    plan = ad.planwerte_sichtbar(angemeldet)
    return {k: (v if k in ("anzahl", "anzahl_ueberfaellig") else ad.rund(v)) for k, v in roh.items() if plan or k not in PLANMARGEN}


def monat_plus(monat: date, n: int) -> date:
    i = monat.year * 12 + monat.month - 1 + n
    return date(i // 12, i % 12 + 1, 1)


def _monat_lesen(wert: str | None, feld: str) -> date | None:
    if wert is None:
        return None
    try:
        jahr, monat = wert.split("-")
        d = date(int(jahr), int(monat), 1)
        if len(jahr) != 4 or len(monat) != 2 or not 2000 <= d.year <= 2099:
            raise ValueError
    except ValueError:
        raise ad.validierung("Bitte einen Monat als JJJJ-MM angeben (2000 bis 2099).", {"feld": feld}) from None
    return d


# ---------------------------------------------------------------- Forecast (W5) [W-03] [P-06]


def forecast(
    sitzung: Session, angemeldet: Angemeldet, *, gruppe: str = "monat", von: str | None = None, bis: str | None = None,
    umfang: str = "pipeline", benutzer_id: int | None = None, team_id: int | None = None, stichtag: date, volle_sicht: bool = False,
) -> dict:
    """GET /auswertungen/forecast. Gruppe monat: jedes Projekt genau eine Zeile, Vorrang Monatszeile (von..bis), dann
    ueberfaellig (vor dem laufenden Monat), dann spaeter (nach bis). Monate zwischen heute und einem späteren `von`
    gehören nicht zur Auswertung (weder Zeile noch Summe)."""
    b = _filter(angemeldet, benutzer_id, team_id, volle_sicht, gruppe)
    b.append(fc.c.ist_pipeline if umfang == "pipeline" else fc.c.ist_offen)
    laufend = stichtag.replace(day=1)
    v, e = _monat_lesen(von, "von"), _monat_lesen(bis, "bis")
    if gruppe == "monat":
        if v is None:
            v = laufend if e is None else min(laufend, e)
        if e is None:
            e = monat_plus(v, 11)
    if v is not None and e is not None and v > e:
        raise ad.validierung("„von“ liegt nach „bis“.", {"feld": "von"})
    aus = {
        **ad.kopf(sitzung, angemeldet, stichtag), "gruppe": gruppe, "umfang": umfang,
        "von": ad.monat_text(v) if v else None, "bis": ad.monat_text(e) if e else None,
    }
    if gruppe == "monat":
        monate = (e.year - v.year) * 12 + e.month - v.month + 1
        if monate > MAX_MONATE:
            raise ad.validierung(f"Höchstens {MAX_MONATE} Monate auf einmal.", {"feld": "bis"})
        m = fc.c.vergabemonat
        zeile = case(
            (m.is_(None), "ohne_monat"), (and_(m >= v, m <= e), func.to_char(m, "YYYY-MM")), (m < laufend, "ueberfaellig"),
            (m > e, "spaeter"), else_="ausserhalb",
        )
        gefunden = {z.zeile: _roh(z) for z in sitzung.execute(select(zeile.label("zeile"), *_werte_spalten()).where(*b).group_by(zeile))}
        schluessel = [ad.monat_text(monat_plus(v, i)) for i in range(monate)]
        rohe = [({"art": "eintrag", "monat": k}, gefunden.get(k, LEER)) for k in schluessel]
        rohe += [({"art": k}, gefunden.get(k, LEER)) for k in ("ueberfaellig", "spaeter", "ohne_monat")]
    else:
        if v is not None:
            b.append(fc.c.vergabemonat >= v)
        if e is not None:
            b.append(fc.c.vergabemonat <= e)
        rohe = _forecast_gruppen(sitzung, gruppe, b)
    aus["summe"] = _ausgeben(_addieren([r for _, r in rohe]), angemeldet)
    aus["zeilen"] = [{**kopf, **_ausgeben(r, angemeldet)} for kopf, r in rohe]
    return aus


def _forecast_gruppen(sitzung: Session, gruppe: str, bedingungen: list) -> list[tuple[dict, dict]]:
    if gruppe == "gesamt":
        return [({"art": "eintrag"}, _roh(sitzung.execute(select(*_werte_spalten()).where(*bedingungen)).one()))]
    spalte = fc.c.verantwortlich_id if gruppe == "verkaeufer" else fc.c.team_id
    gefunden = {z.gruppe: _roh(z) for z in sitzung.execute(select(spalte.label("gruppe"), *_werte_spalten()).where(*bedingungen).group_by(spalte))}
    ids = [i for i in gefunden if i is not None]
    if gruppe == "verkaeufer":
        einheiten = sorted(sitzung.scalars(select(Benutzer).where(Benutzer.id.in_(ids))), key=lambda b: b.kuerzel)
        rohe = [({"art": "eintrag", "verkaeufer": {"id": b.id, "kuerzel": b.kuerzel, "name": b.name}}, gefunden[b.id]) for b in einheiten]
    else:
        einheiten = sorted(sitzung.scalars(select(Team).where(Team.id.in_(ids))), key=lambda t: t.name.lower())
        rohe = [({"art": "eintrag", "team": {"id": t.id, "name": t.name}}, gefunden[t.id]) for t in einheiten]
    if None in gefunden:
        rohe.append(({"art": ad.SONDER[gruppe]}, gefunden[None]))
    return rohe


# ---------------------------------------------------------------- Pipeline je Phase (W5) [W-03] [P-03] [P-08]


def _ueberfaellig(stichtag: date):
    return func.count(fc.c.projekt_id).filter(wv.c.wiedervorlage_am < stichtag).label("anzahl_ueberfaellig")


def pipeline(
    sitzung: Session, angemeldet: Angemeldet, *, benutzer_id: int | None = None, team_id: int | None = None, stichtag: date,
    volle_sicht: bool = False,
) -> dict:
    """GET /auswertungen/pipeline: je offener Phase (Reihenfolge P-03, auch leere), Summen Pipeline und alle offenen."""
    b = _filter(angemeldet, benutzer_id, team_id, volle_sicht)
    q = (
        select(fc.c.phase_code, *_werte_spalten(), _ueberfaellig(stichtag))
        .select_from(fc.outerjoin(wv, wv.c.projekt_id == fc.c.projekt_id)).where(*b, fc.c.ist_offen).group_by(fc.c.phase_code)
    )
    gefunden = {z.phase_code: {**_roh(z), "anzahl_ueberfaellig": int(z.anzahl_ueberfaellig)} for z in sitzung.execute(q)}
    leer = {**LEER, "anzahl_ueberfaellig": 0}
    phasen, summen = [], {True: dict(leer), False: dict(leer)}
    for w in sitzung.scalars(select(Auswahlwert).where(Auswahlwert.liste == "projektphase").order_by(Auswahlwert.sortierung, Auswahlwert.id)):
        if not w.merkmale.get("offen"):
            continue
        ist_pipeline = bool(w.merkmale.get("pipeline"))
        roh = gefunden.get(w.code, leer)
        summen[ist_pipeline] = {k: summen[ist_pipeline][k] + roh[k] for k in leer}
        phasen.append({"phase": {"code": w.code, "bezeichnung": w.bezeichnung}, "ist_pipeline": ist_pipeline, **_ausgeben(roh, angemeldet)})
    offen = {k: summen[True][k] + summen[False][k] for k in leer}
    return {
        **ad.kopf(sitzung, angemeldet, stichtag), "phasen": phasen, "summe_pipeline": _ausgeben(summen[True], angemeldet),
        "summe_offen": _ausgeben(offen, angemeldet),
    }


# ---------------------------------------------------------------- Ampel je Verkäufer [P-09] [W-03]


def ampel(
    sitzung: Session, angemeldet: Angemeldet, *, benutzer_id: int | None = None, team_id: int | None = None, stichtag: date,
    volle_sicht: bool = False,
) -> dict:
    """GET /auswertungen/pipeline-ampel: Werte wie v_pipeline_ampel, aber nur über sichtbare Projekte (15.2). Der Filter steht
    in der JOIN-Bedingung: Ein Verkäufer ohne sichtbares Projekt behält seine Zeile mit 0. Nur auswertung.eigene: immer die
    eigene Zeile, auch wenn `benutzer` jemand anderen nennt (Verhalten seit Block P); team_id dann 403."""
    if not (True if volle_sicht else ad.zugriff(angemeldet)):
        if team_id is not None:
            raise ad.keine_berechtigung(ad.RECHT_ALLE)
        benutzer_id = _ich(angemeldet)
    schwelle = bd.einstellung(sitzung, "ampel_rot_ab_ueberfaellig")
    schwelle = int(schwelle) if schwelle is not None else None
    ue = _ueberfaellig(stichtag)

    def summe(spalte, *nur):
        s = func.sum(spalte)
        return func.coalesce(s.filter(*nur) if nur else s, 0)

    q = (
        select(
            Benutzer, func.count(fc.c.projekt_id).filter(fc.c.ist_pipeline).label("anzahl_pipeline"),
            summe(fc.c.budgetpreis, fc.c.ist_pipeline).label("volumen_pipeline"),
            summe(fc.c.gewichteter_umsatz, fc.c.ist_pipeline).label("volumen_pipeline_gewichtet"),
            func.count(fc.c.projekt_id).label("anzahl_offen"), summe(fc.c.budgetpreis).label("volumen"),
            summe(fc.c.gewichteter_umsatz).label("volumen_gewichtet"), ue,
        )
        .select_from(Benutzer)
        .outerjoin(fc, and_(fc.c.verantwortlich_id == Benutzer.id, fc.c.ist_offen, projekt_sichtbar(angemeldet, fc.c.projekt_id)))
        .outerjoin(wv, wv.c.projekt_id == fc.c.projekt_id)
        .where(Benutzer.ist_verkaeufer).group_by(Benutzer.id).order_by(Benutzer.kuerzel)
    )
    if benutzer_id is not None:
        q = q.where(Benutzer.id == benutzer_id)
    if team_id is not None:
        q = q.where(Benutzer.team_id == team_id)
    zeilen = []
    for z in sitzung.execute(q.options(lazyload(Benutzer.rollenvorlage))):
        b = z.Benutzer
        zeilen.append({
            "benutzer": {"id": b.id, "kuerzel": b.kuerzel, "name": b.name}, "anzahl_pipeline": z.anzahl_pipeline,
            "volumen_pipeline": ad.rund(z.volumen_pipeline), "volumen_pipeline_gewichtet": ad.rund(z.volumen_pipeline_gewichtet),
            "anzahl_offen": z.anzahl_offen, "volumen": ad.rund(z.volumen), "volumen_gewichtet": ad.rund(z.volumen_gewichtet),
            "anzahl_ueberfaellig": z.anzahl_ueberfaellig, "rot": schwelle is not None and z.anzahl_ueberfaellig >= schwelle,
        })
    return {"schwelle_rot": schwelle, "verkaeufer": zeilen}


# ---------------------------------------------------------------- Lead-Quellen (W6) [W-04] [K-12]

ZAEHLER = ("leads", "leads_umgewandelt", "leads_verworfen", "leads_offen", "firmen_neu", "projekte_neu", "projekte_gewonnen",
           "projekte_verloren", "projekte_offen")


def _im_zeitraum(spalte, von: date, bis: date) -> list:
    """timestamptz-Spalte: Kalendertage von..bis inklusiv (Zeitzone der Sitzung, Europe/Vienna)."""
    return [spalte >= von, spalte < bis + timedelta(days=1)]


def lead_quellen(
    sitzung: Session, angemeldet: Angemeldet, *, gj: int | None = None, von: date | None = None, bis: date | None = None, stichtag: date,
    volle_sicht: bool = False,
) -> dict:
    """GET /auswertungen/lead-quellen (nur auswertung.alle)."""
    if not volle_sicht:
        ad.zugriff(angemeldet, nur_alle=True)
    von_, bis_ = ad.zeitraum(gj, von, bis, stichtag)
    basis = ad.ist_basis(sitzung)
    werte: dict[int | None, dict] = {}

    def merken(quelle_id, **felder):
        z = werte.setdefault(quelle_id, {**dict.fromkeys(ZAEHLER, 0), "auftragseingang": Decimal(0), "umsatz_rechnung": Decimal(0)})
        z.update(felder)

    def zaehlen(bedingung):
        return func.count().filter(bedingung)

    q = select(
        Lead.quelle_id, func.count().label("n"), zaehlen(Lead.status == "umgewandelt").label("u"), zaehlen(Lead.status == "verworfen").label("v"),
        zaehlen(Lead.status.in_(("neu", "in_bearbeitung"))).label("o"),
    ).where(lead_sichtbar(angemeldet), *_im_zeitraum(Lead.eingang_am, von_, bis_)).group_by(Lead.quelle_id)
    for z in sitzung.execute(q):
        merken(z.quelle_id, leads=z.n, leads_umgewandelt=z.u, leads_verworfen=z.v, leads_offen=z.o)
    q = select(Firma.lead_quelle_id, func.count().label("n")).where(firma_sichtbar(angemeldet), *_im_zeitraum(Firma.erstellt_am, von_, bis_))
    for z in sitzung.execute(q.group_by(Firma.lead_quelle_id)):
        merken(z.lead_quelle_id, firmen_neu=z.n)
    q = (
        select(Projekt.lead_quelle_id, func.count().label("n"), zaehlen(Auswahlwert.code.in_(GEWONNEN)).label("g"),
               zaehlen(Auswahlwert.code == "verloren").label("v"), zaehlen(Auswahlwert.code.not_in((*GEWONNEN, "verloren"))).label("o"))
        .join(Auswahlwert, Auswahlwert.id == Projekt.phase_id)
        .where(projekt_sichtbar(angemeldet, Projekt.id), *_im_zeitraum(Projekt.erstellt_am, von_, bis_)).group_by(Projekt.lead_quelle_id)
    )
    for z in sitzung.execute(q):
        merken(z.lead_quelle_id, projekte_neu=z.n, projekte_gewonnen=z.g, projekte_verloren=z.v, projekte_offen=z.o)
    # Auftragseingang je Projekt: Anteile der Lieferungen beim richtigen Projekt (B-02); stornierte lässt die Sicht weg
    q = (
        select(Projekt.lead_quelle_id, func.coalesce(func.sum(bp.c.vk_netto), 0).label("s"))
        .select_from(bp).join(Bestellung, Bestellung.id == bp.c.bestellung_id).join(Projekt, Projekt.id == bp.c.projekt_id)
        .where(*ad.bestellung_bedingungen(angemeldet, ad.Filter()), projekt_sichtbar(angemeldet, Projekt.id),
               Bestellung.bestelldatum >= von_, Bestellung.bestelldatum <= bis_)
        .group_by(Projekt.lead_quelle_id)
    )
    for z in sitzung.execute(q):
        merken(z.lead_quelle_id, auftragseingang=Decimal(z.s))
    # Rechnungen: Σ Anteile (eine Provision teilt die Rechnung in mehrere Zeilen, Σ = Rechnungsbetrag)
    rz = ad.rz
    q = (
        select(Projekt.lead_quelle_id, func.sum(rz.c.betrag_anteil).label("s")).select_from(rz).join(Projekt, Projekt.id == rz.c.projekt_id)
        .where(*ad.rechnung_bedingungen(angemeldet, ad.Filter()), rz.c.art == "ausgang", projekt_sichtbar(angemeldet, Projekt.id),
               rz.c.rechnungsdatum >= von_, rz.c.rechnungsdatum <= bis_)
        .group_by(Projekt.lead_quelle_id)
    )
    for z in sitzung.execute(q):
        merken(z.lead_quelle_id, umsatz_rechnung=Decimal(z.s))

    koepfe, rohe = [], []
    leer = {**dict.fromkeys(ZAEHLER, 0), "auftragseingang": Decimal(0), "umsatz_rechnung": Decimal(0)}
    for w in sitzung.scalars(select(Auswahlwert).where(Auswahlwert.liste == "lead_quelle").order_by(Auswahlwert.sortierung, Auswahlwert.id)):
        roh = werte.get(w.id, leer)
        if not w.aktiv and not any(roh.values()):
            continue
        koepfe.append({"art": "eintrag", "quelle": {"code": w.code, "bezeichnung": w.bezeichnung, "aktiv": w.aktiv}})
        rohe.append(roh)
    koepfe.append({"art": "ohne_quelle"})
    rohe.append(werte.get(None, leer))
    umsatz = ad.verteilt_runden([r["umsatz_rechnung"] for r in rohe])

    def ausgeben(roh: dict, ur: Decimal) -> dict:
        ae, ur_ = ad.rund(roh["auftragseingang"]), float(ur)
        return {
            **{k: int(roh[k]) for k in ZAEHLER},
            "gewinnquote_pct": ad.pct(roh["projekte_gewonnen"], roh["projekte_gewonnen"] + roh["projekte_verloren"]),
            "ist": ae if basis == "auftragseingang" else ur_, "auftragseingang": ae, "umsatz_rechnung": ur_,
        }

    gesamt = {k: sum((r[k] for r in rohe), leer[k]) for k in leer}
    return {
        **ad.kopf(sitzung, angemeldet, stichtag), "zeitraum": {"von": von_, "bis": bis_},
        "zeilen": [{**k, **ausgeben(r, u)} for k, r, u in zip(koepfe, rohe, umsatz)],
        "summe": ausgeben(gesamt, sum(umsatz, Decimal(0))),
    }


# ---------------------------------------------------------------- Verlust (W7) [W-04] [P-07]


def verlust(
    sitzung: Session, angemeldet: Angemeldet, *, gj: int | None = None, von: date | None = None, bis: date | None = None,
    benutzer_id: int | None = None, stichtag: date, volle_sicht: bool = False,
) -> dict:
    """GET /auswertungen/verlustgruende (nur auswertung.alle). Kein Schlüssel heißt „gruende“ (14.7)."""
    if not volle_sicht:
        ad.zugriff(angemeldet, nur_alle=True)
    von_, bis_ = ad.zeitraum(gj, von, bis, stichtag)
    verloren = select(Auswahlwert.id).where(Auswahlwert.liste == "projektphase", Auswahlwert.code == "verloren").scalar_subquery()
    b = [projekt_sichtbar(angemeldet, Projekt.id), Projekt.phase_id == verloren, Projekt.phase_seit >= von_, Projekt.phase_seit <= bis_]
    if benutzer_id is not None:
        b.append(Projekt.verantwortlich_id == benutzer_id)
    spalten = [
        func.count(Projekt.id).label("anzahl"), func.coalesce(func.sum(Projekt.budgetpreis), 0).label("budget"),
        func.coalesce(func.sum(Projekt.vergabepreis), 0).label("vergabepreis_summe"),
        func.count(Projekt.vergabepreis).label("anzahl_mit_vergabepreis"),
    ]

    def werte(z) -> dict:
        return {"anzahl": z.anzahl, "budget": ad.rund(z.budget), "vergabepreis_summe": ad.rund(z.vergabepreis_summe),
                "anzahl_mit_vergabepreis": z.anzahl_mit_vergabepreis}

    summe = werte(sitzung.execute(select(*spalten).where(*b)).one())

    def tabelle(spalte, schluessel: str, sonder: str) -> list[dict]:
        q = (
            select(Auswahlwert.code, Auswahlwert.bezeichnung, *spalten).select_from(Projekt).outerjoin(Auswahlwert, Auswahlwert.id == spalte)
            .where(*b).group_by(Auswahlwert.id, Auswahlwert.code, Auswahlwert.bezeichnung)
        )
        zeilen = []
        for z in sitzung.execute(q):
            kopf = {"art": sonder} if z.code is None else {"art": "eintrag", schluessel: {"code": z.code, "bezeichnung": z.bezeichnung}}
            zeilen.append({**kopf, **werte(z)})
        # Sonderzeile am Ende (wie W4), sonst Anzahl absteigend, dann Bezeichnung
        zeilen.sort(key=lambda z: (z["art"] != "eintrag", -z["anzahl"], z.get(schluessel, {}).get("bezeichnung", "").lower()))
        return zeilen

    je_grund = tabelle(Projekt.verlustgrund_id, "grund", "ohne_grund")
    for z in je_grund:
        z["anteil_pct"] = ad.pct(z["anzahl"], summe["anzahl"])
    return {
        **ad.kopf(sitzung, angemeldet, stichtag), "zeitraum": {"von": von_, "bis": bis_}, "summe": summe, "je_grund": je_grund,
        "je_mitbewerber": tabelle(Projekt.mitbewerber_id, "mitbewerber", "unbekannt"),
    }

"""Karte mit Fähnchen und Tourenvorschlag [K-18] [R-02].

Fähnchen je Firma:
* `inaktiv`  – firma.aktiv = false
* `faellig`  – aktiv, besuchsintervall_tage gesetzt und (noch nie besucht oder letzter Besuch + Intervall <= heute);
               letzter Besuch = jüngster Verlaufseintrag der Art `besuch`
* `aktiv`    – sonst

Routenvorschlag: Reihenfolge per Nächster-Nachbar-Verfahren und anschließender 2-opt-Verbesserung auf der
Luftlinie (deterministisch: bei Gleichstand kleinere Firmen-ID zuerst). Strecken/Zeiten je Abschnitt liefert
der Routing-Adapter.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.integrationen.geo import geo_adapter, luftlinie_km, routing_adapter
from app.modelle import Auswahlwert, Firma, Verlaufseintrag

Punkt = tuple[float, float]


# ---------------------------------------------------------------- Fähnchen


def letzte_besuche(sitzung: Session, firma_ids: list[int] | None = None) -> dict[int, date]:
    art = select(Auswahlwert.id).where(Auswahlwert.liste == "verlaufsart", Auswahlwert.code == "besuch").scalar_subquery()
    q = (
        select(Verlaufseintrag.firma_id, func.max(cast(Verlaufseintrag.zeitpunkt, Date)))  # Datum in der Sitzungs-Zeitzone (ZEITZONE)
        .where(Verlaufseintrag.art_id == art, Verlaufseintrag.firma_id.is_not(None))
        .group_by(Verlaufseintrag.firma_id)
    )
    if firma_ids is not None:
        q = q.where(Verlaufseintrag.firma_id.in_(firma_ids))
    return dict(sitzung.execute(q).all())


def fahne(f: Firma, letzter_besuch: date | None, heute: date) -> tuple[str, date | None]:
    """(fahne, Besuch fällig ab)."""
    if not f.aktiv:
        return "inaktiv", None
    if f.besuchsintervall_tage:
        faellig_ab = heute if letzter_besuch is None else letzter_besuch + timedelta(days=f.besuchsintervall_tage)
        return ("faellig" if faellig_ab <= heute else "aktiv"), faellig_ab
    return "aktiv", None


def koordinaten(f: Firma) -> Punkt | None:
    if f.geo_breite is None or f.geo_laenge is None:
        return None
    return float(f.geo_breite), float(f.geo_laenge)


def geocodieren_fehlende(sitzung: Session, firmen: list[Firma]) -> tuple[int, list[int]]:
    """Fehlende Koordinaten über den Geo-Adapter ergänzen (speichert, ohne commit). Rückgabe: (ergänzt, nicht gefunden)."""
    adapter = geo_adapter()
    n, fehlt = 0, []
    for f in firmen:
        if koordinaten(f) is not None:
            continue
        p = adapter.geocodieren(f.strasse, f.plz, f.ort, f.land)
        if p is None:
            fehlt.append(f.id)
            continue
        f.geo_breite, f.geo_laenge = Decimal(str(round(p[0], 6))), Decimal(str(round(p[1], 6)))
        n += 1
    sitzung.flush()
    return n, fehlt


# ---------------------------------------------------------------- Tourenvorschlag


@dataclass
class Stopp:
    firma_id: int
    punkt: Punkt


def _laenge(weg: list[Punkt], rueckkehr: bool) -> float:
    s = sum(luftlinie_km(weg[i], weg[i + 1]) for i in range(len(weg) - 1))
    if rueckkehr and len(weg) > 1:
        s += luftlinie_km(weg[-1], weg[0])
    return s


def reihenfolge(stopps: list[Stopp], start: Punkt | None, rueckkehr: bool) -> list[Stopp]:
    """Nächster Nachbar ab Start (ohne Start: ab dem ersten Stopp der Eingabe), dann 2-opt."""
    if len(stopps) <= 1:
        return list(stopps)
    rest = list(stopps)
    if start is None:
        aktuell = rest.pop(0)
        weg = [aktuell]
        pos = aktuell.punkt
    else:
        weg, pos = [], start
    while rest:
        naechster = min(rest, key=lambda s: (round(luftlinie_km(pos, s.punkt), 9), s.firma_id))
        rest.remove(naechster)
        weg.append(naechster)
        pos = naechster.punkt
    # 2-opt: fester Anfang (Start bzw. erster Stopp)
    kopf = [start] if start is not None else []
    erster = 0 if start is not None else 1
    verbessert = True
    while verbessert:
        verbessert = False
        for i in range(erster, len(weg) - 1):
            for j in range(i + 1, len(weg)):
                neu = weg[:i] + weg[i : j + 1][::-1] + weg[j + 1 :]
                if _laenge(kopf + [s.punkt for s in neu], rueckkehr and start is not None) + 1e-9 < _laenge(
                    kopf + [s.punkt for s in weg], rueckkehr and start is not None
                ):
                    weg, verbessert = neu, True
    return weg


def route_berechnen(stopps: list[Stopp], start: Punkt | None, rueckkehr: bool) -> dict:
    """Abschnitte mit km/Minuten über den Routing-Adapter."""
    router = routing_adapter()
    punkte = ([start] if start is not None else []) + [s.punkt for s in stopps]
    abschnitte = [router.strecke(punkte[i], punkte[i + 1]) for i in range(len(punkte) - 1)]
    rueck = router.strecke(punkte[-1], punkte[0]) if rueckkehr and start is not None and stopps else None
    km = sum(a.km for a in abschnitte) + (rueck.km if rueck else 0)
    minuten = sum(a.minuten for a in abschnitte) + (rueck.minuten if rueck else 0)
    vom_vorherigen = abschnitte if start is not None else [None, *abschnitte]
    return {
        "adapter": router.name,
        "stopps": [
            {"firma_id": s.firma_id, "breite": s.punkt[0], "laenge": s.punkt[1],
             "km_vom_vorherigen": a.km if a else 0.0, "minuten_vom_vorherigen": a.minuten if a else 0.0}
            for s, a in zip(stopps, vom_vorherigen)
        ],
        "rueckweg_km": rueck.km if rueck else None,
        "gesamt_km": round(km, 1),
        "dauer_minuten": round(minuten, 1),
    }

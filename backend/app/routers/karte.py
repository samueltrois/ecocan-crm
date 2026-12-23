"""Tourenplanung: Karte mit Fähnchen je Kunde und Routenvorschlag [K-18] [R-02].

Alle Firmen-Endpunkte zeigen nur Firmen, die die Person sehen darf (R-02). Gespeicherte Touren
(tour, tour_stopp) gehören der Person, die sie angelegt hat.
"""

from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.config import einstellungen
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.firmen_dienst import auswahlwerte_je_id
from app.integrationen.geo import geo_adapter
from app.karte_dienst import Stopp, fahne, geocodieren_fehlende, koordinaten, letzte_besuche, reihenfolge, route_berechnen
from app.modelle import Firma, Tour, TourStopp
from app.rechte import Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import WertKurz
from app.schemas_personen import FirmaKurz
from app.sichtbarkeit import firma_sichtbar

router = APIRouter(tags=["Karte und Touren"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
bearbeiten = recht_erforderlich("firma.bearbeiten")
MAX_STOPPS = 50


# ---------------------------------------------------------------- Schemas


class KartenFirma(BaseModel):
    id: int
    name: str
    strasse: str | None
    plz: str | None
    ort: str | None
    breite: float
    laenge: float
    fahne: str = Field(description="aktiv | faellig | inaktiv")
    status: WertKurz
    klassifizierung: WertKurz | None
    letzter_besuch: date | None
    besuch_faellig_ab: date | None
    besuchsintervall_tage: int | None
    naechster_kontakt: date
    betreuer_id: int | None
    telefon: str | None


class OhneKoordinaten(BaseModel):
    id: int
    name: str
    plz: str | None
    ort: str | None
    fahne: str


class KarteAntwort(BaseModel):
    firmen: list[KartenFirma]
    ohne_koordinaten: list[OhneKoordinaten]
    zaehler: dict[str, int]
    heute: date


class KartenEinstellungen(BaseModel):
    kachel_url: str
    geo_adapter: str
    routing_adapter: str


class Koordinate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    breite: float = Field(ge=-90, le=90)
    laenge: float = Field(ge=-180, le=180)


class GeokodierenEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    firma_ids: list[int] | None = Field(default=None, description="leer = alle sichtbaren Firmen ohne Koordinaten")


class TourVorschlagEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    firma_ids: list[int] = Field(min_length=1, max_length=MAX_STOPPS)
    start: Koordinate | None = Field(default=None, description="Startpunkt (z. B. Büro); ohne: Start beim ersten Stopp")
    rueckkehr: bool = Field(default=True, description="mit Start: zurück zum Startpunkt")


class TourStoppAusgabe(BaseModel):
    reihenfolge: int
    firma: FirmaKurz
    breite: float
    laenge: float
    km_vom_vorherigen: float
    minuten_vom_vorherigen: float


class TourVorschlag(BaseModel):
    adapter: str
    stopps: list[TourStoppAusgabe]
    gesamt_km: float
    dauer_minuten: float
    rueckweg_km: float | None
    ohne_koordinaten: list[FirmaKurz]


class TourNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    datum: date
    firma_ids: list[int] = Field(min_length=1, max_length=MAX_STOPPS, description="Reihenfolge der Stopps")
    start_adresse: str | None = None
    start: Koordinate | None = None
    rueckkehr: bool = True
    optimieren: bool = Field(default=False, description="true = Reihenfolge wie POST /touren/vorschlag berechnen")


class TourAusgabe(BaseModel):
    id: int
    benutzer_id: int
    datum: date
    start_adresse: str | None
    route: dict | None
    stopps: list[FirmaKurz]
    erstellt_am: datetime


# ---------------------------------------------------------------- Karte


@router.get("/karte/einstellungen", response_model=KartenEinstellungen, summary="Einstellungen der Karte", responses=FEHLER)
def get_karte_einstellungen(_: Angemeldet = Depends(angemeldeter_benutzer)):
    """[K-18] Kachel-URL (KARTE_KACHEL_URL) für die Karte im Browser und gewählte Adapter."""
    e = einstellungen()
    return KartenEinstellungen(kachel_url=e.karte_kachel_url, geo_adapter=e.geo_adapter, routing_adapter=e.routing_adapter)


@router.get("/karte/firmen", response_model=KarteAntwort, summary="Firmen auf der Karte mit Fähnchen", responses=FEHLER)
def get_karte_firmen(
    fahne_: list[str] | None = Query(default=None, alias="fahne", description="wiederholbar: aktiv, faellig, inaktiv"),
    status_: list[str] | None = Query(default=None, alias="status", description="Codes der Liste kundenstatus"),
    betreuer_id: int | None = None,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-18] Alle sichtbaren Firmen mit Fähnchen aktiv / faellig (Besuch fällig) / inaktiv. Firmen ohne
    Koordinaten stehen in `ohne_koordinaten` (Geocoding: Worker stündlich oder POST /karte/geokodieren)."""
    erlaubt = {"aktiv", "faellig", "inaktiv"}
    if fahne_ and set(fahne_) - erlaubt:
        raise ApiFehler(422, "validierung", "Unbekanntes Fähnchen.", {"feld": "fahne", "erlaubt": sorted(erlaubt)})
    q = select(Firma).where(firma_sichtbar(angemeldet))
    if betreuer_id is not None:
        q = q.where(Firma.betreuer_id == betreuer_id)
    werte = auswahlwerte_je_id(sitzung)
    if status_:
        ids = [w.id for w in werte.values() if w.liste == "kundenstatus" and w.code in status_]
        q = q.where(Firma.status_id.in_(ids))
    firmen = sitzung.scalars(q.order_by(Firma.name, Firma.id)).all()
    heute = sitzung.scalar(select(func.current_date()))
    besuche = letzte_besuche(sitzung)
    aus, ohne = [], []
    zaehler = {"aktiv": 0, "faellig": 0, "inaktiv": 0}
    for f in firmen:
        fa, faellig_ab = fahne(f, besuche.get(f.id), heute)
        if fahne_ and fa not in fahne_:
            continue
        zaehler[fa] += 1
        p = koordinaten(f)
        if p is None:
            ohne.append(OhneKoordinaten(id=f.id, name=f.name, plz=f.plz, ort=f.ort, fahne=fa))
            continue
        s = werte[f.status_id]
        k = werte.get(f.klassifizierung_id) if f.klassifizierung_id else None
        aus.append(KartenFirma(
            id=f.id, name=f.name, strasse=f.strasse, plz=f.plz, ort=f.ort, breite=p[0], laenge=p[1], fahne=fa,
            status=WertKurz(code=s.code, bezeichnung=s.bezeichnung), klassifizierung=WertKurz(code=k.code, bezeichnung=k.bezeichnung) if k else None,
            letzter_besuch=besuche.get(f.id), besuch_faellig_ab=faellig_ab, besuchsintervall_tage=f.besuchsintervall_tage,
            naechster_kontakt=f.naechster_kontakt, betreuer_id=f.betreuer_id, telefon=f.telefon,
        ))
    return KarteAntwort(firmen=aus, ohne_koordinaten=ohne, zaehler=zaehler, heute=heute)


@router.post("/karte/geokodieren", response_model=dict[str, int | list[int]], summary="Fehlende Koordinaten ergänzen",
             responses={**FEHLER, 403: {"model": Fehler}, 503: {"model": Fehler, "description": "geo_nicht_konfiguriert"}})
def post_geokodieren(eingabe: GeokodierenEingabe, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[K-18] Wie der stündliche Worker-Job, sofort und nur für sichtbare Firmen. Antwort:
    `{"ergaenzt": 3, "nicht_gefunden": [7]}`."""
    q = select(Firma).where(firma_sichtbar(angemeldet), Firma.geo_breite.is_(None))
    if eingabe.firma_ids:
        q = q.where(Firma.id.in_(eingabe.firma_ids))
    n, fehlt = geocodieren_fehlende(sitzung, list(sitzung.scalars(q.order_by(Firma.id).limit(500))))
    sitzung.commit()
    return {"ergaenzt": n, "nicht_gefunden": fehlt}


# ---------------------------------------------------------------- Touren


def _stopps_laden(sitzung: Session, angemeldet: Angemeldet, firma_ids: list[int]) -> tuple[list[Stopp], list[Firma], dict[int, Firma]]:
    if len(set(firma_ids)) != len(firma_ids):
        raise ApiFehler(422, "stopp_doppelt", "Jede Firma darf in einer Tour nur einmal vorkommen.", {"feld": "firma_ids"})
    firmen = {f.id: f for f in sitzung.scalars(select(Firma).where(Firma.id.in_(firma_ids), firma_sichtbar(angemeldet)))}
    fehlend = [i for i in firma_ids if i not in firmen]
    if fehlend:
        raise ApiFehler(404, "nicht_gefunden", "Die Firma wurde nicht gefunden.", {"firma_id": fehlend[0]})
    adapter = geo_adapter()
    stopps, ohne = [], []
    for fid in firma_ids:
        f = firmen[fid]
        p = koordinaten(f) or adapter.geocodieren(f.strasse, f.plz, f.ort, f.land)  # nur für die Berechnung
        if p is None:
            ohne.append(f)
        else:
            stopps.append(Stopp(fid, (float(p[0]), float(p[1]))))
    return stopps, ohne, firmen


def _vorschlag(firmen: dict[int, Firma], stopps: list[Stopp], ohne: list[Firma], start, rueckkehr: bool) -> TourVorschlag:
    r = route_berechnen(stopps, start, rueckkehr)
    return TourVorschlag(
        adapter=r["adapter"],
        stopps=[TourStoppAusgabe(reihenfolge=i + 1, firma=FirmaKurz(id=s["firma_id"], name=firmen[s["firma_id"]].name), breite=s["breite"],
                                 laenge=s["laenge"], km_vom_vorherigen=s["km_vom_vorherigen"], minuten_vom_vorherigen=s["minuten_vom_vorherigen"])
                for i, s in enumerate(r["stopps"])],
        gesamt_km=r["gesamt_km"], dauer_minuten=r["dauer_minuten"], rueckweg_km=r["rueckweg_km"],
        ohne_koordinaten=[FirmaKurz(id=f.id, name=f.name) for f in ohne],
    )


@router.post("/touren/vorschlag", response_model=TourVorschlag, summary="Routenvorschlag berechnen",
             responses={**FEHLER, 404: {"model": Fehler}, 422: {"model": Fehler, "description": "stopp_doppelt"}, 503: {"model": Fehler}})
def post_tour_vorschlag(eingabe: TourVorschlagEingabe, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-18] Reihenfolge per Nächster Nachbar + 2-opt (Luftlinie), Strecke und Fahrzeit je Abschnitt über den
    Routing-Adapter. Speichert nichts. Firmen ohne ermittelbare Koordinaten stehen in `ohne_koordinaten`."""
    stopps, ohne, firmen = _stopps_laden(sitzung, angemeldet, eingabe.firma_ids)
    start = (eingabe.start.breite, eingabe.start.laenge) if eingabe.start else None
    return _vorschlag(firmen, reihenfolge(stopps, start, eingabe.rueckkehr), ohne, start, eingabe.rueckkehr)


def _tour_aus(sitzung: Session, t: Tour, angemeldet: Angemeldet) -> TourAusgabe:
    """[K-18] [R-02] Stopps bei Firmen, die die Person (nicht mehr) sehen darf, fehlen in `stopps` und in der
    gespeicherten Route (Name und Koordinaten); betrifft eigene Touren nach Rechteentzug und Touren anderer mit
    auswertung.alle."""
    zeilen = sitzung.execute(
        select(Firma.id, Firma.name, firma_sichtbar(angemeldet).label("sichtbar"))
        .join(TourStopp, TourStopp.firma_id == Firma.id).where(TourStopp.tour_id == t.id).order_by(TourStopp.reihenfolge)
    ).all()
    verborgen = {i for i, _, sichtbar in zeilen if not sichtbar}
    return TourAusgabe(id=t.id, benutzer_id=t.benutzer_id, datum=t.datum, start_adresse=t.start_adresse,
                       route=_route_ohne(t.route, verborgen), stopps=[FirmaKurz(id=i, name=n) for i, n, s in zeilen if s],
                       erstellt_am=t.erstellt_am)


def _route_ohne(route: dict | None, verborgen: set[int]) -> dict | None:
    """[R-02] Gespeicherte Route ohne Einträge nicht sichtbarer Firmen (stopps[].firma, ohne_koordinaten[]).
    §14.13 E4: Ist ein Stopp ausgeblendet, sind gesamt_km und dauer_minuten null, ebenso km/minuten_vom_vorherigen bei
    jedem sichtbaren Stopp, dessen Vorgänger (gespeicherte Reihenfolge) ausgeblendet war, und rueckweg_km, wenn der letzte
    Stopp ausgeblendet ist. Aus zwei Entfernungen ließe sich sonst der Ort des ausgeblendeten Stopps eingrenzen.
    `stopps_ausgeblendet` wird je Person beim Lesen berechnet, nicht gespeichert."""
    if not isinstance(route, dict):
        return route
    aus = dict(route)
    aus["stopps_ausgeblendet"] = bool(verborgen)
    if not verborgen:
        return aus

    def _versteckt(s) -> bool:
        return isinstance(s, dict) and (s.get("firma") or {}).get("id") in verborgen

    if isinstance(aus.get("stopps"), list):
        sichtbare, vorher_versteckt = [], False
        for s in aus["stopps"]:
            if _versteckt(s):
                vorher_versteckt = True
                continue
            if vorher_versteckt and isinstance(s, dict):
                s = {**s, "km_vom_vorherigen": None, "minuten_vom_vorherigen": None}
            sichtbare.append(s)
            vorher_versteckt = False
        if aus["stopps"] and _versteckt(aus["stopps"][-1]):
            aus["rueckweg_km"] = None
        aus["stopps"] = sichtbare
    if isinstance(aus.get("ohne_koordinaten"), list):
        aus["ohne_koordinaten"] = [f for f in aus["ohne_koordinaten"] if not (isinstance(f, dict) and f.get("id") in verborgen)]
    aus["gesamt_km"] = None
    aus["dauer_minuten"] = None
    return aus


def _tour_sichtbar(angemeldet: Angemeldet):
    if angemeldet.hat("auswertung.alle"):
        return Tour.id.is_not(None)
    return Tour.benutzer_id == angemeldet.benutzer.id


@router.get("/touren", response_model=list[TourAusgabe], summary="Gespeicherte Touren", responses=FEHLER)
def get_touren(
    datum: date | None = None,
    von: date | None = None,
    bis: date | None = None,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-18] Eigene Touren (mit auswertung.alle alle), nach Datum."""
    q = select(Tour).where(_tour_sichtbar(angemeldet))
    if datum:
        q = q.where(Tour.datum == datum)
    if von:
        q = q.where(Tour.datum >= von)
    if bis:
        q = q.where(Tour.datum <= bis)
    return [_tour_aus(sitzung, t, angemeldet) for t in sitzung.scalars(q.order_by(Tour.datum, Tour.id))]


@router.post("/touren", response_model=TourAusgabe, status_code=status.HTTP_201_CREATED, summary="Tour speichern",
             responses={**FEHLER, 404: {"model": Fehler}, 422: {"model": Fehler}, 503: {"model": Fehler}})
def post_tour(eingabe: TourNeu, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-18] Speichert die Tour mit den Stopps in der angegebenen (oder mit `optimieren` berechneten) Reihenfolge und
    der Route (jsonb: Reihenfolge, Strecken, Dauer). Firmen ohne Koordinaten werden am Ende angehängt."""
    stopps, ohne, firmen = _stopps_laden(sitzung, angemeldet, eingabe.firma_ids)
    start = (eingabe.start.breite, eingabe.start.laenge) if eingabe.start else None
    if eingabe.optimieren:
        stopps = reihenfolge(stopps, start, eingabe.rueckkehr)
    v = _vorschlag(firmen, stopps, ohne, start, eingabe.rueckkehr)
    t = Tour(benutzer_id=angemeldet.benutzer.id, datum=eingabe.datum, start_adresse=(eingabe.start_adresse or "").strip() or None,
             route={**v.model_dump(mode="json"), "start": eingabe.start.model_dump() if eingabe.start else None, "rueckkehr": eingabe.rueckkehr})
    sitzung.add(t)
    sitzung.flush()
    for i, fid in enumerate([s.firma_id for s in stopps] + [f.id for f in ohne], start=1):
        sitzung.add(TourStopp(tour_id=t.id, reihenfolge=i, firma_id=fid))
    sitzung.commit()
    sitzung.refresh(t)
    return _tour_aus(sitzung, t, angemeldet)


@router.get("/touren/{tour_id}", response_model=TourAusgabe, summary="Eine Tour", responses={**FEHLER, 404: {"model": Fehler}})
def get_tour(tour_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-18]"""
    t = sitzung.scalars(select(Tour).where(Tour.id == tour_id, _tour_sichtbar(angemeldet))).first()
    if t is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Tour wurde nicht gefunden.", {"tour_id": tour_id})
    return _tour_aus(sitzung, t, angemeldet)


@router.delete("/touren/{tour_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Eigene Tour löschen", responses={**FEHLER, 404: {"model": Fehler}})
def delete_tour(tour_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-18] Nur eigene Touren."""
    t = sitzung.scalars(select(Tour).where(Tour.id == tour_id, Tour.benutzer_id == angemeldet.benutzer.id)).first()
    if t is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Tour wurde nicht gefunden.", {"tour_id": tour_id})
    sitzung.delete(t)
    sitzung.commit()

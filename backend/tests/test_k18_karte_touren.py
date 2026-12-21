"""Tourenplanung: Karte mit Fähnchen je Kunde (aktiv, Besuch fällig, inaktiv) und Routenvorschlag [K-18] [R-02].
Nur synthetische Firmen; Koordinaten aus dem Test-Geo-Adapter."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.config import einstellungen
from app.karte_dienst import Stopp, _laenge, reihenfolge
from app.worker.jobs import geocoding_ausfuehren
from tests.hilfen import API, als, firma_anlegen, recht_entziehen

pytestmark = pytest.mark.anforderung("K-18")


def besuch(client, firma_id: int, vor_tagen: int):
    als(client, "TVK")
    lokal = datetime.now(ZoneInfo("Europe/Vienna")).date() - timedelta(days=vor_tagen)
    zeit = datetime.combine(lokal, time(12), ZoneInfo("Europe/Vienna")).isoformat()  # Mittag, unabhängig von Mitternacht
    r = client.post(f"{API}/verlauf", json={"firma_id": firma_id, "art": "besuch", "text": "Besuch", "zeitpunkt": zeit})
    assert r.status_code == 201, r.text


def test_k18_faehnchen_aktiv_faellig_inaktiv(client, testnutzer):
    nie = firma_anlegen(client, "Nie Besucht GmbH", plz="1010", besuchsintervall_tage=30)
    lange = firma_anlegen(client, "Lange Her GmbH", plz="8010", besuchsintervall_tage=30)
    kurz = firma_anlegen(client, "Kürzlich KG", plz="4020", besuchsintervall_tage=30)
    ohne = firma_anlegen(client, "Ohne Intervall OG", plz="5020")
    inaktiv = firma_anlegen(client, "Inaktiv AG", plz="6020", besuchsintervall_tage=30, aktiv=False)
    besuch(client, lange["id"], 40)
    besuch(client, kurz["id"], 5)
    als(client, "TID")
    assert client.post(f"{API}/karte/geokodieren", json={}).json()["ergaenzt"] == 5
    als(client, "TVK")
    r = client.get(f"{API}/karte/firmen")
    assert r.status_code == 200, r.text
    body = r.json()
    f = {x["id"]: x for x in body["firmen"]}
    assert f[nie["id"]]["fahne"] == "faellig" and f[nie["id"]]["letzter_besuch"] is None
    assert f[lange["id"]]["fahne"] == "faellig"
    assert f[kurz["id"]]["fahne"] == "aktiv" and f[kurz["id"]]["besuch_faellig_ab"] == (date.fromisoformat(body["heute"]) + timedelta(days=25)).isoformat()
    assert f[ohne["id"]]["fahne"] == "aktiv" and f[ohne["id"]]["besuch_faellig_ab"] is None
    assert f[inaktiv["id"]]["fahne"] == "inaktiv"
    assert body["zaehler"] == {"aktiv": 2, "faellig": 2, "inaktiv": 1}
    assert (f[nie["id"]]["breite"], f[nie["id"]]["laenge"]) == (48.2085, 16.3721)  # feste Testkoordinaten Wien 1010
    nur = client.get(f"{API}/karte/firmen", params=[("fahne", "faellig")]).json()["firmen"]
    assert {x["id"] for x in nur} == {nie["id"], lange["id"]}
    assert client.get(f"{API}/karte/firmen", params={"fahne": "rot"}).status_code == 422


def test_k18_ohne_koordinaten_und_geocoding_im_worker(client, testnutzer):
    a = firma_anlegen(client, "Noch Ohne Geo GmbH", plz="3100")
    b = firma_anlegen(client, "Deutschland GmbH", plz="80331", land="DE")
    als(client, "TVK")
    body = client.get(f"{API}/karte/firmen").json()
    assert {x["id"] for x in body["ohne_koordinaten"]} == {a["id"], b["id"]} and body["firmen"] == []
    ergebnis = geocoding_ausfuehren()
    assert ergebnis["ergaenzt"] == 1 and ergebnis["nicht_gefunden"] == [b["id"]]
    body = client.get(f"{API}/karte/firmen").json()
    assert [x["id"] for x in body["firmen"]] == [a["id"]] and [x["id"] for x in body["ohne_koordinaten"]] == [b["id"]]
    assert client.get(f"{API}/firmen/{a['id']}").json()["geo_breite"] is not None


def test_k18_r02_karte_nur_sichtbare_firmen(client, testnutzer):
    firma_anlegen(client, "Fremd Karte GmbH", plz="1010", geo_breite=48.2, geo_laenge=16.3)
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.get(f"{API}/karte/firmen").json()["firmen"] == []


def test_k18_routenvorschlag_naechster_nachbar_und_2opt(client, testnutzer):
    # Wien -> Linz -> Salzburg -> Innsbruck liegt auf einer Linie; Eingabe absichtlich durcheinander
    ibk = firma_anlegen(client, "Tour Innsbruck", plz="6020")
    wien = firma_anlegen(client, "Tour Wien", plz="1010")
    sbg = firma_anlegen(client, "Tour Salzburg", plz="5020")
    linz = firma_anlegen(client, "Tour Linz", plz="4020")
    ohne = firma_anlegen(client, "Tour Ausland", plz="80331", land="DE")
    als(client, "TVK")
    r = client.post(f"{API}/touren/vorschlag", json={
        "firma_ids": [ibk["id"], wien["id"], sbg["id"], linz["id"], ohne["id"]],
        "start": {"breite": 48.2082, "laenge": 16.3738}, "rueckkehr": False})
    assert r.status_code == 200, r.text
    v = r.json()
    assert [s["firma"]["id"] for s in v["stopps"]] == [wien["id"], linz["id"], sbg["id"], ibk["id"]]
    assert [s["reihenfolge"] for s in v["stopps"]] == [1, 2, 3, 4]
    assert v["ohne_koordinaten"] == [{"id": ohne["id"], "name": "Tour Ausland"}] and v["adapter"] == "test"
    assert 400 < v["gesamt_km"] < 700 and v["dauer_minuten"] > 0 and v["rueckweg_km"] is None
    # mit Rückkehr: Rückweg wird gerechnet
    r = client.post(f"{API}/touren/vorschlag", json={"firma_ids": [ibk["id"], linz["id"]], "start": {"breite": 48.2082, "laenge": 16.3738}})
    assert r.json()["rueckweg_km"] > 0
    assert client.post(f"{API}/touren/vorschlag", json={"firma_ids": [ibk["id"], ibk["id"]]}).json()["code"] == "stopp_doppelt"


def test_k18_2opt_verbessert_nachbar_route():
    # Punkte, bei denen der reine Nächste-Nachbar-Weg eine Kreuzung enthält
    punkte = [Stopp(1, (0.0, 0.0)), Stopp(2, (0.0, 1.0)), Stopp(3, (1.0, 1.0)), Stopp(4, (1.0, 0.0)), Stopp(5, (0.5, 0.6))]
    start = (0.5, -0.5)
    weg = reihenfolge(punkte, start, True)
    assert sorted(s.firma_id for s in weg) == [1, 2, 3, 4, 5]
    # Ergebnis ist nicht länger als jede einfache Vertauschung zweier Nachbarn
    laenge = _laenge([start] + [s.punkt for s in weg], True)
    for i in range(len(weg) - 1):
        tausch = weg[:i] + [weg[i + 1], weg[i]] + weg[i + 2:]
        assert laenge <= _laenge([start] + [s.punkt for s in tausch], True) + 1e-9
    assert reihenfolge(punkte, start, True) == weg  # deterministisch


def test_k18_tour_speichern_lesen_loeschen(client, testnutzer):
    a = firma_anlegen(client, "Stopp A", plz="4020")
    b = firma_anlegen(client, "Stopp B", plz="1010")
    als(client, "TVK")
    morgen = (datetime.now(UTC).date() + timedelta(days=1)).isoformat()
    r = client.post(f"{API}/touren", json={"datum": morgen, "firma_ids": [a["id"], b["id"]], "start_adresse": "Büro Wien",
                                           "start": {"breite": 48.2082, "laenge": 16.3738}, "optimieren": True})
    assert r.status_code == 201, r.text
    t = r.json()
    assert [s["id"] for s in t["stopps"]] == [b["id"], a["id"]]  # optimiert: zuerst Wien
    assert t["route"]["gesamt_km"] > 0 and t["start_adresse"] == "Büro Wien"
    assert [x["id"] for x in client.get(f"{API}/touren", params={"datum": morgen}).json()] == [t["id"]]
    als(client, "TID")  # fremde Tour: nicht sichtbar
    assert client.get(f"{API}/touren/{t['id']}").status_code == 404
    als(client, "TGF")  # Geschäftsführung (auswertung.alle) sieht alle
    assert client.get(f"{API}/touren/{t['id']}").status_code == 200
    assert client.delete(f"{API}/touren/{t['id']}").status_code == 404  # löschen nur eigene
    als(client, "TVK")
    assert client.delete(f"{API}/touren/{t['id']}").status_code == 204
    assert client.get(f"{API}/touren").json() == []


def test_k18_echte_dienste_nicht_konfiguriert(client, testnutzer, monkeypatch):
    a = firma_anlegen(client, "Routing A", plz="4020")
    als(client, "TVK")
    monkeypatch.setenv("ROUTING_ADAPTER", "osrm")
    monkeypatch.setenv("GEO_ADAPTER", "nominatim")
    einstellungen.cache_clear()
    try:
        r = client.post(f"{API}/touren/vorschlag", json={"firma_ids": [a["id"]]})
        assert r.status_code == 503 and r.json()["code"] == "geo_nicht_konfiguriert"
        als(client, "TID")
        assert client.post(f"{API}/karte/geokodieren", json={}).json()["code"] == "geo_nicht_konfiguriert"
    finally:
        monkeypatch.delenv("ROUTING_ADAPTER")
        monkeypatch.delenv("GEO_ADAPTER")
        einstellungen.cache_clear()
    als(client, "TID")
    client.post(f"{API}/karte/geokodieren", json={})
    monkeypatch.setenv("ROUTING_ADAPTER", "osrm")
    einstellungen.cache_clear()
    try:
        r = client.post(f"{API}/touren/vorschlag", json={"firma_ids": [a["id"]], "start": {"breite": 48.2, "laenge": 16.3}})
        assert r.status_code == 503 and r.json()["code"] == "routing_nicht_konfiguriert"
    finally:
        monkeypatch.delenv("ROUTING_ADAPTER")
        einstellungen.cache_clear()
    e = client.get(f"{API}/karte/einstellungen").json()
    assert e["geo_adapter"] == "test" and "{z}" in e["kachel_url"]

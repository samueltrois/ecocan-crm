"""R-02-Lücken aus der Stichprobe des backend (Block R, Teil 2, docs/architektur.md 14.7) [R-02].

Prüferin: TVK ohne firma.lesen_alle und ohne preise.ek_sehen, Betreuerin der eigenen Firma. Nur synthetische Daten.
"""

import json

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, als_admin, benutzer_id, firma_anlegen, projekt_anlegen_api

MERKMAL = "R02FREMD"


def _sql(befehl: str, **p):
    with neue_sitzung(kanal="job") as s:
        e = s.execute(text(befehl), p)
        try:
            w = e.scalar()
        except Exception:  # noqa: BLE001 – Anweisung ohne Ergebnis
            w = None
        s.commit()
        return w


def _pruefer(client) -> None:
    als_admin(client)
    r = client.put(f"{API}/benutzer/{benutzer_id('TVK')}/rechte", json={"abweichungen": [
        {"recht_code": "firma.lesen_alle", "erlaubt": False}, {"recht_code": "preise.ek_sehen", "erlaubt": False}]})
    assert r.status_code == 200, r.text
    als(client, "TVK")


@pytest.mark.anforderung("R-02")
def test_r02_aufgaben_verknuepfte_fremde_firma_person_projekt_nicht_sichtbar(client, testnutzer):
    tvk, tgf = benutzer_id("TVK"), benutzer_id("TGF")
    eigen = firma_anlegen(client, "Eigen Aufgaben Test GmbH", betreuer_id=tvk)
    fremd = firma_anlegen(client, f"{MERKMAL} Aufgaben Test GmbH")
    r = client.post(f"{API}/personen", json={"nachname": f"{MERKMAL}Person", "vorname": "Fritz", "beschaeftigung": {"firma_id": fremd["id"]}})
    assert r.status_code == 201, r.text
    person = r.json()
    fremd_projekt = projekt_anlegen_api(client, f"{MERKMAL} Projekt", kuerzel="TGF", verantwortlich_kuerzel="TGF", firma_id=fremd["id"])
    eigen_projekt = projekt_anlegen_api(client, "Eigen Projekt Aufgaben", firma_id=eigen["id"])
    # eigene Aufgabe mit fremder Firma und Person; Aufgabe im eigenen Projekt mit fremder Firma; eigene mit fremdem Projekt
    a1 = _sql("INSERT INTO aufgabe (art, titel, faellig_am, verantwortlich_id, firma_id, person_id) VALUES "
              "('aufgabe', 'Eigene Aufgabe', '2026-12-30', :v, :f, :p) RETURNING id", v=tvk, f=fremd["id"], p=person["id"])
    a2 = _sql("INSERT INTO aufgabe (art, titel, faellig_am, verantwortlich_id, firma_id, projekt_id) VALUES "
              "('aufgabe', 'Projekt Aufgabe', '2026-12-30', :v, :f, :p) RETURNING id", v=tgf, f=fremd["id"], p=eigen_projekt["id"])
    a3 = _sql("INSERT INTO aufgabe (art, titel, faellig_am, verantwortlich_id, projekt_id, firma_id) VALUES "
              "('aufgabe', 'Eigener Termin', '2026-12-30', :v, :p, :e) RETURNING id", v=tvk, p=fremd_projekt["id"], e=eigen["id"])
    _sql("INSERT INTO aufgabe (art, titel, faellig_am, verantwortlich_id, firma_id) VALUES "
         "('aufgabe', 'Fremde Aufgabe', '2026-12-30', :v, :f)", v=tgf, f=fremd["id"])
    _pruefer(client)

    liste = client.get(f"{API}/aufgaben").json()
    assert {a["id"] for a in liste["eintraege"]} == {a1, a2, a3} and liste["gesamt"] == 3
    assert MERKMAL not in json.dumps(liste)
    je_id = {a["id"]: a for a in liste["eintraege"]}
    assert je_id[a1]["firma"] is None and je_id[a1]["person"] is None
    assert je_id[a2]["firma"] is None and je_id[a2]["projekt"]["id"] == eigen_projekt["id"]
    assert je_id[a3]["projekt"] is None and je_id[a3]["firma"]["id"] == eigen["id"]
    for aid in (a1, a2, a3):
        r = client.get(f"{API}/aufgaben/{aid}")
        assert r.status_code == 200 and MERKMAL not in r.text
    # Filter auf die fremde Firma / das fremde Projekt bestätigt keine Verknüpfung
    for params in ({"firma_id": fremd["id"]}, {"projekt_id": fremd_projekt["id"]}):
        r = client.get(f"{API}/aufgaben", params=params).json()
        assert r["gesamt"] == 0 and r["eintraege"] == []
    # erledigt markieren: Antwort ebenfalls ohne fremde Daten
    r = client.post(f"{API}/aufgaben/{a1}/erledigt")
    assert r.status_code == 200, r.text
    assert MERKMAL not in r.text
    # Gegenprobe: mit firma.lesen_alle sind die Verknüpfungen da
    als(client, "TGF")
    r = client.get(f"{API}/aufgaben/{a1}").json()
    assert r["firma"]["id"] == fremd["id"] and r["person"]["id"] == person["id"]


@pytest.mark.anforderung("R-02")
def test_r02_touren_stopps_nicht_sichtbarer_firmen_fehlen_auch_in_der_route(client, testnutzer):
    tvk = benutzer_id("TVK")
    eigen = firma_anlegen(client, "Eigen Tour Test GmbH", betreuer_id=tvk)
    fremd = firma_anlegen(client, f"{MERKMAL} Tour Test GmbH")
    _sql("UPDATE firma SET geo_breite = 48.30, geo_laenge = 14.29 WHERE id = :i", i=eigen["id"])
    _sql("UPDATE firma SET geo_breite = 48.21, geo_laenge = 16.37 WHERE id = :i", i=fremd["id"])
    # Tour anlegen, solange TVK die Firma noch sieht (Vorlage verkauf: firma.lesen_alle)
    als(client, "TVK")
    r = client.post(f"{API}/touren", json={"datum": "2026-12-30", "firma_ids": [eigen["id"], fremd["id"]]})
    assert r.status_code == 201, r.text
    tour = r.json()
    assert MERKMAL in r.text   # Vorbedingung: Stopp und Route nennen die Firma
    _pruefer(client)
    for url in (f"{API}/touren", f"{API}/touren/{tour['id']}"):
        r = client.get(url)
        assert r.status_code == 200 and MERKMAL not in r.text, r.text
        t = r.json()[0] if isinstance(r.json(), list) else r.json()
        assert [s["id"] for s in t["stopps"]] == [eigen["id"]]
        assert fremd["id"] not in {(s.get("firma") or {}).get("id") for s in (t["route"] or {}).get("stopps", [])}
        assert "16.37" not in json.dumps(t["route"])
    # Neue Tour oder Vorschlag mit der fremden Firma: 404
    for url, body in ((f"{API}/touren", {"datum": "2026-12-31", "firma_ids": [eigen["id"], fremd["id"]]}),
                      (f"{API}/touren/vorschlag", {"firma_ids": [eigen["id"], fremd["id"]]})):
        r = client.post(url, json=body)
        assert r.status_code == 404 and MERKMAL not in r.text


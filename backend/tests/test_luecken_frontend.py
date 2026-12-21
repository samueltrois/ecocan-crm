"""Lücken aus dem Frontend: Benutzer-Auswahl, Benachrichtigungen, eigene Freigabe-Anträge,
Klassifizierung in „Heute anrufen“ [R-02] [K-09] [K-04] [K-11]. Nur synthetische Daten."""

from datetime import date

import pytest

from app.db import neue_sitzung
from app.modelle import Benachrichtigung
from tests.hilfen import API, als, benutzer_id, firma_anlegen, firma_daten


@pytest.mark.anforderung("K-09")
def test_k09_r02_benutzer_auswahl_fuer_alle_angemeldeten(client, testnutzer):
    als(client, "TEA")  # externe Akquise, ohne benutzer.verwalten
    assert client.get(f"{API}/benutzer").status_code == 403
    r = client.get(f"{API}/benutzer/auswahl")
    assert r.status_code == 200, r.text
    kuerzel = {b["kuerzel"] for b in r.json()}
    assert {"TGF", "TVK", "TID", "TEA"} <= kuerzel
    eintrag = next(b for b in r.json() if b["kuerzel"] == "TVK")
    assert set(eintrag) == {"id", "kuerzel", "name", "ist_verkaeufer", "aktiv"}  # keine E-Mail, keine Rechte
    client.cookies.clear()
    assert client.get(f"{API}/benutzer/auswahl").status_code == 401


@pytest.mark.anforderung("K-04")
def test_k04_benachrichtigungen_lesen_und_als_gelesen_markieren(client, testnutzer):
    als(client, "TVK")
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Glocke Test GmbH"))
    assert r.status_code == 201, r.text
    als(client, "TID")
    anzahl = client.get(f"{API}/benachrichtigungen/anzahl").json()["ungelesen"]
    assert anzahl >= 1
    liste = client.get(f"{API}/benachrichtigungen", params={"filter": "ungelesen"}).json()
    b = liste["eintraege"][0]
    assert b["art"] == "freigabe_offen" and b["bezug_tabelle"] == "freigabe" and b["gelesen_am"] is None
    r = client.post(f"{API}/benachrichtigungen/{b['id']}/gelesen")
    assert r.status_code == 200 and r.json()["gelesen_am"] is not None
    assert client.get(f"{API}/benachrichtigungen/anzahl").json()["ungelesen"] == anzahl - 1
    # Fremde Benachrichtigung: 404
    als(client, "TVK")
    assert client.post(f"{API}/benachrichtigungen/{b['id']}/gelesen").status_code == 404
    als(client, "TID")
    assert client.post(f"{API}/benachrichtigungen/alle-gelesen").status_code == 200
    assert client.get(f"{API}/benachrichtigungen/anzahl").json()["ungelesen"] == 0
    assert client.post(f"{API}/benachrichtigungen/{b['id']}/gelesen", params={"ungelesen": True}).json()["gelesen_am"] is None


@pytest.mark.anforderung("K-04")
def test_k04_verkaeufer_sieht_eigene_antraege_mit_meine(client, testnutzer):
    als(client, "TVK")
    eigener = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Eigener Antrag KG")).json()
    als(client, "TEA")
    fremder = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Fremder Antrag KG")).json()
    als(client, "TID")
    alle = [f["id"] for f in client.get(f"{API}/freigaben").json()["eintraege"]]
    assert {eigener["id"], fremder["id"]} <= set(alle)
    assert [f["id"] for f in client.get(f"{API}/freigaben", params={"meine": True}).json()["eintraege"]] == []
    client.post(f"{API}/freigaben/{eigener['id']}/entscheiden", json={"entscheidung": "ablehnen", "kommentar": "gibt es schon"})
    als(client, "TVK")
    meine = client.get(f"{API}/freigaben", params={"meine": True}).json()["eintraege"]
    assert [f["id"] for f in meine] == [eigener["id"]]
    assert meine[0]["status"] == "abgelehnt" and meine[0]["kommentar"] == "gibt es schon"


@pytest.mark.anforderung("K-11")
@pytest.mark.anforderung("K-09")
def test_k11_k09_heute_anrufen_klassifizierung_als_code_und_bezeichnung(client, testnutzer):
    firma_anlegen(client, "Klasse Heute", status="angebot", klassifizierung="a", naechster_kontakt=date.today().isoformat())
    firma_anlegen(client, "Ohne Klasse Heute", status="chance", naechster_kontakt=date.today().isoformat())
    als(client, "TVK")
    for params in ({}, {"bis": date.today().isoformat()}):
        e = client.get(f"{API}/heute-anrufen", params=params).json()["eintraege"]
        assert e[0]["klassifizierung"] == {"code": "a", "bezeichnung": "A"}
        assert e[0]["klassifizierung_code"] == "a"
        assert e[1]["klassifizierung"] is None and e[1]["klassifizierung_code"] is None


def test_benachrichtigung_modell_hat_benutzer(client, testnutzer):
    """Hilfstest: Benachrichtigungen gehören genau einer Person."""
    with neue_sitzung(kanal="job") as s:
        s.add(Benachrichtigung(benutzer_id=benutzer_id("TGF"), art="test", titel="T", schluessel="t:1"))
        s.commit()
    als(client, "TGF")
    assert client.get(f"{API}/benachrichtigungen/anzahl").json()["ungelesen"] == 1


@pytest.mark.anforderung("K-04")
def test_k04_freigaben_mehrere_typen_in_einer_abfrage(client, testnutzer):
    als(client, "TVK")
    f = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Typfilter GmbH")).json()
    als(client, "TID")
    assert [x["id"] for x in client.get(f"{API}/freigaben", params={"typ": "firma_anlage"}).json()["eintraege"]] == [f["id"]]
    assert client.get(f"{API}/freigaben", params=[("typ", "person_anlage"), ("typ", "person_aenderung")]).json()["eintraege"] == []
    r = client.get(f"{API}/freigaben", params=[("typ", "person_anlage"), ("typ", "firma_anlage")])
    assert [x["id"] for x in r.json()["eintraege"]] == [f["id"]]
    assert client.get(f"{API}/freigaben", params={"typ": "falsch"}).status_code == 422

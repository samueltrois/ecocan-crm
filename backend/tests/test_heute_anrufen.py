"""Ansicht „Heute anrufen“ [K-09] [K-08] [R-02]. Nur synthetische Daten."""

from datetime import date, timedelta

import pytest

from tests.hilfen import API, als, benutzer_id, firma_anlegen, recht_entziehen


def tage(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.mark.anforderung("K-09")
def test_k09_faellige_firmen_angebote_zuerst_dann_datum(client, testnutzer):
    f_interesse = firma_anlegen(client, "Anruf Interesse", status="interesse", naechster_kontakt=tage(-5))
    f_angebot_heute = firma_anlegen(client, "Anruf Angebot heute", status="angebot", naechster_kontakt=tage(0))
    f_angebot_alt = firma_anlegen(client, "Anruf Angebot alt", status="angebot", naechster_kontakt=tage(-2))
    f_chance = firma_anlegen(client, "Anruf Chance", status="chance", naechster_kontakt=tage(-10))
    f_kein = firma_anlegen(client, "Anruf Kein Bedarf", status="kein_bedarf", naechster_kontakt=tage(-30))
    firma_anlegen(client, "Anruf Morgen", status="angebot", naechster_kontakt=tage(1))           # noch nicht fällig
    firma_anlegen(client, "Anruf Inaktiv", status="angebot", naechster_kontakt=tage(-1), aktiv=False)
    als(client, "TVK")
    r = client.get(f"{API}/heute-anrufen")
    assert r.status_code == 200
    body = r.json()
    assert [e["firma_id"] for e in body["eintraege"]] == [
        f_angebot_alt["id"], f_angebot_heute["id"], f_chance["id"], f_interesse["id"], f_kein["id"]
    ]
    assert body["gesamt"] == 5
    erster = body["eintraege"][0]
    assert erster["status"] == {"code": "angebot", "bezeichnung": "Angebot"} and erster["ueberfaellig_tage"] == 2
    assert body["eintraege"][1]["ueberfaellig_tage"] == 0


@pytest.mark.anforderung("K-09")
@pytest.mark.anforderung("K-08")
def test_k09_k08_naechster_kontakt_verschieben_nimmt_firma_aus_der_liste(client, testnutzer):
    f = firma_anlegen(client, "Verschieben", status="chance", naechster_kontakt=tage(0))
    als(client, "TVK")
    assert client.get(f"{API}/heute-anrufen").json()["gesamt"] == 1
    assert client.patch(f"{API}/firmen/{f['id']}", json={"naechster_kontakt": tage(14)}).status_code == 200
    assert client.get(f"{API}/heute-anrufen").json()["gesamt"] == 0


@pytest.mark.anforderung("K-09")
@pytest.mark.anforderung("R-02")
def test_k09_r02_filter_benutzer_und_nur_sichtbare(client, testnutzer):
    tvk, tid = benutzer_id("TVK"), benutzer_id("TID")
    eigene = firma_anlegen(client, "Meine Fällige", betreuer_id=tvk, naechster_kontakt=tage(-1))
    firma_anlegen(client, "Fremde Fällige", betreuer_id=tid, naechster_kontakt=tage(-1))
    als(client, "TVK")
    assert [e["firma_id"] for e in client.get(f"{API}/heute-anrufen", params={"benutzer": tvk}).json()["eintraege"]] == [eigene["id"]]
    assert client.get(f"{API}/heute-anrufen").json()["gesamt"] == 2
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert [e["firma_id"] for e in client.get(f"{API}/heute-anrufen").json()["eintraege"]] == [eigene["id"]]
    assert client.get(f"{API}/heute-anrufen", params={"benutzer": tid}).json()["gesamt"] == 0

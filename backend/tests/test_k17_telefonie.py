"""Telefonie: Anrufer erkennen, Klick zum Wählen, Telefonnotiz [K-17] [K-10] [R-02]. Nur synthetische Nummern."""

import pytest
from sqlalchemy import text

from app.config import einstellungen
from app.db import neue_sitzung
from app.integrationen.telefon import TestAdapter
from app.telefon_dienst import nummer_normalisieren
from tests.hilfen import API, als, benutzer_id, firma_anlegen, recht_entziehen

pytestmark = pytest.mark.anforderung("K-17")
GEHEIM = "telefon-test-geheimnis"


@pytest.fixture
def geheimnis(monkeypatch):
    monkeypatch.setenv("TELEFON_EREIGNIS_GEHEIMNIS", GEHEIM)
    einstellungen.cache_clear()
    yield
    monkeypatch.delenv("TELEFON_EREIGNIS_GEHEIMNIS")
    einstellungen.cache_clear()


def person_mit_durchwahl(client, firma_id: int, nachname: str, durchwahl: str, mobil: str | None = None) -> dict:
    als(client, "TID")
    daten = {"anrede": "Frau", "nachname": nachname, "beschaeftigung": {"firma_id": firma_id, "telefon": durchwahl}}
    if mobil:
        daten["mobil"] = mobil
    r = client.post(f"{API}/personen", json=daten)
    assert r.status_code == 201, r.text
    return r.json()


def nebenstelle_setzen(kuerzel: str, nebenstelle: str) -> None:
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE benutzer SET nebenstelle = :n WHERE kuerzel = :k"), {"n": nebenstelle, "k": kuerzel})
        s.commit()


@pytest.mark.parametrize(
    "roh, erwartet",
    [
        ("0664 / 123 45 67", "+436641234567"),
        ("+43 (0) 1 234 56 78", "+4312345678"),
        ("0043 1 2345678", "+4312345678"),
        ("0049 89 123456", "+4989123456"),
        ("436641234567", "+436641234567"),
        ("+43-1-234-5678-12", "+43123456781" + "2"),
        ("1234", None),
        ("unbekannt", None),
        ("", None),
    ],
)
def test_k17_nummer_e164_normalisieren(roh, erwartet):
    assert nummer_normalisieren(roh, "43") == erwartet


def test_k17_erkennen_person_firma_zentrale(client, testnutzer):
    f = firma_anlegen(client, "Telefonbau Nord GmbH", telefon="+4312345678")
    p = person_mit_durchwahl(client, f["id"], "Ruferin", "+4312345678" + "15", mobil="+436649876543")
    als(client, "TVK")
    # Mobilnummer der Person, beliebig geschrieben
    r = client.get(f"{API}/telefon/erkennen", params={"nummer": "0664 987 65 43"})
    assert r.status_code == 200, r.text
    assert r.json()["nummer"] == "+436649876543"
    assert r.json()["erkannt"] == {"art": "person", "firma": {"id": f["id"], "name": f["name"]}, "person": {"id": p["id"], "name": "Ruferin"}}
    # Firmennummer
    e = client.get(f"{API}/telefon/erkennen", params={"nummer": "01 2345678"}).json()["erkannt"]
    assert e["art"] == "firma" and e["firma"]["id"] == f["id"] and e["person"] is None
    # Durchwahl der Person
    assert client.get(f"{API}/telefon/erkennen", params={"nummer": "+43 1 2345678-15"}).json()["erkannt"]["person"]["id"] == p["id"]
    # unbekannte Durchwahl derselben Zentrale
    e = client.get(f"{API}/telefon/erkennen", params={"nummer": "+43 1 2345678-99"}).json()["erkannt"]
    assert e["art"] == "zentrale" and e["firma"]["id"] == f["id"]
    # unbekannt / ungültig
    assert client.get(f"{API}/telefon/erkennen", params={"nummer": "+43 316 111111"}).json()["erkannt"] is None
    r = client.get(f"{API}/telefon/erkennen", params={"nummer": "12"})
    assert r.status_code == 422 and r.json()["code"] == "nummer_ungueltig"


def test_k17_r02_erkennen_nur_sichtbare_firmen(client, testnutzer):
    firma_anlegen(client, "Geheimtelefon KG", telefon="+4373212345")
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.get(f"{API}/telefon/erkennen", params={"nummer": "0732 12345"}).json()["erkannt"] is None


def test_k17_ereignis_ohne_geheimnis_503_und_falsches_geheimnis_401(client, testnutzer, monkeypatch):
    r = client.post(f"{API}/integrationen/telefon/ereignis", json={"richtung": "eingehend", "rufnummer": "+4312345678"})
    assert r.status_code == 503 and r.json()["code"] == "telefon_nicht_konfiguriert"
    monkeypatch.setenv("TELEFON_EREIGNIS_GEHEIMNIS", GEHEIM)
    einstellungen.cache_clear()
    try:
        r = client.post(f"{API}/integrationen/telefon/ereignis", json={"richtung": "eingehend", "rufnummer": "+4312345678"},
                        headers={"X-Telefon-Geheimnis": "falsch"})
        assert r.status_code == 401 and r.json()["code"] == "geheimnis_ungueltig"
        r = client.post(f"{API}/integrationen/telefon/ereignis", json={"richtung": "eingehend", "rufnummer": "+4312345678"})
        assert r.status_code == 401
    finally:
        monkeypatch.delenv("TELEFON_EREIGNIS_GEHEIMNIS")
        einstellungen.cache_clear()


def test_k17_ereignis_erkennt_anrufer_ohne_doppelte_und_notiz_im_verlauf(client, testnutzer, geheimnis):
    f = firma_anlegen(client, "Anrufer Süd GmbH", telefon="+43316123456")
    p = person_mit_durchwahl(client, f["id"], "Klingel", "+4331612345622")
    nebenstelle_setzen("TVK", "22")
    client.cookies.clear()
    kopf = {"X-Telefon-Geheimnis": GEHEIM}
    ereignis = {"richtung": "eingehend", "rufnummer": "0316 123456-22", "nebenstelle": "22", "anlage_ref": "anl-4711"}
    r = client.post(f"{API}/integrationen/telefon/ereignis", json=ereignis, headers=kopf)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["neu"] and body["rufnummer"] == "+4331612345622" and body["benutzer_id"] == benutzer_id("TVK")
    assert body["treffer"][0]["person"]["id"] == p["id"]
    # Ende des Gesprächs: gleiche anlage_ref -> derselbe Anruf
    r = client.post(f"{API}/integrationen/telefon/ereignis", json={**ereignis, "dauer_sekunden": 95, "angenommen": True}, headers=kopf)
    assert r.status_code == 200 and r.json()["anruf_id"] == body["anruf_id"] and not r.json()["neu"]
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM anruf")).scalar() == 1
    # Mitarbeiter sieht den Anruf mit erkanntem Anrufer und schreibt die Telefonnotiz
    als(client, "TVK")
    anrufe = client.get(f"{API}/anrufe", params={"richtung": "eingehend"}).json()["eintraege"]
    assert len(anrufe) == 1 and anrufe[0]["erkannt_firma"]["id"] == f["id"] and anrufe[0]["dauer_sekunden"] == 95
    r = client.post(f"{API}/anrufe/{body['anruf_id']}/notiz", json={"text": "Will Angebot für Hallenlicht."})
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["art"]["code"] == "telefon" and v["anruf_id"] == body["anruf_id"] and v["firma"]["id"] == f["id"]
    assert v["person"]["id"] == p["id"] and v["quelle"] == "telefonanlage"
    verlauf = client.get(f"{API}/firmen/{f['id']}/verlauf").json()["eintraege"]
    assert [e["id"] for e in verlauf] == [v["id"]]
    assert client.get(f"{API}/anrufe/{body['anruf_id']}").json()["verlauf_ids"] == [v["id"]]


def test_k17_unbekannter_anrufer_notiz_braucht_firma(client, testnutzer, geheimnis):
    f = firma_anlegen(client, "Zuordnung Später KG")
    nebenstelle_setzen("TVK", "23")
    client.cookies.clear()
    r = client.post(
        f"{API}/integrationen/telefon/ereignis",
        json={"richtung": "eingehend", "rufnummer": "+43 512 999999", "nebenstelle": "23"},
        headers={"X-Telefon-Geheimnis": GEHEIM},
    )
    anruf_id = r.json()["anruf_id"]
    assert r.json()["treffer"] == []
    als(client, "TVK")
    r = client.post(f"{API}/anrufe/{anruf_id}/notiz", json={"text": "Neuer Interessent."})
    assert r.status_code == 422 and r.json()["code"] == "firma_fehlt"
    r = client.post(f"{API}/anrufe/{anruf_id}/notiz", json={"text": "Neuer Interessent.", "firma_id": f["id"]})
    assert r.status_code == 201 and r.json()["firma"]["id"] == f["id"]


def test_k17_klick_zum_waehlen_test_und_tel_link(client, testnutzer, monkeypatch):
    f = firma_anlegen(client, "Wählbar GmbH", telefon="+43662123456")
    nebenstelle_setzen("TVK", "31")
    als(client, "TVK")
    TestAdapter.PROTOKOLL.clear()
    r = client.post(f"{API}/telefon/waehlen", json={"nummer": "0662 123456"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body == {"adapter": "test", "status": "gewaehlt", "nummer": "+43662123456", "tel_link": "tel:+43662123456", "anruf_id": body["anruf_id"]}
    assert TestAdapter.PROTOKOLL[-1]["nebenstelle"] == "31" and TestAdapter.PROTOKOLL[-1]["rufnummer"] == "+43662123456"
    anruf = client.get(f"{API}/anrufe/{body['anruf_id']}").json()
    assert anruf["richtung"] == "ausgehend" and anruf["erkannt_firma"]["id"] == f["id"]
    # Telefonnotiz zum ausgehenden Anruf
    v = client.post(f"{API}/anrufe/{body['anruf_id']}/notiz", json={"text": "Rückruf vereinbart."}).json()
    assert v["anruf_id"] == body["anruf_id"] and v["betreff"] == "Anruf bei +43662123456"
    # tel_link: Oberfläche wählt selbst
    monkeypatch.setenv("TELEFON_ADAPTER", "tel_link")
    einstellungen.cache_clear()
    try:
        r = client.post(f"{API}/telefon/waehlen", json={"nummer": "+43662123456"})
        assert r.json()["status"] == "tel_link" and r.json()["tel_link"] == "tel:+43662123456"
        monkeypatch.setenv("TELEFON_ADAPTER", "beispielanlage")
        einstellungen.cache_clear()
        r = client.post(f"{API}/telefon/waehlen", json={"nummer": "+43662123456"})
        assert r.status_code == 503 and r.json()["code"] == "telefon_nicht_konfiguriert"
        assert client.post(f"{API}/telefon/testanruf", json={"rufnummer": "+43662123456"}).status_code == 409
    finally:
        monkeypatch.delenv("TELEFON_ADAPTER")
        einstellungen.cache_clear()
    assert client.post(f"{API}/telefon/waehlen", json={"nummer": "abc"}).json()["code"] == "nummer_ungueltig"


def test_k17_testanruf_simulieren(client, testnutzer):
    f = firma_anlegen(client, "Simuliert AG", telefon="+43732555666")
    als(client, "TVK")
    r = client.post(f"{API}/telefon/testanruf", json={"rufnummer": "0732 555666"})
    assert r.status_code == 201, r.text
    assert r.json()["richtung"] == "eingehend" and r.json()["erkannt_firma"]["id"] == f["id"]
    assert client.get(f"{API}/anrufe").json()["gesamt"] == 1


def test_k17_telefonnotiz_braucht_recht(client, testnutzer):
    firma_anlegen(client, "Recht Telefon KG", telefon="+43732555777")
    als(client, "TEA")
    a = client.post(f"{API}/telefon/testanruf", json={"rufnummer": "+43732555777"}).json()
    assert client.post(f"{API}/anrufe/{a['id']}/notiz", json={"text": "x"}).status_code == 403

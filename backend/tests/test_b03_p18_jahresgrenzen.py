"""Unplausible Jahreszahlen ergeben 422 `validierung` statt 500 (Befunde B-B1, B-B2 aus der Abnahme Block B).

[B-01] [B-02] [B-03] [P-18]: Die Bestellnummer trägt das Geschäftsjahr zweistellig (B-JJJJ), eindeutig nur innerhalb
eines Jahrhunderts. Lieferdatum und Stichtag 2000-01-01 bis 2099-12-31, Geschäftsjahre 2000 bis 2098, Bestelldatum
in diesen Geschäftsjahren (2000-07-01 bis 2099-06-30).
Nur synthetische Testdaten.
"""

import pytest

from tests.hilfen import API, als
from tests.hilfen_bestellungen import bestellung_anlegen, bestellung_daten, grunddaten, lieferung_anlegen


def _feld_422(r, feld: str):
    assert r.status_code == 422, r.text
    j = r.json()
    assert j["code"] == "validierung"
    assert any(d["feld"].endswith(feld) for d in j["details"]), j


@pytest.mark.anforderung("B-03")
@pytest.mark.parametrize("gj", ["1", "-5", "1999", "2099", "9999", "99999999999"])
def test_b03_gj_ausserhalb_422(client, testnutzer, gj):
    als(client, "TVK")
    _feld_422(client.get(f"{API}/bestellungen/vergleich", params={"gj": gj}), "gj")
    _feld_422(client.get(f"{API}/bestellungen", params={"gj": gj}), "gj")


@pytest.mark.anforderung("B-03")
@pytest.mark.parametrize("stichtag", ["0001-01-01", "1999-12-31", "2100-01-01", "9999-12-31"])
def test_b03_stichtag_ausserhalb_422(client, testnutzer, stichtag):
    als(client, "TVK")
    _feld_422(client.get(f"{API}/bestellungen/vergleich", params={"stichtag": stichtag}), "stichtag")


@pytest.mark.anforderung("B-03")
def test_b03_grenzwerte_erlaubt(client, testnutzer):
    als(client, "TVK")
    for gj in (2000, 2098):
        assert client.get(f"{API}/bestellungen/vergleich", params={"gj": gj}).status_code == 200
        assert client.get(f"{API}/bestellungen", params={"gj": gj}).status_code == 200
    for stichtag in ("2000-01-01", "2099-12-31"):
        assert client.get(f"{API}/bestellungen/vergleich", params={"stichtag": stichtag}).status_code == 200


@pytest.mark.anforderung("B-01")
def test_b01_bestelldatum_ausserhalb_422_keine_nummer(client, testnutzer):
    d = grunddaten(client)
    als(client, "TVK")
    # 2000-06-30 wäre GJ 1999 (Kurzform 9900 wie GJ 2099), 2099-07-01 wäre GJ 2099
    for datum in ("0001-01-01", "1999-12-31", "2000-06-30", "2099-07-01", "2100-01-01", "9999-12-31"):
        _feld_422(client.post(f"{API}/bestellungen", json=bestellung_daten(d, bestelldatum=datum)), "bestelldatum")
    # Grenztage gehen, die Nummer trägt das richtige Geschäftsjahr
    erste = bestellung_anlegen(client, d, bestelldatum="2000-07-01")
    assert (erste["nummer"], erste["geschaeftsjahr"]) == ("B-0001-001", 2000)
    letzte = bestellung_anlegen(client, d, bestelldatum="2099-06-30")
    assert (letzte["nummer"], letzte["geschaeftsjahr"]) == ("B-9899-001", 2098)
    b = bestellung_anlegen(client, d, bestelldatum="2026-12-22")
    _feld_422(client.patch(f"{API}/bestellungen/{b['id']}", json={"bestelldatum": "9999-12-31"}), "bestelldatum")


@pytest.mark.anforderung("P-18")
def test_p18_lieferdatum_ausserhalb_422(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d, bestelldatum="2026-12-22")
    for datum in ("2100-01-01", "9999-12-31"):
        _feld_422(client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": datum, "garantie_monate": 24}),
                  "lieferdatum")
    lf = lieferung_anlegen(client, b["id"], lieferdatum="2099-12-31", garantie_monate=1200)
    assert lf["garantie_bis"] == "2199-12-31"
    _feld_422(client.patch(f"{API}/lieferungen/{lf['id']}", json={"lieferdatum": "9999-12-31"}), "lieferdatum")

"""Filter nach Geschäftsjahr (1.7. bis 30.6.) und Vorjahresvergleich [B-03] (Architektur 13.5, 13.7, Startwert Frage 34).

Nur synthetische Testdaten.
"""

from datetime import date

import pytest

from app.bestellung_dienst import tag_im_gj, zeitraeume
from tests.hilfen import API, als, benutzer_id
from tests.hilfen_bestellungen import bestellung_anlegen, grunddaten, lieferung_anlegen

pytestmark = pytest.mark.anforderung("B-03")


def test_b03_zeitraeume_gleicher_zeitraum_und_ganzes_jahr():
    # laufendes GJ, Stichtag 15.12.2026: gleicher Zeitraum im Vorjahr
    assert zeitraeume(2026, date(2026, 12, 15), None) == (
        "zeitraum", (date(2026, 7, 1), date(2026, 12, 15)), (date(2025, 7, 1), date(2025, 12, 15)))
    # Stichtag 29.2.2028 (GJ 2027) -> Vorjahr 28.2.2027
    assert zeitraeume(2027, date(2028, 2, 29), None)[2] == (date(2026, 7, 1), date(2027, 2, 28))
    # abgeschlossenes GJ: ganzes Jahr gegen ganzes Vorjahr
    assert zeitraeume(2025, date(2026, 12, 15), None) == (
        "ganzes_jahr", (date(2025, 7, 1), date(2026, 6, 30)), (date(2024, 7, 1), date(2025, 6, 30)))
    # umschaltbar
    assert zeitraeume(2026, date(2026, 12, 15), "ganzes_jahr")[1] == (date(2026, 7, 1), date(2027, 6, 30))
    assert zeitraeume(2025, date(2026, 12, 15), "zeitraum")[1:] == ((date(2025, 7, 1), date(2025, 12, 15)), (date(2024, 7, 1), date(2024, 12, 15)))
    assert tag_im_gj(date(2027, 3, 1), 2025) == date(2026, 3, 1)


def test_b03_filter_geschaeftsjahr_grenzen(client, testnutzer):
    d = grunddaten(client)
    ids = {datum: bestellung_anlegen(client, d, bestelldatum=datum)["id"]
           for datum in ("2026-06-30", "2026-07-01", "2027-06-30", "2027-07-01")}
    treffer = {x["id"] for x in client.get(f"{API}/bestellungen", params={"gj": 2026}).json()["eintraege"]}
    assert treffer == {ids["2026-07-01"], ids["2027-06-30"]}
    assert {x["id"] for x in client.get(f"{API}/bestellungen", params={"gj": 2025}).json()["eintraege"]} == {ids["2026-06-30"]}


def test_b03_geschaeftsjahr_wechsel_beim_datum_422(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d, bestelldatum="2026-12-22")
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"bestelldatum": "2027-06-30"})
    assert r.status_code == 200 and r.json()["nummer"] == b["nummer"]
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"bestelldatum": "2027-07-01"})
    assert r.status_code == 422 and r.json()["code"] == "geschaeftsjahr_wechsel"
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"bestelldatum": "2026-06-30"})
    assert r.status_code == 422 and r.json()["code"] == "geschaeftsjahr_wechsel"
    from sqlalchemy import text

    from app.db import neue_sitzung

    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="geschaeftsjahr_wechsel"):
        s.execute(text("UPDATE bestellung SET bestelldatum = '2027-07-01' WHERE id = :b"), {"b": b["id"]})


def _daten_fuer_vergleich(client) -> dict:
    d = grunddaten(client)
    # GJ 2026 bis Stichtag 15.12.2026: zwei mit EK, eine ohne EK, eine stornierte; eine nach dem Stichtag
    bestellung_anlegen(client, d, bestelldatum="2026-07-10", vk_netto=10000, ek_netto=7000)
    bestellung_anlegen(client, d, bestelldatum="2026-12-15", vk_netto=5000, ek_netto=4000)
    bestellung_anlegen(client, d, bestelldatum="2026-09-01", vk_netto=2000, ek_netto=...)
    st = bestellung_anlegen(client, d, bestelldatum="2026-08-01", vk_netto=99999, ek_netto=1)
    r = client.post(f"{API}/bestellungen/{st['id']}/stornieren", json={"grund": "Fehleingabe"})
    assert r.status_code == 200
    bestellung_anlegen(client, d, bestelldatum="2026-12-16", vk_netto=50000, ek_netto=1000)
    # Vorjahr GJ 2025: bis 15.12.2025 eine, danach eine
    bestellung_anlegen(client, d, bestelldatum="2025-12-15", vk_netto=8000, ek_netto=6000)
    bestellung_anlegen(client, d, bestelldatum="2026-03-01", vk_netto=4000, ek_netto=3000)
    return d


def test_b03_vorjahresvergleich_gleicher_zeitraum(client, testnutzer):
    _daten_fuer_vergleich(client)
    als(client, "TVK")
    r = client.get(f"{API}/bestellungen/vergleich", params={"gj": 2026, "stichtag": "2026-12-15"})
    assert r.status_code == 200, r.text
    v = r.json()
    assert (v["gj"], v["vorjahr"], v["vergleich"], v["stichtag"]) == (2026, 2025, "zeitraum", "2026-12-15")
    assert v["zeitraum"] == {"von": "2026-07-01", "bis": "2026-12-15"}
    assert v["vorjahr_zeitraum"] == {"von": "2025-07-01", "bis": "2025-12-15"}
    # stornierte zählen nicht; Marge nur über Bestellungen mit EK; anzahl_ohne_ek
    assert v["aktuell"] == {"anzahl": 3, "vk_netto": 17000.0, "ek_netto": 11000.0, "marge_eur": 4000.0, "marge_pct": 26.67, "anzahl_ohne_ek": 1}
    assert v["vorjahr_werte"] == {"anzahl": 1, "vk_netto": 8000.0, "ek_netto": 6000.0, "marge_eur": 2000.0, "marge_pct": 25.0, "anzahl_ohne_ek": 0}
    ve = v["veraenderung"]
    assert (ve["anzahl"], ve["anzahl_pct"], ve["vk_netto"], ve["vk_pct"]) == (2, 200.0, 9000.0, 112.5)
    assert (ve["marge_eur"], ve["marge_eur_pct"], ve["marge_pct_punkte"]) == (2000.0, 100.0, 1.67)
    # Monatsreihe Juli bis Dezember (Stichtagsmonat)
    assert [m["monat"] for m in v["monate"]] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    assert v["monate"][0]["aktuell"] == {"anzahl": 1, "vk_netto": 10000.0, "marge_eur": 3000.0}
    assert v["monate"][5]["vorjahr_werte"] == {"anzahl": 1, "vk_netto": 8000.0, "marge_eur": 2000.0}
    assert v["monate"][1]["aktuell"]["anzahl"] == 0   # stornierte August-Bestellung zählt nicht
    # ganzes Jahr
    v = client.get(f"{API}/bestellungen/vergleich", params={"gj": 2026, "stichtag": "2026-12-15", "vergleich": "ganzes_jahr"}).json()
    assert v["aktuell"]["anzahl"] == 4 and v["vorjahr_werte"]["anzahl"] == 2 and len(v["monate"]) == 12
    # abgeschlossenes GJ: Standard ganzes Jahr, Vorjahr ohne Bestellungen -> Prozent null
    v = client.get(f"{API}/bestellungen/vergleich", params={"gj": 2025, "stichtag": "2026-12-15"}).json()
    assert v["vergleich"] == "ganzes_jahr" and v["aktuell"]["anzahl"] == 2 and v["vorjahr_werte"]["anzahl"] == 0
    assert v["veraenderung"]["vk_pct"] is None and v["veraenderung"]["marge_pct_punkte"] is None
    # nur stornierte -> leere Summen
    v = client.get(f"{API}/bestellungen/vergleich", params={"gj": 2026, "stichtag": "2026-12-15", "lieferstatus": "storniert"}).json()
    assert v["aktuell"]["anzahl"] == 0 and v["aktuell"]["vk_netto"] == 0.0
    # gleiche Filter wie die Liste
    v = client.get(f"{API}/bestellungen/vergleich", params={"gj": 2026, "stichtag": "2026-12-15", "verkaeufer_id": benutzer_id("TGF")}).json()
    assert v["aktuell"]["anzahl"] == 0
    assert client.get(f"{API}/bestellungen/vergleich", params={"vergleich": "monat"}).status_code == 422
    # ohne gj: laufendes Geschäftsjahr (aus dem Stichtag)
    assert client.get(f"{API}/bestellungen/vergleich", params={"stichtag": "2026-12-15"}).json()["gj"] == 2026


def test_b03_lieferstatus_filter_und_teilgeliefert(client, testnutzer):
    d = grunddaten(client)
    offen = bestellung_anlegen(client, d)
    teil = bestellung_anlegen(client, d)
    lieferung_anlegen(client, teil["id"])
    voll = bestellung_anlegen(client, d)
    lieferung_anlegen(client, voll["id"], letzte_lieferung=True)
    def ids(*status):
        return {x["id"] for x in client.get(f"{API}/bestellungen", params={"lieferstatus": list(status)}).json()["eintraege"]}
    assert ids("offen") == {offen["id"]}
    assert ids("teilgeliefert") == {teil["id"]}
    assert ids("geliefert", "teilgeliefert") == {teil["id"], voll["id"]}
    assert client.get(f"{API}/bestellungen", params={"lieferstatus": "unbekannt"}).status_code == 422

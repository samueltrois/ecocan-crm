"""Aufschlagsfaktor je Produktgruppe und Vertriebsweg, im Projekt anpassbar [A-02] [R-02] (Architektur 12.3, 12.10).

Nur synthetische Testdaten.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.angebot_dienst import geld, menge_runden, vk_aus_faktor
from app.db import neue_sitzung
from tests.hilfen import API, als, projekt_anlegen_api, recht_entziehen
from tests.hilfen_angebote import angebot_anlegen, artikel_anlegen, ek_schluessel_in, grunddaten, pos, positionen, sql

pytestmark = pytest.mark.anforderung("A-02")


def test_a02_kaufmaennisch_gerundet_84_5_mal_1_45_ist_122_53(client, testnutzer):
    from decimal import Decimal

    assert vk_aus_faktor(Decimal("84.5"), Decimal("1.45")) == Decimal("122.53")   # Python round() ergäbe 122.52
    assert geld(Decimal("0.125")) == Decimal("0.13") and menge_runden(Decimal("4.5"), "Stk") == Decimal("5")
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    p = positionen(client, a["id"], [pos(menge=12, ek_einzel=84.5, produktgruppe="leuchten")])["positionen"][0]
    assert (p["vk_einzel"], p["faktor"], p["faktor_quelle"]) == (122.53, 1.45, "standard")
    p = positionen(client, a["id"], [pos(menge=12, ek_einzel=84.5, faktor=1.45)])["positionen"][0]
    assert (p["vk_einzel"], p["faktor_quelle"], p["vk_gesamt"]) == (122.53, "manuell", 1470.36)


def test_a02_reihenfolge_manuell_projekt_standard_keiner(client, testnutzer):
    d = grunddaten(client)
    proj = projekt_anlegen_api(client, "Faktorprojekt", vertriebsweg="direkt", firma_id=d["firma"]["id"])
    als(client, "TVK")
    r = client.put(f"{API}/projekte/{proj['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.38}])
    assert r.status_code == 200, r.text
    a = angebot_anlegen(client, d["firma"]["id"], projekt_id=proj["id"])
    ps = positionen(client, a["id"], [
        pos("Manuell", 1, ek_einzel=100, faktor=1.6, produktgruppe="leuchten"),
        pos("Projekt", 1, ek_einzel=100, produktgruppe="leuchten"),
        pos("Standard", 1, ek_einzel=100, produktgruppe="zubehoer"),
        pos("VK direkt", 1, ek_einzel=100, vk_einzel=99.99),
    ])["positionen"]
    assert [(p["faktor"], p["faktor_quelle"], p["vk_einzel"]) for p in ps] == [
        (1.6, "manuell", 160.0), (1.38, "projekt", 138.0), (1.5, "standard", 150.0), (None, None, 99.99)]
    # Stufe 4: kein Faktor -> 422 preis_fehlt, kein stiller Rückfall auf 1,0
    als(client, "TGF")
    pg = next(g for g in client.get(f"{API}/produktgruppen").json() if g["code"] == "zubehoer")
    assert client.put(f"{API}/produktgruppen/{pg['id']}/faktoren", json=[{"vertriebsweg": "elektriker", "faktor": 1.35}]).status_code == 200
    als(client, "TVK")
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("Neu", 1, ek_einzel=10, produktgruppe="zubehoer")]})
    assert r.status_code == 422 and r.json()["code"] == "preis_fehlt"
    assert r.json()["details"] == {"pos_nr": 1, "grund": "faktor_fehlt"}
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("Ohne Gruppe", 1, ek_einzel=10)]})
    assert r.json()["details"] == {"pos_nr": 1, "grund": "ohne_produktgruppe"}
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("Ohne EK", 1, produktgruppe="leuchten")]})
    assert r.json()["details"] == {"pos_nr": 1, "grund": "ek_fehlt"}
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("Faktor ohne EK", 1, faktor=1.2)]})
    assert r.status_code == 422 and r.json()["code"] == "faktor_ohne_ek"
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("Falscher VK", 1, ek_einzel=10, faktor=1.2, vk_einzel=13)]})
    assert r.status_code == 422 and r.json()["code"] == "validierung"


def test_a02_projektfaktor_gilt_nicht_bei_anderem_vertriebsweg(client, testnutzer):
    d = grunddaten(client)
    proj = projekt_anlegen_api(client, "Elektrikerprojekt", vertriebsweg="elektriker", firma_id=d["firma"]["id"])
    als(client, "TVK")
    client.put(f"{API}/projekte/{proj['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.2}])
    ueber_elektriker = angebot_anlegen(client, d["firma"]["id"], projekt_id=proj["id"], vertriebsweg=None)
    direkt = angebot_anlegen(client, d["firma"]["id"], projekt_id=proj["id"], vertriebsweg="direkt")
    p1 = positionen(client, ueber_elektriker["id"], [pos(ek_einzel=100, produktgruppe="leuchten")])["positionen"][0]
    p2 = positionen(client, direkt["id"], [pos(ek_einzel=100, produktgruppe="leuchten")])["positionen"][0]
    assert (p1["faktor"], p1["faktor_quelle"]) == (1.2, "projekt")
    assert (p2["faktor"], p2["faktor_quelle"]) == (1.45, "standard")   # direkt höher (A-02)
    # Standard über Elektriker niedriger als direkt
    ohne = angebot_anlegen(client, d["firma"]["id"], vertriebsweg="elektriker")
    assert positionen(client, ohne["id"], [pos(ek_einzel=100, produktgruppe="leuchten")])["positionen"][0]["faktor"] == 1.3


def test_a02_check_vk_gleich_ek_mal_faktor_in_der_datenbank(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(ek_einzel=84.5, produktgruppe="leuchten")])
    with neue_sitzung(kanal="web") as s:
        with pytest.raises(IntegrityError, match="angebot_position_faktor_ck"):
            s.execute(text("UPDATE angebot_position SET vk_einzel = 122.52"))
        s.rollback()
        with pytest.raises(IntegrityError, match="angebot_position_faktor_ck"):
            s.execute(text("UPDATE angebot_position SET faktor_quelle = NULL"))


def test_a02_faktoren_anwenden_laesst_manuelle_stehen_und_wirkt_nicht_rueckwirkend(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    ps = positionen(client, a["id"], [
        pos("Standard", 1, ek_einzel=100, produktgruppe="leuchten"),
        pos("Manuell", 1, ek_einzel=100, faktor=1.7, produktgruppe="leuchten"),
        pos("Direkt", 1, ek_einzel=100, vk_einzel=111, produktgruppe="leuchten"),
    ])["positionen"]
    als(client, "TGF")
    pg = next(g for g in client.get(f"{API}/produktgruppen").json() if g["code"] == "leuchten")
    client.put(f"{API}/produktgruppen/{pg['id']}/faktoren", json=[{"vertriebsweg": "direkt", "faktor": 1.55}])
    als(client, "TVK")
    # Erneutes Speichern derselben Liste rechnet nicht still neu (12.3, nicht rückwirkend)
    gleich = positionen(client, a["id"], [{k: p[k] for k in ("id", "text", "menge", "vk_einzel", "faktor", "ek_einzel")} | {
        "produktgruppe": "leuchten"} for p in ps])["positionen"]
    assert [(p["faktor"], p["faktor_quelle"], p["vk_einzel"]) for p in gleich] == [
        (1.45, "standard", 145.0), (1.7, "manuell", 170.0), (None, None, 111.0)]
    r = client.post(f"{API}/angebote/{a['id']}/faktoren-anwenden")
    assert r.status_code == 200, r.text
    assert r.json()["geaendert"] == [1]
    assert [(p["faktor"], p["vk_einzel"]) for p in r.json()["positionen"]] == [(1.55, 155.0), (1.7, 170.0), (None, 111.0)]


def test_a02_positionen_ersetzen_reihenfolge_und_loeschen(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    ps = positionen(client, a["id"], [pos("A", 1, vk_einzel=1), pos("B", 1, vk_einzel=2), pos("C", 1, vk_einzel=3)])["positionen"]
    neu = positionen(client, a["id"], [
        {"id": ps[2]["id"], "text": "C", "menge": 1, "vk_einzel": 3},
        {"text": "D", "menge": 1, "vk_einzel": 4},
        {"id": ps[0]["id"], "text": "A", "menge": 1, "vk_einzel": 1},
    ])["positionen"]
    assert [(p["pos_nr"], p["text"]) for p in neu] == [(1, "C"), (2, "D"), (3, "A")]
    assert neu[0]["id"] == ps[2]["id"] and neu[2]["id"] == ps[0]["id"]
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [{"id": 999999, "text": "X", "menge": 1, "vk_einzel": 1}]})
    assert r.status_code == 404
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("X", 1, vk_einzel=1.00001)]})
    assert r.status_code == 422   # höchstens 4 Nachkommastellen


def test_a02_artikel_schlaegt_ek_einheit_und_gruppe_vor(client, testnutzer):
    d = grunddaten(client)
    art = artikel_anlegen("Panel 60x60", ek=84.5, gruppe="leuchten", nummer="P6060")
    a = angebot_anlegen(client, d["firma"]["id"])
    p = positionen(client, a["id"], [pos("Panel 60x60", 2, artikel_id=art)])["positionen"][0]
    assert (p["ek_einzel"], p["vk_einzel"], p["produktgruppe"]["code"], p["artikel"]["artikelnummer"]) == (84.5, 122.53, "leuchten", "P6060")
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("X", 1, artikel_id=424242)]})
    assert r.status_code == 422 and r.json()["code"] == "artikel_unbekannt"
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("X", 1, vk_einzel=1, produktgruppe="gibtsnicht")]})
    assert r.status_code == 422 and r.json()["code"] == "produktgruppe_unbekannt"


@pytest.mark.anforderung("R-02")
def test_a02_r02_ohne_ek_recht_kein_ek_kein_faktor_aber_verborgener_ek_bleibt(client, testnutzer):
    d = grunddaten(client)
    art = artikel_anlegen("Panel 60x60", ek=84.5, gruppe="leuchten")
    a = angebot_anlegen(client, d["firma"]["id"])
    ps = positionen(client, a["id"], [pos("Gerechnet", 2, ek_einzel=100, produktgruppe="leuchten"),
                                      pos("Zweite", 1, ek_einzel=50, produktgruppe="leuchten")])["positionen"]
    recht_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    sicht = client.get(f"{API}/angebote/{a['id']}").json()
    assert ek_schluessel_in(sicht) == [] and sicht["kalkulation"]["vk_netto"] == 362.5
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("X", 1, ek_einzel=1, vk_einzel=2)]})
    assert r.status_code == 403 and r.json()["code"] == "ek_recht_noetig"
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("X", 1, faktor=1.2)]})
    assert r.status_code == 403
    # Positionen mit id behalten EK und Faktor; geänderter VK -> VK direkt, EK bleibt; Artikel -> EK verborgen gerechnet
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [
        {"id": ps[0]["id"], "text": "Gerechnet", "menge": 3, "vk_einzel": 145},
        {"id": ps[1]["id"], "text": "Zweite", "menge": 1, "vk_einzel": 70},
        pos("Vom Artikel", 1, artikel_id=art),
    ]})
    assert r.status_code == 200, r.text
    assert ek_schluessel_in(r.json()) == []
    assert [p["vk_einzel"] for p in r.json()["positionen"]] == [145.0, 70.0, 122.53]
    zeilen = sql("SELECT json_agg(json_build_array(ek_einzel, faktor, faktor_quelle) ORDER BY pos_nr) FROM angebot_position")
    assert zeilen == [[100.0, 1.45, "standard"], [50.0, None, None], [84.5, 1.45, "standard"]]
    assert client.get(f"{API}/produktgruppen/faktoren").status_code == 403
    assert client.put(f"{API}/projekte/1/faktoren", json=[]).status_code in (403, 404)


def test_a02_produktgruppen_und_faktoren_verwalten(client, testnutzer):
    grunddaten(client)
    als(client, "TGF")
    r = client.post(f"{API}/produktgruppen", json={"code": "leuchten", "name": "Doppelt"})
    assert r.status_code == 409 and r.json()["code"] == "code_doppelt"
    matrix = client.get(f"{API}/produktgruppen/faktoren").json()
    assert {(m["produktgruppe"]["code"], m["vertriebsweg"]["code"], m["faktor"]) for m in matrix} >= {
        ("leuchten", "direkt", 1.45), ("leuchten", "elektriker", 1.3)}
    pg = client.get(f"{API}/produktgruppen").json()[0]
    assert client.patch(f"{API}/produktgruppen/{pg['id']}", json={"name": "Neu", "aktiv": False}).json() == {**pg, "name": "Neu", "aktiv": False}
    r = client.put(f"{API}/produktgruppen/{pg['id']}/faktoren", json=[{"vertriebsweg": "direkt", "faktor": 0}])
    assert r.status_code == 422
    r = client.put(f"{API}/produktgruppen/{pg['id']}/faktoren", json=[{"vertriebsweg": "direkt", "faktor": 1.2345}])
    assert r.status_code == 422   # höchstens 3 Nachkommastellen
    als(client, "TVK")   # ohne einstellungen.verwalten
    assert client.post(f"{API}/produktgruppen", json={"code": "neu", "name": "Neu"}).status_code == 403
    assert client.put(f"{API}/produktgruppen/{pg['id']}/faktoren", json=[]).status_code == 403
    assert len(client.get(f"{API}/produktgruppen").json()) == 3


@pytest.mark.anforderung("R-02")
def test_a02_r02_projektfaktoren_ohne_ek_recht_ohne_faktor(client, testnutzer):
    d = grunddaten(client)
    proj = projekt_anlegen_api(client, "Faktorprojekt", firma_id=d["firma"]["id"])
    als(client, "TVK")
    r = client.put(f"{API}/projekte/{proj['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.38}])
    assert r.json() == [{"produktgruppe": {"code": "leuchten", "name": "Leuchten"}, "faktor": 1.38}]
    r = client.put(f"{API}/projekte/{proj['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.3}, {"produktgruppe": "leuchten", "faktor": 1.2}])
    assert r.status_code == 422
    recht_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    assert client.get(f"{API}/projekte/{proj['id']}/faktoren").json() == [{"produktgruppe": {"code": "leuchten", "name": "Leuchten"}}]
    assert client.put(f"{API}/projekte/{proj['id']}/faktoren", json=[]).status_code == 403

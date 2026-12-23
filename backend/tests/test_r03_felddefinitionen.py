"""Eigene Felder verwalten: GET/POST/PATCH/DELETE /felddefinitionen [R-03] [R-02] [T-04] [T-08].

Nur synthetische Daten.
"""

import pytest

from tests.hilfen import API, als, als_admin, feld_anlegen, firma_anlegen
from tests.hilfen_r import feld_api, felder_recht_geben, sql


@pytest.mark.anforderung("R-03")
def test_r03_felder_verwalten_in_keiner_rollenvorlage():
    assert sql("SELECT count(*) FROM rollenvorlage_recht WHERE recht_code = 'felder.verwalten'") == 0


@pytest.mark.anforderung("R-03")
def test_r03_ohne_felder_verwalten_403_auch_als_gf_und_admin(client, testnutzer):
    for anmelden in (lambda: als(client, "TGF"), lambda: als_admin(client), lambda: als(client, "TVK")):
        anmelden()
        r = client.post(f"{API}/felddefinitionen", json={"objekt": "firma", "code": "region", "bezeichnung": "Region", "datentyp": "text"})
        assert r.status_code == 403 and r.json()["details"] == {"recht": "felder.verwalten"}, r.text
    # lesen dürfen alle Angemeldeten
    assert client.get(f"{API}/felddefinitionen").status_code == 200


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("R-02")
@pytest.mark.anforderung("T-04")
def test_r03_r02_anlegen_pruefungen(client, testnutzer):
    felder_recht_geben(client, "TGF")
    als(client, "TGF")
    f = feld_api(client, "firma", "region", "auswahl", auswahlliste="klassifizierung", bezeichnung="Region",
                 uebersetzungen={"it": "Regione"}, sortierung=20)
    assert f["objekt"] == "firma" and f["code"] == "region" and f["aktiv"] is True and f["pflicht"] is False
    assert f["uebersetzungen"] == {"it": "Regione"} and f["erstellt_von"]["kuerzel"] == "TGF"
    assert f["anzahl_werte"] == 0 and f["anzahl_ohne_wert"] is None
    # gleicher Code am gleichen Objekt 409, an anderem Objekt erlaubt
    r = client.post(f"{API}/felddefinitionen", json={"objekt": "firma", "code": "region", "bezeichnung": "Region 2", "datentyp": "text"})
    assert r.status_code == 409 and r.json()["code"] == "feld_vorhanden"
    feld_api(client, "projekt", "region", "text")
    # [R-02] reservierte Codes, Spaltennamen
    for code, objekt in (("ek_test", "angebot"), ("marge_plan", "projekt"), ("materialmarge", "angebot"), ("faktor_x", "bestellung"),
                         ("name", "firma"), ("nachname", "person"), ("status", "lead")):
        r = client.post(f"{API}/felddefinitionen", json={"objekt": objekt, "code": code, "bezeichnung": "X", "datentyp": "zahl"})
        assert r.status_code == 422 and r.json()["code"] == "feldcode_reserviert", (code, r.text)
    # Liste genau bei Auswahl-Typen, muss existieren
    for daten in ({"datentyp": "auswahl"}, {"datentyp": "text", "auswahlliste": "klassifizierung"}):
        r = client.post(f"{API}/felddefinitionen", json={"objekt": "lead", "code": "x", "bezeichnung": "X", **daten})
        assert r.status_code == 422 and r.json()["code"] == "validierung", r.text
    r = client.post(f"{API}/felddefinitionen", json={"objekt": "lead", "code": "x", "bezeichnung": "X", "datentyp": "auswahl", "auswahlliste": "gibt_es_nicht"})
    assert r.status_code == 422 and r.json()["code"] == "auswahlliste_unbekannt"
    # Format des Codes, unbekanntes Objekt, unbekannte Felder
    for daten in ({"code": "Region"}, {"code": "1x"}, {"code": "x" * 41}, {"objekt": "rechnung"}, {"datentyp": "farbe"}, {"aktiv": False}):
        r = client.post(f"{API}/felddefinitionen", json={"objekt": "lead", "code": "x", "bezeichnung": "X", "datentyp": "text", **daten})
        assert r.status_code == 422 and r.json()["code"] == "validierung", (daten, r.text)


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("T-04")
def test_r03_liste_sortiert_und_nur_aktive(client, testnutzer):
    felder_recht_geben(client, "TGF")
    als(client, "TGF")
    b = feld_api(client, "projekt", "b_feld", sortierung=10)
    feld_api(client, "projekt", "a_feld", sortierung=10)
    feld_api(client, "projekt", "c_feld", sortierung=5)
    feld_api(client, "firma", "z_feld", sortierung=1)
    client.patch(f"{API}/felddefinitionen/{b['id']}", json={"aktiv": False})
    r = client.get(f"{API}/felddefinitionen")
    assert [(f["objekt"], f["code"]) for f in r.json()] == [("firma", "z_feld"), ("projekt", "c_feld"), ("projekt", "a_feld")]
    r = client.get(f"{API}/felddefinitionen", params={"objekt": "projekt", "nur_aktive": False})
    assert [f["code"] for f in r.json()] == ["c_feld", "a_feld", "b_feld"]
    als(client, "TEA")  # alle Angemeldeten lesen
    assert len(client.get(f"{API}/felddefinitionen", params={"objekt": "projekt"}).json()) == 2


@pytest.mark.anforderung("R-03")
def test_r03_aendern_kern_unveraenderlich_loeschen_nur_ohne_werte(client, testnutzer):
    firma = firma_anlegen(client, "Feldtest Kunde GmbH")
    felder_recht_geben(client, "TGF")
    als(client, "TGF")
    f = feld_api(client, "firma", "kundennummer_alt", "text")
    for daten in ({"datentyp": "zahl"}, {"code": "knr"}, {"objekt": "person"}, {"auswahlliste": "klassifizierung"}):
        r = client.patch(f"{API}/felddefinitionen/{f['id']}", json=daten)
        assert r.status_code == 409 and r.json()["code"] == "feld_unveraenderlich", r.text
    # gleicher Wert ist keine Änderung
    assert client.patch(f"{API}/felddefinitionen/{f['id']}", json={"datentyp": "text", "code": "kundennummer_alt"}).status_code == 200
    r = client.patch(f"{API}/felddefinitionen/{f['id']}", json={"bezeichnung": "Alte Kundennummer", "uebersetzungen": {"it": "Numero cliente"},
                                                                  "pflicht": True, "sortierung": 7})
    assert r.status_code == 200, r.text
    assert (r.json()["bezeichnung"], r.json()["pflicht"], r.json()["sortierung"]) == ("Alte Kundennummer", True, 7)
    assert r.json()["anzahl_ohne_wert"] == 1  # die eine Firma hat keinen Wert
    assert client.patch(f"{API}/felddefinitionen/{f['id']}", json={"bezeichnung": None}).status_code == 422
    assert client.patch(f"{API}/felddefinitionen/{f['id']}", json={"farbe": "rot"}).status_code == 422
    assert client.patch(f"{API}/felddefinitionen/999999", json={"aktiv": False}).status_code == 404
    # Löschen mit Werten -> 409 mit Anzahl; ohne Werte -> 204
    sql("UPDATE firma SET zusatzfelder = '{\"kundennummer_alt\": \"K-1\"}' WHERE id = :i", i=firma["id"])
    r = client.delete(f"{API}/felddefinitionen/{f['id']}")
    assert r.status_code == 409 and r.json()["code"] == "feld_in_verwendung" and r.json()["details"] == {"anzahl": 1}
    assert client.get(f"{API}/felddefinitionen", params={"objekt": "firma"}).json()[0]["anzahl_werte"] == 1
    sql("UPDATE firma SET zusatzfelder = '{}' WHERE id = :i", i=firma["id"])
    assert client.delete(f"{API}/felddefinitionen/{f['id']}").status_code == 204
    assert client.delete(f"{API}/felddefinitionen/{f['id']}").status_code == 404
    # ohne Recht kein Ändern/Löschen
    g = feld_api(client, "firma", "notiz2")
    als(client, "TVK")
    assert client.patch(f"{API}/felddefinitionen/{g['id']}", json={"aktiv": False}).status_code == 403
    assert client.delete(f"{API}/felddefinitionen/{g['id']}").status_code == 403


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("T-08")
def test_r03_t08_mcp_token_schreibt_keine_felder(client, testnutzer):
    felder_recht_geben(client, "TGF")
    als(client, "TGF")
    token = client.post(f"{API}/auth/token", json={"art": "mcp"}).json()["token"]
    client.cookies.clear()
    kopf = {"Authorization": f"Bearer {token}"}
    r = client.post(f"{API}/felddefinitionen", headers=kopf, json={"objekt": "firma", "code": "region", "bezeichnung": "Region", "datentyp": "text"})
    assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf"
    assert client.get(f"{API}/felddefinitionen", headers=kopf).status_code == 200


@pytest.mark.anforderung("R-03")
def test_r03_inaktive_felddefinitionen_fuer_alle_lesbar(client, testnutzer):
    feld_anlegen("firma", "altes_merkmal", aktiv=False)
    feld_anlegen("firma", "neues_merkmal")
    for kuerzel in ("TVK", "TEA"):
        als(client, kuerzel)
        r = client.get(f"{API}/felddefinitionen", params={"objekt": "firma", "nur_aktive": False})
        assert r.status_code == 200 and {f["code"] for f in r.json()} == {"altes_merkmal", "neues_merkmal"}, r.text
        assert [f["code"] for f in client.get(f"{API}/felddefinitionen", params={"objekt": "firma"}).json()] == ["neues_merkmal"]

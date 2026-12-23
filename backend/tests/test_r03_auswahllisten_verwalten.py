"""Auswahllisten verwalten [R-03] [T-04] [K-09] [P-03] (docs/architektur.md 14.4, Vertrag Block R, R3).

Nur synthetische Daten.
"""

import pytest

from tests.hilfen import API, als, feld_anlegen, firma_anlegen
from tests.hilfen_r import felder_recht_geben, sql


def _wert(liste: str, code: str) -> int:
    return sql("SELECT id FROM auswahlwert WHERE liste = :l AND code = :c", l=liste, c=code)


@pytest.mark.anforderung("R-03")
def test_r03_ohne_felder_verwalten_403(client, testnutzer):
    als(client, "TGF")
    wid = _wert("verlustgrund", sql("SELECT code FROM auswahlwert WHERE liste = 'verlustgrund' ORDER BY id LIMIT 1"))
    for methode, pfad, body in (
        ("post", "/auswahllisten", {"code": "region", "bezeichnung": "Region"}),
        ("patch", "/auswahllisten/verlustgrund", {"bezeichnung": "X"}),
        ("patch", f"/auswahllisten/verlustgrund/werte/{wid}", {"bezeichnung": "X"}),
        ("put", "/auswahllisten/verlustgrund/reihenfolge", {"ids": [wid]}),
        ("post", "/auswahllisten/verlustgrund/werte", {"bezeichnung": "Neu"}),
    ):
        r = getattr(client, methode)(f"{API}{pfad}", json=body)
        assert r.status_code == 403 and r.json()["details"] == {"recht": "felder.verwalten"}, (pfad, r.text)


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("T-04")
def test_r03_liste_anlegen_umbenennen_werte(client, testnutzer):
    felder_recht_geben(client, "TGF")
    als(client, "TGF")
    r = client.post(f"{API}/auswahllisten", json={"code": "region", "bezeichnung": "Region"})
    assert r.status_code == 201, r.text
    assert r.json() == {"code": "region", "bezeichnung": "Region", "erweiterbar": True, "system": False, "werte": []}
    assert client.post(f"{API}/auswahllisten", json={"code": "region", "bezeichnung": "X"}).json()["code"] == "liste_vorhanden"
    for falsch in ({"code": "Region", "bezeichnung": "X"}, {"code": "r", "bezeichnung": ""}, {"code": "r2", "bezeichnung": "X", "system": True}):
        assert client.post(f"{API}/auswahllisten", json=falsch).status_code == 422
    # Werte anlegen (wie bisher), umbenennen, Übersetzung
    nord = client.post(f"{API}/auswahllisten/region/werte", json={"bezeichnung": "Nord"}).json()
    sued = client.post(f"{API}/auswahllisten/region/werte", json={"bezeichnung": "Süd"}).json()
    r = client.patch(f"{API}/auswahllisten/region", json={"bezeichnung": "Verkaufsregion"})
    assert r.status_code == 200 and r.json()["bezeichnung"] == "Verkaufsregion" and len(r.json()["werte"]) == 2
    r = client.patch(f"{API}/auswahllisten/region/werte/{nord['id']}", json={"bezeichnung": "Norden", "uebersetzungen": {"it": "Nord"}})
    assert r.status_code == 200, r.text
    assert (r.json()["code"], r.json()["bezeichnung"], r.json()["uebersetzungen"], r.json()["anzahl_verwendet"]) == ("nord", "Norden", {"it": "Nord"}, 0)
    # Dublette beim Umbenennen
    r = client.patch(f"{API}/auswahllisten/region/werte/{sued['id']}", json={"bezeichnung": " norden "})
    assert r.status_code == 409 and r.json()["code"] == "auswahlwert_doppelt"
    # code und liste nicht änderbar
    for falsch in ({"code": "x"}, {"liste": "firmentyp"}):
        r = client.patch(f"{API}/auswahllisten/region/werte/{sued['id']}", json=falsch)
        assert r.status_code == 422 and r.json()["code"] == "validierung"
    # Wert gehört nicht zur Liste -> 404; unbekannte Liste 404
    assert client.patch(f"{API}/auswahllisten/region/werte/{_wert('firmentyp', 'kunde')}", json={"bezeichnung": "X"}).status_code == 404
    assert client.patch(f"{API}/auswahllisten/gibts_nicht", json={"bezeichnung": "X"}).status_code == 404
    # Systemliste nicht umbenennen
    r = client.patch(f"{API}/auswahllisten/kundenstatus", json={"bezeichnung": "Status"})
    assert r.status_code == 409 and r.json()["code"] == "systemwert_gesperrt"
    # kein DELETE
    assert client.delete(f"{API}/auswahllisten/region").status_code == 405
    assert client.delete(f"{API}/auswahllisten/region/werte/{nord['id']}").status_code == 405


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("K-09")
@pytest.mark.anforderung("P-03")
def test_r03_systemwerte_und_feste_reihenfolge(client, testnutzer):
    felder_recht_geben(client, "TGF")
    als(client, "TGF")
    angebot = _wert("kundenstatus", "angebot")
    r = client.patch(f"{API}/auswahllisten/kundenstatus/werte/{angebot}", json={"aktiv": False})
    assert r.status_code == 409 and r.json()["code"] == "systemwert_gesperrt"
    r = client.patch(f"{API}/auswahllisten/kundenstatus/werte/{angebot}", json={"sortierung": 99})
    assert r.status_code == 409 and r.json()["code"] == "reihenfolge_fest"
    ids = [w["id"] for w in next(l for l in client.get(f"{API}/auswahllisten", params={"nur_aktive": False}).json() if l["code"] == "kundenstatus")["werte"]]
    r = client.put(f"{API}/auswahllisten/kundenstatus/reihenfolge", json={"ids": list(reversed(ids))})
    assert r.status_code == 409 and r.json()["code"] == "reihenfolge_fest"
    phase = sql("SELECT id FROM auswahlwert WHERE liste = 'projektphase' ORDER BY sortierung LIMIT 1")
    assert client.patch(f"{API}/auswahllisten/projektphase/werte/{phase}", json={"sortierung": 1}).json()["code"] == "reihenfolge_fest"
    # gleiche Sortierung ist keine Änderung; Bezeichnung eines Systemwerts darf sich ändern
    r = client.patch(f"{API}/auswahllisten/kundenstatus/werte/{angebot}", json={"sortierung": 10, "bezeichnung": "Angebot gelegt"})
    assert r.status_code == 200 and r.json()["bezeichnung"] == "Angebot gelegt" and r.json()["system"] is True


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("K-08")
def test_r03_umbenennen_sichtbar_in_firmenliste_und_deaktivieren_benutzter_wert(client, testnutzer):
    firma = firma_anlegen(client, "Status Umbenannt GmbH")  # status interesse
    felder_recht_geben(client, "TGF")
    als(client, "TGF")
    interesse = _wert("kundenstatus", "interesse")
    r = client.patch(f"{API}/auswahllisten/kundenstatus/werte/{interesse}", json={"bezeichnung": "Interessiert"})
    assert r.status_code == 200 and r.json()["anzahl_verwendet"] == 1
    liste = client.get(f"{API}/firmen", params={"suche": "Status Umbenannt"}).json()["eintraege"]
    assert liste[0]["status"] == {"code": "interesse", "bezeichnung": "Interessiert"}
    # benutzter, nicht systemischer Wert: Deaktivieren erlaubt, Anzahl wird genannt (Fachspalte + eigenes Feld)
    sql("INSERT INTO auswahlliste (code, bezeichnung) VALUES ('region', 'Region')")
    sql("INSERT INTO auswahlwert (liste, code, bezeichnung) VALUES ('region', 'tirol', 'Tirol'), ('region', 'wien', 'Wien')")
    feld_anlegen("firma", "region", "auswahl", auswahlliste="region")
    feld_anlegen("projekt", "regionen", "mehrfachauswahl", auswahlliste="region")
    sql("UPDATE firma SET zusatzfelder = '{\"region\": \"tirol\"}' WHERE id = :i", i=firma["id"])
    tirol = _wert("region", "tirol")
    r = client.patch(f"{API}/auswahllisten/region/werte/{tirol}", json={"aktiv": False})
    assert r.status_code == 200 and r.json()["aktiv"] is False and r.json()["anzahl_verwendet"] == 1
    # vorhandener Wert bleibt, neu wählen geht nicht mehr
    als(client, "TID")
    assert client.get(f"{API}/firmen/{firma['id']}").json()["zusatzfelder"] == {"region": "tirol"}
    assert client.patch(f"{API}/firmen/{firma['id']}", json={"zusatzfelder": {"region": "tirol"}}).status_code == 200
    f2 = firma_anlegen(client, "Zweite Region GmbH")
    r = client.patch(f"{API}/firmen/{f2['id']}", json={"zusatzfelder": {"region": "tirol"}})
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"
    # Fachspalte: deaktivierter Verlustgrund ist neu nicht wählbar (wie bisher)
    als(client, "TGF")
    vg = sql("SELECT id FROM auswahlwert WHERE liste = 'verlustgrund' AND NOT system ORDER BY id LIMIT 1")
    assert client.patch(f"{API}/auswahllisten/verlustgrund/werte/{vg}", json={"aktiv": False}).status_code == 200


@pytest.mark.anforderung("R-03")
def test_r03_reihenfolge_setzen(client, testnutzer):
    felder_recht_geben(client, "TGF")
    als(client, "TGF")
    client.post(f"{API}/auswahllisten", json={"code": "farbe", "bezeichnung": "Farbe"})
    ids = [client.post(f"{API}/auswahllisten/farbe/werte", json={"bezeichnung": n}).json()["id"] for n in ("Rot", "Grün", "Blau")]
    client.patch(f"{API}/auswahllisten/farbe/werte/{ids[1]}", json={"aktiv": False})
    r = client.put(f"{API}/auswahllisten/farbe/reihenfolge", json={"ids": [ids[2], ids[1], ids[0]]})
    assert r.status_code == 200, r.text
    assert [(w["bezeichnung"], w["sortierung"]) for w in r.json()["werte"]] == [("Blau", 10), ("Grün", 20), ("Rot", 30)]
    for falsch in ([ids[0], ids[2]], [ids[0], ids[1], ids[2], ids[2]], [ids[0], ids[1], 999999]):
        r = client.put(f"{API}/auswahllisten/farbe/reihenfolge", json={"ids": falsch})
        assert r.status_code == 422 and r.json()["code"] == "validierung", falsch
    # GET zeigt die neue Reihenfolge; nur aktive ohne Grün
    liste = next(l for l in client.get(f"{API}/auswahllisten").json() if l["code"] == "farbe")
    assert [w["bezeichnung"] for w in liste["werte"]] == ["Blau", "Rot"]

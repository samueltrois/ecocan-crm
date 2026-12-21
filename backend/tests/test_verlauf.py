"""Kontaktverlauf mit manuellen Notizen [K-10] [R-02] [T-06]. Nur synthetische Daten."""

import pytest

from app import protokoll
from app.db import neue_sitzung
from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_mit_beteiligung, recht_entziehen


@pytest.mark.anforderung("K-10")
def test_k10_notizen_anlegen_und_neueste_zuerst_lesen(client, testnutzer):
    f = firma_anlegen(client, "Notizfirma")
    als(client, "TVK")
    r = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "text": "Erstkontakt am Telefon", "art": "telefon",
                                            "zeitpunkt": "2026-11-02T09:30:00+01:00"})
    assert r.status_code == 201, r.text
    e1 = r.json()
    assert e1["art"] == {"code": "telefon", "bezeichnung": "Telefonat"}
    assert e1["quelle"] == "manuell" and e1["erfasst_von"]["kuerzel"] == "TVK"
    e2 = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "betreff": "Rückruf", "text": "Angebot folgt"}).json()
    assert e2["art"]["code"] == "notiz"
    liste = client.get(f"{API}/firmen/{f['id']}/verlauf").json()
    assert [e["id"] for e in liste["eintraege"]] == [e2["id"], e1["id"]]
    assert client.get(f"{API}/firmen/{f['id']}/verlauf", params={"art": "telefon"}).json()["gesamt"] == 1


@pytest.mark.anforderung("K-10")
@pytest.mark.anforderung("T-06")
def test_k10_t06_notiz_aendern_wird_protokolliert(client, testnutzer):
    f = firma_anlegen(client, "Änderungsfirma")
    als(client, "TVK")
    e = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "text": "Tippfehlr"}).json()
    r = client.patch(f"{API}/verlauf/{e['id']}", json={"text": "Tippfehler korrigiert", "art": "besuch"})
    assert r.status_code == 200
    assert r.json()["text"] == "Tippfehler korrigiert" and r.json()["art"]["code"] == "besuch"
    with neue_sitzung() as s:
        upd = [x for x in protokoll.eintraege(s, "verlaufseintrag", e["id"]) if x["aktion"] == "UPDATE"][0]
    assert upd["alt"]["text"] == "Tippfehlr" and upd["neu"]["text"] == "Tippfehler korrigiert"
    assert upd["benutzer_id"] == benutzer_id("TVK")
    r = client.patch(f"{API}/verlauf/{e['id']}", json={"text": None, "betreff": ""})
    assert r.status_code == 422 and r.json()["code"] == "inhalt_fehlt"


@pytest.mark.anforderung("K-10")
def test_k10_pruefungen(client, testnutzer):
    f = firma_anlegen(client, "Prüffirma")
    als(client, "TVK")
    r = client.post(f"{API}/verlauf", json={"text": "ohne Bezug"})
    assert r.status_code == 422 and r.json()["code"] == "bezug_fehlt"
    r = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "text": "  "})
    assert r.status_code == 422 and r.json()["code"] == "inhalt_fehlt"
    r = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "text": "x", "art": "fax"})
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"
    assert client.post(f"{API}/verlauf", json={"firma_id": 99999, "text": "x"}).status_code == 404
    als(client, "TEA")
    assert client.post(f"{API}/verlauf", json={"firma_id": f["id"], "text": "x"}).status_code == 403


@pytest.mark.anforderung("K-10")
def test_k10_eintrag_zu_projekt(client, testnutzer):
    f = firma_anlegen(client, "Projektverlauf")
    pid = projekt_mit_beteiligung(f["id"], "TVK")
    als(client, "TVK")
    r = client.post(f"{API}/verlauf", json={"projekt_id": pid, "text": "Lichtplanung besprochen"})
    assert r.status_code == 201 and r.json()["projekt_id"] == pid and r.json()["firma"] is None
    assert client.post(f"{API}/verlauf", json={"projekt_id": 99999, "text": "x"}).status_code == 404


@pytest.mark.anforderung("K-10")
@pytest.mark.anforderung("R-02")
def test_k10_r02_verlauf_fremder_firmen_nicht_sichtbar(client, testnutzer):
    fremde = firma_anlegen(client, "Fremder Verlauf")
    als(client, "TID")
    e = client.post(f"{API}/verlauf", json={"firma_id": fremde["id"], "text": "intern"}).json()
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.get(f"{API}/firmen/{fremde['id']}/verlauf").status_code == 404
    assert client.get(f"{API}/verlauf/{e['id']}").status_code == 404
    assert client.patch(f"{API}/verlauf/{e['id']}", json={"text": "x"}).status_code == 404
    assert client.post(f"{API}/verlauf", json={"firma_id": fremde["id"], "text": "x"}).status_code == 404

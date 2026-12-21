"""Konzernverknüpfung [K-06] [R-02]. Nur synthetische Daten."""

import pytest

from tests.hilfen import API, als, benutzer_id, firma_anlegen, recht_entziehen


def konzern_anlegen(client, name: str) -> dict:
    als(client, "TVK")
    r = client.post(f"{API}/konzerne", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.anforderung("K-06")
def test_k06_gesellschaften_sind_eigene_firmen_mit_konzern(client, testnutzer):
    k = konzern_anlegen(client, "Beispiel Holding AG")
    a = firma_anlegen(client, "Beispiel Nord GmbH", konzern_id=k["id"])
    b = firma_anlegen(client, "Beispiel Süd GmbH")
    firma_anlegen(client, "Unabhängig GmbH")
    als(client, "TVK")
    r = client.patch(f"{API}/firmen/{b['id']}", json={"konzern_id": k["id"]})
    assert r.status_code == 200 and r.json()["konzern"] == {"id": k["id"], "name": "Beispiel Holding AG"}
    assert a["konzern"]["id"] == k["id"]
    firmen = client.get(f"{API}/konzerne/{k['id']}/firmen").json()
    assert firmen["gesamt"] == 2 and {f["id"] for f in firmen["eintraege"]} == {a["id"], b["id"]}
    assert client.get(f"{API}/konzerne/{k['id']}").json()["anzahl_firmen"] == 2
    assert client.get(f"{API}/firmen", params={"konzern_id": k["id"]}).json()["gesamt"] == 2
    # Verknüpfung lösen
    assert client.patch(f"{API}/firmen/{b['id']}", json={"konzern_id": None}).json()["konzern"] is None
    assert client.get(f"{API}/konzerne/{k['id']}").json()["anzahl_firmen"] == 1


@pytest.mark.anforderung("K-06")
def test_k06_konzernname_ohne_rechtsform_eindeutig(client, testnutzer):
    k = konzern_anlegen(client, "Muster Gruppe GmbH")
    r = client.post(f"{API}/konzerne", json={"name": "Muster Gruppe AG"})
    assert r.status_code == 409 and r.json()["code"] == "konzern_vorhanden"
    assert r.json()["details"]["treffer"][0]["id"] == k["id"]
    r = client.patch(f"{API}/konzerne/{k['id']}", json={"name": "Muster Gruppe SE", "notiz": "Dachgesellschaft"})
    assert r.status_code == 200 and r.json()["notiz"] == "Dachgesellschaft"
    assert client.get(f"{API}/konzerne", params={"suche": "muster"}).json()["gesamt"] == 1


@pytest.mark.anforderung("K-06")
def test_k06_unbekannter_konzern_422_und_rechte(client, testnutzer):
    als(client, "TID")
    r = client.post(f"{API}/firmen", json={"name": "X", "status": "chance", "naechster_kontakt": "2027-01-01", "konzern_id": 999})
    assert r.status_code == 422 and r.json()["code"] == "konzern_unbekannt"
    als(client, "TEA")
    assert client.post(f"{API}/konzerne", json={"name": "Ohne Recht"}).status_code == 403
    assert client.get(f"{API}/konzerne/999").status_code == 404


@pytest.mark.anforderung("K-06")
@pytest.mark.anforderung("R-02")
def test_k06_r02_konzernfirmen_nur_sichtbare(client, testnutzer):
    k = konzern_anlegen(client, "Sicht Konzern")
    eigene = firma_anlegen(client, "Sicht Tochter Eins", konzern_id=k["id"], betreuer_id=benutzer_id("TVK"))
    firma_anlegen(client, "Sicht Tochter Zwei", konzern_id=k["id"])
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    firmen = client.get(f"{API}/konzerne/{k['id']}/firmen").json()
    assert [f["id"] for f in firmen["eintraege"]] == [eigene["id"]]
    assert client.get(f"{API}/konzerne/{k['id']}").json()["anzahl_firmen"] == 1

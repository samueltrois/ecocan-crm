"""Aufgaben und Termine je Projekt und Firma [P-14] [R-01] [R-02].

Vertrag: API-VERTRAG.md „Block P, Scheibe B“. Eigene Liste, Outlook-Abgleich folgt (P-15).
"""

import pytest

from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen, tag

pytestmark = pytest.mark.anforderung("P-14")


def _post(client, **daten):
    return client.post(f"{API}/aufgaben", json=daten)


def test_p14_aufgabe_und_termin_je_projekt_und_firma(client, testnutzer):
    f = firma_anlegen(client, "Aufgaben Firma GmbH")
    p = projekt_anlegen_api(client, "Aufgaben Projekt")
    als(client, "TVK")
    person = client.post(f"{API}/personen", json={"vorname": "Petra", "nachname": "Planerin", "beschaeftigung": {"firma_id": f["id"], "funktion": "Planung"}}).json()
    r = _post(client, titel="Lichtberechnung schicken", projekt_id=p["id"], faellig_am=tag(-1))
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["art"] == "aufgabe" and a["verantwortlich"]["kuerzel"] == "TVK" and a["projekt"]["id"] == p["id"] and a["firma"] is None
    assert a["faellig"] == tag(-1) and a["ueberfaellig"] is True and a["erledigt"] is False and a["outlook_event_id"] is None
    r = _post(client, art="termin", titel="Begehung", firma_id=f["id"], projekt_id=p["id"], person_id=person["id"],
              beginn=f"{tag(2)}T09:00:00+01:00", ende=f"{tag(2)}T10:30:00+01:00", ort="Halle 3", verantwortlich_id=benutzer_id("TID"))
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["faellig"] == tag(2) and t["person"]["name"] == "Petra Planerin" and t["firma"]["name"] == "Aufgaben Firma GmbH"
    assert t["verantwortlich"]["kuerzel"] == "TID" and t["ort"] == "Halle 3"
    r = _post(client, titel="Firmenaufgabe ohne Datum", firma_id=f["id"])
    assert r.status_code == 201 and r.json()["faellig"] is None
    # Listen
    assert client.get(f"{API}/aufgaben", params={"projekt_id": p["id"]}).json()["gesamt"] == 2
    assert client.get(f"{API}/aufgaben", params={"firma_id": f["id"]}).json()["gesamt"] == 2
    meine = client.get(f"{API}/aufgaben", params={"meine": True}).json()
    assert [x["titel"] for x in meine["eintraege"]] == ["Lichtberechnung schicken", "Firmenaufgabe ohne Datum"]  # fällige zuerst, ohne Datum zuletzt
    assert client.get(f"{API}/aufgaben", params={"faellig_bis": tag(0)}).json()["gesamt"] == 1
    assert client.get(f"{API}/aufgaben", params={"art": "termin"}).json()["eintraege"][0]["id"] == t["id"]
    assert client.get(f"{API}/aufgaben", params={"verantwortlich_id": benutzer_id("TID")}).json()["gesamt"] == 1


def test_p14_erledigen_wieder_oeffnen_und_aendern(client, testnutzer):
    p = projekt_anlegen_api(client, "Aufgaben Erledigen")
    als(client, "TVK")
    a = _post(client, titel="Angebot nachfassen", projekt_id=p["id"], faellig_am=tag(0)).json()
    r = client.post(f"{API}/aufgaben/{a['id']}/erledigt")
    assert r.status_code == 200 and r.json()["erledigt"] is True and r.json()["ueberfaellig"] is False
    zeit = r.json()["erledigt_am"]
    assert client.post(f"{API}/aufgaben/{a['id']}/erledigt").json()["erledigt_am"] == zeit  # bleibt unverändert
    assert client.get(f"{API}/aufgaben", params={"offen": True}).json()["gesamt"] == 0
    assert client.get(f"{API}/aufgaben", params={"offen": False}).json()["gesamt"] == 1
    r = client.patch(f"{API}/aufgaben/{a['id']}", json={"erledigt": False, "titel": "Angebot erneut nachfassen", "faellig_am": tag(5)})
    assert r.status_code == 200 and r.json()["erledigt_am"] is None and r.json()["titel"] == "Angebot erneut nachfassen"
    r = client.patch(f"{API}/aufgaben/{a['id']}", json={"art": "termin"})  # Termin ohne Beginn
    assert r.status_code == 422 and r.json()["code"] == "beginn_fehlt"
    r = client.patch(f"{API}/aufgaben/{a['id']}", json={"art": "termin", "beginn": f"{tag(5)}T14:00:00+01:00"})
    assert r.status_code == 200 and r.json()["art"] == "termin"


def test_p14_validierung(client, testnutzer):
    f = firma_anlegen(client, "Aufgaben Validierung")
    als(client, "TVK")
    assert _post(client, titel="ohne Bezug").json()["code"] == "bezug_fehlt"
    assert _post(client, art="termin", titel="Termin", firma_id=f["id"]).json()["code"] == "beginn_fehlt"
    r = _post(client, art="termin", titel="T", firma_id=f["id"], beginn=f"{tag(1)}T10:00:00+01:00", ende=f"{tag(1)}T09:00:00+01:00")
    assert r.json()["code"] == "zeitraum_ungueltig"
    assert _post(client, titel="x", projekt_id=999999).json()["code"] == "projekt_unbekannt"
    assert _post(client, titel="x", firma_id=999999).json()["code"] == "firma_unbekannt"
    assert _post(client, titel="x", firma_id=f["id"], person_id=999999).json()["code"] == "person_unbekannt"
    assert _post(client, titel="x", firma_id=f["id"], verantwortlich_id=999999).json()["code"] == "benutzer_unbekannt"
    assert _post(client, titel="", firma_id=f["id"]).status_code == 422
    assert _post(client, titel="x", firma_id=f["id"], outlook_event_id="abc").status_code == 422  # nur lesen
    a = _post(client, titel="ok", firma_id=f["id"]).json()
    assert client.patch(f"{API}/aufgaben/{a['id']}", json={"firma_id": None}).json()["code"] == "bezug_fehlt"
    assert client.patch(f"{API}/aufgaben/{a['id']}", json={"titel": None}).json()["code"] == "validierung"


@pytest.mark.anforderung("R-01")
def test_p14_rechte(client, testnutzer):
    f = firma_anlegen(client, "Aufgaben Rechte")
    p = projekt_anlegen_api(client, "Aufgaben Rechte Projekt")
    als(client, "TEA")  # externe Akquise: weder projekt.bearbeiten noch firma.bearbeiten
    r = _post(client, titel="x", firma_id=f["id"])
    assert r.status_code == 403 and r.json()["details"]["recht"] == "firma.bearbeiten"
    r = _post(client, titel="x", projekt_id=p["id"])
    assert r.status_code == 403 and r.json()["details"]["recht"] == "projekt.bearbeiten"
    recht_entziehen(client, "TVK", "projekt.bearbeiten")
    als(client, "TVK")
    assert _post(client, titel="Firmenaufgabe", firma_id=f["id"]).status_code == 201
    assert _post(client, titel="Projektaufgabe", projekt_id=p["id"]).status_code == 403


@pytest.mark.anforderung("R-02")
def test_p14_r02_sichtbarkeit(client, testnutzer):
    fremd = firma_anlegen(client, "Aufgaben Fremdfirma")
    pf = projekt_anlegen_api(client, "Aufgaben fremdes Projekt", kuerzel="TID", verantwortlich_kuerzel="TID")
    als(client, "TID")
    a_fremd = _post(client, titel="fremd", firma_id=fremd["id"]).json()
    a_projekt = _post(client, titel="fremdes Projekt", projekt_id=pf["id"]).json()
    a_fuer_tvk = _post(client, titel="fuer TVK", firma_id=fremd["id"], verantwortlich_id=benutzer_id("TVK")).json()
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    ids = [x["id"] for x in client.get(f"{API}/aufgaben").json()["eintraege"]]
    assert ids == [a_fuer_tvk["id"]]  # selbst verantwortlich -> sichtbar
    assert client.get(f"{API}/aufgaben/{a_fremd['id']}").status_code == 404
    assert client.get(f"{API}/aufgaben/{a_projekt['id']}").status_code == 404
    assert client.post(f"{API}/aufgaben/{a_projekt['id']}/erledigt").status_code == 404
    assert _post(client, titel="x", projekt_id=pf["id"]).json()["code"] == "projekt_unbekannt"

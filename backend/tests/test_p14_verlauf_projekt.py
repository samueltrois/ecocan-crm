"""Notiz nur zum Projekt mit Recht projekt.bearbeiten (wie Projektdokumente P-13) [P-14] [R-01] [K-10]."""

import pytest

from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen

pytestmark = [pytest.mark.anforderung("P-14"), pytest.mark.anforderung("R-01")]


def test_p14_r01_projektnotiz_braucht_projekt_bearbeiten_nicht_firma_bearbeiten(client, testnutzer):
    f = firma_anlegen(client, "Notizfirma GmbH")
    p = projekt_anlegen_api(client, "Notizprojekt")
    recht_entziehen(client, "TVK", "firma.bearbeiten")
    als(client, "TVK")
    r = client.post(f"{API}/verlauf", json={"projekt_id": p["id"], "text": "Rückruf zum Projekt"})
    assert r.status_code == 201, r.text
    vid = r.json()["id"]
    assert client.patch(f"{API}/verlauf/{vid}", json={"text": "Rückruf erledigt"}).status_code == 200
    # mit Firma weiterhin firma.bearbeiten
    r = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "projekt_id": p["id"], "text": "x"})
    assert r.status_code == 403 and r.json()["details"]["recht"] == "firma.bearbeiten"


def test_p14_r01_projektnotiz_ohne_projekt_bearbeiten_403_und_unsichtbares_projekt_404(client, testnutzer):
    p = projekt_anlegen_api(client, "Notizprojekt Zwei")
    recht_entziehen(client, "TVK", "projekt.bearbeiten")
    als(client, "TVK")
    r = client.post(f"{API}/verlauf", json={"projekt_id": p["id"], "text": "x"})
    assert r.status_code == 403 and r.json()["details"]["recht"] == "projekt.bearbeiten"
    als(client, "TID")
    vid = client.post(f"{API}/verlauf", json={"projekt_id": p["id"], "text": "Innendienst-Notiz"}).json()["id"]
    als(client, "TVK")
    r = client.patch(f"{API}/verlauf/{vid}", json={"text": "y"})
    assert r.status_code == 403



def test_p14_r02_projektnotiz_zu_nicht_sichtbarem_projekt_404(client, testnutzer):
    p = projekt_anlegen_api(client, "Fremdes Projekt", kuerzel="TID", verantwortlich_id=benutzer_id("TID"))
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.post(f"{API}/verlauf", json={"projekt_id": p["id"], "text": "x"}).status_code == 404

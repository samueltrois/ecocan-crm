"""Neue Auswahlwerte für alle erweiterbaren Listen: direkt mit felder.verwalten, sonst Vorschlag mit Freigabe
[R-03] [P-01] [P-07] (docs/architektur.md 11.3, Punkt 5). Nur erfundene Werte."""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, als_admin, benutzer_id

pytestmark = pytest.mark.anforderung("R-03")


@pytest.fixture(autouse=True)
def werte_aufraeumen():
    with neue_sitzung() as s:
        bis = s.execute(text("SELECT max(id) FROM auswahlwert")).scalar_one()
    yield
    with neue_sitzung(kanal="job") as s:
        s.execute(text("TRUNCATE freigabe, projekt CASCADE"))
        s.execute(text("DELETE FROM auswahlwert WHERE id > :b AND liste <> 'mitbewerber'"), {"b": bis})
        s.commit()


def recht_geben(client, kuerzel: str, recht: str) -> None:
    als_admin(client)
    r = client.put(f"{API}/benutzer/{benutzer_id(kuerzel)}/rechte", json={"abweichungen": [{"recht_code": recht, "erlaubt": True}]})
    assert r.status_code == 200, r.text


def test_r03_p01_wert_direkt_nur_mit_felder_verwalten(client, testnutzer):
    als(client, "TGF")  # keine Vorlage enthält felder.verwalten
    r = client.post(f"{API}/auswahllisten/projektrolle/werte", json={"bezeichnung": "Lichtplaner"})
    assert r.status_code == 403 and r.json()["details"]["recht"] == "felder.verwalten"
    recht_geben(client, "TID", "felder.verwalten")
    als(client, "TID")
    r = client.post(f"{API}/auswahllisten/projektrolle/werte", json={"bezeichnung": "  Lichtplaner ", "sortierung": 75})
    assert r.status_code == 201, r.text
    w = r.json()
    assert w["code"] == "lichtplaner" and w["bezeichnung"] == "Lichtplaner" and w["sortierung"] == 75 and w["system"] is False
    r = client.post(f"{API}/auswahllisten/projektrolle/werte", json={"bezeichnung": "LICHTPLANER"})
    assert r.status_code == 409 and r.json()["code"] == "auswahlwert_doppelt" and r.json()["details"]["auswahlwert_id"] == w["id"]
    assert client.post(f"{API}/auswahllisten/projektphase/werte", json={"bezeichnung": "Pause"}).json()["code"] == "liste_nicht_erweiterbar"
    assert client.post(f"{API}/auswahllisten/gibtsnicht/werte", json={"bezeichnung": "x"}).status_code == 404
    # der neue Wert ist sofort als Rolle nutzbar
    listen = {l["code"]: l for l in client.get(f"{API}/auswahllisten").json()}
    assert "lichtplaner" in [x["code"] for x in listen["projektrolle"]["werte"]]


def test_r03_p01_vorschlag_wird_freigabe_ohne_doppelte_und_freigabe_legt_wert_an(client, testnutzer):
    recht_geben(client, "TID", "felder.verwalten")
    als(client, "TVK")
    r = client.post(f"{API}/auswahllisten/verlustgrund/vorschlaege", json={"bezeichnung": "Förderung abgelehnt"})
    assert r.status_code == 200, r.text
    assert r.json()["ergebnis"] == "freigabe" and r.json()["wert"] is None
    fid = r.json()["freigabe_id"]
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM auswahlwert WHERE liste = 'verlustgrund' AND bezeichnung = 'Förderung abgelehnt'")).scalar_one() == 0
    # gleiche Eingabe in anderer Schreibweise -> dieselbe Freigabe
    r = client.post(f"{API}/auswahllisten/verlustgrund/vorschlaege", json={"bezeichnung": " FÖRDERUNG  abgelehnt"})
    assert r.json() == {"ergebnis": "freigabe", "wert": None, "freigabe_id": fid}
    # vorhandener Wert -> keine Freigabe
    r = client.post(f"{API}/auswahllisten/verlustgrund/vorschlaege", json={"bezeichnung": "preis zu hoch"})
    assert r.json()["ergebnis"] == "vorhanden" and r.json()["wert"]["code"] == "preis" and r.json()["freigabe_id"] is None
    assert client.post(f"{API}/auswahllisten/kundenstatus/vorschlaege", json={"bezeichnung": "x"}).json()["code"] == "liste_nicht_erweiterbar"
    als(client, "TID")
    f = client.get(f"{API}/freigaben/{fid}").json()
    assert f["typ"] == "auswahlwert_anlage" and f["bezug_tabelle"] is None and f["daten"]["liste"] == "verlustgrund"
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 200, r.text
    assert r.json()["ergebnis_tabelle"] == "auswahlwert"
    with neue_sitzung() as s:
        code = s.execute(text("SELECT code FROM auswahlwert WHERE id = :i"), {"i": r.json()["ergebnis_id"]}).scalar_one()
    assert code == "foerderung_abgelehnt"
    # jetzt im Verlust nutzbar
    als(client, "TVK")
    p = client.post(f"{API}/projekte", json={"name": "Vorschlag Verlust", "phase": "verloren", "verlustgrund": "foerderung_abgelehnt"})
    assert p.status_code == 201, p.text


def test_r03_vorschlag_mit_felder_verwalten_legt_direkt_an(client, testnutzer):
    recht_geben(client, "TID", "felder.verwalten")
    als(client, "TID")
    r = client.post(f"{API}/auswahllisten/projektrolle/vorschlaege", json={"bezeichnung": "Facility Manager"})
    assert r.json()["ergebnis"] == "angelegt" and r.json()["wert"]["code"] == "facility_manager"

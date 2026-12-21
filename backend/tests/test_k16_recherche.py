"""Firmenanlage aus dem Internet: Recherche, UID-Prüfung (VIES), Übernahme nur mit Bestätigung
[K-16] [K-02] [K-03] [K-04]. Nur synthetische Beispielfirmen (Domains *.example)."""

import pytest
from sqlalchemy import func, select, table, text

from app.config import einstellungen
from app.db import neue_sitzung
from tests.hilfen import API, als, firma_anlegen, heute, recht_entziehen

pytestmark = pytest.mark.anforderung("K-16")


def anzahl(tabelle: str) -> int:
    with neue_sitzung() as s:
        return s.scalar(select(func.count()).select_from(table(tabelle)))


def test_k16_recherche_nach_name_liefert_vorschlag_mit_vies_ohne_anlage(client, testnutzer):
    als(client, "TID")
    r = client.post(f"{API}/firmen/recherche", json={"name": "Beispiel Leuchten"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["adapter"] == "test" and len(body["vorschlaege"]) == 1
    v = body["vorschlaege"][0]
    assert v["daten"]["name"] == "Beispiel Leuchten GmbH" and v["daten"]["uid"] == "ATU99000001"
    assert v["daten"]["plz"] == "1010" and v["daten"]["firmenbuchnummer"] == "999001A"
    assert v["uid_pruefung"]["gueltig"] is True and v["uid_pruefung"]["name"] == "BEISPIEL LEUCHTEN GMBH"
    assert v["dublette"] is None and v["aehnliche"] == [] and v["uebernahme"] == "anlegen"
    assert anzahl("firma") == 0 and anzahl("uid_pruefung") == 1  # keine Firma ohne Bestätigung


def test_k16_recherche_nach_website(client, testnutzer):
    als(client, "TVK")
    r = client.post(f"{API}/firmen/recherche", json={"website": "https://www.musterhallen.example/kontakt"})
    v = r.json()["vorschlaege"]
    assert [x["daten"]["name"] for x in v] == ["Musterhallen Bau GmbH"]
    assert v[0]["uebernahme"] == "vorschlagen"  # Verkauf ohne firma.anlegen
    assert client.post(f"{API}/firmen/recherche", json={"website": "unbekannt.example"}).json()["vorschlaege"] == []
    r = client.post(f"{API}/firmen/recherche", json={"name": " "})
    assert r.status_code == 422 and r.json()["code"] == "eingabe_fehlt"


@pytest.mark.anforderung("K-02")
@pytest.mark.anforderung("K-03")
def test_k16_k02_k03_recherche_zeigt_dublette_und_aehnliche(client, testnutzer):
    firma_anlegen(client, "Beispiel Leuchten Vertrieb", uid="ATU99000001")
    als(client, "TID")
    v = client.post(f"{API}/firmen/recherche", json={"name": "Beispiel Leuchten"}).json()["vorschlaege"][0]
    assert v["dublette"]["code"] == "dublette_uid" and v["uebernahme"] == "keine"
    assert v["aehnliche"] and v["aehnliche"][0]["name"] == "Beispiel Leuchten Vertrieb"


@pytest.mark.anforderung("K-04")
def test_k16_k04_uebernahme_als_vorschlag_mit_vies_nachweis_und_freigabe(client, testnutzer):
    als(client, "TVK")
    v = client.post(f"{API}/firmen/recherche", json={"name": "Probe Elektrotechnik"}).json()["vorschlaege"][0]
    daten = {**v["daten"], "status": "interesse", "naechster_kontakt": heute(), "uid_pruefung_id": v["uid_pruefung"]["id"]}
    assert client.post(f"{API}/firmen", json=daten).status_code == 403  # Verkauf legt nicht direkt an
    r = client.post(f"{API}/firmenvorschlaege", json=daten)
    assert r.status_code == 201, r.text
    f = r.json()
    assert f["daten"]["vies"]["gueltig"] is True and f["daten"]["uid"] == "ATU99000004"
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 200, r.text
    firma = client.get(f"{API}/firmen/{r.json()['ergebnis_id']}").json()
    assert firma["uid"] == "ATU99000004" and firma["ort"] == "Linz"


def test_k16_direkte_anlage_prueft_dass_nachweis_zur_uid_passt(client, testnutzer):
    als(client, "TID")
    p = client.get(f"{API}/uid/ATU 990 000 01/pruefung").json()
    daten = {"name": "Andere UID GmbH", "uid": "ATU99000002", "status": "interesse", "naechster_kontakt": heute(), "uid_pruefung_id": p["id"]}
    r = client.post(f"{API}/firmen", json=daten)
    assert r.status_code == 422 and r.json()["code"] == "uid_pruefung_passt_nicht"
    daten["uid"] = "ATU99000001"
    assert client.post(f"{API}/firmen", json=daten).status_code == 201


@pytest.mark.anforderung("K-02")
def test_k16_uid_pruefung_gueltig_ungueltig_format_und_nachweis(client, testnutzer):
    als(client, "TVK")
    r = client.get(f"{API}/uid/ATU99000002/pruefung")
    assert r.status_code == 200, r.text
    assert r.json()["gueltig"] is True and r.json()["adresse"] == "Hallenweg 7, 8010 Graz" and r.json()["adapter"] == "test"
    r = client.get(f"{API}/uid/ATU12345675/pruefung")
    assert r.status_code == 200 and r.json()["gueltig"] is False
    r = client.get(f"{API}/uid/XY/pruefung")
    assert r.status_code == 422 and r.json()["code"] == "uid_ungueltig"
    with neue_sitzung() as s:
        zeilen = s.execute(text("SELECT uid, gueltig, geprueft_von IS NOT NULL FROM uid_pruefung ORDER BY id")).all()
    assert [tuple(z) for z in zeilen] == [("ATU99000002", True, True), ("ATU12345675", False, True)]


def test_k16_echte_dienste_nicht_konfiguriert_503(client, testnutzer, monkeypatch):
    als(client, "TID")
    monkeypatch.setenv("VIES_ADAPTER", "vies")
    monkeypatch.setenv("RECHERCHE_ADAPTER", "web")
    einstellungen.cache_clear()
    try:
        r = client.get(f"{API}/uid/ATU99000001/pruefung")
        assert r.status_code == 503 and r.json()["code"] == "vies_nicht_konfiguriert"
        r = client.post(f"{API}/firmen/recherche", json={"name": "Beispiel"})
        assert r.status_code == 503 and r.json()["code"] == "recherche_nicht_konfiguriert"
    finally:
        monkeypatch.delenv("VIES_ADAPTER")
        monkeypatch.delenv("RECHERCHE_ADAPTER")
        einstellungen.cache_clear()


def test_k16_recherche_braucht_recht(client, testnutzer):
    recht_entziehen(client, "TEA", "firma.vorschlagen")
    als(client, "TEA")
    assert client.post(f"{API}/firmen/recherche", json={"name": "Beispiel"}).status_code == 403

"""Änderungsprotokoll per Trigger mit dem richtigen Benutzer [T-06]."""

import pytest

from app import protokoll
from app.db import neue_sitzung
from tests.conftest import anmelden

pytestmark = pytest.mark.anforderung("T-06")


def test_T06_aenderung_ueber_api_protokolliert_mit_benutzer_und_kanal(admin_client, testnutzer):
    admin = admin_client.get("/api/v1/auth/ich").json()
    tvk = next(b for b in admin_client.get("/api/v1/benutzer").json() if b["kuerzel"] == "TVK")
    r = admin_client.patch(f"/api/v1/benutzer/{tvk['id']}", json={"nebenstelle": "42"})
    assert r.status_code == 200
    with neue_sitzung() as s:
        eintraege = protokoll.eintraege(s, "benutzer", tvk["id"])
    update = [e for e in eintraege if e["aktion"] == "UPDATE"]
    assert len(update) == 1
    e = update[0]
    assert e["benutzer_id"] == admin["id"]
    assert e["kanal"] == "web"
    assert e["alt"]["nebenstelle"] is None and e["neu"]["nebenstelle"] == "42"
    assert "passwort_hash" not in e["neu"]  # Geheimnisse nie ins Protokoll


def test_T06_rechteaenderung_protokolliert(admin_client, testnutzer):
    admin = admin_client.get("/api/v1/auth/ich").json()
    tea = next(b for b in admin_client.get("/api/v1/benutzer").json() if b["kuerzel"] == "TEA")
    admin_client.put(
        f"/api/v1/benutzer/{tea['id']}/rechte",
        json={"abweichungen": [{"recht_code": "preise.ek_sehen", "erlaubt": False}]},
    )
    with neue_sitzung() as s:
        eintraege = protokoll.eintraege(s, "benutzer_recht")
    assert eintraege and eintraege[0]["aktion"] == "INSERT"
    assert eintraege[0]["benutzer_id"] == admin["id"]
    assert eintraege[0]["neu"]["recht_code"] == "preise.ek_sehen"


def test_T06_aenderung_per_token_hat_kanal_api_und_richtigen_benutzer(admin_client, testnutzer):
    token = admin_client.post("/api/v1/auth/token", json={"art": "api"}).json()["token"]
    admin_id = admin_client.get("/api/v1/auth/ich").json()["id"]
    admin_client.cookies.clear()
    kopf = {"Authorization": f"Bearer {token}"}
    tid = next(b for b in admin_client.get("/api/v1/benutzer", headers=kopf).json() if b["kuerzel"] == "TID")
    assert admin_client.patch(f"/api/v1/benutzer/{tid['id']}", json={"nebenstelle": "7"}, headers=kopf).status_code == 200
    with neue_sitzung() as s:
        e = [x for x in protokoll.eintraege(s, "benutzer", tid["id"]) if x["aktion"] == "UPDATE"][0]
    assert e["benutzer_id"] == admin_id and e["kanal"] == "api"


def test_T06_kein_benutzer_sickert_in_folgende_anfrage(admin_client, testnutzer):
    """Der Protokoll-Kontext gilt nur je Transaktion (SET LOCAL), nicht für die Verbindung im Pool.

    Geprüft über rohe Pool-Verbindungen ohne Session-Ereignis: nach API-Anfragen ist dort
    weder app.benutzer_id noch app.kanal gesetzt.
    """
    from sqlalchemy import text

    from app.db import engine

    assert admin_client.patch("/api/v1/benutzer/1", json={"nebenstelle": "1"}).status_code == 200
    assert admin_client.get("/api/v1/benutzer").status_code == 200
    verbindungen = [engine().connect() for _ in range(3)]  # mehrere, um wiederverwendete zu erwischen
    try:
        for v in verbindungen:
            werte = v.execute(
                text("SELECT current_setting('app.benutzer_id', true), current_setting('app.kanal', true)")
            ).one()
            assert werte[0] in (None, ""), werte
            assert werte[1] in (None, ""), werte
    finally:
        for v in verbindungen:
            v.close()


def test_T06_anlage_start_admin_mit_kanal_job(client):
    with neue_sitzung() as s:
        e = protokoll.eintraege(s, "benutzer")
    assert e[-1]["aktion"] == "INSERT" and e[-1]["kanal"] == "job"


def test_T06_aenderung_durch_anderen_benutzer(client, testnutzer):
    """Ein zweiter Verwalter (TGF) wird als Urheber protokolliert, nicht der Admin."""
    tgf = anmelden(client, "TGF")
    r = client.patch(f"/api/v1/benutzer/{tgf['id']}", json={"nebenstelle": "99"})
    assert r.status_code == 200
    with neue_sitzung() as s:
        e = [x for x in protokoll.eintraege(s, "benutzer", tgf["id"]) if x["aktion"] == "UPDATE"][0]
    assert e["benutzer_id"] == tgf["id"]

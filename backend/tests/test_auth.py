"""Anmeldung, Abmeldung, /auth/ich, Token [R-01] [T-05] [T-08]."""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.conftest import ADMIN, TEST_PASSWORT, anmelden

pytestmark = pytest.mark.anforderung("R-01")


def test_R01_anmelden_liefert_benutzer_und_httponly_cookie(client):
    r = client.post("/api/v1/auth/anmelden", json=ADMIN)
    assert r.status_code == 200
    b = r.json()["benutzer"]
    assert set(b) == {"id", "name", "kuerzel", "email", "rollenvorlage", "rechte"}
    assert b["name"] == "Ada Administra"
    assert b["kuerzel"] == "ADM"
    assert b["email"] == "admin@ecocan.example"
    assert b["rollenvorlage"] == {"code": "geschaeftsfuehrung", "bezeichnung": "Geschäftsführung"}
    assert "benutzer.verwalten" in b["rechte"]
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("ecocan_sitzung=")
    assert "HttpOnly" in cookie
    assert "samesite=lax" in cookie.lower()


def test_R01_anmelden_mit_kuerzel_ohne_grossschreibung(client):
    r = client.post("/api/v1/auth/anmelden", json={"login": "adm", "passwort": ADMIN["passwort"]})
    assert r.status_code == 200
    assert r.json()["benutzer"]["kuerzel"] == "ADM"


def test_R01_falsches_passwort_401_im_fehlerformat(client):
    r = client.post("/api/v1/auth/anmelden", json={"login": ADMIN["login"], "passwort": "falsch"})
    assert r.status_code == 401
    assert set(r.json()) == {"code", "meldung", "details"}
    assert r.json()["code"] == "anmeldung_fehlgeschlagen"
    assert "set-cookie" not in r.headers


def test_R01_unbekannter_login_401(client):
    r = client.post("/api/v1/auth/anmelden", json={"login": "niemand@ecocan.example", "passwort": "x"})
    assert r.status_code == 401


def test_R01_ich_ohne_anmeldung_401(client):
    r = client.get("/api/v1/auth/ich")
    assert r.status_code == 401
    assert r.json() == {"code": "nicht_angemeldet", "meldung": "Bitte melden Sie sich an.", "details": None}


def test_R01_ich_nach_anmeldung(admin_client):
    r = admin_client.get("/api/v1/auth/ich")
    assert r.status_code == 200
    assert r.json()["kuerzel"] == "ADM"


def test_R01_abmelden_loescht_cookie_und_sitzung(admin_client):
    alt = admin_client.cookies.get("ecocan_sitzung")
    r = admin_client.post("/api/v1/auth/abmelden")
    assert r.status_code == 204
    assert 'ecocan_sitzung=""' in r.headers["set-cookie"] or "Max-Age=0" in r.headers["set-cookie"]
    assert admin_client.get("/api/v1/auth/ich").status_code == 401
    # Das alte Cookie ist serverseitig widerrufen
    admin_client.cookies.set("ecocan_sitzung", alt)
    assert admin_client.get("/api/v1/auth/ich").status_code == 401


def test_R01_deaktivierter_benutzer_kann_sich_nicht_anmelden(client, testnutzer):
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE benutzer SET aktiv = false WHERE kuerzel = 'TVK'"))
        s.commit()
    r = client.post("/api/v1/auth/anmelden", json={"login": "TVK", "passwort": TEST_PASSWORT})
    assert r.status_code == 401


def test_R01_benutzer_ohne_passwort_kein_login(admin_client):
    r = admin_client.post(
        "/api/v1/benutzer",
        json={"kuerzel": "WX", "vorname": "Alt", "nachname": "Import", "rollenvorlage": "verkauf"},
    )
    assert r.status_code == 201
    assert r.json()["hat_login"] is False
    admin_client.cookies.clear()
    assert admin_client.post("/api/v1/auth/anmelden", json={"login": "WX", "passwort": "irgendwas"}).status_code == 401


def test_R01_start_admin_nur_wenn_keine_benutzer(client):
    from app.start_admin import start_admin_anlegen

    assert start_admin_anlegen() is None  # es gibt schon den Admin
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM benutzer")).scalar() == 1


@pytest.mark.anforderung("T-08")
@pytest.mark.anforderung("T-05")
def test_T08_T05_persoenliches_token_nur_hash_gespeichert_und_bearer(admin_client):
    r = admin_client.post("/api/v1/auth/token", json={"name": "Claude Desktop", "art": "mcp", "gueltig_tage": 30})
    assert r.status_code == 201
    daten = r.json()
    token = daten["token"]
    assert daten["art"] == "mcp"
    with neue_sitzung() as s:
        hashes = [z[0] for z in s.execute(text("SELECT token_hash FROM zugangstoken WHERE id = :i"), {"i": daten["id"]})]
    assert hashes and hashes[0] != token and token not in hashes[0]
    admin_client.cookies.clear()
    r = admin_client.get("/api/v1/auth/ich", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["kuerzel"] == "ADM"
    # Liste ohne Klartext, Widerruf sperrt das Token
    r = admin_client.get("/api/v1/auth/token", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and "token" not in r.json()[0]
    r = admin_client.delete(f"/api/v1/auth/token/{daten['id']}", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 204
    assert admin_client.get("/api/v1/auth/ich", headers={"Authorization": f"Bearer {token}"}).status_code == 401


@pytest.mark.anforderung("T-08")
def test_T08_sitzungstoken_gilt_nicht_als_bearer(client):
    r = client.post("/api/v1/auth/anmelden", json=ADMIN)
    sitzung = r.cookies.get("ecocan_sitzung") or client.cookies.get("ecocan_sitzung")
    client.cookies.clear()
    assert client.get("/api/v1/auth/ich", headers={"Authorization": f"Bearer {sitzung}"}).status_code == 401


def test_R01_token_ohne_anmeldung_401(client):
    assert client.post("/api/v1/auth/token", json={}).status_code == 401


def test_R01_testnutzer_je_rollenvorlage(client, testnutzer):
    for vorlage, kuerzel in testnutzer.items():
        b = anmelden(client, kuerzel)
        assert b["rollenvorlage"]["code"] == vorlage

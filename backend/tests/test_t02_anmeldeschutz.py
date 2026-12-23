"""Schutz gegen Passwort-Raten bei POST /auth/anmelden [T-02] [T-06] [R-01] (Art. 32 DSGVO). Nur erfundene Testdaten."""

import pytest

from app import anmeldeschutz
from tests.conftest import ADMIN, TEST_PASSWORT

pytestmark = [pytest.mark.anforderung("T-02"), pytest.mark.anforderung("T-06")]
URL = "/api/v1/auth/anmelden"


def _an(client, login, passwort, **kopf):
    client.cookies.clear()
    return client.post(URL, json={"login": login, "passwort": passwort}, headers=kopf)


def test_t02_fuenf_fehlversuche_dann_429_auch_mit_richtigem_passwort(client, testnutzer):
    for _ in range(5):
        r = _an(client, "TVK", "falsch")
        assert r.status_code == 401 and r.json()["code"] == "anmeldung_fehlgeschlagen"
    r = _an(client, "  tvk ", TEST_PASSWORT)   # normalisierter Login, richtiges Passwort
    assert r.status_code == 429 and r.json()["code"] == "zu_viele_versuche"
    assert 1 <= int(r.headers["Retry-After"]) <= 15 * 60 and r.json()["details"]["retry_after"] == int(r.headers["Retry-After"])
    assert "ecocan_sitzung" not in r.cookies


def test_t02_kein_hinweis_ob_login_existiert(client, testnutzer):
    antworten = []
    for login in ("TVK", "GIBTESNICHT"):
        for _ in range(5):
            antworten.append(_an(client, login, "falsch").json())
        anmeldeschutz.zuruecksetzen()
    assert all(a == antworten[0] for a in antworten)
    for login in ("TVK", "GIBTESNICHT"):
        for _ in range(5):
            _an(client, login, "falsch")
        r = _an(client, login, "falsch")
        assert r.status_code == 429 and r.json()["meldung"] == "Zu viele fehlgeschlagene Anmeldeversuche. Bitte später erneut versuchen."
        anmeldeschutz.zuruecksetzen()


def test_t02_erfolg_setzt_login_zaehler_zurueck(client, testnutzer):
    for _ in range(4):
        _an(client, "TVK", "falsch")
    assert _an(client, "TVK", TEST_PASSWORT).status_code == 200
    anmeldeschutz._ip.clear()   # nur den Login-Zähler betrachten
    for _ in range(4):
        assert _an(client, "TVK", "falsch").status_code == 401
    assert _an(client, "TVK", TEST_PASSWORT).status_code == 200


def test_t02_zaehler_je_ip(client, testnutzer):
    for i in range(5):
        _an(client, f"RATEN{i}", "falsch")
    r = _an(client, ADMIN["login"], ADMIN["passwort"])   # gleiche IP, anderer Login
    assert r.status_code == 429


def test_t02_x_forwarded_for_nur_vom_vertrauten_proxy(client, testnutzer, monkeypatch):
    from app.config import einstellungen

    for i in range(5):
        _an(client, f"RATEN{i}", "falsch", **{"X-Forwarded-For": "203.0.113.7"})
    # ohne vertrauten Proxy zählt client.host (testclient): gesperrt, auch mit anderem Kopf
    assert _an(client, "TVK", TEST_PASSWORT, **{"X-Forwarded-For": "198.51.100.1"}).status_code == 429
    anmeldeschutz.zuruecksetzen()
    monkeypatch.setenv("ANMELDUNG_VERTRAUTE_PROXIES", "testclient")
    einstellungen.cache_clear()
    try:
        for i in range(5):
            _an(client, f"RATEN{i}", "falsch", **{"X-Forwarded-For": "198.51.100.9, 203.0.113.7"})
        assert _an(client, "TVK", TEST_PASSWORT, **{"X-Forwarded-For": "198.51.100.1"}).status_code == 200
        assert _an(client, "TID", TEST_PASSWORT, **{"X-Forwarded-For": "203.0.113.7"}).status_code == 429
    finally:
        monkeypatch.delenv("ANMELDUNG_VERTRAUTE_PROXIES")
        einstellungen.cache_clear()


def test_t02_grenzwerte_aus_config(client, testnutzer, monkeypatch):
    from app.config import einstellungen

    monkeypatch.setenv("ANMELDUNG_MAX_VERSUCHE", "2")
    monkeypatch.setenv("ANMELDUNG_SPERRE_MINUTEN", "1")
    einstellungen.cache_clear()
    try:
        _an(client, "TVK", "falsch")
        _an(client, "TVK", "falsch")
        r = _an(client, "TVK", TEST_PASSWORT)
        assert r.status_code == 429 and int(r.headers["Retry-After"]) <= 60
    finally:
        monkeypatch.delenv("ANMELDUNG_MAX_VERSUCHE")
        monkeypatch.delenv("ANMELDUNG_SPERRE_MINUTEN")
        einstellungen.cache_clear()


def test_t02_fenster_laeuft_ab(client, testnutzer, monkeypatch):
    jetzt = [1000.0]
    monkeypatch.setattr(anmeldeschutz.time, "monotonic", lambda: jetzt[0])
    for _ in range(5):
        _an(client, "TVK", "falsch")
    assert _an(client, "TVK", TEST_PASSWORT).status_code == 429
    jetzt[0] += 15 * 60 + 1
    assert _an(client, "TVK", TEST_PASSWORT).status_code == 200


@pytest.mark.anforderung("A-08")
def test_t06_startwert_oeffnungsverfolgung_aus(client, testnutzer):
    """Art. 25 DSGVO: ab 0010 ist die Öffnungsverfolgung per Pixel standardmäßig aus."""
    from sqlalchemy import text

    from app.db import neue_sitzung

    with neue_sitzung() as s:
        assert s.execute(text("SELECT wert FROM einstellung WHERE schluessel = 'angebot_oeffnung_verfolgen'")).scalar() is False

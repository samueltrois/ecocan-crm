"""Adapter-Status: Testmodus sichtbar, ohne Geheimnisse [T-03] [K-14] [P-15] [P-19]."""

import pytest

from app.config import einstellungen
from tests.hilfen import API, als

pytestmark = pytest.mark.anforderung("T-03")

GEHEIM = "GEHEIM-MARKE-4711"


def test_t03_adapter_status_fuer_jede_angemeldete_person_mit_testmodus(client, testnutzer):
    assert client.get(f"{API}/system/adapter").status_code == 401
    als(client, "TEA")  # externe Akquise: wenigste Rechte
    r = client.get(f"{API}/system/adapter")
    assert r.status_code == 200, r.text
    eintraege = {a["dienst"]: a for a in r.json()["adapter"]}
    assert list(eintraege) == ["m365", "mailversand", "ki", "transkription", "telefon", "website", "vies", "recherche", "geo", "routing"]
    for dienst in ("m365", "mailversand", "ki", "transkription", "telefon", "vies", "recherche", "geo", "routing"):
        assert eintraege[dienst]["adapter"] == "test" and eintraege[dienst]["testmodus"] is True and eintraege[dienst]["bereit"] is True
    assert "P-15" in eintraege["m365"]["kennungen"] and "P-19" in eintraege["ki"]["kennungen"]


def test_t03_adapter_status_gibt_keine_geheimnisse_aus_und_meldet_nicht_bereit(client, testnutzer, monkeypatch):
    e = einstellungen()
    for feld in ("m365_client_secret", "m365_tenant_id", "m365_client_id", "ki_api_key", "smtp_passwort", "telefon_token", "website_secret", "telefon_ereignis_geheimnis"):
        monkeypatch.setattr(e, feld, GEHEIM)
    monkeypatch.setattr(e, "ki_url", f"http://nutzer:{GEHEIM}@ki.example")
    monkeypatch.setattr(e, "smtp_host", f"{GEHEIM}.example")
    monkeypatch.setattr(e, "m365_adapter", "graph")
    monkeypatch.setattr(e, "ki_adapter", "ollama")
    monkeypatch.setattr(e, "geo_adapter", "unbekannt_xy")
    monkeypatch.setattr(e, "mail_adapter", "smtp")
    als(client, "TVK")
    r = client.get(f"{API}/system/adapter")
    assert r.status_code == 200 and GEHEIM not in r.text
    a = {x["dienst"]: x for x in r.json()["adapter"]}
    assert a["m365"] == {**a["m365"], "adapter": "graph", "testmodus": False, "bereit": False}
    assert a["ki"]["adapter"] == "ollama" and a["ki"]["bereit"] is False
    assert a["geo"]["bereit"] is False and a["geo"]["testmodus"] is False
    assert a["mailversand"]["adapter"] == "smtp" and a["mailversand"]["bereit"] is True and a["mailversand"]["testmodus"] is False
    assert a["website"]["adapter"] == "hmac" and a["website"]["bereit"] is True

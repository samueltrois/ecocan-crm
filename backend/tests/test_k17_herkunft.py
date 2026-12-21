"""anruf.herkunft je Entstehungsweg (Migration 0002, docs/architektur.md 10.5) [K-17]. Nur synthetische Nummern."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import einstellungen
from app.db import neue_sitzung
from tests.hilfen import API, als, firma_anlegen
from tests.test_k17_telefonie import GEHEIM, geheimnis, nebenstelle_setzen  # noqa: F401

pytestmark = pytest.mark.anforderung("K-17")


def _herkunft(anruf_id: int) -> str:
    with neue_sitzung() as s:
        return s.execute(text("SELECT herkunft FROM anruf WHERE id = :i"), {"i": anruf_id}).scalar_one()


def _ereignis(client, **daten):
    client.cookies.clear()
    return client.post(f"{API}/integrationen/telefon/ereignis", json=daten, headers={"X-Telefon-Geheimnis": GEHEIM})


def test_k17_herkunft_ereignis_mit_und_ohne_anlage_ref(client, testnutzer, geheimnis):
    f = firma_anlegen(client, "Herkunft Ereignis GmbH", telefon="+43316777888")
    r = _ereignis(client, richtung="eingehend", rufnummer="+43316777888", anlage_ref="anl-h1")
    assert r.status_code == 201 and _herkunft(r.json()["anruf_id"]) == "ereignis"
    # Ereignis ohne anlage_ref: trotzdem von der Anlage gemeldet -> Telefonnotiz mit Quelle telefonanlage
    r = _ereignis(client, richtung="ausgehend", rufnummer="+43316777888")
    anruf_id = r.json()["anruf_id"]
    assert r.status_code == 201 and _herkunft(anruf_id) == "ereignis"
    als(client, "TVK")
    assert client.get(f"{API}/anrufe/{anruf_id}").json()["herkunft"] == "ereignis"
    v = client.post(f"{API}/anrufe/{anruf_id}/notiz", json={"text": "Gemeldet ohne Referenz.", "firma_id": f["id"]})
    assert v.status_code == 201 and v.json()["quelle"] == "telefonanlage"


def test_k17_herkunft_waehlen_bleibt_bei_spaeterem_ereignis(client, testnutzer, geheimnis):
    firma_anlegen(client, "Herkunft Wählen KG", telefon="+43662777888")
    nebenstelle_setzen("TVK", "41")
    als(client, "TVK")
    anruf_id = client.post(f"{API}/telefon/waehlen", json={"nummer": "+43662777888"}).json()["anruf_id"]
    assert _herkunft(anruf_id) == "waehlen"
    with neue_sitzung() as s:
        ref = s.execute(text("SELECT anlage_ref FROM anruf WHERE id = :i"), {"i": anruf_id}).scalar_one()
    # Die Anlage meldet den gewählten Anruf später mit derselben anlage_ref
    r = _ereignis(client, richtung="ausgehend", rufnummer="+43662777888", anlage_ref=ref, dauer_sekunden=30)
    assert r.status_code == 200 and r.json()["anruf_id"] == anruf_id
    assert _herkunft(anruf_id) == "waehlen"
    als(client, "TVK")
    a = client.get(f"{API}/anrufe/{anruf_id}").json()
    assert a["herkunft"] == "waehlen" and a["dauer_sekunden"] == 30
    v = client.post(f"{API}/anrufe/{anruf_id}/notiz", json={"text": "Über die Anlage gewählt."}).json()
    assert v["quelle"] == "telefonanlage"


def test_k17_herkunft_waehlen_per_tel_link_quelle_manuell(client, testnutzer, monkeypatch):
    firma_anlegen(client, "Herkunft Link OG", telefon="+43662777999")
    monkeypatch.setenv("TELEFON_ADAPTER", "tel_link")
    einstellungen.cache_clear()
    try:
        als(client, "TVK")
        anruf_id = client.post(f"{API}/telefon/waehlen", json={"nummer": "+43662777999"}).json()["anruf_id"]
        assert _herkunft(anruf_id) == "waehlen"
        v = client.post(f"{API}/anrufe/{anruf_id}/notiz", json={"text": "Selbst gewählt."}).json()
        assert v["quelle"] == "manuell"  # die Anlage kennt den Anruf nicht
    finally:
        monkeypatch.delenv("TELEFON_ADAPTER")
        einstellungen.cache_clear()


def test_k17_herkunft_testanruf(client, testnutzer):
    firma_anlegen(client, "Herkunft Test AG", telefon="+43732777888")
    als(client, "TVK")
    r = client.post(f"{API}/telefon/testanruf", json={"rufnummer": "+43732777888"})
    assert r.status_code == 201 and r.json()["herkunft"] == "testanruf" and _herkunft(r.json()["id"]) == "testanruf"
    v = client.post(f"{API}/anrufe/{r.json()['id']}/notiz", json={"text": "Simuliert."}).json()
    assert v["quelle"] == "telefonanlage"


def test_k17_herkunft_pflicht_und_nur_erlaubte_werte(client):
    for wert in (None, "unbekannt"):
        with neue_sitzung(kanal="job") as s:
            with pytest.raises(IntegrityError):
                s.execute(
                    text("INSERT INTO anruf (richtung, rufnummer, beginn, herkunft) VALUES ('eingehend', '+43100000', now(), :h)"),
                    {"h": wert},
                )
            s.rollback()

"""Dokumentenablage je Firma [K-13] [R-02] [T-06]. Nur synthetische Dateien."""

import hashlib
from pathlib import Path

import pytest

from app.config import einstellungen
from tests.hilfen import API, als, benutzer_id, firma_anlegen, recht_entziehen


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    monkeypatch.setenv("DATEIEN_VERZEICHNIS", str(tmp_path))
    einstellungen.cache_clear()
    yield tmp_path / "dokumente"
    einstellungen.cache_clear()


def hochladen(client, firma_id, inhalt: bytes, name="angebot.pdf", typ="application/pdf", **felder):
    daten = {"firma_id": str(firma_id), **felder} if firma_id is not None else felder
    return client.post(f"{API}/dokumente", data=daten, files={"datei": (name, inhalt, typ)})


@pytest.mark.anforderung("K-13")
def test_k13_hochladen_auflisten_herunterladen(client, testnutzer, ablage):
    f = firma_anlegen(client, "Dokumentenfirma")
    als(client, "TVK")
    inhalt = b"%PDF-1.4 synthetischer Testinhalt"
    r = hochladen(client, f["id"], inhalt, name="Prüfbericht Halle Süd.pdf", kategorie="datenblatt", beschreibung="Test")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["sha256"] == hashlib.sha256(inhalt).hexdigest()
    assert d["groesse_bytes"] == len(inhalt) and d["mime_typ"] == "application/pdf"
    assert d["dateiname"] == "Prüfbericht Halle Süd.pdf" and d["kategorie"]["code"] == "datenblatt"
    assert d["firma_id"] == f["id"] and d["hochgeladen_von"]["kuerzel"] == "TVK"
    # Datei liegt in der Ablage aus der Konfiguration, nicht unter dem Nutzernamen
    dateien = [p for p in ablage.rglob("*") if p.is_file()]
    assert len(dateien) == 1 and dateien[0].read_bytes() == inhalt and "Prüfbericht" not in str(dateien[0])

    liste = client.get(f"{API}/dokumente", params={"firma_id": f["id"]}).json()
    assert [x["id"] for x in liste["eintraege"]] == [d["id"]]
    r = client.get(f"{API}/dokumente/{d['id']}/datei")
    assert r.status_code == 200 and r.content == inhalt
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.headers["content-disposition"].startswith("attachment")
    assert "filename*=utf-8''Pr%C3%BCfbericht" in r.headers["content-disposition"]


@pytest.mark.anforderung("K-13")
def test_k13_groessenlimit(client, testnutzer, ablage, monkeypatch):
    f = firma_anlegen(client, "Limitfirma")
    monkeypatch.setenv("DOKUMENT_MAX_BYTES", "10")
    einstellungen.cache_clear()
    als(client, "TVK")
    r = hochladen(client, f["id"], b"12345678901")
    assert r.status_code == 413 and r.json()["code"] == "datei_zu_gross"
    assert r.json()["details"] == {"max_bytes": 10}
    assert not [p for p in ablage.rglob("*") if p.is_file()]  # keine Reste
    assert hochladen(client, f["id"], b"1234567890").status_code == 201


@pytest.mark.anforderung("K-13")
def test_k13_pruefungen(client, testnutzer, ablage):
    f = firma_anlegen(client, "Prüfdokumente")
    als(client, "TVK")
    r = hochladen(client, None, b"abc")
    assert r.status_code == 422 and r.json()["code"] == "bezug_fehlt"
    r = hochladen(client, f["id"], b"")
    assert r.status_code == 422 and r.json()["code"] == "datei_leer"
    r = hochladen(client, f["id"], b"abc", kategorie="unbekannt")
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"
    assert hochladen(client, 99999, b"abc").status_code == 404
    assert hochladen(client, f["id"], b"gleich").status_code == 201
    r = hochladen(client, f["id"], b"gleich", name="anderer_name.pdf")
    assert r.status_code == 409 and r.json()["code"] == "dokument_doppelt"
    als(client, "TEA")
    assert hochladen(client, f["id"], b"xyz").status_code == 403


@pytest.mark.anforderung("K-13")
@pytest.mark.anforderung("R-02")
def test_k13_r02_herunterladen_nur_mit_sicht_auf_die_firma(client, testnutzer, ablage):
    eigene = firma_anlegen(client, "Eigene Dokfirma", betreuer_id=benutzer_id("TVK"))
    fremde = firma_anlegen(client, "Fremde Dokfirma")
    als(client, "TID")
    d_eigen = hochladen(client, eigene["id"], b"eigen").json()
    d_fremd = hochladen(client, fremde["id"], b"fremd").json()
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.get(f"{API}/dokumente/{d_fremd['id']}/datei").status_code == 404
    assert client.get(f"{API}/dokumente/{d_fremd['id']}").status_code == 404
    assert client.get(f"{API}/dokumente", params={"firma_id": fremde["id"]}).status_code == 404
    assert [x["id"] for x in client.get(f"{API}/dokumente").json()["eintraege"]] == [d_eigen["id"]]
    assert client.get(f"{API}/dokumente/{d_eigen['id']}/datei").content == b"eigen"
    client.cookies.clear()
    assert client.get(f"{API}/dokumente/{d_eigen['id']}/datei").status_code == 401


@pytest.mark.anforderung("K-13")
def test_k13_fehlende_datei_404(client, testnutzer, ablage):
    f = firma_anlegen(client, "Verlorene Datei")
    als(client, "TVK")
    d = hochladen(client, f["id"], b"weg").json()
    for p in ablage.rglob("*"):
        if p.is_file():
            Path(p).unlink()
    r = client.get(f"{API}/dokumente/{d['id']}/datei")
    assert r.status_code == 404 and r.json()["code"] == "datei_fehlt"

"""Dokumentenablage je Projekt: Pläne, Lichtberechnungen, Fotos, Datenblätter [P-13] [R-01] [R-02].

Vertrag: API-VERTRAG.md „Block P, Scheibe B“ (Projektdokumente). Nur synthetische Dateien.
"""

import pytest

from app.config import einstellungen
from tests.hilfen import API, als, projekt_anlegen_api, recht_entziehen

pytestmark = pytest.mark.anforderung("P-13")


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    monkeypatch.setenv("DATEIEN_VERZEICHNIS", str(tmp_path))
    einstellungen.cache_clear()
    yield tmp_path / "dokumente"
    einstellungen.cache_clear()


def hochladen(client, projekt_id, inhalt: bytes, kategorie: str, name="datei.pdf", typ="application/pdf"):
    return client.post(f"{API}/dokumente", data={"projekt_id": str(projekt_id), "kategorie": kategorie}, files={"datei": (name, inhalt, typ)})


def test_p13_vier_kategorien_nur_mit_projekt_ablegen_und_auflisten(client, testnutzer, ablage):
    p = projekt_anlegen_api(client, "Dokumentenprojekt")
    als(client, "TVK")
    ids = []
    for kategorie, name, typ in (
        ("plan", "Grundriss EG.pdf", "application/pdf"),
        ("lichtberechnung", "DIALux Halle.pdf", "application/pdf"),
        ("foto", "Bestand.jpg", "image/jpeg"),
        ("datenblatt", "Leuchte LX-100.pdf", "application/pdf"),
    ):
        r = hochladen(client, p["id"], f"synthetisch {kategorie}".encode(), kategorie, name, typ)
        assert r.status_code == 201, r.text
        d = r.json()
        assert d["projekt_id"] == p["id"] and d["firma_id"] is None and d["kategorie"]["code"] == kategorie
        ids.append(d["id"])
    r = client.get(f"{API}/dokumente", params={"projekt_id": p["id"]})
    assert r.status_code == 200 and r.json()["gesamt"] == 4
    assert {d["kategorie"]["code"] for d in r.json()["eintraege"]} == {"plan", "lichtberechnung", "foto", "datenblatt"}
    datei = client.get(f"{API}/dokumente/{ids[2]}/datei")
    assert datei.status_code == 200 and datei.content == b"synthetisch foto"
    # dieselbe Datei im selben Projekt -> 409
    assert hochladen(client, p["id"], b"synthetisch plan", "plan").json()["code"] == "dokument_doppelt"


@pytest.mark.anforderung("R-01")
def test_p13_recht_projekt_bearbeiten_fuer_reine_projektdokumente(client, testnutzer, ablage):
    p = projekt_anlegen_api(client, "Dokumentenprojekt Rechte")
    recht_entziehen(client, "TVK", "firma.bearbeiten")
    als(client, "TVK")  # hat projekt.bearbeiten, aber nicht firma.bearbeiten
    assert hochladen(client, p["id"], b"plan ohne firma.bearbeiten", "plan").status_code == 201
    als(client, "TEA")  # externe Akquise: kein projekt.bearbeiten
    r = hochladen(client, p["id"], b"plan von TEA", "plan")
    assert r.status_code == 403 and r.json()["details"]["recht"] == "projekt.bearbeiten"


@pytest.mark.anforderung("R-02")
def test_p13_r02_sichtbarkeit_ueber_das_projekt(client, testnutzer, ablage):
    p = projekt_anlegen_api(client, "Dokumentenprojekt fremd", kuerzel="TID", verantwortlich_kuerzel="TID")
    d = hochladen(client, p["id"], b"fremder plan", "plan").json()
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.get(f"{API}/dokumente", params={"projekt_id": p["id"]}).status_code == 404
    assert client.get(f"{API}/dokumente/{d['id']}").status_code == 404
    assert client.get(f"{API}/dokumente/{d['id']}/datei").status_code == 404
    assert hochladen(client, p["id"], b"anderer plan", "plan").status_code == 404

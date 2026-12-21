"""KI-Zusammenfassung von Gesprächen und Notizen im Verlauf [K-15] [K-21]. Nur synthetische Daten."""

import pytest

from app.config import einstellungen
from app.db import neue_sitzung
from app.modelle import Verlaufseintrag
from tests.hilfen import API, als, firma_anlegen, recht_entziehen

pytestmark = pytest.mark.anforderung("K-15")

GESPRAECH = (
    "Telefonat mit Testlicht Süd wegen der neuen Hallenbeleuchtung. Herr Probemann ist neuer Einkaufsleiter. "
    "Er war übrigens lange im Krankenhaus. Nächster Kontakt im März."
)


def notiz(client, firma_id: int, text: str) -> dict:
    r = client.post(f"{API}/verlauf", json={"firma_id": firma_id, "art": "telefon", "text": text})
    assert r.status_code == 201, r.text
    return r.json()


def test_k15_zusammenfassen_speichert_ki_zusammenfassung_deterministisch(client, testnutzer):
    f = firma_anlegen(client, "Testlicht Süd GmbH")
    als(client, "TVK")
    e = notiz(client, f["id"], GESPRAECH)
    r = client.post(f"{API}/verlauf/{e['id']}/zusammenfassen")
    assert r.status_code == 200, r.text
    z = r.json()["ki_zusammenfassung"]
    assert z.startswith("• Telefonat mit Testlicht Süd")
    assert "Ansprechpartner Herr Probemann: Einkaufsleiter" in z
    assert "Nächster Kontakt: 01.03." in z
    # Datenschutz: Gesundheit wird weder zusammengefasst noch gespeichert, nur die Kategorie gemeldet
    assert "Krankenhaus" not in z
    assert r.json()["entfernt"] == [{"kategorie": "gesundheit", "hinweis": "Angabe zur Gesundheit", "anzahl": 1}]
    # Deterministisch: zweiter Aufruf gibt dieselbe Kurzfassung
    assert client.post(f"{API}/verlauf/{e['id']}/zusammenfassen").json()["ki_zusammenfassung"] == z
    assert client.get(f"{API}/verlauf/{e['id']}").json()["ki_zusammenfassung"] == z


def test_k15_zusammenfassen_braucht_recht_und_text(client, testnutzer):
    f = firma_anlegen(client, "Ohne Text KG")
    als(client, "TVK")
    r = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "art": "notiz", "betreff": "  "})
    assert r.status_code == 422
    e = notiz(client, f["id"], "Kurz angerufen.")
    als(client, "TEA")  # ohne firma.bearbeiten
    assert client.post(f"{API}/verlauf/{e['id']}/zusammenfassen").status_code == 403
    als(client, "TVK")
    with neue_sitzung(kanal="job") as s:  # Text besteht nur aus einer sensiblen Angabe
        v = s.get(Verlaufseintrag, e["id"])
        v.text = "Er hatte eine Operation."
        s.commit()
    r = client.post(f"{API}/verlauf/{e['id']}/zusammenfassen")
    assert r.status_code == 422 and r.json()["code"] == "kein_text"

def test_k15_ki_nicht_konfiguriert_503(client, testnutzer, monkeypatch):
    f = firma_anlegen(client, "Ollama Wartet GmbH")
    als(client, "TVK")
    e = notiz(client, f["id"], "Gespräch über Angebot.")
    monkeypatch.setenv("KI_ADAPTER", "ollama")
    einstellungen.cache_clear()
    try:
        r = client.post(f"{API}/verlauf/{e['id']}/zusammenfassen")
    finally:
        monkeypatch.delenv("KI_ADAPTER")
        einstellungen.cache_clear()
    assert r.status_code == 503 and r.json()["code"] == "ki_nicht_konfiguriert"
    assert "nicht konfiguriert" in r.json()["meldung"]


@pytest.mark.anforderung("K-21")
def test_k15_k21_sprachnotiz_landet_mit_zusammenfassung_im_verlauf(client, testnutzer):
    f = firma_anlegen(client, "Sprachbau Ost GmbH")
    als(client, "TVK")
    r = client.post(
        f"{API}/sprachnotizen",
        data={"text": "War gerade bei Firma Sprachbau Ost, Frau Musterfrau ist neue Einkaufsleiterin, sie hatte eine Operation. Nächster Besuch im März."},
    )
    assert r.status_code == 201, r.text
    entwurf = r.json()
    r = client.post(f"{API}/entwuerfe/{entwurf['id']}/bestaetigen")
    assert r.status_code == 200, r.text
    vid = next(x["id"] for x in r.json()["ergebnis"] if x["tabelle"] == "verlaufseintrag")
    v = client.get(f"{API}/verlauf/{vid}").json()
    assert v["firma"]["id"] == f["id"] and v["quelle"] == "sprachnotiz"
    assert v["ki_zusammenfassung"] and "Besuch bei Sprachbau Ost" in v["ki_zusammenfassung"]
    assert "Operation" not in v["ki_zusammenfassung"] and "Operation" not in (v["text"] or "")


def test_k15_zusammenfassen_ohne_sichtbarkeit_404(client, testnutzer):
    f = firma_anlegen(client, "Unsichtbar Zusammen GmbH")
    als(client, "TID")
    e = notiz(client, f["id"], "Notiz zur Firma.")
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.post(f"{API}/verlauf/{e['id']}/zusammenfassen").status_code == 404

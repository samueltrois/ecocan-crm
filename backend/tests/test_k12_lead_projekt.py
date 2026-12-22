"""Lead-Umwandlung mit Projekt: Lead-Quelle und Tippgeber gehen ins Projekt über [K-12] [K-21] [K-20] [K-04] [P-03].

Derselbe Projekt-Dienst wie POST /projekte. Nur synthetische Daten.
"""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, firma_anlegen, firma_daten, projekt_daten


def tipp_lead(client, tippgeber_id: int, firmenname: str = "Hallenbau Neu KG") -> int:
    als(client, "TVK")
    r = client.post(
        f"{API}/leads",
        json={"quelle": "kundentipp", "firmenname": firmenname, "nachricht": "baut neue Halle", "tippgeber_firma_id": tippgeber_id},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.mark.anforderung("K-12")
@pytest.mark.anforderung("K-21")
def test_k12_k21_umwandeln_in_bestehende_firma_mit_projekt(client, testnutzer):
    tippgeber = firma_anlegen(client, "Tippgeber Stammkunde GmbH")
    ziel = firma_anlegen(client, "Hallenbau Bestand KG")
    lead_id = tipp_lead(client, tippgeber["id"])
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma_id": ziel["id"], "projekt": projekt_daten("Neue Halle")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ergebnis"] == "umgewandelt" and body["projekt_id"] and body["lead"]["projekt_id"] == body["projekt_id"]
    p = client.get(f"{API}/projekte/{body['projekt_id']}").json()
    assert p["lead_quelle"]["code"] == "kundentipp"
    assert p["tippgeber_firma"] == {"id": tippgeber["id"], "name": "Tippgeber Stammkunde GmbH"}
    assert [(b["firma"]["id"], b["rolle"]["code"]) for b in p["beteiligte"]] == [(ziel["id"], "auftraggeber")]
    assert p["nummer"].startswith("P-")
    # angegebene Quelle hat Vorrang
    lead2 = tipp_lead(client, tippgeber["id"], "Zweite Halle KG")
    r = client.post(f"{API}/leads/{lead2}/umwandeln", json={"firma_id": ziel["id"], "projekt": projekt_daten("Zweite Halle", lead_quelle="messe")})
    assert client.get(f"{API}/projekte/{r.json()['projekt_id']}").json()["lead_quelle"]["code"] == "messe"


@pytest.mark.anforderung("K-12")
def test_k12_umwandeln_ohne_projekt_wie_bisher_und_pflichtfehler(client, testnutzer):
    tippgeber = firma_anlegen(client, "Tippgeber Zwei GmbH")
    ziel = firma_anlegen(client, "Ziel Zwei GmbH")
    lead_id = tipp_lead(client, tippgeber["id"])
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma_id": ziel["id"], "projekt": projekt_daten("Ohne WV", wiedervorlage_am=None)})
    assert r.status_code == 422 and r.json()["code"] == "wiedervorlage_fehlt"
    assert client.get(f"{API}/leads/{lead_id}").json()["status"] == "neu"  # nichts gespeichert
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma_id": ziel["id"]})
    assert r.status_code == 200 and r.json()["projekt_id"] is None
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM projekt")).scalar_one() == 0


@pytest.mark.anforderung("K-12")
@pytest.mark.anforderung("K-04")
def test_k12_k04_neue_firma_direkt_und_ueber_freigabe_mit_projekt(client, testnutzer):
    tippgeber = firma_anlegen(client, "Tippgeber Drei GmbH")
    # Innendienst: Firma sofort angelegt, Projekt gleich mit
    lead_a = tipp_lead(client, tippgeber["id"], "Direkt Neu GmbH")
    als(client, "TID")
    r = client.post(
        f"{API}/leads/{lead_a}/umwandeln",
        json={"firma": firma_daten("Direkt Neu GmbH", aehnliche_bestaetigt=True), "projekt": projekt_daten("Direkt Halle")},
    )
    assert r.status_code == 200, r.text
    p = client.get(f"{API}/projekte/{r.json()['projekt_id']}").json()
    assert p["beteiligte"][0]["firma"]["id"] == r.json()["firma"]["id"] and p["lead_quelle"]["code"] == "kundentipp"
    # Verkauf: Firmenvorschlag; Projekt entsteht erst mit der Freigabe
    lead_b = tipp_lead(client, tippgeber["id"], "Vorschlag Neu GmbH")
    r = client.post(
        f"{API}/leads/{lead_b}/umwandeln",
        json={"firma": firma_daten("Vorschlag Neu GmbH", aehnliche_bestaetigt=True), "projekt": projekt_daten("Vorschlag Halle", budgetpreis=5000)},
    )
    assert r.status_code == 200, r.text
    assert r.json()["ergebnis"] == "freigabe_beantragt" and r.json()["projekt_id"] is None
    fid = r.json()["freigabe_id"]
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM projekt WHERE name = 'Vorschlag Halle'")).scalar_one() == 0
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben", "aehnliche_bestaetigt": True})
    assert r.status_code == 200, r.text
    lead = client.get(f"{API}/leads/{lead_b}").json()
    assert lead["status"] == "umgewandelt" and lead["projekt_id"]
    p = client.get(f"{API}/projekte/{lead['projekt_id']}").json()
    assert p["name"] == "Vorschlag Halle" and p["budgetpreis"] == 5000.0
    assert p["tippgeber_firma"]["id"] == tippgeber["id"] and p["beteiligte"][0]["firma"]["id"] == r.json()["ergebnis_id"]
    # Projektdaten werden schon beim Einreichen geprüft
    lead_c = tipp_lead(client, tippgeber["id"], "Fehler Neu GmbH")
    r = client.post(
        f"{API}/leads/{lead_c}/umwandeln",
        json={"firma": firma_daten("Fehler Neu GmbH", aehnliche_bestaetigt=True), "projekt": projekt_daten("X", phase="gibtsnicht")},
    )
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"


@pytest.mark.anforderung("K-12")
def test_k12_projekt_bei_umwandlung_braucht_projekt_bearbeiten(client, testnutzer):
    from tests.hilfen import recht_entziehen

    tippgeber = firma_anlegen(client, "Tippgeber Vier GmbH")
    ziel = firma_anlegen(client, "Ziel Vier GmbH")
    lead_id = tipp_lead(client, tippgeber["id"])
    recht_entziehen(client, "TVK", "projekt.bearbeiten")
    als(client, "TVK")
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma_id": ziel["id"], "projekt": projekt_daten("Ohne Recht")})
    assert r.status_code == 403 and r.json()["details"] == {"recht": "projekt.bearbeiten"}

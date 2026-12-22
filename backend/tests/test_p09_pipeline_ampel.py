"""Pipeline-Ampel je Verkäufer und änderbare Schwelle [P-09] [R-01].

Vertrag: backend/API-VERTRAG.md „Block P, Scheibe B“; Sicht v_pipeline_ampel (docs/architektur.md 11.4).
"""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, benutzer_id, projekt_anlegen_api, tag

pytestmark = pytest.mark.anforderung("P-09")


def _zeile(client, kuerzel: str) -> dict:
    r = client.get(f"{API}/auswertungen/pipeline-ampel")
    assert r.status_code == 200, r.text
    return next(z for z in r.json()["verkaeufer"] if z["benutzer"]["kuerzel"] == kuerzel)


def test_p09_anzahl_volumen_gewichtet_pipeline_ohne_auftrag(client, testnutzer):
    projekt_anlegen_api(client, "Ampel A", budgetpreis=100000, wahrscheinlichkeit_pct=50)
    projekt_anlegen_api(client, "Ampel B", budgetpreis=40000, wahrscheinlichkeit_pct=25, phase="verhandlung")
    projekt_anlegen_api(client, "Ampel Auftrag", budgetpreis=60000, wahrscheinlichkeit_pct=100, phase="auftrag")
    als(client, "TGF")
    z = _zeile(client, "TVK")
    assert z["anzahl_pipeline"] == 2 and z["volumen_pipeline"] == 140000.0 and z["volumen_pipeline_gewichtet"] == 60000.0
    assert z["anzahl_offen"] == 3 and z["volumen"] == 200000.0 and z["volumen_gewichtet"] == 120000.0
    assert z["anzahl_ueberfaellig"] == 0 and z["rot"] is False
    tea = _zeile(client, "TEA")
    assert tea["anzahl_offen"] == 0 and tea["volumen"] == 0.0
    assert client.get(f"{API}/auswertungen/pipeline-ampel").json()["schwelle_rot"] == 3


def test_p09_rot_ab_schwelle_und_schwelle_aenderbar(client, testnutzer):
    for i in range(2):
        projekt_anlegen_api(client, f"Ampel ueberfaellig {i}", wiedervorlage_am=tag(-1 - i))
    projekt_anlegen_api(client, "Ampel Auftrag ueberfaellig", phase="lieferung", wiedervorlage_am=tag(-3))  # zählt mit (alle offenen)
    projekt_anlegen_api(client, "Ampel puenktlich", wiedervorlage_am=tag(2))
    als(client, "TGF")
    z = _zeile(client, "TVK")
    assert z["anzahl_ueberfaellig"] == 3 and z["rot"] is True  # 3 >= Startwert 3
    r = client.patch(f"{API}/einstellungen/ampel_rot_ab_ueberfaellig", json={"wert": 4})
    assert r.status_code == 200, r.text
    assert r.json()["wert"] == 4 and r.json()["startwert_unbestaetigt"] is False
    z = _zeile(client, "TVK")
    assert z["rot"] is False
    assert client.get(f"{API}/auswertungen/pipeline-ampel").json()["schwelle_rot"] == 4
    client.patch(f"{API}/einstellungen/ampel_rot_ab_ueberfaellig", json={"wert": 2})
    assert _zeile(client, "TVK")["rot"] is True


@pytest.mark.anforderung("R-01")
def test_p09_rechte_alle_eigene_keine(client, testnutzer):
    projekt_anlegen_api(client, "Ampel Rechte")
    als(client, "TGF")  # auswertung.alle
    assert {z["benutzer"]["kuerzel"] for z in client.get(f"{API}/auswertungen/pipeline-ampel").json()["verkaeufer"]} == {"TVK", "TEA"}
    r = client.get(f"{API}/auswertungen/pipeline-ampel", params={"benutzer": benutzer_id("TEA")})
    assert [z["benutzer"]["kuerzel"] for z in r.json()["verkaeufer"]] == ["TEA"]
    als(client, "TVK")  # auswertung.eigene
    r = client.get(f"{API}/auswertungen/pipeline-ampel", params={"benutzer": benutzer_id("TEA")})
    assert [z["benutzer"]["kuerzel"] for z in r.json()["verkaeufer"]] == ["TVK"]
    als(client, "TEA")  # externe Akquise: keine Auswertung
    r = client.get(f"{API}/auswertungen/pipeline-ampel")
    assert r.status_code == 403 and r.json()["code"] == "keine_berechtigung"


# ---------------------------------------------------------------- Einstellungen


def test_p09_einstellungen_lesen_startwert_bestaetigen_und_pruefen(client, testnutzer):
    als(client, "TVK")
    alle = {e["schluessel"]: e for e in client.get(f"{API}/einstellungen").json()}
    assert alle["ampel_rot_ab_ueberfaellig"]["wert"] == 3 and alle["ampel_rot_ab_ueberfaellig"]["startwert_unbestaetigt"] is True
    assert alle["co2_faktor_g_kwh_standard"]["wert"] is None and alle["co2_faktor_g_kwh_standard"]["startwert_unbestaetigt"] is False
    assert alle["ki_bewertung_nachts"]["wert"] is True
    r = client.patch(f"{API}/einstellungen/ampel_rot_ab_ueberfaellig", json={"wert": 5})
    assert r.status_code == 403 and r.json()["details"]["recht"] == "einstellungen.verwalten"
    als(client, "TGF")
    # unverändert speichern = bestätigen, mit Protokoll [T-06]
    r = client.patch(f"{API}/einstellungen/ampel_rot_ab_ueberfaellig", json={"wert": 3})
    assert r.status_code == 200 and r.json()["startwert_unbestaetigt"] is False and r.json()["geaendert_von"]["kuerzel"] == "TGF"
    with neue_sitzung() as s:
        n = s.execute(text("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'einstellung' AND aktion = 'UPDATE' AND benutzer_id = :b"), {"b": benutzer_id("TGF")}).scalar()
    assert n == 1
    for falsch in (0, "3", 2.5, True):
        r = client.patch(f"{API}/einstellungen/ampel_rot_ab_ueberfaellig", json={"wert": falsch})
        assert r.status_code == 422 and r.json()["code"] == "validierung", falsch
    assert client.patch(f"{API}/einstellungen/ki_bewertung_nachts", json={"wert": "ja"}).status_code == 422
    assert client.patch(f"{API}/einstellungen/wiedervorlage_warnung_tage", json={"wert": 0}).status_code == 200
    assert client.patch(f"{API}/einstellungen/mindestmarge_pct", json={"wert": 12.5}).json()["wert"] == 12.5
    assert client.patch(f"{API}/einstellungen/co2_faktor_g_kwh_standard", json={"wert": None}).json()["wert"] is None
    assert client.get(f"{API}/einstellungen/gibt_es_nicht").status_code == 404
    assert client.patch(f"{API}/einstellungen/gibt_es_nicht", json={"wert": 1}).status_code == 404

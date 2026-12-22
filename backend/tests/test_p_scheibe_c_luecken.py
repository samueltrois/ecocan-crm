"""Vertragslücken aus dem Frontend (Scheibe B), nachgezogen in Scheibe C:
DELETE /ausschreibungen [P-12] [T-06], projekt_id an Benachrichtigungen [P-12] [P-17] [P-15],
Typ/Min/Max der Einstellungen [P-08] [P-09]. Nur erfundene Testdaten."""

from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.worker.jobs import fristen_erinnern
from tests.hilfen import API, als, projekt_anlegen_api, tag


@pytest.mark.anforderung("P-12")
@pytest.mark.anforderung("T-06")
def test_p12_ausschreibung_loeschen_mit_recht_und_protokoll(client, testnutzer):
    p = projekt_anlegen_api(client, "Ausschreibung löschen")
    aid = client.post(f"{API}/ausschreibungen", json={"projekt_id": p["id"], "bezeichnung": "LV Fehleingabe",
                                                       "abgabefrist": f"{tag(10)}T12:00:00+01:00"}).json()["id"]
    als(client, "TEA")  # kein projekt.bearbeiten
    assert client.delete(f"{API}/ausschreibungen/{aid}").status_code == 403
    als(client, "TVK")
    assert client.delete(f"{API}/ausschreibungen/{aid}").status_code == 204
    assert client.get(f"{API}/ausschreibungen/{aid}").status_code == 404
    assert client.delete(f"{API}/ausschreibungen/{aid}").status_code == 404
    with neue_sitzung() as s:
        z = s.execute(text("SELECT kanal, alt FROM aenderungsprotokoll WHERE tabelle = 'ausschreibung' AND aktion = 'DELETE'")).one()
    assert z[0] == "web" and z[1]["bezeichnung"] == "LV Fehleingabe"
    assert fristen_erinnern(date.today() + timedelta(days=8))["ausschreibungen"] == 0


@pytest.mark.anforderung("P-12")
@pytest.mark.anforderung("P-17")
def test_p12_p17_benachrichtigungen_liefern_projekt_id_zum_verlinken(client, testnutzer):
    p = projekt_anlegen_api(client, "Verlinkte Erinnerung")
    client.post(f"{API}/ausschreibungen", json={"projekt_id": p["id"], "bezeichnung": "LV", "abgabefrist": f"{tag(2)}T12:00:00+01:00"})
    client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "frist_antrag": tag(2)})
    fristen_erinnern()
    als(client, "TVK")
    eintraege = client.get(f"{API}/benachrichtigungen").json()["eintraege"]
    arten = {e["art"]: e for e in eintraege}
    assert arten["ausschreibung_frist"]["projekt_id"] == p["id"] and arten["ausschreibung_frist"]["bezug_tabelle"] == "ausschreibung"
    assert arten["foerderung_frist"]["projekt_id"] == p["id"]
    r = client.post(f"{API}/benachrichtigungen/{arten['foerderung_frist']['id']}/gelesen")
    assert r.status_code == 200 and r.json()["projekt_id"] == p["id"]


@pytest.mark.anforderung("P-08")
@pytest.mark.anforderung("P-09")
def test_p08_p09_einstellungen_mit_typ_und_grenzen(client, testnutzer):
    als(client, "TVK")
    e = {x["schluessel"]: x for x in client.get(f"{API}/einstellungen").json()}
    assert (e["ampel_rot_ab_ueberfaellig"]["typ"], e["ampel_rot_ab_ueberfaellig"]["min"], e["ampel_rot_ab_ueberfaellig"]["max"]) == ("ganzzahl", 1, None)
    assert (e["garantie_monate_standard"]["typ"], e["garantie_monate_standard"]["min"]) == ("ganzzahl", 0)
    assert (e["mindestmarge_pct"]["typ"], e["mindestmarge_pct"]["min"], e["mindestmarge_pct"]["max"]) == ("dezimal", 0, 100)  # [A-03] ab 0005 (12.4)
    assert e["ki_bewertung_nachts"]["typ"] == "bool" and e["co2_faktor_g_kwh_standard"]["typ"] == "dezimal"
    assert client.get(f"{API}/einstellungen/wiedervorlage_warnung_tage").json()["min"] == 0

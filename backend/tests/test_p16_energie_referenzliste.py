"""Energie- und CO₂-Einsparung je Projekt, Referenzliste auf Knopfdruck [P-16] (docs/architektur.md 11.2).

Nur erfundene Testdaten."""

import io

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen

pytestmark = pytest.mark.anforderung("P-16")


def abschliessen(client, pid, **weitere):
    r = client.patch(f"{API}/projekte/{pid}", json={"phase": "abgeschlossen", **weitere})
    assert r.status_code == 200, r.text
    return r.json()


def test_p16_ohne_faktor_kwh_sichtbar_co2_leer_mit_faktor_beides(client, testnutzer):
    p = projekt_anlegen_api(client, "Energie Halle", verbrauch_alt_kwh_jahr=120000, verbrauch_neu_kwh_jahr=45000)
    assert p["einsparung_kwh_jahr"] == 75000.0 and p["co2_faktor_g_kwh"] is None and p["einsparung_co2_kg_jahr"] is None
    assert p["als_referenz_freigegeben"] is False
    r = client.patch(f"{API}/projekte/{p['id']}", json={"co2_faktor_g_kwh": 250, "als_referenz_freigegeben": True})
    assert r.status_code == 200, r.text
    assert r.json()["einsparung_co2_kg_jahr"] == 18750.0 and r.json()["als_referenz_freigegeben"] is True
    r = client.patch(f"{API}/projekte/{p['id']}", json={"verbrauch_neu_kwh_jahr": None})
    assert r.json()["einsparung_kwh_jahr"] is None and r.json()["einsparung_co2_kg_jahr"] is None
    assert client.patch(f"{API}/projekte/{p['id']}", json={"verbrauch_alt_kwh_jahr": -1}).status_code == 422
    assert client.patch(f"{API}/projekte/{p['id']}", json={"als_referenz_freigegeben": None}).json()["code"] == "validierung"


def test_p16_standardfaktor_nur_wenn_festgelegt_und_als_momentaufnahme(client, testnutzer):
    p = projekt_anlegen_api(client, "Ohne Standard", verbrauch_alt_kwh_jahr=1000, verbrauch_neu_kwh_jahr=400)
    assert p["co2_faktor_g_kwh"] is None  # Startwert: kein Standardfaktor (Frage 19)
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE einstellung SET wert = '200'::jsonb WHERE schluessel = 'co2_faktor_g_kwh_standard'"))
        s.commit()
    q = projekt_anlegen_api(client, "Mit Standard", verbrauch_alt_kwh_jahr=1000, verbrauch_neu_kwh_jahr=400)
    assert q["co2_faktor_g_kwh"] == 200.0 and q["einsparung_co2_kg_jahr"] == 120.0
    eigen = projekt_anlegen_api(client, "Eigener Faktor", co2_faktor_g_kwh=100)
    assert eigen["co2_faktor_g_kwh"] == 100.0
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE einstellung SET wert = '300'::jsonb WHERE schluessel = 'co2_faktor_g_kwh_standard'"))
        s.commit()
    assert client.get(f"{API}/projekte/{q['id']}").json()["co2_faktor_g_kwh"] == 200.0  # Standard ändert alte Projekte nicht
    assert client.get(f"{API}/projekte/{p['id']}").json()["co2_faktor_g_kwh"] is None


def _referenzprojekte(client):
    f = firma_anlegen(client, "Referenz „Kunde“ – Süd GmbH", ort="Graz")
    a = projekt_anlegen_api(client, "Referenz Halle", verbrauch_alt_kwh_jahr=100000, verbrauch_neu_kwh_jahr=40000, co2_faktor_g_kwh=250,
                            firma_id=f["id"], umsetzung_bis="2026-10-31")
    b = projekt_anlegen_api(client, "Referenz Büro", verbrauch_alt_kwh_jahr=20000, verbrauch_neu_kwh_jahr=8000, umsetzung_bis="2026-06-30")
    nicht_frei = projekt_anlegen_api(client, "Nicht freigegeben", verbrauch_alt_kwh_jahr=1, verbrauch_neu_kwh_jahr=0)
    offen = projekt_anlegen_api(client, "Noch offen", als_referenz_freigegeben=True)
    als(client, "TVK")
    abschliessen(client, a["id"], als_referenz_freigegeben=True)
    abschliessen(client, b["id"], als_referenz_freigegeben=True)
    abschliessen(client, nicht_frei["id"])
    return a, b, offen, f


def test_p16_referenzliste_nur_freigegebene_abgeschlossene_mit_auftraggeber_ort_einsparung(client, testnutzer):
    a, b, offen, f = _referenzprojekte(client)
    r = client.get(f"{API}/referenzliste")
    assert r.status_code == 200, r.text
    liste = r.json()
    assert [e["projekt_id"] for e in liste["eintraege"]] == [a["id"], b["id"]]
    ea, eb = liste["eintraege"]
    assert ea["auftraggeber"] == {"id": f["id"], "name": f["name"]} and ea["ort"] == "Graz"
    assert ea["einsparung_kwh_jahr"] == 60000.0 and ea["einsparung_co2_kg_jahr"] == 15000.0 and ea["co2_faktor_fehlt"] is False
    assert eb["auftraggeber"] is None and eb["einsparung_kwh_jahr"] == 12000.0 and eb["einsparung_co2_kg_jahr"] is None and eb["co2_faktor_fehlt"] is True
    assert liste["summe"] == {"einsparung_kwh_jahr": 72000.0, "einsparung_co2_kg_jahr": 15000.0, "projekte": 2, "projekte_mit_co2": 1}


def test_p16_referenzliste_als_excel_und_pdf(client, testnutzer):
    from openpyxl import load_workbook

    a, b, _, f = _referenzprojekte(client)
    r = client.get(f"{API}/referenzliste", params={"format": "xlsx"})
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    assert 'filename="referenzliste.xlsx"' in r.headers["content-disposition"]
    ws = load_workbook(io.BytesIO(r.content)).active
    zeilen = [list(z) for z in ws.iter_rows(values_only=True)]
    assert zeilen[0][0] == "Nummer" and zeilen[0][6] == "Einsparung kg CO2/Jahr"
    assert zeilen[1][:4] == [a["nummer"], "Referenz Halle", f["name"], "Graz"] and zeilen[1][5] == 60000 and zeilen[1][6] == 15000
    assert zeilen[2][5] == 12000 and zeilen[2][6] == "Faktor fehlt"
    assert zeilen[3][0] == "Summe" and zeilen[3][5] == 72000 and zeilen[4][1] == "CO2: 1 von 2 Projekten"
    r = client.get(f"{API}/referenzliste", params={"format": "pdf"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert client.get(f"{API}/referenzliste", params={"format": "doc"}).status_code == 422


def test_p16_referenzliste_nur_sichtbare_projekte_r02(client, testnutzer):
    a, b, _, _ = _referenzprojekte(client)
    recht_entziehen(client, "TID", "firma.lesen_alle")
    als(client, "TID")
    assert client.get(f"{API}/referenzliste").json()["eintraege"] == []
    assert client.get(f"{API}/referenzliste").status_code == 200
    client.cookies.clear()
    assert client.get(f"{API}/referenzliste").status_code == 401
    assert benutzer_id("TID")

"""Projekte anlegen, ändern, filtern [P-03] [P-04] [P-05] [P-06] [P-08] [K-12] [K-21] [Z-01] [R-01] [R-02] [T-08].

Nur synthetische Daten.
"""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import (
    API,
    als,
    benutzer_id,
    firma_anlegen,
    projekt_anlegen_api,
    projekt_daten,
    recht_entziehen,
    tag,
)
from tests.test_migration_0003 import gj_kurz


@pytest.mark.anforderung("P-03")
@pytest.mark.anforderung("Z-01")
def test_p03_z01_anlegen_mit_systemnummer(client, testnutzer):
    a = projekt_anlegen_api(client, "Hallenlicht Nord")
    b = projekt_anlegen_api(client, "Hallenlicht Süd")
    assert a["nummer"] == f"P-{gj_kurz()}-001" and b["nummer"] == f"P-{gj_kurz()}-002"
    assert a["phase"] == {"code": "anfrage", "bezeichnung": "Anfrage"}
    assert a["ist_offen"] is True and a["ist_pipeline"] is True
    assert a["verantwortlich"]["kuerzel"] == "TVK" and a["erstellt_von"]["kuerzel"] == "TVK"
    assert a["beteiligte"] == [] and a["provisionen"] == []
    assert client.get(f"{API}/projekte/{a['id']}").json()["nummer"] == a["nummer"]


@pytest.mark.anforderung("Z-01")
def test_z01_nummer_wird_nicht_angenommen(client, testnutzer):
    als(client, "TVK")
    r = client.post(f"{API}/projekte", json=projekt_daten("Mit Nummer", nummer="999"))
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    assert r.json()["details"][0]["feld"] == "nummer" and r.json()["details"][0]["fehler"] == "extra_forbidden"
    p = projekt_anlegen_api(client, "Ohne Nummer")
    r = client.patch(f"{API}/projekte/{p['id']}", json={"nummer": "P-2627-777"})
    assert r.status_code == 422 and r.json()["details"][0]["feld"] == "nummer"


@pytest.mark.anforderung("P-03")
@pytest.mark.anforderung("P-08")
def test_p03_p08_pflichtfelder_bei_offener_phase_422(client, testnutzer):
    als(client, "TVK")
    r = client.post(f"{API}/projekte", json={"name": "Ohne Phase"})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    r = client.post(f"{API}/projekte", json=projekt_daten("Ohne Verantwortlichen", verantwortlich_kuerzel=None))
    assert r.status_code == 422 and r.json()["code"] == "verantwortlich_fehlt"
    assert r.json()["details"] == {"feld": "verantwortlich_id", "phase": "anfrage"}
    r = client.post(f"{API}/projekte", json=projekt_daten("Ohne Wiedervorlage", wiedervorlage_am=None))
    assert r.status_code == 422 and r.json()["code"] == "wiedervorlage_fehlt"
    r = client.post(f"{API}/projekte", json=projekt_daten("Falsche Phase", phase="gibtsnicht"))
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"
    r = client.post(f"{API}/projekte", json=projekt_daten("Unbekannter VK", verantwortlich_id=999999))
    assert r.status_code == 422 and r.json()["code"] == "benutzer_unbekannt"
    # geschlossene Phase braucht keine Wiedervorlage und keinen Verantwortlichen
    r = client.post(f"{API}/projekte", json={"name": "Altprojekt", "phase": "abgeschlossen"})
    assert r.status_code == 201, r.text
    assert r.json()["ist_offen"] is False
    # Wiedervorlage leeren bei offener Phase -> 422
    p = projekt_anlegen_api(client, "Offen")
    r = client.patch(f"{API}/projekte/{p['id']}", json={"wiedervorlage_am": None})
    assert r.status_code == 422 and r.json()["code"] == "wiedervorlage_fehlt"
    r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": None})
    assert r.status_code == 422
    # Wiedereröffnen eines geschlossenen Projekts verlangt die Pflichtfelder
    r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": "abgeschlossen"})
    assert r.status_code == 200
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE projekt SET verantwortlich_id = NULL WHERE id = :p"), {"p": p["id"]})
        s.commit()
    r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": "angebot"})
    assert r.status_code == 422 and r.json()["code"] == "verantwortlich_fehlt"


@pytest.mark.anforderung("P-03")
def test_p03_alle_phasen_und_phasenwechsel(client, testnutzer):
    p = projekt_anlegen_api(client, "Phasenprojekt")
    for phase in ("lichtplanung", "angebot", "verhandlung", "auftrag", "lieferung", "abgeschlossen"):
        r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": phase})
        assert r.status_code == 200, r.text
        assert r.json()["phase"]["code"] == phase
    assert r.json()["ist_offen"] is False and r.json()["phase_seit"] == tag(0)
    with neue_sitzung() as s:
        codes = list(s.execute(text("SELECT code FROM auswahlwert WHERE liste = 'projektphase' ORDER BY sortierung")).scalars())
    assert codes == ["anfrage", "lichtplanung", "angebot", "verhandlung", "auftrag", "lieferung", "abgeschlossen", "verloren"]
    # phase_seit springt beim Wechsel auf heute
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE projekt SET phase_seit = current_date - 10 WHERE id = :p"), {"p": p["id"]})
        s.commit()
    assert client.get(f"{API}/projekte/{p['id']}").json()["phase_seit"] == tag(-10)
    r = client.patch(f"{API}/projekte/{p['id']}", json={"name": "Phasenprojekt umbenannt"})
    assert r.json()["phase_seit"] == tag(-10)
    r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": "auftrag", "wiedervorlage_am": tag(3)})
    assert r.json()["phase_seit"] == tag(0)


@pytest.mark.anforderung("P-04")
def test_p04_vertriebsweg_direkt_oder_elektriker(client, testnutzer):
    p = projekt_anlegen_api(client, "Direktprojekt", vertriebsweg="direkt")
    assert p["vertriebsweg"]["code"] == "direkt"
    r = client.patch(f"{API}/projekte/{p['id']}", json={"vertriebsweg": "elektriker"})
    assert r.json()["vertriebsweg"]["code"] == "elektriker"
    r = client.patch(f"{API}/projekte/{p['id']}", json={"vertriebsweg": "grosshandel"})
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"


@pytest.mark.anforderung("P-05")
@pytest.mark.anforderung("P-06")
def test_p05_p06_forecast_felder_und_getrennte_werte(client, testnutzer):
    p = projekt_anlegen_api(
        client,
        "Forecastprojekt",
        budgetpreis=125000,
        wahrscheinlichkeit_pct=40,
        marge_pct=22.5,
        vergabemonat="2027-03-17",
        umsetzung_von="2027-04-01",
        umsetzung_bis="2027-06-30",
    )
    assert p["budgetpreis"] == 125000.0 and p["wahrscheinlichkeit_pct"] == 40 and p["marge_pct"] == 22.5
    assert p["vergabemonat"] == "2027-03-01"  # immer der 1. des Monats
    assert p["umsetzung_von"] == "2027-04-01" and p["umsetzung_bis"] == "2027-06-30"
    assert p["gewichteter_umsatz"] == 50000.0  # Budget × Wahrscheinlichkeit
    assert p["erwartete_marge"] == 28125.0  # Budget × Marge %, ungewichtet
    assert p["erwartete_marge_gewichtet"] == 11250.0
    r = client.patch(f"{API}/projekte/{p['id']}", json={"vergabemonat": "2027-05-31", "wahrscheinlichkeit_pct": 80})
    assert r.json()["vergabemonat"] == "2027-05-01" and r.json()["gewichteter_umsatz"] == 100000.0
    ohne = projekt_anlegen_api(client, "Ohne Budget")
    assert ohne["gewichteter_umsatz"] is None and ohne["erwartete_marge"] is None
    als(client, "TVK")
    for falsch in ({"wahrscheinlichkeit_pct": 101}, {"marge_pct": 12.345}, {"budgetpreis": -1}):
        r = client.patch(f"{API}/projekte/{p['id']}", json=falsch)
        assert r.status_code == 422, falsch
    r = client.patch(f"{API}/projekte/{p['id']}", json={"umsetzung_bis": "2027-01-01"})
    assert r.status_code == 422 and r.json()["details"]["feld"] == "umsetzung_bis"


@pytest.mark.anforderung("K-12")
@pytest.mark.anforderung("K-21")
def test_k12_k21_lead_quelle_und_tippgeber_je_projekt(client, testnutzer):
    tipp = firma_anlegen(client, "Tippgeber Bau GmbH")
    p = projekt_anlegen_api(client, "Messeprojekt", lead_quelle="messe")
    assert p["lead_quelle"] == {"code": "messe", "bezeichnung": "Messe"}
    q = projekt_anlegen_api(client, "Tippprojekt", lead_quelle="kundentipp", tippgeber_firma_id=tipp["id"])
    assert q["tippgeber_firma"] == {"id": tipp["id"], "name": "Tippgeber Bau GmbH"}
    liste = client.get(f"{API}/projekte", params={"lead_quelle": "messe"}).json()
    assert [e["name"] for e in liste["eintraege"]] == ["Messeprojekt"]
    r = client.post(f"{API}/projekte", json=projekt_daten("Falscher Tipp", tippgeber_firma_id=999999))
    assert r.status_code == 422 and r.json()["code"] == "firma_unbekannt"


@pytest.mark.anforderung("P-01")
def test_p01_anlegen_mit_firma_als_auftraggeber(client, testnutzer):
    f = firma_anlegen(client, "Auftraggeber Halle GmbH")
    p = projekt_anlegen_api(client, "Mit Firma", firma_id=f["id"])
    assert [(b["firma"]["id"], b["rolle"]["code"]) for b in p["beteiligte"]] == [(f["id"], "auftraggeber")]
    q = projekt_anlegen_api(client, "Mit Planer", firma_id=f["id"], firma_rolle="planer")
    assert q["beteiligte"][0]["rolle"]["code"] == "planer"


@pytest.mark.anforderung("P-03")
def test_p03_liste_mit_filtern_und_suche(client, testnutzer):
    f = firma_anlegen(client, "Filterfirma GmbH")
    a = projekt_anlegen_api(client, "Turnhalle Alpha", firma_id=f["id"])
    b = projekt_anlegen_api(client, "Bürohaus Beta", kuerzel="TID", verantwortlich_kuerzel="TID")
    als(client, "TVK")
    c = client.post(f"{API}/projekte", json={"name": "Lager Gamma", "phase": "abgeschlossen"}).json()

    def namen(**params):
        r = client.get(f"{API}/projekte", params=params)
        assert r.status_code == 200, r.text
        return sorted(e["name"] for e in r.json()["eintraege"])

    assert namen() == ["Bürohaus Beta", "Lager Gamma", "Turnhalle Alpha"]
    assert namen(offen="true") == ["Bürohaus Beta", "Turnhalle Alpha"]
    assert namen(offen="false") == ["Lager Gamma"]
    assert namen(phase=["abgeschlossen", "anfrage"]) == ["Bürohaus Beta", "Lager Gamma", "Turnhalle Alpha"]
    assert namen(verantwortlich_id=benutzer_id("TID")) == ["Bürohaus Beta"]
    assert namen(firma_id=f["id"]) == ["Turnhalle Alpha"]
    assert namen(suche="halle") == ["Turnhalle Alpha"]
    assert namen(suche=b["nummer"]) == ["Bürohaus Beta"]
    seite = client.get(f"{API}/projekte", params={"pro_seite": 1, "sortierung": "nummer"}).json()
    assert seite["gesamt"] == 3 and [e["id"] for e in seite["eintraege"]] == [a["id"]]
    assert c["nummer"].startswith("P-")


@pytest.mark.anforderung("R-01")
def test_r01_externe_akquise_legt_keine_projekte_an(client, testnutzer):
    p = projekt_anlegen_api(client, "Nur Verkauf")
    als(client, "TEA")
    r = client.post(f"{API}/projekte", json=projekt_daten("Akquise"))
    assert r.status_code == 403 and r.json()["details"] == {"recht": "projekt.bearbeiten"}
    r = client.patch(f"{API}/projekte/{p['id']}", json={"name": "x"})
    assert r.status_code == 403
    assert client.get(f"{API}/projekte/{p['id']}").status_code == 200  # Lesen darf sie (firma.lesen_alle)


@pytest.mark.anforderung("R-02")
def test_r02_ohne_lesen_alle_nur_eigene_projekte(client, testnutzer):
    f = firma_anlegen(client, "Fremde Firma GmbH")
    fremd = projekt_anlegen_api(client, "Fremdes Projekt", kuerzel="TID", verantwortlich_kuerzel="TID", firma_id=f["id"])
    eigen = projekt_anlegen_api(client, "Eigenes Projekt", verantwortlich_kuerzel="TVK")
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert [e["id"] for e in client.get(f"{API}/projekte").json()["eintraege"]] == [eigen["id"]]
    assert client.get(f"{API}/projekte/{fremd['id']}").status_code == 404
    r = client.patch(f"{API}/projekte/{fremd['id']}", json={"name": "x"})
    assert r.status_code == 404
    assert client.get(f"{API}/firmen/{f['id']}/projekte").status_code == 404
    # Betreut TVK die Firma, sieht er auch deren Projekte
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE firma SET betreuer_id = :b WHERE id = :f"), {"b": benutzer_id("TVK"), "f": f["id"]})
        s.commit()
    assert client.get(f"{API}/projekte/{fremd['id']}").status_code == 200


@pytest.mark.anforderung("T-08")
def test_t08_mcp_token_schreibt_keine_projekte(client, testnutzer):
    p = projekt_anlegen_api(client, "MCP Projekt")
    als(client, "TVK")
    token = client.post(f"{API}/auth/token", json={"name": "Claude", "art": "mcp"}).json()["token"]
    client.cookies.clear()
    h = {"Authorization": f"Bearer {token}"}
    assert client.get(f"{API}/projekte/{p['id']}", headers=h).status_code == 200
    for methode, pfad, body in (
        ("post", "/projekte", projekt_daten("Per MCP")),
        ("patch", f"/projekte/{p['id']}", {"name": "x"}),
        ("put", f"/projekte/{p['id']}/beteiligte", {"beteiligte": []}),
        ("put", f"/projekte/{p['id']}/provisionen", {"provisionen": []}),
    ):
        r = getattr(client, methode)(f"{API}{pfad}", json=body, headers=h)
        assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf", pfad


@pytest.mark.anforderung("T-06")
def test_t06_projekt_aenderungen_im_protokoll(client, testnutzer):
    f = firma_anlegen(client, "Protokollfirma GmbH")
    p = projekt_anlegen_api(client, "Protokollprojekt")
    client.patch(f"{API}/projekte/{p['id']}", json={"budgetpreis": 1000})
    als(client, "TGF")
    assert client.put(f"{API}/projekte/{p['id']}/beteiligte", json={"beteiligte": [{"firma_id": f["id"], "rolle": "planer"}]}).status_code == 200
    r = client.put(f"{API}/projekte/{p['id']}/provisionen", json={"provisionen": [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 100}]})
    assert r.status_code == 200, r.text
    # unverändert erneut senden -> kein neuer Eintrag
    client.put(f"{API}/projekte/{p['id']}/beteiligte", json={"beteiligte": [{"firma_id": f["id"], "rolle": "planer"}]})
    client.put(f"{API}/projekte/{p['id']}/provisionen", json={"provisionen": [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 100}]})
    with neue_sitzung() as s:
        zeilen = s.execute(
            text(
                "SELECT tabelle, aktion, kanal, benutzer_id FROM aenderungsprotokoll "
                "WHERE tabelle IN ('projekt', 'projekt_beteiligung', 'projekt_provision') ORDER BY id"
            )
        ).all()
    assert [(z[0], z[1]) for z in zeilen] == [
        ("projekt", "INSERT"),
        ("projekt", "UPDATE"),
        ("projekt_beteiligung", "INSERT"),
        ("projekt_provision", "INSERT"),
    ]
    assert all(z[2] == "web" for z in zeilen)
    assert [z[3] for z in zeilen] == [benutzer_id("TVK")] * 2 + [benutzer_id("TGF")] * 2

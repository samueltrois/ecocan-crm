"""Angebote anlegen, lesen, ändern, löschen [A-01] [A-08] [R-01] [R-02] [T-06] [T-08] (Architektur 12.2, 12.6).

Nur synthetische Testdaten.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import neue_sitzung
from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen, tag
from tests.hilfen_angebote import DATUM, als_versendet, angebot_anlegen, gj_kurz, grunddaten, pos, positionen, sql

pytestmark = pytest.mark.anforderung("A-01")


def test_a01_nummer_a_jjjj_nnn_fortlaufend_aus_dem_datum(client, testnutzer):
    d = grunddaten(client)
    a1 = angebot_anlegen(client, d["firma"]["id"])
    a2 = angebot_anlegen(client, d["firma"]["id"])
    gj = gj_kurz()
    assert (a1["nummer"], a2["nummer"]) == (f"A-{gj}-001", f"A-{gj}-002")
    assert a1["status"] == "entwurf" and a1["version"] == 1 and a1["bearbeitbar"] is True
    # Nachgetragenes altes Angebot verbraucht keine Nummer des laufenden Jahres (12.2)
    alt = angebot_anlegen(client, d["firma"]["id"], datum="2025-01-15")
    assert alt["nummer"] == f"A-{gj_kurz('2025-01-15')}-001"


def test_a01_nummer_vergibt_nur_das_system(client, testnutzer):
    d = grunddaten(client)
    als(client, "TVK")
    r = client.post(f"{API}/angebote", json={"firma_id": d["firma"]["id"], "vertriebsweg": "direkt", "nummer": "A-2627-999"})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    a = angebot_anlegen(client, d["firma"]["id"])
    with neue_sitzung(kanal="job") as s:
        with pytest.raises(IntegrityError, match="vergibt nur das System"):
            s.execute(text("INSERT INTO angebot (nummer, firma_id, vertriebsweg_id, ersteller_id) SELECT 'A-2627-500', firma_id, "
                           "vertriebsweg_id, ersteller_id FROM angebot WHERE id = :a"), {"a": a["id"]})
        s.rollback()
        with pytest.raises(IntegrityError, match="unveränderlich"):
            s.execute(text("UPDATE angebot SET nummer = 'X-1' WHERE id = :a"), {"a": a["id"]})
        s.rollback()


@pytest.mark.anforderung("A-08")
def test_a01_a08_gueltig_bis_standard_und_vertriebsweg_aus_projekt(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    assert a["gueltig_bis"] == "2027-01-21" and a["datum"] == DATUM   # 30 Tage (Frage 23)
    assert a["vertriebsweg"] == {"code": "direkt", "bezeichnung": a["vertriebsweg"]["bezeichnung"]}
    p = projekt_anlegen_api(client, "Halle Angebot", vertriebsweg="elektriker", firma_id=d["firma"]["id"])
    a = angebot_anlegen(client, d["firma"]["id"], vertriebsweg=None, projekt_id=p["id"])
    assert a["vertriebsweg"]["code"] == "elektriker" and a["projekt"]["id"] == p["id"]
    als(client, "TVK")
    r = client.post(f"{API}/angebote", json={"firma_id": d["firma"]["id"]})
    assert r.status_code == 422 and r.json()["code"] == "vertriebsweg_fehlt"
    r = client.post(f"{API}/angebote", json={"firma_id": d["firma"]["id"], "vertriebsweg": "direkt", "datum": DATUM, "gueltig_bis": "2026-12-01"})
    assert r.status_code == 422


@pytest.mark.anforderung("R-01")
def test_a01_r01_schreiben_nur_mit_angebot_bearbeiten(client, testnutzer):
    d = grunddaten(client)
    als(client, "TEA")
    r = client.post(f"{API}/angebote", json={"firma_id": d["firma"]["id"], "vertriebsweg": "direkt"})
    assert r.status_code == 403
    a = angebot_anlegen(client, d["firma"]["id"])
    als(client, "TEA")
    assert client.get(f"{API}/angebote/{a['id']}").status_code == 200   # Lesen: sichtbare Firma reicht (12.1)
    assert client.patch(f"{API}/angebote/{a['id']}", json={"einleitung": "x"}).status_code == 403


@pytest.mark.anforderung("R-02")
def test_a01_r02_angebot_fremder_firma_ist_404(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"], kuerzel="TID")
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.get(f"{API}/angebote/{a['id']}").status_code == 404
    assert client.get(f"{API}/angebote").json()["gesamt"] == 0
    assert client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": []}).status_code == 404
    r = client.post(f"{API}/angebote", json={"firma_id": d["firma"]["id"], "vertriebsweg": "direkt"})
    assert r.status_code == 404


def test_a01_liste_filter_und_suche(client, testnutzer):
    d = grunddaten(client)
    andere = firma_anlegen(client, "Zweite Leuchten KG")
    a1 = angebot_anlegen(client, d["firma"]["id"])
    a2 = angebot_anlegen(client, andere["id"])
    positionen(client, a1["id"], [pos(menge=2, ek_einzel=100, produktgruppe="leuchten")])
    als(client, "TVK")
    alle = client.get(f"{API}/angebote").json()
    assert alle["gesamt"] == 2 and alle["eintraege"][0]["summe_netto"] in (0, 290.0)
    assert {e["id"] for e in client.get(f"{API}/angebote", params={"suche": "Zweite"}).json()["eintraege"]} == {a2["id"]}
    assert {e["id"] for e in client.get(f"{API}/angebote", params={"firma_id": d["firma"]["id"]}).json()["eintraege"]} == {a1["id"]}
    kurz = next(e for e in alle["eintraege"] if e["id"] == a1["id"])
    assert kurz["summe_netto"] == 290.0 and kurz["status"] == "entwurf" and kurz["abgelaufen"] is False
    assert client.get(f"{API}/angebote", params={"status": ["storniert"]}).json()["gesamt"] == 0


@pytest.mark.anforderung("A-08")
def test_a01_a08_status_von_hand_und_sperren(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"], einleitung="Hallo")
    positionen(client, a["id"], [pos(menge=1, ek_einzel=100, produktgruppe="leuchten")])
    als(client, "TVK")
    r = client.patch(f"{API}/angebote/{a['id']}", json={"status": "abgelehnt"})
    assert r.status_code == 409 and r.json()["code"] == "status_wechsel_unzulaessig"
    assert r.json()["details"] == {"von": "entwurf", "nach": "abgelehnt"}
    r = client.patch(f"{API}/angebote/{a['id']}", json={"status": "angenommen", "angenommen_name": "X"})
    assert r.status_code == 409
    als_versendet(a["id"])
    als(client, "TVK")
    for feld, wert in (("einleitung", "Neu"), ("vertriebsweg", "elektriker"), ("ansprechpartner_id", None)):
        if feld == "ansprechpartner_id":
            continue
        r = client.patch(f"{API}/angebote/{a['id']}", json={feld: wert})
        assert r.status_code == 409 and r.json()["code"] == "angebot_gesperrt" and r.json()["details"]["feld"] == feld
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": []})
    assert r.status_code == 409 and r.json()["code"] == "angebot_gesperrt"
    # Lexware-Nummer und Verlängern bleiben änderbar
    r = client.patch(f"{API}/angebote/{a['id']}", json={"lexware_nummer": "AG3459", "gueltig_bis": tag(60)})
    assert r.status_code == 200 and r.json()["lexware_nummer"] == "AG3459" and r.json()["bearbeitbar"] is False
    r = client.patch(f"{API}/angebote/{a['id']}", json={"status": "angenommen"})
    assert r.status_code == 422
    r = client.patch(f"{API}/angebote/{a['id']}", json={"status": "angenommen", "angenommen_name": "Maria Beispiel"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "angenommen" and r.json()["annahme"]["angenommen_name"] == "Maria Beispiel"
    r = client.patch(f"{API}/angebote/{a['id']}", json={"status": "storniert"})
    assert r.status_code == 409


@pytest.mark.anforderung("A-08")
def test_a08_annahme_von_hand_nicht_nach_gueltig_bis(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"], datum=tag(-40), gueltig_bis=tag(-1))
    positionen(client, a["id"], [pos(menge=1, ek_einzel=100, produktgruppe="leuchten")])
    als_versendet(a["id"])
    als(client, "TVK")
    r = client.patch(f"{API}/angebote/{a['id']}", json={"status": "angenommen", "angenommen_name": "Zu spät"})
    assert r.status_code == 409 and r.json()["code"] == "abgelaufen"
    assert client.get(f"{API}/angebote/{a['id']}").json()["abgelaufen"] is True


def test_a01_lexware_nummer_ohne_doppelte(client, testnutzer):
    d = grunddaten(client)
    a1 = angebot_anlegen(client, d["firma"]["id"])
    a2 = angebot_anlegen(client, d["firma"]["id"])
    assert client.patch(f"{API}/angebote/{a1['id']}", json={"lexware_nummer": " AG1 "}).json()["lexware_nummer"] == "AG1"
    r = client.patch(f"{API}/angebote/{a2['id']}", json={"lexware_nummer": "AG1"})
    assert r.status_code == 409 and r.json()["code"] == "lexware_nummer_doppelt"


def test_a01_loeschen_nur_als_entwurf_ohne_anhang(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=1, ek_einzel=1, vk_einzel=1)])
    assert client.delete(f"{API}/angebote/{a['id']}").status_code == 204
    assert client.get(f"{API}/angebote/{a['id']}").status_code == 404
    b = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, b["id"], [pos(menge=1, ek_einzel=100, vk_einzel=101)])
    assert client.post(f"{API}/angebote/{b['id']}/freigabe-anfordern", json={}).status_code == 201
    r = client.delete(f"{API}/angebote/{b['id']}")
    assert r.status_code == 409 and r.json()["code"] == "angebot_nicht_loeschbar"
    assert client.patch(f"{API}/angebote/{b['id']}", json={"status": "storniert"}).json()["status"] == "storniert"
    with neue_sitzung(kanal="job") as s:   # [A-03] offene Freigabe beim Stornieren zurückgezogen
        assert s.execute(text("SELECT status FROM freigabe")).scalar() == "zurueckgezogen"
    with neue_sitzung(kanal="job") as s:   # die Datenbank verhindert das Löschen ebenso (12.6)
        with pytest.raises(IntegrityError, match="nur storniert"):
            s.execute(text("DELETE FROM angebot WHERE id = :a"), {"a": b["id"]})


@pytest.mark.anforderung("T-06")
def test_a01_t06_aenderungen_im_protokoll(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=2, ek_einzel=10, produktgruppe="leuchten")])
    with neue_sitzung() as s:
        zeilen = s.execute(text("SELECT tabelle, aktion, benutzer_id, kanal, neu ->> 'faktor_quelle' FROM aenderungsprotokoll "
                                "WHERE tabelle IN ('angebot', 'angebot_position') ORDER BY id")).all()
    assert ("angebot", "INSERT", benutzer_id("TVK"), "web", None) in zeilen
    assert ("angebot_position", "INSERT", benutzer_id("TVK"), "web", "standard") in zeilen


@pytest.mark.anforderung("T-08")
def test_a01_t08_mcp_token_schreibt_nicht(client, testnutzer):
    d = grunddaten(client)
    als(client, "TVK")
    r = client.post(f"{API}/auth/token", json={"name": "Claude", "art": "mcp"})
    token = r.json()["token"]
    client.cookies.clear()
    kopf = {"authorization": f"Bearer {token}"}
    r = client.post(f"{API}/angebote", json={"firma_id": d["firma"]["id"], "vertriebsweg": "direkt"}, headers=kopf)
    assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf"
    assert client.get(f"{API}/angebote", headers=kopf).status_code == 200


def test_a01_datenbank_neue_angebote_beginnen_als_entwurf(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    with neue_sitzung(kanal="web") as s:
        with pytest.raises(IntegrityError, match="leerer Entwurf"):
            s.execute(text("INSERT INTO angebot (firma_id, vertriebsweg_id, ersteller_id, status, annahme_token, gueltig_bis) "
                           "SELECT firma_id, vertriebsweg_id, ersteller_id, 'versendet', gen_random_uuid(), gueltig_bis "
                           "FROM angebot WHERE id = :a"), {"a": a["id"]})
    assert sql("SELECT count(*) FROM angebot") == 1


@pytest.mark.anforderung("A-08")
def test_a08_einstellungen_nachfass_tage_aufsteigend_gueltig_tage_und_pixel(client, testnutzer):
    """nachfass_tage: die API sortiert beim Speichern aufsteigend (absteigende Eingabe wird angenommen),
    lehnt Doppelte, leere Listen und Werte außerhalb 1 … 365 ab (12.12)."""
    als(client, "TGF")
    r = client.patch(f"{API}/einstellungen/nachfass_tage", json={"wert": [14, 7, 21]})
    assert r.status_code == 200 and r.json()["wert"] == [7, 14, 21] and r.json()["typ"] == "liste_ganzzahl"
    for falsch in ([], [7, 7], [0], [366], 7):
        assert client.patch(f"{API}/einstellungen/nachfass_tage", json={"wert": falsch}).status_code == 422, falsch
    assert client.patch(f"{API}/einstellungen/angebot_gueltig_tage", json={"wert": 0}).status_code == 422
    assert client.patch(f"{API}/einstellungen/angebot_gueltig_tage", json={"wert": 45}).json()["wert"] == 45
    assert client.patch(f"{API}/einstellungen/angebot_oeffnung_verfolgen", json={"wert": "ja"}).status_code == 422
    assert client.patch(f"{API}/einstellungen/angebot_oeffnung_verfolgen", json={"wert": False}).json()["wert"] is False
    # foerderung_erinnerung_tage bleibt absteigend (P-17, unverändert)
    assert client.patch(f"{API}/einstellungen/foerderung_erinnerung_tage", json={"wert": [2, 7]}).json()["wert"] == [7, 2]

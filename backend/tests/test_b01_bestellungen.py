"""Bestellliste mit eigener Nummer [B-01] (Architektur 13.3–13.6, 13.10, Vertrag „# Block B“).

Nur synthetische Testdaten.
"""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.protokoll import eintraege
from tests.hilfen import API, als, benutzer_id, firma_anlegen, recht_entziehen
from tests.hilfen_bestellungen import bestellung_anlegen, bestellung_daten, grunddaten, lieferant_anlegen, lieferung_anlegen, sql

pytestmark = pytest.mark.anforderung("B-01")


def test_b01_nummer_automatisch_je_geschaeftsjahr(client, testnutzer):
    d = grunddaten(client)
    a = bestellung_anlegen(client, d)
    b = bestellung_anlegen(client, d, bestelldatum="2027-06-30")
    c = bestellung_anlegen(client, d, bestelldatum="2026-06-30")   # Vorjahr (GJ 2025/26)
    assert (a["nummer"], b["nummer"], c["nummer"]) == ("B-2627-001", "B-2627-002", "B-2526-001")
    assert (a["geschaeftsjahr"], c["geschaeftsjahr"]) == (2026, 2025)
    assert a["status"] == "offen" and a["lieferstatus"] == "offen" and a["storno_grund"] is None


def test_b01_nummer_nicht_eingebbar_und_unveraenderlich(client, testnutzer):
    d = grunddaten(client)
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, nummer="B-2627-777"))
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, status="geliefert"))
    assert r.status_code == 422
    b = bestellung_anlegen(client, d)
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"nummer": "B-2627-099"})
    assert r.status_code == 422
    # die Datenbank lehnt jede Änderung der Nummer ab, auch im Import-Kanal
    with neue_sitzung(kanal="import") as s, pytest.raises(Exception, match="unveränderlich"):
        s.execute(text("UPDATE bestellung SET nummer = 'B-2627-099' WHERE id = :b"), {"b": b["id"]})
    # mitgegebene Nummer im Web-Kanal lehnt der Trigger ab
    with neue_sitzung(kanal="web") as s, pytest.raises(Exception, match="vergibt das System"):
        s.execute(text("INSERT INTO bestellung (nummer, kunde_firma_id, lieferant_firma_id, bestelldatum, vk_netto) "
                       "VALUES ('B-2627-500', :k, :l, '2026-12-01', 1)"), {"k": d["kunde"]["id"], "l": d["lieferant"]["id"]})


def test_b01_z01_importnummer_erhoeht_zaehler(client, testnutzer):
    d = grunddaten(client)
    for nummer in ("B-2627-050", "B-2627-010"):   # niedrigere Importnummer senkt den Zähler nicht
        with neue_sitzung(kanal="import") as s:
            s.execute(text("INSERT INTO bestellung (nummer, kunde_firma_id, lieferant_firma_id, bestelldatum, vk_netto) "
                           "VALUES (:n, :k, :l, '2026-12-01', 1)"), {"n": nummer, "k": d["kunde"]["id"], "l": d["lieferant"]["id"]})
            s.commit()
    assert sql("SELECT letzte_nummer FROM nummernkreis WHERE kreis = 'bestellung' AND geschaeftsjahr = 2026") == 50
    assert bestellung_anlegen(client, d)["nummer"] == "B-2627-051"


def test_b01_pflichtfelder_vk_pflicht_ek_optional(client, testnutzer):
    d = grunddaten(client)
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, vk_netto=...))
    assert r.status_code == 422 and r.json()["details"][0]["feld"] == "vk_netto"
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, lieferant_firma_id=...))
    assert r.status_code == 422
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, vk_netto=-1))
    assert r.status_code == 422
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, vk_netto=1.005))
    assert r.status_code == 422
    b = bestellung_anlegen(client, d, ek_netto=...)
    assert b["ek_netto"] is None and b["marge_eur"] is None and b["marge_pct"] is None
    b = bestellung_anlegen(client, d)
    assert b["vk_netto"] == 18450.0 and b["ek_netto"] == 12900.0 and b["marge_eur"] == 5550.0 and b["marge_pct"] == 30.08
    # alle Felder aus B-01: Kunde, Lieferant, Konditionen, Datum, EK, VK, Verkäufer
    assert b["kunde"]["id"] == d["kunde"]["id"] and b["lieferant"] == {"id": d["lieferant"]["id"], "name": d["lieferant"]["name"], "sichtbar": True}
    assert b["konditionen"] == "30 Tage netto" and b["bestelldatum"] == "2026-12-22" and b["verkaeufer"]["kuerzel"] == "TVK"


def test_b01_lieferant_und_kunde_pruefen(client, testnutzer):
    d = grunddaten(client)
    ohne_typ = firma_anlegen(client, "Kein Lieferant GmbH")
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, lieferant_firma_id=ohne_typ["id"]))
    assert r.status_code == 422 and r.json()["code"] == "kein_lieferant"
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, lieferant_firma_id=999999))
    assert r.status_code == 422 and r.json()["code"] == "firma_unbekannt"
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, kunde_firma_id=999999, projekt_id=None))
    assert r.status_code == 422 and r.json()["code"] == "firma_unbekannt"
    # Kunde = Lieferant
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, kunde_firma_id=d["lieferant"]["id"], projekt_id=None))
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="bestellung_firmen_ck"):
        s.execute(text("INSERT INTO bestellung (kunde_firma_id, lieferant_firma_id, bestelldatum, vk_netto) VALUES (:f, :f, '2026-12-01', 1)"),
                  {"f": d["kunde"]["id"]})


def _typen(firma_id: int) -> set[str]:
    return set(sql("SELECT array_agg(w.code) FROM firma_typ t JOIN auswahlwert w ON w.id = t.typ_id WHERE t.firma_id = :f", f=firma_id) or [])


def test_b01_k01_typ_kunde_wird_ergaenzt_startwert_frage_33(client, testnutzer):
    d = grunddaten(client)
    interessent = firma_anlegen(client, "Interessent Test KG", typen=["interessent"])
    nur_lieferant = lieferant_anlegen(client, "Auch Kunde Lieferant AG")
    elektriker = firma_anlegen(client, "Elektro Test OG", typen=["partner_elektriker"])
    for firma, erwartet in ((interessent, {"interessent", "kunde"}), (nur_lieferant, {"lieferant", "kunde"})):
        b = bestellung_anlegen(client, d, kunde_firma_id=firma["id"], projekt_id=None)
        assert b["hinweise"] == ["typ_kunde_ergaenzt"]
        assert _typen(firma["id"]) == erwartet
    b = bestellung_anlegen(client, d, kunde_firma_id=elektriker["id"], projekt_id=None)
    assert b["hinweise"] == [] and _typen(elektriker["id"]) == {"partner_elektriker"}
    b = bestellung_anlegen(client, d, kunde_firma_id=interessent["id"], projekt_id=None)
    assert "typ_kunde_ergaenzt" not in b["hinweise"]
    # [T-06] die Ergänzung steht im Protokoll
    with neue_sitzung() as s:
        assert any(e["aktion"] == "INSERT" and e["kanal"] == "web" for e in eintraege(s, "firma_typ"))


def test_b01_verkaeufer_vorschlag_und_pflicht(client, testnutzer):
    d = grunddaten(client)
    # Vorschlag 1: Verantwortlicher des Projekts (TVK), auch wenn TID anlegt
    b = bestellung_anlegen(client, d, kuerzel="TID")
    assert b["verkaeufer"]["kuerzel"] == "TVK"
    # ohne Projekt: anlegende Person, wenn Verkäufer (TVK) ...
    assert bestellung_anlegen(client, d, projekt_id=None)["verkaeufer"]["kuerzel"] == "TVK"
    # ... sonst 422 verkaeufer_fehlt (TID ist kein Verkäufer)
    als(client, "TID")
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, projekt_id=None))
    assert r.status_code == 422 and r.json()["code"] == "verkaeufer_fehlt"
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, projekt_id=None, verkaeufer_id=999999))
    assert r.status_code == 422 and r.json()["code"] == "benutzer_unbekannt"
    # eigene Angabe darf vom Projekt abweichen
    b = bestellung_anlegen(client, d, kuerzel="TID", verkaeufer_id=benutzer_id("TGF"))
    assert b["verkaeufer"]["kuerzel"] == "TGF"
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"verkaeufer_id": None})
    assert r.status_code == 422 and r.json()["code"] == "verkaeufer_fehlt"


def test_b01_stornieren_statt_loeschen(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d)
    # kein DELETE
    assert client.delete(f"{API}/bestellungen/{b['id']}").status_code == 405
    r = client.post(f"{API}/bestellungen/{b['id']}/stornieren", json={"grund": "  "})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    r = client.post(f"{API}/bestellungen/{b['id']}/stornieren", json={})
    assert r.status_code == 422
    # mit Lieferung nicht stornierbar
    mit = bestellung_anlegen(client, d)
    lieferung_anlegen(client, mit["id"])
    r = client.post(f"{API}/bestellungen/{mit['id']}/stornieren", json={"grund": "Fehleingabe"})
    assert r.status_code == 409 and r.json()["code"] == "bestellung_hat_lieferungen"
    # stornieren mit Grund
    r = client.post(f"{API}/bestellungen/{b['id']}/stornieren", json={"grund": "Fehleingabe"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "storniert" and r.json()["lieferstatus"] == "storniert" and r.json()["storno_grund"] == "Fehleingabe"
    assert r.json()["nummer"] == b["nummer"]
    # danach nur notiz und zusatzfelder
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"notiz": "storniert wegen Doppelerfassung", "zusatzfelder": {}})
    assert r.status_code == 200 and r.json()["notiz"] == "storniert wegen Doppelerfassung"
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"konditionen": "neu"})
    assert r.status_code == 409 and r.json()["code"] == "bestellung_storniert" and r.json()["details"]["feld"] == "konditionen"
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"status": "offen"})
    assert r.status_code == 409 and r.json()["code"] == "bestellung_storniert"
    r = client.post(f"{API}/bestellungen/{b['id']}/stornieren", json={"grund": "nochmal"})
    assert r.status_code == 409 and r.json()["code"] == "bestellung_storniert"
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-01-10"})
    assert r.status_code == 409 and r.json()["code"] == "bestellung_storniert"
    # Datenbank: Sperre nach Storno, Storno nur mit Grund
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="bestellung_storniert"):
        s.execute(text("UPDATE bestellung SET vk_netto = 1 WHERE id = :b"), {"b": b["id"]})
    neu = bestellung_anlegen(client, d)
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="bestellung_storno_ck"):
        s.execute(text("UPDATE bestellung SET status = 'storniert' WHERE id = :b"), {"b": neu["id"]})
    # stornierte bleiben in der Liste (Filter lieferstatus)
    liste = client.get(f"{API}/bestellungen", params={"lieferstatus": "storniert"}).json()
    assert [x["id"] for x in liste["eintraege"]] == [b["id"]]
    # gelieferte Bestellung lässt sich nicht stornieren
    r = client.patch(f"{API}/bestellungen/{mit['id']}", json={"status": "geliefert"})
    assert r.status_code == 200 and r.json()["status"] == "geliefert"
    r = client.post(f"{API}/bestellungen/{mit['id']}/stornieren", json={"grund": "x"})
    assert r.status_code == 409 and r.json()["code"] == "status_wechsel_unzulaessig"


def test_b01_t06_aenderungsprotokoll(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d)
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"vk_netto": 19000, "konditionen": "60 Tage"})
    assert r.status_code == 200 and r.json()["vk_netto"] == 19000.0
    with neue_sitzung() as s:
        p = eintraege(s, "bestellung", b["id"])
    assert [e["aktion"] for e in p] == ["UPDATE", "INSERT"]
    assert p[0]["kanal"] == "web" and p[0]["benutzer_id"] == benutzer_id("TVK")
    assert p[0]["alt"]["vk_netto"] == 18450.0 and p[0]["neu"]["vk_netto"] == 19000.0 and p[0]["neu"]["konditionen"] == "60 Tage"


def test_b01_rechte_schreiben_nur_mit_bestellung_bearbeiten(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d)
    als(client, "TEA")   # externe Akquise: kein bestellung.bearbeiten
    assert client.get(f"{API}/bestellungen/{b['id']}").status_code == 200
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d))
    assert r.status_code == 403 and r.json()["code"] == "keine_berechtigung"
    assert client.patch(f"{API}/bestellungen/{b['id']}", json={"notiz": "x"}).status_code == 403
    assert client.post(f"{API}/bestellungen/{b['id']}/stornieren", json={"grund": "x"}).status_code == 403
    assert client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-01-10"}).status_code == 403
    assert client.get(f"{API}/lieferanten").status_code == 403


def test_b01_lieferanten_auswahl_ohne_zeilenfilter(client, testnutzer):
    d = grunddaten(client)
    lieferant_anlegen(client, "Zubehör Großhandel Test GmbH")
    firma_anlegen(client, "Kein Lieferant Test GmbH")
    fremd = firma_anlegen(client, "Fremder Kunde Test GmbH")
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    namen = [x["name"] for x in client.get(f"{API}/lieferanten").json()]
    assert namen == ["Leuchten Lieferant Test AG", "Zubehör Großhandel Test GmbH"]
    assert client.get(f"{API}/lieferanten", params={"suche": "zubeh"}).json()[0].keys() == {"id", "name", "ort"}
    assert len(client.get(f"{API}/lieferanten", params={"limit": 1}).json()) == 1
    assert client.get(f"{API}/lieferanten", params={"limit": 101}).status_code == 422
    # Lieferant muss für die Bestellung nicht sichtbar sein (13.6); Kunde schon
    b = bestellung_anlegen(client, d, kunde_firma_id=firma_anlegen(client, "Eigener Kunde Test", betreuer_id=benutzer_id("TVK"))["id"],
                           projekt_id=None)
    assert b["lieferant"]["sichtbar"] is False and b["lieferant"]["name"] == "Leuchten Lieferant Test AG"
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, kunde_firma_id=fremd["id"], projekt_id=None))   # fremder Kunde
    assert r.status_code == 422 and r.json()["code"] == "firma_unbekannt"


def test_b01_liste_felder_filter_sortierung(client, testnutzer):
    d = grunddaten(client)
    a = bestellung_anlegen(client, d, bestelldatum="2026-08-01", vk_netto=1000, ek_netto=900, konditionen="Vorkasse")
    b = bestellung_anlegen(client, d, bestelldatum="2026-09-01", vk_netto=5000, ek_netto=2000)
    c = bestellung_anlegen(client, d, bestelldatum="2026-10-01", vk_netto=3000, ek_netto=...)
    liste = client.get(f"{API}/bestellungen").json()
    assert [x["id"] for x in liste["eintraege"]] == [c["id"], b["id"], a["id"]] and liste["gesamt"] == 3
    z = liste["eintraege"][1]
    assert {"id", "nummer", "geschaeftsjahr", "bestelldatum", "kunde", "lieferant", "projekt", "verkaeufer", "konditionen", "vk_netto",
            "lieferstatus", "anzahl_lieferungen", "ek_netto", "marge_eur", "marge_pct"} <= set(z)
    assert "rolle" not in z
    assert [x["id"] for x in client.get(f"{API}/bestellungen", params={"sortierung": "-marge_pct"}).json()["eintraege"]] == [b["id"], a["id"], c["id"]]
    assert [x["id"] for x in client.get(f"{API}/bestellungen", params={"sortierung": "vk_netto"}).json()["eintraege"]] == [a["id"], c["id"], b["id"]]
    assert [x["id"] for x in client.get(f"{API}/bestellungen", params={"suche": "vorkasse"}).json()["eintraege"]] == [a["id"]]
    assert client.get(f"{API}/bestellungen", params={"suche": "Leuchten Lieferant"}).json()["gesamt"] == 3
    assert [x["id"] for x in client.get(f"{API}/bestellungen", params={"suche": a["nummer"]}).json()["eintraege"]] == [a["id"]]
    assert client.get(f"{API}/bestellungen", params={"sortierung": "kunde"}).status_code == 422
    # Filter firma_id mit Rolle
    zeilen = client.get(f"{API}/bestellungen", params={"firma_id": d["lieferant"]["id"]}).json()["eintraege"]
    assert {x["rolle"] for x in zeilen} == {"lieferant"}
    zeilen = client.get(f"{API}/bestellungen", params={"firma_id": d["kunde"]["id"]}).json()["eintraege"]
    assert {x["rolle"] for x in zeilen} == {"kunde"} and len(zeilen) == 3
    assert client.get(f"{API}/bestellungen", params={"verkaeufer_id": benutzer_id("TVK")}).json()["gesamt"] == 3
    assert client.get(f"{API}/bestellungen", params={"datum_von": "2026-09-01", "datum_bis": "2026-09-30"}).json()["gesamt"] == 1
    assert client.get(f"{API}/bestellungen", params={"kunde_id": d["kunde"]["id"], "lieferant_id": d["lieferant"]["id"]}).json()["gesamt"] == 3
    assert client.get(f"{API}/bestellungen", params={"pro_seite": 201}).status_code == 422
    seite = client.get(f"{API}/bestellungen", params={"pro_seite": 2, "seite": 2}).json()
    assert seite["gesamt"] == 3 and [x["id"] for x in seite["eintraege"]] == [a["id"]]


def test_b01_k06_filter_konzern(client, testnutzer):
    d = grunddaten(client)
    als(client, "TGF")
    r = client.post(f"{API}/konzerne", json={"name": "Testkonzern Holding"})
    assert r.status_code == 201, r.text
    kid = r.json()["id"]
    r = client.patch(f"{API}/firmen/{d['kunde']['id']}", json={"konzern_id": kid})
    assert r.status_code == 200, r.text
    bestellung_anlegen(client, d)
    assert client.get(f"{API}/bestellungen", params={"konzern_id": kid}).json()["gesamt"] == 1
    assert client.get(f"{API}/bestellungen", params={"konzern_id": kid + 1}).json()["gesamt"] == 0

"""Abnahme B-01 bis B-03: Bestellliste mit eigener Nummer, Projekt optional, Teillieferungen, Geschäftsjahr und
Vorjahresvergleich [T-07].

Wortlaut:
- B-01 Eigene Bestellliste mit eigener Nummer (z. B. B-2627-001): Kunde, Lieferant, Konditionen, Datum, EK, VK, Verkäufer
- B-02 Projektnummer optional. Nachbestellungen ohne Projekt sind möglich, Teillieferungen werden dem richtigen Projekt
  zugeordnet.
- B-03 Filter nach Geschäftsjahr (1.7. bis 30.6.) und Vorjahresvergleich

Schnittstellen aus backend/API-VERTRAG.md „# Block B“; verbindliche Entscheidungen aus docs/architektur.md §13.
Alle Werte der Vergleiche sind von Hand nachgerechnet (Kommentare). Nur erfundene Testdaten.
"""

import pytest

from tests.abnahme._basis import API, als, benutzer, fehlercode, projekt_neu, protokoll, tag
from tests.abnahme._bestellung_basis import (
    beteiligen,
    bestellung,
    kunde,
    lesen,
    lieferant,
    lieferung,
    liste,
    nie_500,
    vergleich,
)

NUMMER = r"^B-\d{4}-\d{3,}$"


# ---------------------------------------------------------------- B-01


def test_abnahme_b01_eigene_nummer_fortlaufend_je_geschaeftsjahr(client, testnutzer):
    k = kunde(client, "Abnahme Bestellkunde Nummer GmbH")
    l = lieferant(client, "Abnahme Leuchtenlieferant Nummer AG")
    b1 = bestellung(client, k["id"], l["id"], bestelldatum="2026-12-22")
    b2 = bestellung(client, k["id"], l["id"], bestelldatum="2026-12-23")
    b3 = bestellung(client, k["id"], l["id"], bestelldatum="2026-06-30")  # GJ 2025/26
    assert (b1["nummer"], b2["nummer"], b3["nummer"]) == ("B-2627-001", "B-2627-002", "B-2526-001")
    assert (b1["geschaeftsjahr"], b3["geschaeftsjahr"]) == (2026, 2025)
    # ohne Datum: heute (22.12.2026 oder später im selben GJ) -> nächste Nummer im laufenden GJ
    b4 = bestellung(client, k["id"], l["id"])
    assert b4["bestelldatum"] == tag(0)
    # Eigene Nummer: der Server vergibt sie, eine mitgesendete Nummer wird abgelehnt
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen", json={"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1,
                                                 "nummer": "B-2627-999"})
    assert r.status_code == 422 and fehlercode(r) == "validierung", r.text
    # Nummer unveränderlich
    r = client.patch(f"{API}/bestellungen/{b1['id']}", json={"nummer": "B-2627-777"})
    assert r.status_code == 422, r.text
    assert lesen(client, b1["id"])["nummer"] == "B-2627-001"
    # Löschen gibt es nicht (Lücke in der Liste verhindert), stornieren statt löschen
    r = client.delete(f"{API}/bestellungen/{b1['id']}")
    assert r.status_code == 405, r.text
    nummern = sorted(x["nummer"] for x in liste(client))
    assert {"B-2627-001", "B-2627-002", "B-2526-001"} <= set(nummern) and len(nummern) == 4
    # Eine nach Storno neu angelegte Bestellung bekommt die nächste Nummer, die stornierte bleibt in der Liste
    r = client.post(f"{API}/bestellungen/{b2['id']}/stornieren", json={"grund": "Fehleingabe"})
    assert r.status_code == 200, r.text
    b5 = bestellung(client, k["id"], l["id"], bestelldatum="2026-12-24")
    assert b5["nummer"] not in {b1["nummer"], b2["nummer"], b4["nummer"]}
    import re
    assert all(re.match(NUMMER, x["nummer"]) for x in liste(client))
    assert b2["nummer"] in {x["nummer"] for x in liste(client)}


def test_abnahme_b01_bestellung_mit_kunde_lieferant_konditionen_datum_ek_vk_verkaeufer(client, testnutzer):
    k = kunde(client, "Abnahme Hallenbau Kunde GmbH")
    l = lieferant(client, "Abnahme Hallenstrahler Lieferant AG")
    b = bestellung(client, k["id"], l["id"], vk=18450.00, ek_netto=12900.00, bestelldatum="2026-12-01",
                   liefertermin="2027-02-15", konditionen="30 Tage netto, frei Baustelle", verkaeufer_id=benutzer("TVK"),
                   notiz="Abruf in zwei Teilen")
    assert b["kunde"]["id"] == k["id"] and b["kunde"]["name"] == "Abnahme Hallenbau Kunde GmbH"
    assert b["lieferant"]["id"] == l["id"] and b["lieferant"]["name"] == "Abnahme Hallenstrahler Lieferant AG"
    assert b["konditionen"] == "30 Tage netto, frei Baustelle"
    assert b["bestelldatum"] == "2026-12-01" and b["liefertermin"] == "2027-02-15"
    assert b["vk_netto"] == 18450.0 and b["ek_netto"] == 12900.0
    # Marge abgeleitet: 18450 − 12900 = 5550; 5550 / 18450 = 30,081 % -> 30,08
    assert b["marge_eur"] == 5550.0 and b["marge_pct"] == 30.08
    assert b["verkaeufer"]["kuerzel"] == "TVK"
    assert b["status"] == "offen" and b["lieferstatus"] == "offen" and b["projekt"] is None
    # dieselben Angaben in der Liste (Bestellliste ersetzt die Excel-Bestellliste)
    (z,) = [x for x in liste(client) if x["id"] == b["id"]]
    assert z["nummer"] == b["nummer"] and z["kunde"]["id"] == k["id"] and z["lieferant"]["id"] == l["id"]
    assert z["konditionen"] == "30 Tage netto, frei Baustelle" and z["bestelldatum"] == "2026-12-01"
    assert z["vk_netto"] == 18450.0 and z["ek_netto"] == 12900.0 and z["marge_eur"] == 5550.0
    assert z["verkaeufer"]["kuerzel"] == "TVK" and z["lieferstatus"] == "offen"
    # änderbar: Konditionen, VK, EK, Verkäufer (Innendienst mit bestellung.bearbeiten)
    als(client, "TID")
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"konditionen": "14 Tage 2 % Skonto", "vk_netto": 19000,
                                                             "ek_netto": 13000.5, "verkaeufer_id": benutzer("TEA")})
    assert r.status_code == 200, r.text
    x = r.json()
    assert x["konditionen"] == "14 Tage 2 % Skonto" and x["vk_netto"] == 19000.0 and x["ek_netto"] == 13000.5
    assert x["verkaeufer"]["kuerzel"] == "TEA" and x["marge_eur"] == 5999.5 and x["marge_pct"] == 31.58  # 5999,5/19000
    # EK optional: ohne EK keine Marge
    b2 = bestellung(client, k["id"], l["id"], vk=500)
    assert b2["ek_netto"] is None and b2["marge_eur"] is None and b2["marge_pct"] is None


def test_abnahme_b01_pruefungen_kunde_lieferant_verkaeufer_betraege(client, testnutzer):
    k = kunde(client, "Abnahme Pruefkunde GmbH")
    l = lieferant(client, "Abnahme Pruef Lieferant AG")
    nur_interessent = kunde(client, "Abnahme Interessent Bestellt GmbH", typen=["interessent"])
    elektriker = kunde(client, "Abnahme Elektro Partner KG", typen=["partner_elektriker"])
    ohne_typ = kunde(client, "Abnahme Kein Lieferant GmbH")
    als(client, "TVK")

    def post(**d):
        daten = {"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 100}
        daten.update(d)
        r = client.post(f"{API}/bestellungen", json=daten)
        nie_500(r)
        return r

    for daten, status, code in [
        ({"lieferant_firma_id": ohne_typ["id"]}, 422, "kein_lieferant"),
        ({"lieferant_firma_id": 999999}, 422, "firma_unbekannt"),
        ({"kunde_firma_id": 999999}, 422, "firma_unbekannt"),
        ({"kunde_firma_id": l["id"]}, 422, "validierung"),  # Kunde = Lieferant
        ({"vk_netto": None}, 422, "validierung"),
        ({"vk_netto": -1}, 422, "validierung"),
        ({"vk_netto": 1.234}, 422, "validierung"),
        ({"ek_netto": -5}, 422, "validierung"),
        ({"verkaeufer_id": 999999}, 422, "benutzer_unbekannt"),
        ({"projekt_id": 999999}, 422, "projekt_unbekannt"),
        ({"status": "geliefert"}, 422, "validierung"),
        ({"garantie_monate": 12}, 422, "validierung"),
        ({"unbekannt": 1}, 422, "validierung"),
        ({"trotzdem": True}, 422, "validierung"),
        ({"kunde_beteiligen": {"rolle": "elektriker"}}, 422, "validierung"),
    ]:
        r = post(**daten)
        assert r.status_code == status and fehlercode(r) == code, (daten, r.text)
    vk = post().json()
    vk_d = {"vk_netto": vk["vk_netto"], "verkaeufer": vk["verkaeufer"]["kuerzel"]}
    assert vk_d == {"vk_netto": 100.0, "verkaeufer": "TVK"}  # Vorschlag: die anlegende Person, wenn Verkäufer
    # Innendienst ist kein Verkäufer: ohne Projekt und ohne Angabe -> verkaeufer_fehlt
    als(client, "TID")
    r = client.post(f"{API}/bestellungen", json={"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1})
    assert r.status_code == 422 and fehlercode(r) == "verkaeufer_fehlt", r.text
    # mit Projekt: Verantwortlicher des Projekts wird vorgeschlagen
    p = projekt_neu(client, "Abnahme Verkaeufer Projekt", verantwortlich="TVK")
    beteiligen(client, p["id"], [(k["id"], "auftraggeber")])
    b = bestellung(client, k["id"], l["id"], kuerzel="TID", projekt_id=p["id"])
    assert b["verkaeufer"]["kuerzel"] == "TVK"
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"verkaeufer_id": None})
    assert r.status_code == 422 and fehlercode(r) == "verkaeufer_fehlt", r.text
    # Kunde nur Interessent -> Typ kunde ergänzt (Hinweis), Partner-Typ bleibt unverändert
    b = bestellung(client, nur_interessent["id"], l["id"])
    assert "typ_kunde_ergaenzt" in b["hinweise"]
    typen = {t["code"] for t in client.get(f"{API}/firmen/{nur_interessent['id']}").json()["typen"]}
    assert typen == {"interessent", "kunde"}
    b = bestellung(client, elektriker["id"], l["id"])
    assert "typ_kunde_ergaenzt" not in b["hinweise"]
    typen = {t["code"] for t in client.get(f"{API}/firmen/{elektriker['id']}").json()["typen"]}
    assert typen == {"partner_elektriker"}
    # Rechte: externe Akquise hat kein bestellung.bearbeiten
    als(client, "TEA")
    r = client.post(f"{API}/bestellungen", json={"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1})
    assert r.status_code == 403, r.text
    # Lieferanten-Auswahl: nur Firmen mit Typ lieferant
    als(client, "TVK")
    r = client.get(f"{API}/lieferanten", params={"suche": "Abnahme"})
    assert r.status_code == 200, r.text
    assert [x["id"] for x in r.json()] == [l["id"]] and set(r.json()[0]) == {"id", "name", "ort"}


def test_abnahme_b01_stornieren_statt_loeschen_mit_grund(client, testnutzer):
    k = kunde(client, "Abnahme Storno Kunde GmbH")
    l = lieferant(client, "Abnahme Storno Lieferant AG")
    b = bestellung(client, k["id"], l["id"], vk=4000, ek_netto=3000, bestelldatum="2026-12-01")
    for body in ({}, {"grund": ""}, {"grund": "   "}):
        r = client.post(f"{API}/bestellungen/{b['id']}/stornieren", json=body)
        assert r.status_code == 422 and fehlercode(r) == "validierung", (body, r.text)
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"status": "storniert"})
    assert r.status_code in (409, 422), r.text  # Storno nur über /stornieren mit Grund
    r = client.post(f"{API}/bestellungen/{b['id']}/stornieren", json={"grund": "Kunde hat abgesagt"})
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["status"] == "storniert" and s["lieferstatus"] == "storniert" and s["storno_grund"] == "Kunde hat abgesagt"
    assert s["nummer"] == b["nummer"]
    # gesperrt nach Storno, außer Notiz und Zusatzfelder
    for feld, wert in [("vk_netto", 1), ("konditionen", "x"), ("bestelldatum", "2026-12-02"), ("status", "offen")]:
        r = client.patch(f"{API}/bestellungen/{b['id']}", json={feld: wert})
        assert r.status_code == 409 and fehlercode(r) == "bestellung_storniert", (feld, r.text)
        assert r.json()["details"]["feld"] == feld
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"notiz": "storniert wegen Absage"})
    assert r.status_code == 200 and r.json()["notiz"] == "storniert wegen Absage", r.text
    r = client.post(f"{API}/bestellungen/{b['id']}/stornieren", json={"grund": "nochmal"})
    assert r.status_code == 409 and fehlercode(r) == "bestellung_storniert", r.text
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2026-12-10"})
    assert r.status_code == 409 and fehlercode(r) == "bestellung_storniert", r.text
    # bleibt in der Liste, Filter lieferstatus=storniert
    assert [x["id"] for x in liste(client, lieferstatus="storniert")] == [b["id"]]
    assert b["id"] not in [x["id"] for x in liste(client, lieferstatus="offen")]
    # mit Lieferung nicht stornierbar, aus geliefert nicht stornierbar
    b2 = bestellung(client, k["id"], l["id"], vk=100, bestelldatum="2026-12-01")
    lieferung(client, b2["id"], "2026-12-05")
    r = client.post(f"{API}/bestellungen/{b2['id']}/stornieren", json={"grund": "Fehleingabe"})
    assert r.status_code == 409 and fehlercode(r) == "bestellung_hat_lieferungen", r.text
    r = client.patch(f"{API}/bestellungen/{b2['id']}", json={"status": "geliefert"})
    assert r.status_code == 200 and r.json()["status"] == "geliefert", r.text
    r = client.post(f"{API}/bestellungen/{b2['id']}/stornieren", json={"grund": "Fehleingabe"})
    assert r.status_code == 409 and fehlercode(r) in ("status_wechsel_unzulaessig", "bestellung_hat_lieferungen"), r.text


def test_abnahme_b01_lieferstatus_offen_teilgeliefert_geliefert(client, testnutzer):
    k = kunde(client, "Abnahme Status Kunde GmbH")
    l = lieferant(client, "Abnahme Status Lieferant AG")
    l2 = lieferant(client, "Abnahme Anderer Lieferant AG")
    b = bestellung(client, k["id"], l["id"], vk=1000, bestelldatum="2026-12-01")
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"status": "geliefert"})
    assert r.status_code == 409 and fehlercode(r) == "keine_lieferung", r.text
    l1 = lieferung(client, b["id"], "2026-12-05", lieferschein_nr="LS-1", umfang="1. Teil")
    x = lesen(client, b["id"])
    assert x["status"] == "offen" and x["lieferstatus"] == "teilgeliefert" and x["anzahl_lieferungen"] == 1
    assert x["letzte_lieferung"] == "2026-12-05"
    # Kunde und Lieferant nach der ersten Lieferung fest
    k2 = kunde(client, "Abnahme Anderer Kunde GmbH")
    als(client, "TVK")
    for feld, wert in [("kunde_firma_id", k2["id"]), ("lieferant_firma_id", l2["id"])]:
        r = client.patch(f"{API}/bestellungen/{b['id']}", json={feld: wert})
        assert r.status_code == 409 and fehlercode(r) == "bestellung_hat_lieferungen", (feld, r.text)
    # doppelt erfasste Lieferung (gleicher Lieferschein) abgewiesen
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2026-12-06", "lieferschein_nr": "LS-1"})
    assert r.status_code == 409 and fehlercode(r) == "lieferschein_doppelt", r.text
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2026-11-30"})
    assert r.status_code == 422 and fehlercode(r) == "lieferdatum_vor_bestellung", r.text
    l2_ = lieferung(client, b["id"], "2026-12-10", lieferschein_nr="LS-2", letzte_lieferung=True)
    x = lesen(client, b["id"])
    assert x["status"] == "geliefert" and x["lieferstatus"] == "geliefert" and x["anzahl_lieferungen"] == 2
    assert x["letzte_lieferung"] == "2026-12-10"
    # letzte Lieferung einer gelieferten Bestellung nicht löschbar; erst wieder offen
    r = client.delete(f"{API}/lieferungen/{l2_['id']}")
    assert r.status_code == 204, r.text  # es bleibt eine Lieferung -> zulässig
    r = client.delete(f"{API}/lieferungen/{l1['id']}")
    assert r.status_code == 409 and fehlercode(r) == "bestellung_geliefert", r.text
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"status": "offen"})
    assert r.status_code == 200 and r.json()["lieferstatus"] == "teilgeliefert", r.text
    r = client.delete(f"{API}/lieferungen/{l1['id']}")
    assert r.status_code == 204, r.text
    x = lesen(client, b["id"])
    assert x["lieferstatus"] == "offen" and x["anzahl_lieferungen"] == 0
    # Bestelldatum nicht nach dem frühesten Lieferdatum
    lieferung(client, b["id"], "2026-12-03")
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"bestelldatum": "2026-12-04"})
    assert r.status_code == 422 and fehlercode(r) == "lieferdatum_vor_bestellung", r.text


def _angenommenes_angebot(client, umgebung):
    """Angebot mit Artikeln zweier Lieferanten, versendet (Mail-Testadapter) und von Hand angenommen."""
    from tests.abnahme._angebot_basis import angebot, kunde as angebot_kunde, positionen, pos, versenden

    umgebung(MAIL_ADAPTER="test")
    la = lieferant(client, "Abnahme Vorschlag Leuchten AG")
    lb = lieferant(client, "Abnahme Vorschlag Steuerung GmbH")
    f, ansprechpartner = angebot_kunde(client, "Abnahme Vorschlag Kunde GmbH")
    als(client, "TGF")
    arts = []
    for lief, text in [(la, "Hallenstrahler 150 W"), (lb, "Lichtsteuerung DALI")]:
        r = client.post(f"{API}/artikel", json={"lieferant_firma_id": lief["id"], "bezeichnung": text, "einheit": "Stk"})
        assert r.status_code == 201, r.text
        arts.append(r.json())
    a = angebot(client, f["id"], ansprechpartner_id=ansprechpartner)
    positionen(client, a["id"], [
        pos("Hallenstrahler 150 W", menge=10, ek=100, vk=150, artikel_id=arts[0]["id"]),
        pos("Lichtsteuerung DALI", menge=1, ek=800, vk=1200, artikel_id=arts[1]["id"]),
        pos("Notlicht-Option", menge=2, ek=50, vk=90, artikel_id=arts[0]["id"], ist_optional=True),
    ])
    versenden(client, a["id"])
    return a, f, la, lb


def test_abnahme_b01_bestellung_aus_angenommenem_angebot_ohne_doppeleintrag(client, testnutzer, umgebung, startvorlagen):
    a, f, la, lb = _angenommenes_angebot(client, umgebung)
    als(client, "TVK")
    r = client.get(f"{API}/angebote/{a['id']}/bestellvorschlag")
    assert r.status_code == 409 and fehlercode(r) == "angebot_status", r.text  # erst nach Annahme
    r = client.patch(f"{API}/angebote/{a['id']}", json={"status": "angenommen", "angenommen_name": "Telefonisch"})
    assert r.status_code == 200, r.text
    r = client.get(f"{API}/angebote/{a['id']}/bestellvorschlag")
    assert r.status_code == 200, r.text
    v = r.json()
    gruppen = {g["lieferant"]["id"]: g for g in v["gruppen"] if g["lieferant"]}
    assert set(gruppen) == {la["id"], lb["id"]}
    assert gruppen[la["id"]]["vk_netto"] == 1500.0 and gruppen[la["id"]]["ek_netto"] == 1000.0
    assert [o["vk_gesamt"] for o in gruppen[la["id"]]["optionen"]] == [180.0]
    assert v["vorschlag"]["kunde_firma_id"] == f["id"]
    option = gruppen[la["id"]]["optionen"][0]["position_id"]
    b = bestellung(client, None, la["id"], vk=None, kuerzel="TVK",
                   aus_angebot={"angebot_id": a["id"], "gruppe_lieferant_id": la["id"], "optionen": [option]})
    # VK = 10 × 150 + Option 2 × 90 = 1.680; EK = 1.000 + 100 = 1.100
    assert b["kunde"]["id"] == f["id"] and b["angebot"]["id"] == a["id"]
    assert b["vk_netto"] == 1680.0 and b["ek_netto"] == 1100.0 and b["verkaeufer"]["kuerzel"] == "TVK"
    # zweite Bestellung derselben Gruppe: Doppeleintrag verhindert
    als(client, "TVK")
    daten = {"lieferant_firma_id": la["id"], "aus_angebot": {"angebot_id": a["id"], "gruppe_lieferant_id": la["id"], "optionen": []}}
    r = client.post(f"{API}/bestellungen", json=daten)
    assert r.status_code == 409 and fehlercode(r) == "bestellung_vorhanden", r.text
    assert r.json()["details"]["bestellung_id"] == b["id"] and r.json()["details"]["nummer"] == b["nummer"]
    # andere Gruppe geht, die Angebotsseite zeigt beide Bestellungen
    b2 = bestellung(client, None, lb["id"], vk=None, aus_angebot={"angebot_id": a["id"], "gruppe_lieferant_id": lb["id"], "optionen": []})
    assert b2["vk_netto"] == 1200.0 and b2["ek_netto"] == 800.0
    an = client.get(f"{API}/angebote/{a['id']}").json()
    assert {x["id"] for x in an["bestellungen"]} == {b["id"], b2["id"]}
    # echte Nachbestellung nur bewusst
    b3 = bestellung(client, None, la["id"], vk=None, aus_angebot={"angebot_id": a["id"], "gruppe_lieferant_id": la["id"], "optionen": []},
                    trotzdem=True)
    assert b3["vk_netto"] == 1500.0 and b3["nummer"] != b["nummer"]
    # fremde Option -> 422
    r = client.post(f"{API}/bestellungen", json={"lieferant_firma_id": lb["id"], "trotzdem": True,
                                                 "aus_angebot": {"angebot_id": a["id"], "gruppe_lieferant_id": lb["id"], "optionen": [option]}})
    assert r.status_code == 422, r.text
    # Das Angebot selbst bleibt unverändert
    assert client.get(f"{API}/angebote/{a['id']}").json()["status"] == "angenommen"


# ---------------------------------------------------------------- B-02


def test_abnahme_b02_projekt_optional_nachbestellung_ohne_projekt(client, testnutzer):
    k = kunde(client, "Abnahme Nachbestell Kunde GmbH")
    l = lieferant(client, "Abnahme Nachbestell Lieferant AG")
    p = projekt_neu(client, "Abnahme Halle Nord")
    beteiligen(client, p["id"], [(k["id"], "auftraggeber")])
    mit = bestellung(client, k["id"], l["id"], vk=5000, projekt_id=p["id"], bestelldatum="2026-12-01")
    ohne = bestellung(client, k["id"], l["id"], vk=300, bestelldatum="2026-12-02", konditionen="Nachbestellung Ersatzteile")
    assert mit["projekt"]["id"] == p["id"] and mit["projekt"]["nummer"] == p["nummer"]
    assert ohne["projekt"] is None
    assert "projekt_phase_pruefen" in mit["hinweise"]  # Projekt noch in Pipeline-Phase, Phase ändert sich nicht
    assert client.get(f"{API}/projekte/{p['id']}").json()["phase"]["code"] == "anfrage"
    assert [x["id"] for x in liste(client, ohne_projekt="true")] == [ohne["id"]]
    assert [x["id"] for x in liste(client, projekt_id=p["id"])] == [mit["id"]]
    # Projekt nachträglich setzen und wieder entfernen
    r = client.patch(f"{API}/bestellungen/{ohne['id']}", json={"projekt_id": p["id"]})
    assert r.status_code == 200 and r.json()["projekt"]["id"] == p["id"], r.text
    r = client.patch(f"{API}/bestellungen/{ohne['id']}", json={"projekt_id": None})
    assert r.status_code == 200 and r.json()["projekt"] is None, r.text
    # Kunde nicht am Projekt beteiligt -> 422, mit kunde_beteiligen wird er beteiligt
    k2 = kunde(client, "Abnahme Elektriker Fakturiert KG", typen=["partner_elektriker"])
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen", json={"kunde_firma_id": k2["id"], "lieferant_firma_id": l["id"], "vk_netto": 10,
                                                 "projekt_id": p["id"]})
    assert r.status_code == 422 and fehlercode(r) == "kunde_nicht_beteiligt", r.text
    b = bestellung(client, k2["id"], l["id"], vk=10, projekt_id=p["id"], kunde_beteiligen={"rolle": "elektriker"})
    rollen = {(x["firma"]["id"], x["rolle"]["code"]) for x in client.get(f"{API}/projekte/{p['id']}").json()["beteiligte"]}
    assert (k2["id"], "elektriker") in rollen and b["projekt"]["id"] == p["id"]
    # verlorenes Projekt nicht wählbar
    pv = projekt_neu(client, "Abnahme Verlorenes Projekt")
    beteiligen(client, pv["id"], [(k["id"], "auftraggeber")])
    r = client.patch(f"{API}/projekte/{pv['id']}", json={"phase": "verloren", "verlustgrund": "preis"})
    assert r.status_code == 200, r.text
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen", json={"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 10,
                                                 "projekt_id": pv["id"]})
    assert r.status_code == 422 and fehlercode(r) == "projekt_verloren", r.text


def _wert(projektwerte, projekt_id):
    vk = sum(w["vk_netto"] for w in projektwerte if (w["projekt"] or {}).get("id") == projekt_id)
    ek = sum(w.get("ek_netto") or 0 for w in projektwerte if (w["projekt"] or {}).get("id") == projekt_id)
    return round(vk, 2), round(ek, 2)


def test_abnahme_b02_teillieferungen_dem_richtigen_projekt_zugeordnet(client, testnutzer):
    k = kunde(client, "Abnahme Teillieferung Kunde GmbH")
    l = lieferant(client, "Abnahme Teillieferung Lieferant AG")
    pa = projekt_neu(client, "Abnahme Projekt A Halle")
    pb = projekt_neu(client, "Abnahme Projekt B Buero")
    pc = projekt_neu(client, "Abnahme Projekt C Lager")
    fremd = projekt_neu(client, "Abnahme Fremdes Projekt")
    for p in (pa, pb, pc):
        beteiligen(client, p["id"], [(k["id"], "auftraggeber")])
    b = bestellung(client, k["id"], l["id"], vk=10000, ek_netto=7000, projekt_id=pa["id"], bestelldatum="2026-12-01")
    l1 = lieferung(client, b["id"], "2026-12-05", lieferschein_nr="LS-A1", vk_netto=4000, ek_netto=2800)
    l2 = lieferung(client, b["id"], "2026-12-08", lieferschein_nr="LS-B1", projekt_id=pb["id"], vk_netto=3000, ek_netto=2100)
    l3 = lieferung(client, b["id"], "2026-12-09", lieferschein_nr="LS-A2", projekt_id=pa["id"])  # gleiches Projekt -> erbt
    assert l1["projekt"]["id"] == pa["id"] and l1["projekt_abweichend"] is False
    assert l2["projekt"]["id"] == pb["id"] and l2["projekt_abweichend"] is True
    assert l3["projekt"]["id"] == pa["id"] and l3["projekt_abweichend"] is False
    # keine Doppelinformation: gleiches Projekt wird nicht gespeichert (erbt von der Bestellung)
    from sqlalchemy import text

    from app.db import neue_sitzung

    with neue_sitzung() as s:
        gespeichert = dict(s.execute(text("SELECT id, projekt_id FROM lieferung WHERE bestellung_id = :b"), {"b": b["id"]}).all())
    assert gespeichert == {l1["id"]: None, l2["id"]: pb["id"], l3["id"]: None}
    x = lesen(client, b["id"])
    assert x["vk_aufgeteilt"] == 7000.0 and x["ek_aufgeteilt"] == 4900.0
    # Wert je Projekt: A = Anteil 4.000 + Rest 3.000 = 7.000 (EK 2.800 + 2.100 = 4.900); B = 3.000 (EK 2.100)
    assert _wert(x["projektwerte"], pa["id"]) == (7000.0, 4900.0)
    assert _wert(x["projektwerte"], pb["id"]) == (3000.0, 2100.0)
    # Reiter Projekt B: Bestellung (über die Teillieferung) mit dem Wert für B; Lieferungen nur L2
    (zb,) = liste(client, projekt_id=pb["id"])
    assert zb["id"] == b["id"] and zb["projektwert"]["vk_netto"] == 3000.0 and zb["projektwert"]["ek_netto"] == 2100.0
    (za,) = liste(client, projekt_id=pa["id"])
    assert za["projektwert"]["vk_netto"] == 7000.0
    r = client.get(f"{API}/lieferungen", params={"projekt_id": pb["id"]})
    assert [z["id"] for z in r.json()["eintraege"]] == [l2["id"]]
    r = client.get(f"{API}/lieferungen", params={"projekt_id": pa["id"]})
    assert {z["id"] for z in r.json()["eintraege"]} == {l1["id"], l3["id"]}
    # Projekt der Bestellung wechselt auf C: Lieferungen ohne eigene Zuordnung folgen, L2 bleibt bei B
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"projekt_id": pc["id"]})
    assert r.status_code == 200, r.text
    assert client.get(f"{API}/lieferungen/{l1['id']}").json()["projekt"]["id"] == pc["id"]
    assert client.get(f"{API}/lieferungen/{l3['id']}").json()["projekt"]["id"] == pc["id"]
    assert client.get(f"{API}/lieferungen/{l2['id']}").json()["projekt"]["id"] == pb["id"]
    assert liste(client, projekt_id=pa["id"]) == []
    # Teillieferung nachträglich einem anderen Projekt zuordnen und zurück
    r = client.patch(f"{API}/lieferungen/{l1['id']}", json={"projekt_id": pb["id"]})
    assert r.status_code == 200 and r.json()["projekt"]["id"] == pb["id"], r.text
    (zb,) = liste(client, projekt_id=pb["id"])
    assert zb["projektwert"]["vk_netto"] == 7000.0  # 4.000 + 3.000
    r = client.patch(f"{API}/lieferungen/{l1['id']}", json={"projekt_id": None})
    assert r.status_code == 200 and r.json()["projekt"]["id"] == pc["id"] and r.json()["projekt_abweichend"] is False
    # Summe der Anteile höchstens Bestellwert (neue Lieferung und Senken des Bestellwerts)
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2026-12-10", "vk_netto": 3000.01})
    assert r.status_code == 422 and fehlercode(r) == "anteil_zu_hoch", r.text
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"vk_netto": 6999.99})
    assert r.status_code == 422 and fehlercode(r) == "anteil_zu_hoch", r.text
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"ek_netto": 4000})
    assert r.status_code == 422 and fehlercode(r) == "anteil_zu_hoch", r.text
    r = client.patch(f"{API}/lieferungen/{l2['id']}", json={"vk_netto": 6000.01})
    assert r.status_code == 422 and fehlercode(r) == "anteil_zu_hoch", r.text
    assert lesen(client, b["id"])["vk_netto"] == 10000.0  # nichts übernommen
    lieferung(client, b["id"], "2026-12-10", vk_netto=3000)  # genau Bestellwert ist erlaubt
    # Projekt einer Teillieferung: Kunde muss beteiligt sein, sichtbar, nicht verloren
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2026-12-11", "projekt_id": fremd["id"]})
    assert r.status_code == 422 and fehlercode(r) == "kunde_nicht_beteiligt", r.text
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2026-12-11", "projekt_id": 999999})
    assert r.status_code == 422 and fehlercode(r) == "projekt_unbekannt", r.text


def test_abnahme_b02_nachbestellung_ohne_projekt_lieferung_einem_projekt_zugeordnet(client, testnutzer):
    k = kunde(client, "Abnahme Ersatzteil Kunde GmbH")
    l = lieferant(client, "Abnahme Ersatzteil Lieferant AG")
    p = projekt_neu(client, "Abnahme Sanierung Werk 2")
    beteiligen(client, p["id"], [(k["id"], "auftraggeber")])
    b = bestellung(client, k["id"], l["id"], vk=900, bestelldatum="2026-12-01")
    lo = lieferung(client, b["id"], "2026-12-02", vk_netto=400)
    lp = lieferung(client, b["id"], "2026-12-03", projekt_id=p["id"], vk_netto=500)
    assert lo["projekt"] is None and lp["projekt"]["id"] == p["id"]
    x = lesen(client, b["id"])
    assert x["projekt"] is None
    assert _wert(x["projektwerte"], p["id"])[0] == 500.0 and _wert(x["projektwerte"], None)[0] == 400.0
    (z,) = liste(client, projekt_id=p["id"])
    assert z["id"] == b["id"] and z["projektwert"]["vk_netto"] == 500.0
    assert [y["id"] for y in liste(client, ohne_projekt="true")] == [b["id"]]


# ---------------------------------------------------------------- B-03


def test_abnahme_b03_filter_geschaeftsjahr_grenztage(client, testnutzer):
    k = kunde(client, "Abnahme Geschaeftsjahr Kunde GmbH")
    l = lieferant(client, "Abnahme Geschaeftsjahr Lieferant AG")
    daten = ["2026-06-30", "2026-07-01", "2027-06-30", "2027-07-01"]
    b = {d: bestellung(client, k["id"], l["id"], vk=100, bestelldatum=d) for d in daten}
    assert [b[d]["geschaeftsjahr"] for d in daten] == [2025, 2026, 2026, 2027]
    assert [b[d]["nummer"] for d in daten] == ["B-2526-001", "B-2627-001", "B-2627-002", "B-2728-001"]
    assert {x["id"] for x in liste(client, gj=2026)} == {b["2026-07-01"]["id"], b["2027-06-30"]["id"]}
    assert {x["id"] for x in liste(client, gj=2025)} == {b["2026-06-30"]["id"]}
    assert {x["id"] for x in liste(client, gj=2027)} == {b["2027-07-01"]["id"]}
    assert liste(client, gj=2024) == []
    assert {x["geschaeftsjahr"] for x in liste(client, gj=2026)} == {2026}
    # Zeitraum-Filter (Grenzen eingeschlossen)
    assert {x["id"] for x in liste(client, datum_von="2026-06-30", datum_bis="2026-07-01")} == {b["2026-06-30"]["id"], b["2026-07-01"]["id"]}
    # Datum innerhalb des GJ änderbar (Nummer bleibt), über die GJ-Grenze nicht
    r = client.patch(f"{API}/bestellungen/{b['2026-07-01']['id']}", json={"bestelldatum": "2027-06-30"})
    assert r.status_code == 200 and r.json()["nummer"] == "B-2627-001", r.text
    for bid, d in [(b["2026-07-01"]["id"], "2026-06-30"), (b["2027-06-30"]["id"], "2027-07-01"), (b["2026-06-30"]["id"], "2026-07-01")]:
        r = client.patch(f"{API}/bestellungen/{bid}", json={"bestelldatum": d})
        assert r.status_code == 422 and fehlercode(r) == "geschaeftsjahr_wechsel", (d, r.text)
    for falsch in ("2026", "abc", "-1"):
        r = client.get(f"{API}/bestellungen", params={"gj": falsch})
        nie_500(r)


def _vergleichsdaten(client):
    """Bestellungen für den Vorjahresvergleich (Stichtag 15.12.2026)."""
    k = kunde(client, "Abnahme Vergleich Kunde GmbH")
    k2 = kunde(client, "Abnahme Vergleich Neukunde GmbH")
    l = lieferant(client, "Abnahme Vergleich Lieferant AG")
    ids = {}

    def neu(name, kid, d, vk, ek=None):
        extra = {"ek_netto": ek} if ek is not None else {}
        ids[name] = bestellung(client, kid, l["id"], vk=vk, bestelldatum=d, **extra)["id"]

    # GJ 2026 (1.7.2026–30.6.2027)
    neu("a1", k["id"], "2026-07-01", 10000, 7000)
    neu("a2", k["id"], "2026-12-15", 5000, 4000)   # am Stichtag: zählt
    neu("a3", k["id"], "2026-12-16", 8000, 6000)   # nach dem Stichtag: nur ganzes Jahr
    neu("a4", k2["id"], "2026-09-10", 2000)        # ohne EK
    neu("a5", k["id"], "2026-10-01", 99999, 1)     # storniert: zählt nie
    r = client.post(f"{API}/bestellungen/{ids['a5']}/stornieren", json={"grund": "Fehleingabe"})
    assert r.status_code == 200, r.text
    # GJ 2025 (1.7.2025–30.6.2026)
    neu("v1", k["id"], "2025-07-01", 6000, 4500)
    neu("v2", k["id"], "2025-12-15", 4000, 3000)
    neu("v3", k["id"], "2025-12-16", 1000, 500)    # nach dem Vorjahres-Stichtag
    neu("v5", k["id"], "2026-06-30", 3000, 2000)   # letzter Tag GJ 2025
    neu("v4", k["id"], "2025-06-30", 7777, 1)      # GJ 2024: zählt nie
    return k, k2, l, ids


def test_abnahme_b03_vorjahresvergleich_gleicher_zeitraum_rechnerisch_richtig(client, testnutzer):
    k, k2, l, ids = _vergleichsdaten(client)
    als(client, "TGF")
    v = vergleich(client, gj=2026, stichtag="2026-12-15")
    assert v["gj"] == 2026 and v["vorjahr"] == 2025 and v["vergleich"] == "zeitraum"
    assert v["zeitraum"] == {"von": "2026-07-01", "bis": "2026-12-15"}
    assert v["vorjahr_zeitraum"] == {"von": "2025-07-01", "bis": "2025-12-15"}
    # aktuell: a1, a2, a4 -> 3 Stück, VK 17.000; EK nur a1+a2 = 11.000; Marge über Bestellungen mit EK:
    # (15.000 − 11.000) = 4.000; 4.000 / 15.000 = 26,67 %
    assert v["aktuell"] == {"anzahl": 3, "vk_netto": 17000.0, "ek_netto": 11000.0, "marge_eur": 4000.0,
                            "marge_pct": 26.67, "anzahl_ohne_ek": 1}
    # Vorjahr: v1, v2 -> 2 Stück, VK 10.000, EK 7.500, Marge 2.500 = 25 %
    assert v["vorjahr_werte"] == {"anzahl": 2, "vk_netto": 10000.0, "ek_netto": 7500.0, "marge_eur": 2500.0,
                                  "marge_pct": 25.0, "anzahl_ohne_ek": 0}
    ve = v["veraenderung"]
    assert (ve["anzahl"], ve["anzahl_pct"]) == (1, 50.0)
    assert (ve["vk_netto"], ve["vk_pct"]) == (7000.0, 70.0)
    assert (ve["marge_eur"], ve["marge_eur_pct"]) == (1500.0, 60.0)
    assert ve["marge_pct_punkte"] == 1.67  # 26,667 − 25,000
    assert (ve["ek_netto"], ve["ek_pct"], ve["anzahl_ohne_ek"]) == (3500.0, 46.67, 1)
    # Monatsreihe Juli bis Stichtagsmonat
    m = {x["monat"]: x for x in v["monate"]}
    assert list(m) == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    assert m["2026-07"]["aktuell"]["anzahl"] == 1 and m["2026-07"]["aktuell"]["vk_netto"] == 10000.0
    assert m["2026-07"]["aktuell"]["marge_eur"] == 3000.0
    assert m["2026-07"]["vorjahr_werte"] == {"anzahl": 1, "vk_netto": 6000.0, "marge_eur": 1500.0}
    assert m["2026-09"]["aktuell"]["anzahl"] == 1 and m["2026-09"]["aktuell"]["vk_netto"] == 2000.0
    assert m["2026-10"]["aktuell"]["anzahl"] == 0  # stornierte zählt nicht
    assert m["2026-12"]["aktuell"]["vk_netto"] == 5000.0 and m["2026-12"]["vorjahr_werte"]["vk_netto"] == 4000.0
    assert sum(x["aktuell"]["vk_netto"] for x in v["monate"]) == v["aktuell"]["vk_netto"]
    assert sum(x["vorjahr_werte"]["vk_netto"] for x in v["monate"]) == v["vorjahr_werte"]["vk_netto"]
    # ohne gj: laufendes GJ zum Stichtag, Standard "zeitraum"
    assert vergleich(client, stichtag="2026-12-15")["aktuell"] == v["aktuell"]


def test_abnahme_b03_vorjahresvergleich_ganzes_jahr_filter_und_grenzfaelle(client, testnutzer):
    k, k2, l, ids = _vergleichsdaten(client)
    als(client, "TGF")
    v = vergleich(client, gj=2026, vergleich="ganzes_jahr", stichtag="2026-12-15")
    assert v["vergleich"] == "ganzes_jahr"
    # aktuell: a1..a4 = 4, VK 25.000, EK 17.000, Marge (23.000 − 17.000) = 6.000 / 23.000 = 26,09 %
    assert v["aktuell"] == {"anzahl": 4, "vk_netto": 25000.0, "ek_netto": 17000.0, "marge_eur": 6000.0,
                            "marge_pct": 26.09, "anzahl_ohne_ek": 1}
    # Vorjahr: v1, v2, v3, v5 = 4, VK 14.000, EK 10.000, Marge 4.000 = 28,57 %
    assert v["vorjahr_werte"] == {"anzahl": 4, "vk_netto": 14000.0, "ek_netto": 10000.0, "marge_eur": 4000.0,
                                  "marge_pct": 28.57, "anzahl_ohne_ek": 0}
    ve = v["veraenderung"]
    assert (ve["anzahl"], ve["anzahl_pct"], ve["vk_netto"], ve["vk_pct"]) == (0, 0.0, 11000.0, 78.57)
    assert (ve["marge_eur"], ve["marge_eur_pct"], ve["marge_pct_punkte"]) == (2000.0, 50.0, -2.48)
    assert len(v["monate"]) == 12 and v["monate"][0]["monat"] == "2026-07" and v["monate"][-1]["monat"] == "2027-06"
    # abgeschlossenes GJ: Standard ganzes Jahr
    v25 = vergleich(client, gj=2025, stichtag="2026-12-15")
    assert v25["vergleich"] == "ganzes_jahr" and v25["aktuell"]["anzahl"] == 4 and v25["aktuell"]["vk_netto"] == 14000.0
    assert v25["vorjahr_werte"]["anzahl"] == 1 and v25["vorjahr_werte"]["vk_netto"] == 7777.0
    # Filter wie die Liste: Neukunde ohne Vorjahr -> Prozent null statt Division durch 0
    vn = vergleich(client, gj=2026, vergleich="ganzes_jahr", stichtag="2026-12-15", kunde_id=k2["id"])
    assert vn["aktuell"]["anzahl"] == 1 and vn["aktuell"]["vk_netto"] == 2000.0
    assert vn["aktuell"]["marge_eur"] == 0 and vn["aktuell"]["marge_pct"] is None and vn["aktuell"]["anzahl_ohne_ek"] == 1
    assert vn["vorjahr_werte"]["anzahl"] == 0 and vn["veraenderung"]["anzahl_pct"] is None and vn["veraenderung"]["vk_pct"] is None
    leer = vergleich(client, gj=2026, stichtag="2026-12-15", lieferstatus="storniert")
    assert leer["aktuell"]["anzahl"] == 0 and leer["aktuell"]["vk_netto"] == 0
    # Liste und Vergleich gleich gefiltert: Summe der Liste = Vergleich (ganzes Jahr, ohne stornierte)
    z = [x for x in liste(client, gj=2026) if x["lieferstatus"] != "storniert"]
    assert round(sum(x["vk_netto"] for x in z), 2) == v["aktuell"]["vk_netto"]
    # 29.2. -> 28.2. im Vorjahr
    vs = vergleich(client, gj=2027, vergleich="zeitraum", stichtag="2028-02-29")
    assert vs["zeitraum"] == {"von": "2027-07-01", "bis": "2028-02-29"}
    assert vs["vorjahr_zeitraum"] == {"von": "2026-07-01", "bis": "2027-02-28"}
    # ungültige Eingaben: 422, nie 500
    for params in ({"vergleich": "quartal"}, {"stichtag": "2026-02-30"}, {"gj": "x"}):
        r = client.get(f"{API}/bestellungen/vergleich", params=params)
        assert r.status_code == 422, (params, r.text)


def test_abnahme_b03_liste_filter_und_sortierung(client, testnutzer):
    k, k2, l, ids = _vergleichsdaten(client)
    l2 = lieferant(client, "Abnahme Zweitlieferant GmbH")
    b = bestellung(client, k2["id"], l2["id"], vk=123.45, bestelldatum="2026-11-11", konditionen="Sonderkondition Zebra",
                   verkaeufer_id=benutzer("TEA"))
    als(client, "TGF")
    assert [x["id"] for x in liste(client, lieferant_id=l2["id"])] == [b["id"]]
    assert {x["id"] for x in liste(client, kunde_id=k2["id"])} == {ids["a4"], b["id"]}
    assert [x["id"] for x in liste(client, verkaeufer_id=benutzer("TEA"))] == [b["id"]]
    assert [x["id"] for x in liste(client, suche="Zebra")] == [b["id"]]
    assert [x["id"] for x in liste(client, suche="Zweitlieferant")] == [b["id"]]
    assert [x["id"] for x in liste(client, suche=b["nummer"])] == [b["id"]]
    rollen = {x["id"]: x["rolle"] for x in liste(client, firma_id=l2["id"])}
    assert rollen == {b["id"]: "lieferant"}
    assert {x["rolle"] for x in liste(client, firma_id=k2["id"])} == {"kunde"}
    gj26 = liste(client, gj=2026)
    assert [x["bestelldatum"] for x in gj26] == sorted((x["bestelldatum"] for x in gj26), reverse=True)  # Standard -bestelldatum
    vk = [x["vk_netto"] for x in liste(client, gj=2026, sortierung="-vk_netto")]
    assert vk == sorted(vk, reverse=True)
    marge = [x["marge_eur"] for x in liste(client, gj=2026, sortierung="-marge_eur") if x["marge_eur"] is not None]
    assert marge == sorted(marge, reverse=True)
    for falsch in ({"sortierung": "geheim"}, {"lieferstatus": "teilstorniert"}):
        r = client.get(f"{API}/bestellungen", params=falsch)
        assert r.status_code == 422 and fehlercode(r) == "validierung", (falsch, r.text)
    assert {x["lieferstatus"] for x in liste(client, lieferstatus=["offen", "storniert"])} == {"offen", "storniert"}


# ---------------------------------------------------------------- T-06 (Block B)


def test_abnahme_t06_aenderungsprotokoll_bestellung_und_lieferung(client, testnutzer):
    k = kunde(client, "Abnahme Protokoll Kunde GmbH")
    l = lieferant(client, "Abnahme Protokoll Lieferant AG")
    p = projekt_neu(client, "Abnahme Protokoll Projekt")
    beteiligen(client, p["id"], [(k["id"], "auftraggeber")])
    b = bestellung(client, k["id"], l["id"], vk=1000, ek_netto=800, bestelldatum="2026-12-01")
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"vk_netto": 1100, "projekt_id": p["id"]})
    assert r.status_code == 200, r.text
    li = lieferung(client, b["id"], "2026-12-03", lieferschein_nr="LS-P1", garantie_monate=12)
    r = client.delete(f"{API}/lieferungen/{li['id']}")
    assert r.status_code == 204, r.text
    r = client.post(f"{API}/bestellungen/{b['id']}/stornieren", json={"grund": "Kunde storniert"})
    assert r.status_code == 200, r.text
    pb = protokoll("bestellung", b["id"])
    aktionen = [z["aktion"] for z in pb]
    assert aktionen[0].lower().startswith("i") and len(pb) >= 3
    tvk = benutzer("TVK")
    assert all(z["benutzer_id"] == tvk for z in pb)
    aenderung = [z for z in pb if z["neu"] and z["alt"] and z["neu"].get("vk_netto") != z["alt"].get("vk_netto")]
    assert any(float(z["alt"]["vk_netto"]) == 1000 and float(z["neu"]["vk_netto"]) == 1100 for z in aenderung)
    assert any(z["alt"] and z["alt"].get("projekt_id") is None and z["neu"].get("projekt_id") == p["id"] for z in pb)
    assert any(z["neu"] and z["neu"].get("status") == "storniert" and z["neu"].get("storno_grund") == "Kunde storniert" for z in pb)
    pl = protokoll("lieferung", li["id"])
    assert len(pl) == 2 and pl[-1]["alt"]["lieferschein_nr"] == "LS-P1" and pl[-1]["neu"] is None  # gelöschte Zeile bleibt

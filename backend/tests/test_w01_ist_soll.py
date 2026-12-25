"""W-01 Ist-Soll je Monat und Geschäftsjahr mit Soll-Pflege und Vorjahresvergleich [W-01] [R-01] [R-02] [T-06]
(docs/architektur.md 15.1, 15.4; Vertrag W2, W3, W10). Nur erfundene Testdaten."""

import pytest

from tests.hilfen_w import API, als, benutzer_id, bestellung, firma, get, rechnung, soll, sql, team

pytestmark = pytest.mark.anforderung("W-01")

ST = "2026-12-23"   # Stichtag im laufenden GJ 2026


def _grunddaten() -> dict:
    k = firma("Wolkenlicht Kunde GmbH")
    l = firma("Strahlwerk Lieferant AG")
    b1 = bestellung(k, l, "2026-07-10", 1000, verkaeufer="TVK")
    bestellung(k, l, "2026-12-05", 500, verkaeufer="TVK")
    bestellung(k, l, "2026-12-28", 999, verkaeufer="TVK")                 # nach dem Stichtag
    bestellung(k, l, "2026-08-01", 7000, verkaeufer="TVK", storniert=True)  # zählt nie
    bestellung(k, l, "2025-07-15", 800, verkaeufer="TVK")
    bestellung(k, l, "2025-12-20", 200, verkaeufer="TVK")
    bestellung(k, l, "2025-12-27", 300, verkaeufer="TVK")                 # Vorjahr nach dem gleichen Tag
    rechnung("ausgang", k, "2026-07-20", 2000, bestellung_id=b1)
    rechnung("ausgang", k, "2026-12-10", -300, bestellung_id=b1)          # Gutschrift
    for m in (7, 8, 9, 10, 11):
        soll(2026, m, 1000)
    soll(2026, 12, 3100)
    return {"k": k, "l": l}


def _monat(d: dict, monat: str) -> dict:
    return next(m for m in d["monate"] if m["monat"] == monat)


def test_w01_ist_soll_gesamt_vorjahr_gleicher_zeitraum_gutschrift_storno(client, testnutzer):
    _grunddaten()
    als(client, "TGF")
    d = get(client, "/auswertungen/ist-soll", stichtag=ST)
    assert d["ebene"] == "gesamt" and d["gj"] == 2026 and d["vergleich"] == "zeitraum"
    assert d["zeitraum"] == {"von": "2026-07-01", "bis": "2026-12-23"} and d["vorjahr_zeitraum"] == {"von": "2025-07-01", "bis": "2025-12-23"}
    assert d["ist_basis"] == "auftragseingang" and d["nur_eigene"] is False and d["nur_sichtbare_firmen"] is False
    s = d["summe"]
    assert s["soll"] == 8100.0
    assert s["soll_bis_stichtag"] == 7300.0          # 5 × 1000 + 3100 × 23/31
    assert s["ist"] == s["auftragseingang"] == 1500.0  # Storno und Bestellung nach dem Stichtag zählen nicht
    assert s["umsatz_rechnung"] == 1700.0             # Gutschrift mindert
    assert s["vorjahr_ist"] == 1000.0 and s["vorjahr_umsatz_rechnung"] == 0.0
    assert s["erreichung_pct"] == 20.55 and s["veraenderung_pct"] == 50.0
    assert [m["monat"] for m in d["monate"]] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12",
                                                  "2027-01", "2027-02", "2027-03", "2027-04", "2027-05", "2027-06"]
    jul, aug, dez, jan = (_monat(d, m) for m in ("2026-07", "2026-08", "2026-12", "2027-01"))
    assert jul == {"monat": "2026-07", "abgeschlossen": True, "soll": 1000.0, "ist": 1000.0, "auftragseingang": 1000.0,
                   "umsatz_rechnung": 2000.0, "vorjahr_ist": 800.0, "vorjahr_auftragseingang": 800.0, "vorjahr_umsatz_rechnung": 0.0,
                   "erreichung_pct": 100.0}
    assert aug["ist"] == 0.0   # Storno
    assert dez["abgeschlossen"] is False and dez["ist"] == 500.0 and dez["umsatz_rechnung"] == -300.0 and dez["vorjahr_ist"] == 200.0
    assert jan["ist"] == 0.0 and jan["vorjahr_ist"] == 0.0 and jan["soll"] is None and jan["erreichung_pct"] is None
    assert sum(m["ist"] for m in d["monate"]) == s["ist"] and sum(m["umsatz_rechnung"] for m in d["monate"]) == s["umsatz_rechnung"]
    # kein EK-Schlüssel in dieser Antwort
    assert "marge" not in str(d.keys()) and all(not k.startswith("ek_") for k in s)


def test_w01_ganzes_jahr_und_abgeschlossenes_jahr(client, testnutzer):
    _grunddaten()
    als(client, "TGF")
    d = get(client, "/auswertungen/ist-soll", stichtag=ST, vergleich="ganzes_jahr")
    assert d["zeitraum"] == {"von": "2026-07-01", "bis": "2027-06-30"}
    assert d["summe"]["ist"] == 2499.0 and d["summe"]["vorjahr_ist"] == 1300.0
    v = get(client, "/auswertungen/ist-soll", stichtag=ST, gj=2025)
    assert v["vergleich"] == "ganzes_jahr" and v["summe"]["ist"] == 1300.0 and v["summe"]["soll"] is None
    assert v["summe"]["erreichung_pct"] is None and v["summe"]["soll_bis_stichtag"] is None


def test_w01_ist_basis_umschalten_aendert_nur_ist(client, testnutzer):
    _grunddaten()
    als(client, "TGF")
    vorher = get(client, "/auswertungen/ist-soll", stichtag=ST)
    r = client.patch(f"{API}/einstellungen/auswertung_ist_basis", json={"wert": "rechnung"})
    assert r.status_code == 200, r.text
    nachher = get(client, "/auswertungen/ist-soll", stichtag=ST)
    assert nachher["ist_basis"] == "rechnung"
    assert nachher["summe"]["ist"] == 1700.0 and nachher["summe"]["auftragseingang"] == 1500.0
    for schl in ("soll", "soll_bis_stichtag", "auftragseingang", "umsatz_rechnung", "vorjahr_auftragseingang"):
        assert nachher["summe"][schl] == vorher["summe"][schl]
    assert _monat(nachher, "2026-12")["ist"] == -300.0


def test_w01_vorjahr_am_29_februar(client, testnutzer):
    k, l = firma("Schaltjahr Kunde GmbH"), firma("Schaltjahr Lieferant AG")
    bestellung(k, l, "2027-02-28", 10, verkaeufer="TVK")
    bestellung(k, l, "2027-03-01", 20, verkaeufer="TVK")
    bestellung(k, l, "2028-02-29", 5, verkaeufer="TVK")
    als(client, "TGF")
    d = get(client, "/auswertungen/ist-soll", stichtag="2028-02-29")
    assert d["gj"] == 2027 and d["zeitraum"]["bis"] == "2028-02-29" and d["vorjahr_zeitraum"]["bis"] == "2027-02-28"
    assert d["summe"]["ist"] == 5.0 and d["summe"]["vorjahr_ist"] == 10.0


def test_w01_ebene_team_summe_der_mitglieder_und_zeilen(client, testnutzer):
    g = _grunddaten()
    bestellung(g["k"], g["l"], "2026-09-01", 250, verkaeufer="TEA")
    bestellung(g["k"], g["l"], "2026-09-02", 50, verkaeufer="TID")
    bestellung(g["k"], g["l"], "2026-09-03", 70)    # ohne Verkäufer (Import)
    t = team("Team Wolke", "TVK", "TEA")
    soll(2026, 9, 400, team_id=t)
    als(client, "TGF")
    d = get(client, "/auswertungen/ist-soll", stichtag=ST, team_id=t)
    assert d["ebene"] == "team" and d["team"] == {"id": t, "name": "Team Wolke"}
    assert d["summe"]["ist"] == 1750.0 and d["summe"]["soll"] == 400.0
    gesamt = get(client, "/auswertungen/ist-soll", stichtag=ST)
    assert gesamt["summe"]["ist"] == 1870.0   # alle Zeilen, auch TID und ohne Verkäufer
    z = get(client, "/auswertungen/ist-soll", stichtag=ST, ebene="team")
    assert z["monate"] is None and [x["team"]["name"] for x in z["zeilen"]] == ["Team Wolke"]
    assert z["zeilen"][0]["summe"]["ist"] == 1750.0
    v = get(client, "/auswertungen/ist-soll", stichtag=ST, ebene="verkaeufer")
    je = {x["benutzer"]["kuerzel"]: x["summe"]["ist"] for x in v["zeilen"]}
    assert je["TVK"] == 1500.0 and je["TEA"] == 250.0 and je["TID"] == 50.0
    e = get(client, "/auswertungen/ist-soll", stichtag=ST, benutzer_id=benutzer_id("TEA"))
    assert e["ebene"] == "verkaeufer" and e["benutzer"]["kuerzel"] == "TEA" and e["summe"]["ist"] == 250.0
    r = client.get(f"{API}/auswertungen/ist-soll", params={"benutzer_id": benutzer_id("TEA"), "team_id": t})
    assert r.status_code == 422


@pytest.mark.anforderung("R-02")
def test_w01_nur_eigene_rechte(client, testnutzer):
    g = _grunddaten()
    bestellung(g["k"], g["l"], "2026-09-01", 250, verkaeufer="TEA")
    t = team("Team Eigen", "TVK")
    als(client, "TVK")   # nur auswertung.eigene
    d = get(client, "/auswertungen/ist-soll", stichtag=ST)
    assert d["ebene"] == "verkaeufer" and d["benutzer"]["kuerzel"] == "TVK" and d["nur_eigene"] is True
    assert d["summe"]["ist"] == 1500.0
    for params in ({"ebene": "gesamt"}, {"ebene": "team"}, {"team_id": t}, {"benutzer_id": benutzer_id("TEA")}, {"ebene": "verkaeufer"}):
        r = client.get(f"{API}/auswertungen/ist-soll", params=params)
        if params == {"ebene": "verkaeufer"}:
            assert r.status_code == 200 and r.json()["benutzer"]["kuerzel"] == "TVK"
            continue
        assert r.status_code == 403 and r.json()["details"]["recht"] == "auswertung.alle", params
    sql("DELETE FROM rollenvorlage_recht WHERE recht_code = 'auswertung.eigene' AND rollenvorlage_id = "
        "(SELECT id FROM rollenvorlage WHERE code = 'externe_akquise')")
    als(client, "TEA")
    r = client.get(f"{API}/auswertungen/ist-soll")
    assert r.status_code == 403 and r.json()["details"]["recht"] == "auswertung.eigene"


# ---------------------------------------------------------------- Soll-Werte (W2)


def test_w01_soll_je_monat_speichern_kalendermonat_jahressumme(client, testnutzer):
    als(client, "TGF")
    tvk = benutzer_id("TVK")
    r = client.put(f"{API}/soll-werte", json={"gj": 2026, "benutzer_id": tvk,
                                              "monate": [{"monat": "2026-07", "betrag": 25000}, {"monat": "2027-01", "betrag": 12345.67}]})
    assert r.status_code == 200, r.text
    z = r.json()
    assert z["ebene"] == "verkaeufer" and z["benutzer"]["id"] == tvk and len(z["monate"]) == 12 and z["summe"] == 37345.67
    assert z["monate"][0] == {"monat": "2026-07", "betrag": 25000.0} and z["monate"][6] == {"monat": "2027-01", "betrag": 12345.67}
    assert sql("SELECT geschaeftsjahr || '/' || monat FROM soll_wert WHERE betrag = 12345.67") == "2026/1"
    # unverändert gesendet -> kein Protokolleintrag; Änderung -> Protokoll [T-06]
    vorher = sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'soll_wert'")
    assert vorher == 2
    client.put(f"{API}/soll-werte", json={"gj": 2026, "benutzer_id": tvk, "monate": [{"monat": "2026-07", "betrag": 25000.00}]})
    assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'soll_wert'") == 2
    r = client.put(f"{API}/soll-werte", json={"gj": 2026, "benutzer_id": tvk, "monate": [{"monat": "2027-01", "betrag": None}]})
    assert r.json()["summe"] == 25000.0 and r.json()["monate"][6]["betrag"] is None
    assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'soll_wert' AND aktion = 'DELETE'") == 1
    assert sql("SELECT benutzer_id FROM aenderungsprotokoll WHERE tabelle = 'soll_wert' ORDER BY id DESC LIMIT 1") == benutzer_id("TGF")
    # Gesamtziel und Übersicht
    client.put(f"{API}/soll-werte", json={"gj": 2026, "monate": [{"monat": "2026-08", "betrag": 90000}]})
    u = get(client, "/soll-werte", gj=2026)
    assert [z["ebene"] for z in u["zeilen"]][0] == "gesamt" and u["zeilen"][0]["summe"] == 90000.0
    vk = [z["benutzer"]["kuerzel"] for z in u["zeilen"] if z["ebene"] == "verkaeufer"]
    assert vk == ["TEA", "TVK"]   # alle aktiven Verkäufer, auch ohne Soll
    assert u["summe_verkaeufer"] == 25000.0 and u["summe_teams"] == 0.0
    assert get(client, "/soll-werte", gj=2026, ebene="gesamt")["zeilen"][0]["ebene"] == "gesamt"


def test_w01_soll_pruefungen_und_rechte(client, testnutzer):
    als(client, "TGF")
    tvk = benutzer_id("TVK")

    def put(daten, code, status=422):
        r = client.put(f"{API}/soll-werte", json=daten)
        assert r.status_code == status and r.json()["code"] == code, r.text

    put({"gj": 2026, "benutzer_id": tvk, "monate": [{"monat": "2026-06", "betrag": 1}]}, "monat_ausserhalb_gj")
    put({"gj": 2026, "benutzer_id": tvk, "monate": [{"monat": "2027-07", "betrag": 1}]}, "monat_ausserhalb_gj")
    put({"gj": 2026, "benutzer_id": benutzer_id("TGF"), "monate": [{"monat": "2026-07", "betrag": 1}]}, "kein_verkaeufer")
    put({"gj": 2026, "benutzer_id": 999999, "monate": [{"monat": "2026-07", "betrag": 1}]}, "benutzer_unbekannt")
    put({"gj": 2026, "team_id": 999999, "monate": [{"monat": "2026-07", "betrag": 1}]}, "team_unbekannt")
    put({"gj": 2026, "monate": [{"monat": "2026-07", "betrag": 1}, {"monat": "2026-07", "betrag": 2}]}, "validierung")
    put({"gj": 2026, "monate": [{"monat": "2026-07", "betrag": -1}]}, "validierung")
    put({"gj": 2026, "monate": [{"monat": "2026-07", "betrag": 1.234}]}, "validierung")
    put({"gj": 2099, "monate": [{"monat": "2099-07", "betrag": 1}]}, "validierung")
    put({"gj": 2026, "benutzer_id": tvk, "team_id": 1, "monate": [{"monat": "2026-07", "betrag": 1}]}, "validierung")
    put({"gj": 2026, "monate": [{"monat": "2026-07", "betrag": 1}], "unbekannt": 1}, "validierung")
    assert sql("SELECT count(*) FROM soll_wert") == 0
    als(client, "TVK")   # ohne einstellungen.verwalten und ohne auswertung.alle
    put({"gj": 2026, "monate": [{"monat": "2026-07", "betrag": 1}]}, "keine_berechtigung", 403)
    r = client.get(f"{API}/soll-werte")
    assert r.status_code == 403


def test_w01_einstellung_ist_basis_auswahl(client, testnutzer):
    als(client, "TGF")
    e = get(client, "/einstellungen/auswertung_ist_basis")
    assert e["wert"] == "auftragseingang" and e["typ"] == "auswahl" and e["werte"] == ["auftragseingang", "rechnung"]
    assert e["startwert_unbestaetigt"] is True
    r = client.patch(f"{API}/einstellungen/auswertung_ist_basis", json={"wert": "umsatz"})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    r = client.patch(f"{API}/einstellungen/auswertung_ist_basis", json={"wert": None})
    assert r.status_code == 422 and r.json()["code"] == "wert_pflicht"
    r = client.patch(f"{API}/einstellungen/auswertung_ist_basis", json={"wert": "auftragseingang"})
    assert r.status_code == 200 and r.json()["startwert_unbestaetigt"] is False
    als(client, "TVK")
    assert client.patch(f"{API}/einstellungen/auswertung_ist_basis", json={"wert": "rechnung"}).status_code == 403


def test_w01_beispieldaten_fuer_die_vorfuehrung(client, testnutzer):
    from app.seed_test import auswertung_beispiele_anlegen

    assert auswertung_beispiele_anlegen() == ["auswertung:beispiele"]
    assert auswertung_beispiele_anlegen() == []   # idempotent
    als(client, "TGF")
    d = get(client, "/auswertungen/ist-soll")
    assert d["summe"]["soll"] == 60000.0 and d["summe"]["ist"] > 0
    k = get(client, "/auswertungen/umsatz-marge", gruppe="konzern")
    assert any(z.get("konzern", {}).get("name") == "Beispiel Sonnenschein Holding" for z in k["eintraege"])


def test_w01_bw2_zeilen_auf_den_cent_mit_sonderzeilen_und_vorjahr(client, testnutzer):
    """Befund B-W2 (15.15): Zeilen je Verkäufer/Team werden mit größtem Rest über alle Gruppen verteilt, auch über die nicht
    ausgegebenen Sonderzeilen; das Vorjahr für sich.
    100,00 zu 25/25/50 (Partner) und 100,01 zu 50/50: TVK und TEA je 25 + 50,005 = 75,005, einzeln 75,01, Partner 50. Σ einzeln 200,02
    statt 200,01, also bekommt eine Person 75,00. Vorjahr 100,00 und 100,03: je 25 + 50,015 = 75,015, einzeln 75,02, Σ 200,04 statt 200,03."""
    from tests.hilfen_w import firma, projekt, provision, rechnung, sql, team

    k, partner = firma("Restcent GmbH"), firma("Restcent Partner KG")
    p = projekt("Restcent", "TVK", k)
    provision(p, [("TVK", 25), ("TEA", 25), (partner, 50)])
    q = projekt("Restcent Hälfte", "TVK", k)
    provision(q, [("TVK", 50), ("TEA", 50)])
    rechnung("ausgang", k, "2026-08-01", 100, projekt_id=p)
    rechnung("ausgang", k, "2026-08-02", 100.01, projekt_id=q)
    rechnung("ausgang", k, "2025-08-01", 100, projekt_id=p)
    rechnung("ausgang", k, "2025-08-02", 100.03, projekt_id=q)
    team("Team Eins", "TVK")
    team("Team Zwei", "TEA")
    sql("UPDATE einstellung SET wert = '\"rechnung\"' WHERE schluessel = 'auswertung_ist_basis'")
    als(client, "TGF")
    gesamt = get(client, "/auswertungen/ist-soll", gj=2026, stichtag="2026-12-23")["summe"]
    assert (gesamt["umsatz_rechnung"], gesamt["vorjahr_umsatz_rechnung"]) == (200.01, 200.03)
    for ebene, objekt, sonder in (("verkaeufer", "benutzer", "partneranteile"), ("team", "team", "ohne_team")):
        d = get(client, "/auswertungen/ist-soll", gj=2026, stichtag="2026-12-23", ebene=ebene)
        for feld, spanne in (("umsatz_rechnung", d["zeitraum"]), ("vorjahr_umsatz_rechnung", d["vorjahr_zeitraum"])):
            um = get(client, "/auswertungen/umsatz-marge", gruppe=ebene, stichtag="2026-12-23", **spanne)
            je = {z[ebene]["id"]: z["umsatz_rechnung"] for z in um["eintraege"] if z["art"] == "eintrag"}
            rest = sum(z["umsatz_rechnung"] for z in um["eintraege"] if z["art"] == sonder)
            zeilen = {z[objekt]["id"]: z["summe"][feld] for z in d["zeilen"] if z["summe"][feld]}
            assert zeilen == je and len(zeilen) == 2, (ebene, feld)
            assert sorted(zeilen.values()) == ([75.0, 75.01] if feld == "umsatz_rechnung" else [75.01, 75.02])
            assert round(sum(zeilen.values()) + rest, 2) == gesamt[feld], (ebene, feld)
        for z in d["zeilen"]:
            s = z["summe"]
            assert (s["ist"], s["vorjahr_ist"]) == (s["umsatz_rechnung"], s["vorjahr_umsatz_rechnung"])
            if s["vorjahr_ist"]:
                assert s["veraenderung_pct"] == pytest.approx((s["ist"] - s["vorjahr_ist"]) / s["vorjahr_ist"] * 100, abs=0.0051)

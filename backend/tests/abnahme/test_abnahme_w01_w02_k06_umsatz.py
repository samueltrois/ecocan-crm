"""Abnahme W-01, W-02, K-06 mit von Hand gerechneten Zahlen (Zahlenwelt: _auswertung_basis.welt).

W-01: Ist-Soll je Monat und Geschäftsjahr mit Vorjahresvergleich, Soll einstellbar.
W-02: Umsatz und Marge je Verkäufer, Kunde, Konzern, Lieferant.
K-06: Jede Gesellschaft ist ein eigener Kunde mit dem Feld „gehört zu Konzern“. Der Konzernumsatz ist auswertbar.
R-02: Beides (alle Kunden, Einkaufspreise) lässt sich je Person abschalten – auch in Summen (§15.2).
"""

import csv
import io

import pytest

from tests.abnahme._auswertung_basis import auswertung, einstellung, felder, konzern, provisionen, rechnung, soll, sql, team, welt
from tests.abnahme._basis import API, als, benutzer, fehlercode, neue_firma, projekt_neu, protokoll, rechte_setzen
from tests.abnahme._bestellung_basis import beteiligen, bestellung, lieferant

STICHTAG = "2026-11-15"
MONATE = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05", "2027-06"]
SOLL_GESAMT = {m: 30000 for m in MONATE} | {"2026-11": 40000}   # Jahr: 11 × 30000 + 40000 = 370000
EK = {"ek_bestellung", "marge_bestellung_eur", "marge_bestellung_pct", "anzahl_ohne_ek", "ek_rechnung", "marge_rechnung_eur", "marge_rechnung_pct"}


# ---------------------------------------------------------------- W-01


def test_abnahme_w01_soll_je_monat_einstellbar(client, testnutzer):
    """„Soll einstellbar“: je Monat, für gesamt, Team und Verkäufer; Jahres-Soll = Σ Monate; nur mit Recht; im Protokoll (T-06)."""
    nord = team(client, "Team Nord", "TVK")
    z = soll(client, 2026, SOLL_GESAMT)
    assert z["ebene"] == "gesamt" and z["summe"] == 370000.0 and [m["monat"] for m in z["monate"]] == MONATE
    z = soll(client, 2026, {"2026-07": 25000.5, "2027-01": 5000}, benutzer_id=benutzer("TVK"))
    assert z["summe"] == 30000.5 and {m["monat"]: m["betrag"] for m in z["monate"]}["2027-01"] == 5000.0
    soll(client, 2026, {"2026-07": 15000}, team_id=nord)
    # ein Monat ändern, einer löschen; die übrigen bleiben
    z = soll(client, 2026, {"2026-07": 20000, "2027-01": None}, benutzer_id=benutzer("TVK"))
    assert z["summe"] == 20000.0 and {m["monat"]: m["betrag"] for m in z["monate"]}["2027-01"] is None
    u = client.get(f"{API}/soll-werte", params={"gj": 2026}).json()
    assert [(x["ebene"], x["summe"]) for x in u["zeilen"]] == [("gesamt", 370000.0), ("team", 15000.0), ("verkaeufer", 0.0), ("verkaeufer", 20000.0)]
    assert [x["benutzer"]["kuerzel"] for x in u["zeilen"][2:]] == ["TEA", "TVK"]
    assert (u["summe_verkaeufer"], u["summe_teams"]) == (20000.0, 15000.0)
    # Prüfungen
    assert soll(client, 2026, {"2027-07": 1}, erwartet=422)["code"] == "monat_ausserhalb_gj"
    assert soll(client, 2026, {"2026-06": 1}, erwartet=422)["code"] == "monat_ausserhalb_gj"
    assert soll(client, 2026, {"2026-07": 1}, erwartet=422, benutzer_id=benutzer("TID"))["code"] == "kein_verkaeufer"
    soll(client, 2026, {"2026-07": -1}, erwartet=422)
    soll(client, 2026, {"2026-07": 1}, erwartet=422, benutzer_id=benutzer("TVK"), team_id=nord)
    for k in ("TVK", "TID", "TEA"):
        assert soll(client, 2026, {"2026-07": 1}, erwartet=403, kuerzel=k)["details"]["recht"] == "einstellungen.verwalten"
    sid = sql("SELECT s.id FROM soll_wert s JOIN benutzer b ON b.id = s.benutzer_id WHERE b.kuerzel = 'TVK' AND s.monat = 7")
    assert [(p["aktion"], p["benutzer_id"]) for p in protokoll("soll_wert", sid)] == [("INSERT", benutzer("TGF")), ("UPDATE", benutzer("TGF"))]


def test_abnahme_w01_ist_soll_je_monat_mit_vorjahr_laufendes_geschaeftsjahr(client, testnutzer):
    welt(client)
    soll(client, 2026, SOLL_GESAMT)
    a = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG)
    assert (a["ebene"], a["vergleich"], a["ist_basis"]) == ("gesamt", "zeitraum", "auftragseingang")
    assert a["zeitraum"] == {"von": "2026-07-01", "bis": "2026-11-15"} and a["vorjahr_zeitraum"] == {"von": "2025-07-01", "bis": "2025-11-15"}
    s = a["summe"]
    # Ist: 10000 + 20000 + 5000 + 1000 + 8000 = 44000 (Storno nie, 20.11. liegt nach dem Stichtag)
    assert felder(s, "ist", "auftragseingang", "umsatz_rechnung") == (44000.0, 44000.0, 6000.01)
    # Soll bis Stichtag: 4 × 30000 + 40000 × 15/30 = 140000; Erreichung 44000 / 140000 = 31,43 %
    assert felder(s, "soll", "soll_bis_stichtag", "erreichung_pct") == (370000.0, 140000.0, 31.43)
    # Vorjahr bis 15.11.2025: 9000 + 6000 = 15000; Veränderung 44000/15000 - 1 = 193,33 %
    assert felder(s, "vorjahr_ist", "vorjahr_umsatz_rechnung", "veraenderung_pct") == (15000.0, 800.0, 193.33)
    m = {x["monat"]: x for x in a["monate"]}
    assert list(m) == MONATE
    assert [m[x]["ist"] for x in MONATE] == [10000, 20000, 5000, 1000, 8000] + [0] * 7
    assert [m[x]["umsatz_rechnung"] for x in MONATE] == [0, 100.01, 1000, 5000, -100] + [0] * 7   # Gutschrift mindert November
    assert [m[x]["vorjahr_ist"] for x in MONATE] == [9000, 0, 0, 0, 6000] + [0] * 7               # 20.11.25 nach dem Vergleichstag
    assert [m[x]["soll"] for x in MONATE] == [30000.0] * 4 + [40000.0] + [30000.0] * 7
    assert [m[x]["abgeschlossen"] for x in MONATE] == [True] * 4 + [False] * 8
    assert [m[x]["erreichung_pct"] for x in MONATE[:4]] == [33.33, 66.67, 16.67, 3.33]


def test_abnahme_w01_ganzes_jahr_und_abgeschlossenes_geschaeftsjahr(client, testnutzer):
    welt(client)
    als(client, "TGF")
    s = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG, vergleich="ganzes_jahr")["summe"]
    assert s["vorjahr_ist"] == 33000.0   # 9000 + 6000 + 7000 + 11000
    assert felder(s, "soll", "erreichung_pct") == (None, None)   # kein Soll gesetzt: keine erfundene 0
    # abgeschlossenes GJ 2025: ganzes Jahr, ganzes Soll; Vorjahr 2024 leer -> keine Prozentzahl
    soll(client, 2025, {"2025-07": 40000, "2026-06": 26000})
    a = auswertung(client, "ist-soll", gj=2025, stichtag=STICHTAG)
    assert a["vergleich"] == "ganzes_jahr" and all(m["abgeschlossen"] for m in a["monate"])
    assert felder(a["summe"], "ist", "soll", "soll_bis_stichtag", "erreichung_pct", "veraenderung_pct") == (33000.0, 66000.0, 66000.0, 50.0, None)
    assert {m["monat"]: m["ist"] for m in a["monate"]}["2026-03"] == 11000.0


def test_abnahme_w01_schalttag_vorjahr_und_monatslaenge(client, testnutzer):
    """29.2.2028 im GJ 2027 gegen GJ 2026 (28.2.2027); Soll anteilig nach Tagen des Monats (Februar 2028: 29)."""
    k, l = neue_firma(client, "Schalttag Kunde"), lieferant(client, "Schalttag Lieferant")
    for datum, vk in (("2027-02-28", 100), ("2027-03-01", 1000)):
        bestellung(client, k["id"], l["id"], vk=vk, kuerzel="TGF", bestelldatum=datum, verkaeufer_id=benutzer("TVK"))
    soll(client, 2027, {"2028-02": 2900})
    s = auswertung(client, "ist-soll", gj=2027, stichtag="2028-02-29")["summe"]
    assert felder(s, "vorjahr_ist", "soll_bis_stichtag") == (100.0, 2900.0)
    assert auswertung(client, "ist-soll", gj=2027, stichtag="2028-02-10")["summe"]["soll_bis_stichtag"] == 1000.0   # 2900 × 10/29


def test_abnahme_w01_je_verkaeufer_und_team(client, testnutzer):
    w = welt(client)
    soll(client, 2026, {"2026-07": 10000, "2026-08": 10000, "2027-01": 5000}, benutzer_id=benutzer("TVK"))
    soll(client, 2026, {"2026-07": 20000}, team_id=w["team"])
    # TVK bis 15.11.: 10000 + 20000 = 30000, Soll 20000 -> 150 %; Vorjahr 9000
    s = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG, benutzer_id=benutzer("TVK"))["summe"]
    assert felder(s, "ist", "umsatz_rechnung", "soll", "soll_bis_stichtag", "erreichung_pct", "vorjahr_ist") == (
        30000.0, 3060.01, 25000.0, 20000.0, 150.0, 9000.0)
    # Team Nord = TVK 30000 + TEA 13000 = 43000 (ohne die Bestellung ohne Verkäufer); 43000 / 20000 = 215 %
    s = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG, team_id=w["team"])["summe"]
    assert felder(s, "ist", "erreichung_pct", "vorjahr_ist") == (43000.0, 215.0, 15000.0)
    z = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG, ebene="verkaeufer")["zeilen"]
    assert {x["benutzer"]["kuerzel"]: x["summe"]["ist"] for x in z} == {"TEA": 13000.0, "TVK": 30000.0}
    z = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG, ebene="team")["zeilen"]
    assert [(x["team"]["name"], x["summe"]["ist"]) for x in z] == [("Team Nord", 43000.0)]


def test_abnahme_w01_ist_basis_umschaltbar(client, testnutzer):
    """§15.1: Die Einstellung ändert nur, welche Größe das Ist ist; beide Größen bleiben sichtbar."""
    welt(client)
    soll(client, 2026, SOLL_GESAMT)
    vor = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG)["summe"]
    einstellung(client, "auswertung_ist_basis", "rechnung")
    a = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG)
    s = a["summe"]
    assert a["ist_basis"] == "rechnung"
    # 6000,01 / 140000 = 4,29 %; Vorjahr 800: 6000,01/800 - 1 = 650,00 %
    assert felder(s, "ist", "vorjahr_ist", "erreichung_pct", "veraenderung_pct") == (6000.01, 800.0, 4.29, 650.0)
    gleich = ("soll", "soll_bis_stichtag", "auftragseingang", "umsatz_rechnung", "vorjahr_auftragseingang", "vorjahr_umsatz_rechnung")
    assert felder(s, *gleich) == felder(vor, *gleich)
    for falsch in ("umsatz", None, 3):
        einstellung(client, "auswertung_ist_basis", falsch, erwartet=422)


def test_abnahme_w01_rechte(client, testnutzer):
    w = welt(client)
    als(client, "TVK")   # nur auswertung.eigene
    a = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG)
    assert a["nur_eigene"] is True and a["benutzer"]["kuerzel"] == "TVK" and a["summe"]["ist"] == 30000.0
    for p in ({"ebene": "gesamt"}, {"ebene": "team"}, {"team_id": w["team"]}, {"benutzer_id": benutzer("TEA")}):
        assert auswertung(client, "ist-soll", erwartet=403, gj=2026, **p)["details"]["recht"] == "auswertung.alle", p
    als(client, "TEA")   # Vorlage externe Akquise: kein Auswertungsrecht
    for pfad in ("ist-soll", "umsatz-marge", "forecast", "pipeline", "pipeline-ampel", "lead-quellen", "verlustgruende"):
        assert auswertung(client, pfad, erwartet=403)["code"] == "keine_berechtigung", pfad


# ---------------------------------------------------------------- W-02

WERTE = ("auftragseingang", "anzahl_bestellungen", "umsatz_rechnung", "ek_bestellung", "marge_bestellung_eur", "marge_bestellung_pct",
         "anzahl_ohne_ek", "ek_rechnung", "marge_rechnung_eur")
# Summe: 10000+20000+5000+1000+8000+4000 = 48000; EK 31400; Marge nur über Bestellungen mit EK: 43000 - 31400 = 11600 = 26,98 %
# Rechnungen 100,01+1000+2000-500+3000+400 = 6000,01; Eingang 40+1200+250 = 1490; Marge 4510,01
SUMME = (48000.0, 6, 6000.01, 31400.0, 11600.0, 26.98, 1, 1490.0, 4510.01)
SOLLZEILEN = {
    # TVK: 34000 / 25000 -> 9000 = 26,47 %; Rechnungen 60 % von 100,01 = 60,006 -> 60,01 + 3000; Eingang 24 + 1200
    # TEA: 13000, mit EK nur 8000 / 6000 -> 2000 = 25 %; 40,00 + 700 + 2000 - 500; Eingang 16
    "verkaeufer": {"TVK": (34000.0, 3, 3060.01, 25000.0, 9000.0, 26.47, 0, 1224.0, 1836.01),
                   "TEA": (13000.0, 2, 2240.0, 6000.0, 2000.0, 25.0, 1, 16.0, 2224.0),
                   "partneranteile": (0.0, 0, 300.0, 0.0, 0.0, None, 0, 0.0, 300.0),
                   "nicht_zugeordnet": (1000.0, 1, 400.0, 400.0, 600.0, 60.0, 0, 250.0, 150.0)},
    "team": {"Team Nord": (47000.0, 5, 5300.01, 31000.0, 11000.0, 26.19, 1, 1240.0, 4060.01),
             "ohne_team": (1000.0, 1, 700.0, 400.0, 600.0, 60.0, 0, 250.0, 450.0)},
    "kunde": {"Sonnwend Werk Alpha GmbH": (18000.0, 2, 3100.01, 13000.0, 5000.0, 27.78, 0, 1240.0, 1860.01),
              "Birkenhof Logistik KG": (24000.0, 2, 1000.0, 18000.0, 6000.0, 25.0, 0, 0.0, 1000.0),
              "Ziegelau Druckerei OG": (6000.0, 2, 1900.0, 400.0, 600.0, 60.0, 1, 0.0, 1900.0),
              "ohne_kunde": (0.0, 0, 0.0, 0.0, 0.0, None, 0, 250.0, -250.0)},
    "konzern": {"Holding Abnahme Morgenrot": (42000.0, 4, 4100.01, 31000.0, 11000.0, 26.19, 0, 1240.0, 2860.01),
                "ohne_konzern": (6000.0, 2, 1900.0, 400.0, 600.0, 60.0, 1, 250.0, 1650.0)},
    "lieferant": {"Lumenta Leuchten AG": (34000.0, 3, 3000.0, 25000.0, 9000.0, 26.47, 0, 1240.0, 1760.0),
                  "Kabelquelle Nord GmbH": (14000.0, 3, 0.0, 6400.0, 2600.0, 28.89, 1, 250.0, -250.0),
                  "ohne_lieferant": (0.0, 0, 3000.01, 0.0, 0.0, None, 0, 0.0, 3000.01)},
}


def _schluessel(z: dict, gruppe: str) -> str:
    if z["art"] != "eintrag":
        return z["art"]
    return z[gruppe]["kuerzel"] if gruppe == "verkaeufer" else z[gruppe]["name"]


@pytest.mark.parametrize("gruppe", list(SOLLZEILEN))
def test_abnahme_w02_umsatz_und_marge_je_gruppe(client, testnutzer, gruppe):
    welt(client)
    als(client, "TGF")
    a = auswertung(client, "umsatz-marge", gruppe=gruppe, gj=2026)
    assert felder(a["summe"], *WERTE) == SUMME and a["summe"]["marge_rechnung_pct"] == 75.17   # 4510,01 / 6000,01
    zeilen = {_schluessel(z, gruppe): felder(z, *WERTE) for z in a["eintraege"]}
    assert zeilen == SOLLZEILEN[gruppe]
    # Σ Zeilen = Summe, auf den Cent
    for i in (0, 2, 3, 4, 7, 8):
        assert round(sum(z[i] for z in zeilen.values()), 2) == SUMME[i], WERTE[i]
    assert all(z["ist"] == z["auftragseingang"] for z in a["eintraege"])
    arten = [z["art"] for z in a["eintraege"]]
    assert arten == sorted(arten, key=lambda x: x != "eintrag")   # Sonderzeilen am Ende
    if gruppe == "verkaeufer":
        assert "Quendel" not in client.get(f"{API}/auswertungen/umsatz-marge", params={"gruppe": gruppe, "gj": 2026}).text


def test_abnahme_w02_je_monat_filter_zeitraum_und_sortierung(client, testnutzer):
    w = welt(client)
    als(client, "TGF")
    a = auswertung(client, "umsatz-marge", gruppe="monat", gj=2026)
    assert [z["monat"] for z in a["eintraege"]] == MONATE
    assert [z["auftragseingang"] for z in a["eintraege"]] == [10000, 20000, 5000, 1000, 12000] + [0] * 7
    assert [z["umsatz_rechnung"] for z in a["eintraege"]] == [0, 100.01, 1000, 5000, -100] + [0] * 7
    assert [z["ek_rechnung"] for z in a["eintraege"]] == [0, 40, 0, 1450, 0] + [0] * 7
    # Anteile von TEA je Kunde: KA 8000 / 40,00; KB 0 / 700; KC 5000 / 1500 (Rechnungsanteil KA auf den Cent: siehe Befund B-W1)
    a = auswertung(client, "umsatz-marge", gruppe="kunde", gj=2026, benutzer_id=benutzer("TEA"))
    assert {z["kunde"]["name"]: z["auftragseingang"] for z in a["eintraege"]} == {
        "Sonnwend Werk Alpha GmbH": 8000.0, "Birkenhof Logistik KG": 0.0, "Ziegelau Druckerei OG": 5000.0}
    assert {z["kunde"]["name"]: z["umsatz_rechnung"] for z in a["eintraege"] if "Sonnwend" not in z["kunde"]["name"]} == {
        "Birkenhof Logistik KG": 700.0, "Ziegelau Druckerei OG": 1500.0}
    # Verkäufer beim Lieferanten L2: TEA 13000, ohne Verkäufer 1000
    a = auswertung(client, "umsatz-marge", gruppe="verkaeufer", gj=2026, lieferant_id=w["l2"]["id"])
    assert {_schluessel(z, "verkaeufer"): z["auftragseingang"] for z in a["eintraege"]} == {"TEA": 13000.0, "nicht_zugeordnet": 1000.0}
    # Zeitraum inklusiv: 20.8. bis 5.9.
    assert auswertung(client, "umsatz-marge", von="2026-08-20", bis="2026-09-05")["summe"]["auftragseingang"] == 25000.0
    auswertung(client, "umsatz-marge", erwartet=422, gj=2026, von="2026-08-20")
    # Sortierung: Standard nach Ist absteigend, nach Marge möglich
    n = [z["kunde"]["name"][:4] for z in auswertung(client, "umsatz-marge", gruppe="kunde", gj=2026)["eintraege"] if z["art"] == "eintrag"]
    assert n == ["Birk", "Sonn", "Zieg"]
    n = [z["kunde"]["name"][:4] for z in auswertung(client, "umsatz-marge", gruppe="kunde", gj=2026,
                                                    sortierung="marge_bestellung_eur")["eintraege"] if z["art"] == "eintrag"]
    assert n == ["Zieg", "Sonn", "Birk"]   # 600, 5000, 6000


def test_abnahme_w02_r02_ohne_ek_recht_keine_marge(client, testnutzer):
    welt(client)
    rechte_setzen(client, "TGF", {"preise.ek_sehen": False})
    als(client, "TGF")
    for g, soll_ in SOLLZEILEN.items():
        a = auswertung(client, "umsatz-marge", gruppe=g, gj=2026)
        assert a["ek_sichtbar"] is False
        for z in [a["summe"], *a["eintraege"]]:
            assert not EK & set(z), (g, EK & set(z))
        assert felder(a["summe"], "auftragseingang", "umsatz_rechnung") == (48000.0, 6000.01)
        # reine EK-Zeile „ohne_kunde“ verschwindet ganz (sie verriete, dass es Eingangsrechnungen gibt)
        assert {_schluessel(z, g) for z in a["eintraege"]} == set(soll_) - {"ohne_kunde"}, g
    for s in ("marge_bestellung_eur", "-marge_rechnung_eur"):
        assert auswertung(client, "umsatz-marge", erwartet=403, sortierung=s)["code"] == "ek_recht_noetig"


def test_abnahme_w02_eigene_auswertung_nur_eigene_anteile(client, testnutzer):
    welt(client)
    als(client, "TVK")
    a = auswertung(client, "umsatz-marge", gj=2026)
    assert [_schluessel(z, "verkaeufer") for z in a["eintraege"]] == ["TVK"]
    for g in ("verkaeufer", "kunde", "konzern", "lieferant", "monat"):
        a = auswertung(client, "umsatz-marge", gruppe=g, gj=2026)
        assert felder(a["summe"], "auftragseingang", "umsatz_rechnung", "ek_rechnung") == (34000.0, 3060.01, 1224.0), g
    assert auswertung(client, "umsatz-marge", erwartet=403, gruppe="team")["details"]["recht"] == "auswertung.alle"
    auswertung(client, "umsatz-marge", erwartet=403, benutzer_id=benutzer("TEA"))


def test_abnahme_w02_befund_bw1_zeilen_ergeben_summe_auf_den_cent_auch_mit_filter(client, testnutzer):
    """Vertrag „Rundung“: Σ Zeilen = summe gilt exakt (60/40 von 100,01 -> 60,01 + 40,00), auch gefiltert und bei eigener Sicht.

    TVK: 60,006 + 3000 = 3060,006 -> 3060,01; TEA: 40,004 + 700 + 1500 = 2240,004 -> 2240,00 (Kunde KA 40,00).
    GJ 2024, zwei Rechnungen zu 100,03 (KA, KB) auf P1: TEA 40,012 + 40,012 = 80,024 -> Zeilen 40,01 + 40,01, Summe 80,02."""
    w = welt(client)
    for nr, f in (("CENT-A", w["ka"]), ("CENT-B", w["kb"])):
        rechnung(client, "ausgang", nr, f["id"], "2024-10-01", 100.03, projekt_id=w["p1"])
    falsch = []

    def pruefen(wer, k, erwartet, **p):
        for g in ("verkaeufer", "kunde", "konzern", "lieferant", "monat"):
            a = auswertung(client, "umsatz-marge", gruppe=g, gj=2026, **p)
            zeilen = round(sum(z["umsatz_rechnung"] for z in a["eintraege"]), 2)
            if a["summe"]["umsatz_rechnung"] != erwartet:
                falsch.append((wer, k, g, "SUMME", a["summe"]["umsatz_rechnung"], "statt", erwartet))
            if zeilen != erwartet:
                falsch.append((wer, k, g, "zeilen", zeilen, "summe", erwartet))

    als(client, "TGF")
    pruefen("GF mit Filter", "TVK", 3060.01, benutzer_id=benutzer("TVK"))
    pruefen("GF mit Filter", "TEA", 2240.0, benutzer_id=benutzer("TEA"))
    a = auswertung(client, "umsatz-marge", gruppe="kunde", gj=2026, benutzer_id=benutzer("TEA"))
    ka = next(z["umsatz_rechnung"] for z in a["eintraege"] if z["kunde"]["id"] == w["ka"]["id"])
    if ka != 40.0:
        falsch.append(("GF mit Filter", "TEA", "Kunde KA", ka, "statt", 40.0))
    a = auswertung(client, "umsatz-marge", gruppe="kunde", gj=2024, benutzer_id=benutzer("TEA"))
    ist = ([z["umsatz_rechnung"] for z in a["eintraege"]], a["summe"]["umsatz_rechnung"])
    assert auswertung(client, "ist-soll", gj=2024, benutzer_id=benutzer("TEA"))["summe"]["umsatz_rechnung"] == 80.02
    if ist != ([40.01, 40.01], 80.02):
        falsch.append(("GF mit Filter", "TEA", "GJ 2024 je Kunde (Zeilen, SUMME)", ist, "statt", ([40.01, 40.01], 80.02)))
    als(client, "TVK")
    pruefen("eigene Sicht", "TVK", 3060.01)
    assert falsch == [], "\n".join(map(str, falsch))


@pytest.mark.parametrize("ebene", ["verkaeufer", "team"])
def test_abnahme_w01_ist_soll_zeilen_ergeben_gesamt_auf_den_cent(client, testnutzer, ebene):
    """Rechnung 100,01 mit Provision 50/50 (je 50,005), TVK und TEA in zwei Teams, sonst nichts: Die Zeilen je Verkäufer bzw. Team
    ergeben zusammen die Rechnung (100,01) und stimmen mit umsatz-marge überein."""
    team(client, "Team Nord", "TVK")
    team(client, "Team Süd", "TEA")
    k = neue_firma(client, "Halbcent Kunde")
    p = projekt_neu(client, "Halbcent Projekt")["id"]
    beteiligen(client, p, [(k["id"], "auftraggeber")], kuerzel="TGF")
    provisionen(client, p, [{"benutzer_id": benutzer("TVK"), "anteil_pct": 50}, {"benutzer_id": benutzer("TEA"), "anteil_pct": 50}])
    rechnung(client, "ausgang", "HALB", k["id"], "2026-10-01", 100.01, projekt_id=p)
    rechnung(client, "ausgang", "HALB-VJ", k["id"], "2025-10-01", 100.01, projekt_id=p)
    als(client, "TGF")
    gesamt = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG)["summe"]
    assert felder(gesamt, "umsatz_rechnung", "vorjahr_umsatz_rechnung") == (100.01, 100.01)
    z = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG, ebene=ebene)["zeilen"]
    um = auswertung(client, "umsatz-marge", gj=2026, gruppe=ebene)["eintraege"]
    ist = {"ist-soll": [x["summe"]["umsatz_rechnung"] for x in z], "vorjahr": [x["summe"]["vorjahr_umsatz_rechnung"] for x in z],
           "umsatz-marge": [x["umsatz_rechnung"] for x in um]}
    assert {n: round(sum(w), 2) for n, w in ist.items()} == {"ist-soll": 100.01, "vorjahr": 100.01, "umsatz-marge": 100.01}, ist
    assert sorted(ist["ist-soll"]) == sorted(ist["umsatz-marge"]), ist


def test_abnahme_w01_w02_export_csv_gleiche_zahlen(client, testnutzer):
    welt(client)
    als(client, "TGF")
    r = client.get(f"{API}/auswertungen/umsatz-marge", params={"gruppe": "kunde", "gj": 2026, "format": "csv"})
    assert r.status_code == 200 and r.content.startswith(b"\xef\xbb\xbf") and r.headers["content-type"].startswith("text/csv")
    assert "auswertung-umsatz-marge-2026.csv" in r.headers["content-disposition"]
    z = {x["kunde.name"]: x for x in csv.DictReader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";")}
    ka = z["Sonnwend Werk Alpha GmbH"]
    assert (float(ka["auftragseingang"].replace(",", ".")), ka["umsatz_rechnung"], ka["marge_bestellung_pct"]) == (18000.0, "3100,01", "27,78")
    r = client.get(f"{API}/auswertungen/ist-soll", params={"gj": 2026, "stichtag": STICHTAG, "format": "csv"})
    z = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
    assert [x["monat"] for x in z] == MONATE and z[1]["umsatz_rechnung"] == "100,01"


# ---------------------------------------------------------------- K-06


def test_abnahme_k06_konzernumsatz_ist_summe_der_gesellschaften(client, testnutzer):
    w = welt(client)
    als(client, "TGF")
    a = auswertung(client, "umsatz-marge", gruppe="konzern", konzern_id=w["konzern"], gj=2026)
    assert [z["konzern"]["id"] for z in a["eintraege"]] == [w["konzern"]] and a["nur_sichtbare_firmen"] is False
    assert felder(a["eintraege"][0], "auftragseingang", "umsatz_rechnung") == (42000.0, 4100.01)
    g = auswertung(client, "umsatz-marge", gruppe="kunde", konzern_id=w["konzern"], gj=2026)
    assert {z["kunde"]["id"]: z["auftragseingang"] for z in g["eintraege"]} == {w["ka"]["id"]: 18000.0, w["kb"]["id"]: 24000.0}
    assert g["summe"]["auftragseingang"] == 42000.0 and g["summe"]["umsatz_rechnung"] == 4100.01
    # Zuordnung ist nicht kopiert: KC kommt dazu -> Konzernumsatz enthält 6000 / 1900 mehr
    als(client, "TID")
    assert client.patch(f"{API}/firmen/{w['kc']['id']}", json={"konzern_id": w["konzern"]}).status_code == 200
    als(client, "TGF")
    a = auswertung(client, "umsatz-marge", gruppe="konzern", konzern_id=w["konzern"], gj=2026)
    assert felder(a["summe"], "auftragseingang", "umsatz_rechnung") == (48000.0, 6000.01)


def test_abnahme_k06_r02_konzernumsatz_nur_sichtbare_gesellschaften(client, testnutzer):
    """Person mit auswertung.alle, ohne firma.lesen_alle, Betreuerin nur von KA: Konzernumsatz = KA, von KB keine Spur."""
    w = welt(client)
    als(client, "TID")
    assert client.patch(f"{API}/firmen/{w['ka']['id']}", json={"betreuer_id": benutzer("TID")}).status_code == 200
    rechte_setzen(client, "TID", {"firma.lesen_alle": False, "auswertung.alle": True})
    als(client, "TID")
    assert client.get(f"{API}/firmen/{w['kb']['id']}").status_code == 404   # Vorbedingung
    for g in ("konzern", "kunde", "verkaeufer", "lieferant", "monat", "team"):
        r = client.get(f"{API}/auswertungen/umsatz-marge", params={"gruppe": g, "konzern_id": w["konzern"], "gj": 2026})
        a = r.json()
        assert felder(a["summe"], "auftragseingang", "umsatz_rechnung") == (18000.0, 3100.01), (g, a["summe"])
        assert a["nur_sichtbare_firmen"] is True
        assert "Birkenhof" not in r.text and "24000" not in r.text and "42000" not in r.text, g
    s = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG)["summe"]
    assert felder(s, "auftragseingang", "umsatz_rechnung", "vorjahr_ist") == (18000.0, 3100.01, 9000.0)
    # Filter auf die verborgene Gesellschaft: leer, kein Hinweis auf ihre Existenz
    a = auswertung(client, "umsatz-marge", gruppe="kunde", kunde_id=w["kb"]["id"], gj=2026)
    assert a["eintraege"] == [] and a["summe"]["auftragseingang"] == 0


def test_abnahme_r02_w02_eigene_bestellung_mit_nicht_sichtbarem_kunden_zaehlt_nicht(client, testnutzer):
    """§15.2 Bedingung 2: Die Bestellung ist für ihre Verkäuferin lesbar, in keiner Auswertung steht aber ihr verborgener Kunde."""
    sichtbar = neue_firma(client, "Sichtbar Kunde", betreuer_id=benutzer("TVK"))
    verborgen = neue_firma(client, "Verborgen Kunde")
    lief = lieferant(client, "Basisfilter Lieferant")
    kz = konzern(client, "Basisfilter Holding", sichtbar, verborgen)
    bestellung(client, sichtbar["id"], lief["id"], vk=1000, kuerzel="TGF", bestelldatum="2026-09-01", verkaeufer_id=benutzer("TVK"))
    b2 = bestellung(client, verborgen["id"], lief["id"], vk=5000, kuerzel="TGF", bestelldatum="2026-09-02", verkaeufer_id=benutzer("TVK"))
    rechte_setzen(client, "TVK", {"firma.lesen_alle": False})
    als(client, "TVK")
    assert client.get(f"{API}/bestellungen/{b2['id']}").status_code == 200   # Vorbedingung: einzeln lesbar
    assert client.get(f"{API}/firmen/{verborgen['id']}").status_code == 404
    for g in ("verkaeufer", "kunde", "konzern", "lieferant", "monat"):
        r = client.get(f"{API}/auswertungen/umsatz-marge", params={"gruppe": g, "gj": 2026, "konzern_id": kz})
        assert r.json()["summe"]["auftragseingang"] == 1000.0 and "Verborgen" not in r.text, g
    assert auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG)["summe"]["ist"] == 1000.0


# ---------------------------------------------------------------- Teams (W-03, R-01)


def test_abnahme_w03_r01_teams_pflegen(client, testnutzer):
    nord = team(client, "Team Nord", "TVK")
    r = client.post(f"{API}/teams", json={"name": "  team nord "})
    assert r.status_code == 409 and fehlercode(r) == "team_vorhanden"
    r = client.delete(f"{API}/teams/{nord}")
    assert r.status_code == 409 and fehlercode(r) == "team_in_verwendung" and r.json()["details"]["benutzer"] == 1
    leer = team(client, "Team Leer")
    assert client.delete(f"{API}/teams/{leer}").status_code == 204
    als(client, "TVK")
    assert [(t["name"], [m["kuerzel"] for m in t["mitglieder"]]) for t in client.get(f"{API}/teams").json()] == [("Team Nord", ["TVK"])]
    assert client.post(f"{API}/teams", json={"name": "X"}).status_code == 403
    assert client.patch(f"{API}/teams/{nord}", json={"name": "X"}).status_code == 403
    assert client.delete(f"{API}/teams/{nord}").status_code == 403

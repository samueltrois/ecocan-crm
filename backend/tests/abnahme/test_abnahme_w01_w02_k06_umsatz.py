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
EK = {"ek_bestellung", "marge_bestellung_eur", "marge_bestellung_pct", "anzahl_ohne_ek", "ek_rechnung", "marge_rechnung_eur", "marge_rechnung_pct",
      "marge_rechnung_anzahl_ohne_ek", "marge_rechnung_anzahl_ohne_umsatz"}   # neun seit §15.14
MARGE_R = ("marge_rechnung_eur", "marge_rechnung_pct", "marge_rechnung_anzahl_ohne_ek", "marge_rechnung_anzahl_ohne_umsatz")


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
         "anzahl_ohne_ek", "ek_rechnung", *MARGE_R)
# Summe: 10000+20000+5000+1000+8000+4000 = 48000; EK 31400; Marge nur über Bestellungen mit EK: 43000 - 31400 = 11600 = 26,98 %
# Rechnungen vollständig: 100,01+1000+2000-500+3000+400 = 6000,01; Eingang 40+1200+250 = 1490
# Rechnungsmarge nur mit Gegenstück (§15.14): Projekt P1 (AR1 100,01 / ER1 40) und Bestellung 10.07. (AR4 3000 / ER2 1200).
#   Umsatz 3100,01 - EK 1240 = 1860,01 = 60,00 %. Ohne EK: AR2, AR3, GS3, AR5 = 4. Ohne Umsatz: ER3 = 1.
SUMME = (48000.0, 6, 6000.01, 31400.0, 11600.0, 26.98, 1, 1490.0, 1860.01, 60.0, 4, 1)
SOLLZEILEN = {
    # TVK: 34000 / 25000 -> 9000 = 26,47 %; Rechnungen 60 % von 100,01 = 60,006 -> 60,01 + 3000; Eingang 24 + 1200;
    #      alles mit Gegenstück: 3060,01 - 1224 = 1836,01 = 60,00 %
    # TEA: 13000, mit EK nur 8000 / 6000 -> 2000 = 25 %; 40,00 + 700 + 2000 - 500; Eingang 16;
    #      mit Gegenstück nur AR1: 40,00 - 16 = 24,00 = 60,00 %; ohne EK AR2, AR3, GS3
    "verkaeufer": {"TVK": (34000.0, 3, 3060.01, 25000.0, 9000.0, 26.47, 0, 1224.0, 1836.01, 60.0, 0, 0),
                   "TEA": (13000.0, 2, 2240.0, 6000.0, 2000.0, 25.0, 1, 16.0, 24.0, 60.0, 3, 0),
                   "partneranteile": (0.0, 0, 300.0, 0.0, 0.0, None, 0, 0.0, 0.0, None, 1, 0),              # AR2
                   "nicht_zugeordnet": (1000.0, 1, 400.0, 400.0, 600.0, 60.0, 0, 250.0, 0.0, None, 1, 1)},  # AR5, ER3
    # ohne_team: AR2 (Partneranteil) und AR5; ER3
    "team": {"Team Nord": (47000.0, 5, 5300.01, 31000.0, 11000.0, 26.19, 1, 1240.0, 1860.01, 60.0, 3, 0),
             "ohne_team": (1000.0, 1, 700.0, 400.0, 600.0, 60.0, 0, 250.0, 0.0, None, 2, 1)},
    # KA: AR1, AR4 gegen ER1, ER2; KB: AR2; KC: AR3, GS3, AR5
    "kunde": {"Sonnwend Werk Alpha GmbH": (18000.0, 2, 3100.01, 13000.0, 5000.0, 27.78, 0, 1240.0, 1860.01, 60.0, 0, 0),
              "Birkenhof Logistik KG": (24000.0, 2, 1000.0, 18000.0, 6000.0, 25.0, 0, 0.0, 0.0, None, 1, 0),
              "Ziegelau Druckerei OG": (6000.0, 2, 1900.0, 400.0, 600.0, 60.0, 1, 0.0, 0.0, None, 3, 0),
              "ohne_kunde": (0.0, 0, 0.0, 0.0, 0.0, None, 0, 250.0, 0.0, None, 0, 1)},
    "konzern": {"Holding Abnahme Morgenrot": (42000.0, 4, 4100.01, 31000.0, 11000.0, 26.19, 0, 1240.0, 1860.01, 60.0, 1, 0),
                "ohne_konzern": (6000.0, 2, 1900.0, 400.0, 600.0, 60.0, 1, 250.0, 0.0, None, 3, 1)},
    # L1: Umsatz AR4 3000 - EK ER1 40 - ER2 1200 = 1760 = 58,67 %. AR1 hat keine Bestellung und steht unter ohne_lieferant:
    # 100,01 ohne EK in der Zeile -> kein Prozentwert (nie 100 %)
    "lieferant": {"Lumenta Leuchten AG": (34000.0, 3, 3000.0, 25000.0, 9000.0, 26.47, 0, 1240.0, 1760.0, 58.67, 0, 0),
                  "Kabelquelle Nord GmbH": (14000.0, 3, 0.0, 6400.0, 2600.0, 28.89, 1, 250.0, 0.0, None, 0, 1),
                  "ohne_lieferant": (0.0, 0, 3000.01, 0.0, 0.0, None, 0, 0.0, 100.01, None, 4, 0)},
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
    assert felder(a["summe"], *WERTE) == SUMME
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
    # August AR1 100,01 - ER1 40; September AR2; Oktober AR4 3000 - ER2 1200, dazu AR3 und ER3 ohne Gegenstück; November GS3, AR5
    leer = (0.0, None, 0, 0)
    assert [felder(z, *MARGE_R) for z in a["eintraege"]] == [
        leer, (60.01, 60.0, 0, 0), (0.0, None, 1, 0), (1800.0, 60.0, 1, 1), (0.0, None, 2, 0)] + [leer] * 7
    # Filter ändern die Prüfung auf Vollständigkeit nicht: ER1 von L1 hat sein Gegenstück AR1 außerhalb des Filters
    assert felder(auswertung(client, "umsatz-marge", gj=2026, lieferant_id=w["l1"]["id"])["summe"], *MARGE_R) == (1760.0, 58.67, 0, 0)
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
        assert felder(a["summe"], *MARGE_R) == (1836.01, 60.0, 0, 0), g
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


def test_abnahme_w01_ist_soll_zeilen_mit_partneranteil_wie_umsatz_marge(client, testnutzer):
    """§15.15: 100,01 zu 33,33 / 33,33 / 33,34 (TVK, TEA, Partner; je rund 33,33 und ein Rest). Der Partneranteil steht nicht in
    ist-soll, zählt beim Verteilen aber mit: gleiche Beträge wie umsatz-marge, Zeilen + Partneranteil = 100,01. Auch als Ist."""
    k, partner = neue_firma(client, "Drittel Kunde"), neue_firma(client, "Drittel Partner")
    p = projekt_neu(client, "Drittel Projekt")["id"]
    beteiligen(client, p, [(k["id"], "auftraggeber")], kuerzel="TGF")
    provisionen(client, p, [{"benutzer_id": benutzer("TVK"), "anteil_pct": 33.33}, {"benutzer_id": benutzer("TEA"), "anteil_pct": 33.33},
                            {"partner_firma_id": partner["id"], "anteil_pct": 33.34}])
    for nr, datum, betrag in (("D1", "2026-10-01", 100.01), ("D2", "2026-10-02", 50.03), ("D0", "2025-10-01", 100.01)):
        rechnung(client, "ausgang", nr, k["id"], datum, betrag, projekt_id=p)
    einstellung(client, "auswertung_ist_basis", "rechnung")
    als(client, "TGF")
    for gj, feld, gesamt in ((2026, "umsatz_rechnung", 150.04), (2025, "vorjahr_umsatz_rechnung", 100.01)):
        z = auswertung(client, "ist-soll", gj=2026, stichtag=STICHTAG, ebene="verkaeufer")["zeilen"]
        ist = {x["benutzer"]["kuerzel"]: x["summe"][feld] for x in z}
        um = {_schluessel(x, "verkaeufer"): x["umsatz_rechnung"] for x in auswertung(client, "umsatz-marge", gj=gj)["eintraege"]}
        assert ist == {n: b for n, b in um.items() if n != "partneranteile"}, gj
        assert round(sum(ist.values()) + um["partneranteile"], 2) == gesamt, gj
        assert ist == {x["benutzer"]["kuerzel"]: x["summe"]["ist" if gj == 2026 else "vorjahr_ist"] for x in z}


# ---------------------------------------------------------------- §15.14 Rechnungsmarge nur mit Gegenstück


@pytest.fixture
def paar(client, testnutzer):
    """Kunde, Lieferant, zwei Projekte und Bestellungen; buchen(art, betrag, datum, projekt/bestellung) und werte(...)."""
    class W:
        k, l = neue_firma(client, "Gegenstück Kunde"), lieferant(client, "Gegenstück Lieferant")
        n = 0

        def projekt(self) -> int:
            self.n += 1
            p = projekt_neu(client, f"Gegenstück Projekt {self.n}")["id"]
            beteiligen(client, p, [(self.k["id"], "auftraggeber")], kuerzel="TGF")
            return p

        def bestellung(self, **p) -> int:
            return bestellung(client, self.k["id"], self.l["id"], vk=1, kuerzel="TGF", bestelldatum="2026-07-01", verkaeufer_id=benutzer("TVK"), **p)["id"]

        def buchen(self, betrag, art="ausgang", datum="2026-09-10", **bezug) -> int:
            self.n += 1
            return rechnung(client, art, f"G{self.n}", (self.k if art == "ausgang" else self.l)["id"], datum, betrag, **bezug)

        def werte(self, **p) -> tuple:
            als(client, "TGF")
            p = p or {"gj": 2026}
            a = auswertung(client, "umsatz-marge", **p)
            for g in ("verkaeufer", "kunde", "lieferant", "monat", "konzern", "team"):   # Σ Zeilen = Summe in jeder Gruppe
                x = auswertung(client, "umsatz-marge", gruppe=g, **p)
                assert felder(x["summe"], *MARGE_R) == felder(a["summe"], *MARGE_R), g
                assert round(sum(z["marge_rechnung_eur"] for z in x["eintraege"]), 2) == a["summe"]["marge_rechnung_eur"], g
                assert all(z["marge_rechnung_pct"] is None for z in x["eintraege"] if z["ek_rechnung"] <= 0), g   # nie 100 %
            return felder(a["summe"], "umsatz_rechnung", "ek_rechnung", *MARGE_R)

    return W()


def test_abnahme_w02_rechnung_ohne_einkauf_ist_keine_marge(paar):
    paar.buchen(25000, projekt_id=paar.projekt())
    assert paar.werte() == (25000.0, 0.0, 0.0, None, 1, 0)


def test_abnahme_w02_gegenstueck_ueber_projekt_oder_bestellung(paar):
    # beide Seiten ohne jeden Bezug
    paar.buchen(100)
    paar.buchen(70, "eingang")
    assert paar.werte() == (100.0, 70.0, 0.0, None, 1, 1)
    # Bezug über bestellung.projekt_id zählt nicht: Ausgang am Projekt, Eingang nur an dessen Bestellung
    p = paar.projekt()
    b = paar.bestellung(projekt_id=p)
    paar.buchen(1000, projekt_id=p)
    paar.buchen(600, "eingang", bestellung_id=b, projekt_id=None)   # ausdrücklich ohne Projekt (sonst übernimmt die API es, §13.11)
    assert paar.werte() == (1100.0, 670.0, 0.0, None, 2, 2)
    # Eingang auch am Projekt: 1000 - 100 = 900 = 90 %; die 600 bleiben ohne Umsatz
    paar.buchen(100, "eingang", projekt_id=p)
    assert paar.werte() == (1100.0, 770.0, 900.0, 90.0, 1, 2)
    # Ausgang an der Bestellung: jetzt zählen auch 200 und 600 -> 1200 - 700 = 500 = 41,67 %
    paar.buchen(200, bestellung_id=b, projekt_id=None)
    assert paar.werte() == (1300.0, 770.0, 500.0, 41.67, 1, 1)
    # Üblicher Weg: Rechnung zur Bestellung ohne Projektangabe übernimmt das Projekt und zählt dort: 1500 - 700 = 800 = 53,33 %
    paar.buchen(300, bestellung_id=paar.bestellung(projekt_id=p))
    assert paar.werte() == (1600.0, 770.0, 800.0, 53.33, 1, 1)


def test_abnahme_w02_gutschrift_allein_ist_kein_gegenstueck(paar):
    p1, p2 = paar.projekt(), paar.projekt()
    paar.buchen(1000, projekt_id=p1)
    paar.buchen(-50, "eingang", projekt_id=p1)
    assert paar.werte() == (1000.0, -50.0, 0.0, None, 1, 1)
    paar.buchen(500, "eingang", projekt_id=p2)
    paar.buchen(-500, projekt_id=p2)
    assert paar.werte() == (500.0, 450.0, 0.0, None, 2, 2)
    # mit echtem Einkauf in p1 mindern Gutschriften beide Seiten: 1000 - 200 - (450 - 50) = 400 von 800 = 50 %
    paar.buchen(450, "eingang", projekt_id=p1)
    paar.buchen(-200, projekt_id=p1)
    assert paar.werte() == (300.0, 900.0, 400.0, 50.0, 1, 1)


def test_abnahme_w02_kein_prozentwert_bei_umsatz_oder_ek_bis_null(paar):
    p = paar.projekt()
    for b, art in ((100, "ausgang"), (-300, "ausgang"), (50, "eingang")):
        paar.buchen(b, art, projekt_id=p)
    assert paar.werte() == (-200.0, 50.0, -250.0, None, 0, 0)   # Umsatz mit Gegenstück -200
    paar.buchen(1200, projekt_id=p)
    paar.buchen(-80, "eingang", projekt_id=p)
    assert paar.werte() == (1000.0, -30.0, 1030.0, None, 0, 0)   # EK -30


def test_abnahme_w02_paar_ueber_zwei_monate_und_ueber_das_geschaeftsjahr(client, paar):
    p, q = paar.projekt(), paar.projekt()
    paar.buchen(600, "eingang", "2026-10-20", projekt_id=p)
    paar.buchen(1000, datum="2026-11-05", projekt_id=p)
    assert paar.werte() == (1000.0, 600.0, 400.0, 40.0, 0, 0)
    assert paar.werte(von="2026-10-01", bis="2026-10-31") == (0.0, 600.0, 0.0, None, 0, 1)
    assert paar.werte(von="2026-11-01", bis="2026-11-30") == (1000.0, 0.0, 0.0, None, 1, 0)
    # gruppe=monat prüft gegen den ganzen Zeitraum: Teile des Paares stehen in ihren Monaten
    z = {x["monat"]: felder(x, *MARGE_R) for x in auswertung(client, "umsatz-marge", gruppe="monat", gj=2026)["eintraege"]}
    assert z["2026-10"] == (-600.0, None, 0, 0) and z["2026-11"] == (1000.0, None, 0, 0)
    # über den 30.6. hinweg: in keinem der beiden Geschäftsjahre, erst im gemeinsamen Zeitraum
    paar.buchen(300, "eingang", "2025-06-30", projekt_id=q)
    paar.buchen(500, datum="2025-07-01", projekt_id=q)
    assert paar.werte(gj=2024) == (0.0, 300.0, 0.0, None, 0, 1) and paar.werte(gj=2025) == (500.0, 0.0, 0.0, None, 1, 0)
    assert paar.werte(von="2025-06-30", bis="2025-07-01") == (500.0, 300.0, 200.0, 40.0, 0, 0)


def test_abnahme_w02_rechnungsmarge_auf_den_cent_bei_provision(client, paar):
    """100,01 und Eingang 50,01 je 50/50: Umsatz 50,005, EK 25,005 je Person; Σ Zeilen = 50,00 (Prüfung in werte)."""
    p = paar.projekt()
    provisionen(client, p, [{"benutzer_id": benutzer("TVK"), "anteil_pct": 50}, {"benutzer_id": benutzer("TEA"), "anteil_pct": 50}])
    paar.buchen(100.01, projekt_id=p)
    paar.buchen(50.01, "eingang", projekt_id=p)
    assert paar.werte() == (100.01, 50.01, 50.0, 50.0, 0, 0)   # 50,00 / 100,01 = 49,995 %
    r = client.get(f"{API}/auswertungen/umsatz-marge", params={"gruppe": "lieferant", "gj": 2026, "format": "csv"})
    z = {x["lieferant.name"]: x for x in csv.DictReader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";")}
    assert z[""]["marge_rechnung_pct"] == "" and z[""]["marge_rechnung_eur"] == "100,01"   # ohne_lieferant: leere Zelle statt 100


def test_abnahme_r02_w02_verborgenes_gegenstueck_verraet_nichts(client, testnutzer):
    """Prüferin TID: auswertung.alle und EK-Recht, ohne firma.lesen_alle; Betreuerin von Kunde E und Lieferant M.
    1. Eingang vom verborgenen Lieferanten L zur Bestellung von E: AR an E steht da wie ohne Einkauf.
    2. Ausgang an den verborgenen Kunden F im sichtbaren Projekt ohne Auftraggeber: ER von M steht da wie ohne Umsatz.
    Maßstab: dieselbe Antwort wie nach dem Löschen der verborgenen Rechnung."""
    tid = benutzer("TID")
    e, m = neue_firma(client, "Paar Kunde E", betreuer_id=tid), neue_firma(client, "Paar Lieferant M", betreuer_id=tid, typen=["lieferant"])
    f, l = neue_firma(client, "Paar Verborgen F"), lieferant(client, "Paar Verborgen L")
    b = bestellung(client, e["id"], l["id"], vk=9000, kuerzel="TGF", bestelldatum="2026-09-01", verkaeufer_id=benutzer("TVK"))["id"]
    p = projekt_neu(client, "Paar Projekt", kuerzel="TGF", verantwortlich="TID")["id"]
    rechnung(client, "ausgang", "PA1", e["id"], "2026-09-05", 8000, bestellung_id=b)
    v1 = rechnung(client, "eingang", "PE1", l["id"], "2026-09-06", 5123.45, bestellung_id=b)
    rechnung(client, "eingang", "PE2", m["id"], "2026-09-07", 700, projekt_id=p)
    v2 = rechnung(client, "ausgang", "PA2", f["id"], "2026-09-08", 1234.56, projekt_id=p)
    als(client, "TGF")   # volle Sicht: 9234,56 - 5823,45 = 3411,11 = 36,94 %
    assert felder(auswertung(client, "umsatz-marge", gj=2026)["summe"], "umsatz_rechnung", "ek_rechnung", *MARGE_R) == (
        9234.56, 5823.45, 3411.11, 36.94, 0, 0)
    rechte_setzen(client, "TID", {"firma.lesen_alle": False, "auswertung.alle": True})
    als(client, "TID")
    for x in (f, l):
        assert client.get(f"{API}/firmen/{x['id']}").status_code == 404   # Vorbedingungen
    for x in (e, m):
        assert client.get(f"{API}/firmen/{x['id']}").status_code == 200

    gruppen = ("verkaeufer", "team", "kunde", "konzern", "lieferant", "monat")

    def antworten() -> dict:
        return {g: auswertung(client, "umsatz-marge", gruppe=g, gj=2026) for g in gruppen}

    vor = antworten()
    for g, a in vor.items():
        assert felder(a["summe"], "umsatz_rechnung", "ek_rechnung", *MARGE_R) == (8000.0, 700.0, 0.0, None, 1, 1), (g, a["summe"])
        roh = str(a)
        assert not [w for w in ("5123.45", "2876.55", "1234.56", "534.56", "3411.11", "Verborgen F") if w in roh], g
    # Filter auf die verborgene Seite verrät ebenfalls nichts
    assert auswertung(client, "umsatz-marge", gj=2026, kunde_id=f["id"])["summe"]["marge_rechnung_anzahl_ohne_ek"] == 0
    s = auswertung(client, "umsatz-marge", gj=2026, lieferant_id=l["id"])["summe"]
    assert felder(s, "ek_rechnung", *MARGE_R) == (0.0, 0.0, None, 1, 0)   # AR an E zur Bestellung bei L, sonst nichts
    sql("DELETE FROM rechnung WHERE id IN (:a, :b)", a=v1, b=v2)
    assert antworten() == vor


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

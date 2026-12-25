"""Abnahme W-03, W-04 und Sichtbarkeitsfilter der Ampel (P-09, R-02) mit von Hand gerechneten Zahlen.

W-03: Forecast je Monat, Verkäufer, Team, gesamt; Pipeline-Dashboard.
W-04: Auswertung der Lead-Quellen und der Verlustgründe.
P-09: Pipeline-Ampel je Verkäufer: Anzahl, Volumen, rot ab einstellbarer Zahl überfälliger Wiedervorlagen.
"""

import csv
import io
from datetime import date

from sqlalchemy import text

from app.db import neue_sitzung
from tests.abnahme._auswertung_basis import auswertung, felder, rechnung, sql, team
from tests.abnahme._basis import API, als, benutzer, neue_firma, projekt_neu, rechte_setzen, tag
from tests.abnahme._bestellung_basis import beteiligen, bestellung, lieferant, lieferung

STICHTAG = "2026-11-15"
PLAN = ("anzahl", "budget", "gewichteter_umsatz", "erwartete_marge", "erwartete_marge_gewichtet")


def _projekt(client, name, verk, phase, budget, prozent, marge, monat, wv="2027-01-10", **weitere) -> int:
    return projekt_neu(client, name, verantwortlich=verk, phase=phase, budgetpreis=budget, wahrscheinlichkeit_pct=prozent, marge_pct=marge,
                       vergabemonat=monat and f"{monat}-01", wiedervorlage_am=wv, **weitere)["id"]


def _forecast_welt(client) -> None:
    """          Budget   W%   Marge%  gewichtet  Marge   Marge gew.  Monat
    F1 TVK  100000   50    20      50000     20000   10000      11/2026  Anfrage, Wiedervorlage überfällig
    F2 TEA   40000   25    10      10000      4000    1000      12/2026  Angebot
    F3 TVK   10000   10    30       1000      3000     300      09/2026  Verhandlung (Vergabemonat vorbei), WV überfällig
    F4 TVK  200000    5    15      10000     30000    1500      12/2027  Lichtplanung
    F5 TEA    7000  100     –       7000         0       0      –        Anfrage
    F6 TVK   60000  100    25      60000     15000   15000      12/2026  Auftrag (nur umfang=offen)
    F7 verloren, zählt nie."""
    _projekt(client, "F1", "TVK", "anfrage", 100000, 50, 20, "2026-11", wv="2026-11-01")
    _projekt(client, "F2", "TEA", "angebot", 40000, 25, 10, "2026-12")
    _projekt(client, "F3", "TVK", "verhandlung", 10000, 10, 30, "2026-09", wv="2026-11-14")
    _projekt(client, "F4", "TVK", "lichtplanung", 200000, 5, 15, "2027-12", wv=STICHTAG)   # heute fällig ist nicht überfällig
    _projekt(client, "F5", "TEA", "anfrage", 7000, 100, None, None)
    _projekt(client, "F6", "TVK", "auftrag", 60000, 100, 25, "2026-12")
    f7 = _projekt(client, "F7", "TVK", "anfrage", 888888, 90, 50, "2026-12", wv="2026-11-01")
    r = client.patch(f"{API}/projekte/{f7}", json={"phase": "verloren", "verlustgrund": "preis"})
    assert r.status_code == 200, r.text


F1, F2, F3 = (1, 100000.0, 50000.0, 20000.0, 10000.0), (1, 40000.0, 10000.0, 4000.0, 1000.0), (1, 10000.0, 1000.0, 3000.0, 300.0)
F4, F5 = (1, 200000.0, 10000.0, 30000.0, 1500.0), (1, 7000.0, 7000.0, 0.0, 0.0)
PIPELINE = (5, 357000.0, 78000.0, 57000.0, 12800.0)    # Σ F1..F5; je Projekt gewichtet (nicht Σ Budget × Durchschnitt)
OFFEN = (6, 417000.0, 138000.0, 72000.0, 27800.0)      # dazu F6
NULL = (0, 0.0, 0.0, 0.0, 0.0)


def test_abnahme_w03_forecast_je_monat(client, testnutzer):
    _forecast_welt(client)
    als(client, "TGF")
    a = auswertung(client, "forecast", stichtag=STICHTAG)
    assert (a["gruppe"], a["umfang"], a["von"], a["bis"]) == ("monat", "pipeline", "2026-11", "2027-10")
    assert felder(a["summe"], *PLAN) == PIPELINE
    monate = {z["monat"]: felder(z, *PLAN) for z in a["zeilen"] if z["art"] == "eintrag"}
    assert list(monate) == ["2026-11", "2026-12"] + [f"2027-{m:02d}" for m in range(1, 11)]
    assert monate.pop("2026-11") == F1 and monate.pop("2026-12") == F2 and set(monate.values()) == {NULL}
    assert {z["art"]: felder(z, *PLAN) for z in a["zeilen"] if z["art"] != "eintrag"} == {"ueberfaellig": F3, "spaeter": F4, "ohne_monat": F5}
    # umfang=offen nimmt Auftrag/Lieferung dazu: Dezember 40000 + 60000, gewichtet 10000 + 60000
    a = auswertung(client, "forecast", stichtag=STICHTAG, umfang="offen")
    assert felder(a["summe"], *PLAN) == OFFEN
    assert next(felder(z, *PLAN) for z in a["zeilen"] if z.get("monat") == "2026-12") == (2, 100000.0, 70000.0, 19000.0, 16000.0)


def test_abnahme_w03_forecast_je_verkaeufer_team_gesamt(client, testnutzer):
    team(client, "Team Nord", "TVK")
    _forecast_welt(client)
    als(client, "TGF")
    tvk, tea = (3, 310000.0, 61000.0, 53000.0, 11800.0), (2, 47000.0, 17000.0, 4000.0, 1000.0)   # F1+F3+F4, F2+F5
    a = auswertung(client, "forecast", gruppe="verkaeufer", stichtag=STICHTAG)
    assert {z["verkaeufer"]["kuerzel"]: felder(z, *PLAN) for z in a["zeilen"]} == {"TVK": tvk, "TEA": tea}
    a = auswertung(client, "forecast", gruppe="team", stichtag=STICHTAG)
    assert [(z["art"], z.get("team", {}).get("name"), felder(z, *PLAN)) for z in a["zeilen"]] == [
        ("eintrag", "Team Nord", tvk), ("ohne_team", None, tea)]
    a = auswertung(client, "forecast", gruppe="gesamt", stichtag=STICHTAG)
    assert [felder(z, *PLAN) for z in a["zeilen"]] == [PIPELINE] and felder(a["summe"], *PLAN) == PIPELINE
    # Zeitraum nach Vergabemonat
    a = auswertung(client, "forecast", gruppe="verkaeufer", von="2026-11", bis="2026-12", stichtag=STICHTAG)
    assert {z["verkaeufer"]["kuerzel"]: felder(z, *PLAN) for z in a["zeilen"]} == {"TVK": F1, "TEA": F2}
    # Verkauf (nur auswertung.eigene): eigene Projekte, kein Team, keine fremde Person
    als(client, "TVK")
    for g in ("monat", "verkaeufer", "gesamt"):
        a = auswertung(client, "forecast", gruppe=g, stichtag=STICHTAG)
        assert felder(a["summe"], *PLAN) == tvk and a["nur_eigene"] is True
    auswertung(client, "forecast", erwartet=403, gruppe="team")
    auswertung(client, "forecast", erwartet=403, benutzer_id=benutzer("TEA"))
    # Datei: Dezimalkomma, gleiche Werte
    als(client, "TGF")
    r = client.get(f"{API}/auswertungen/forecast", params={"gruppe": "verkaeufer", "stichtag": STICHTAG, "format": "csv"})
    z = {x["verkaeufer.kuerzel"]: x for x in csv.DictReader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";")}
    assert float(z["TVK"]["gewichteter_umsatz"].replace(",", ".")) == 61000.0


def test_abnahme_w03_pipeline_dashboard_je_phase(client, testnutzer):
    _forecast_welt(client)
    als(client, "TGF")
    a = auswertung(client, "pipeline", stichtag=STICHTAG)
    ph = {p["phase"]["code"]: p for p in a["phasen"]}
    assert list(ph) == ["anfrage", "lichtplanung", "angebot", "verhandlung", "auftrag", "lieferung"]   # Reihenfolge P-03, auch leere
    assert [ph[p]["ist_pipeline"] for p in ph] == [True] * 4 + [False] * 2
    assert felder(ph["anfrage"], *PLAN) == (2, 107000.0, 57000.0, 20000.0, 10000.0)   # F1 + F5
    assert felder(ph["lichtplanung"], *PLAN) == F4 and felder(ph["angebot"], *PLAN) == F2 and felder(ph["verhandlung"], *PLAN) == F3
    assert felder(ph["lieferung"], *PLAN) == NULL
    assert felder(a["summe_pipeline"], *PLAN) == PIPELINE and felder(a["summe_offen"], *PLAN) == OFFEN
    # überfällig am 15.11.: F1 (1.11.) und F3 (14.11.); F4 ist am 15.11. fällig, noch nicht überfällig; verlorenes F7 nie
    assert {p: ph[p]["anzahl_ueberfaellig"] for p in ph if ph[p]["anzahl_ueberfaellig"]} == {"anfrage": 1, "verhandlung": 1}
    assert a["summe_pipeline"]["anzahl_ueberfaellig"] == a["summe_offen"]["anzahl_ueberfaellig"] == 2


def test_abnahme_w03_zeilen_ergeben_summe_auf_den_cent(client, testnutzer):
    """Halbe Cent: Budget 100,01 × 50 % = 50,005 je Projekt. In Forecast (alle Gruppen) und Pipeline gilt Σ Zeilen = summe, und
    alle Sichten nennen dieselbe Summe."""
    team(client, "Team Nord", "TVK")
    for i, (verk, phase, monat) in enumerate([("TVK", "anfrage", "2026-11"), ("TEA", "angebot", "2026-12"), ("TVK", "verhandlung", "2027-01"),
                                              ("TEA", "lichtplanung", None), ("TVK", "auftrag", "2026-09")]):
        _projekt(client, f"H{i}", verk, phase, 100.01, 50, 50, monat)
    als(client, "TGF")
    falsch, summen = [], {}

    def pruefen(ort, umfang, zeilen, summe):
        for feld in PLAN:
            if round(sum(z[feld] for z in zeilen), 2) != summe[feld]:
                falsch.append((ort, umfang, feld, [z[feld] for z in zeilen], "summe", summe[feld]))
        summen.setdefault(umfang, set()).add(felder(summe, *PLAN))

    for umfang in ("pipeline", "offen"):
        for g in ("monat", "verkaeufer", "team", "gesamt"):
            a = auswertung(client, "forecast", gruppe=g, umfang=umfang, stichtag=STICHTAG)
            pruefen(f"forecast {g}", umfang, a["zeilen"], a["summe"])
    a = auswertung(client, "pipeline", stichtag=STICHTAG)
    pruefen("pipeline", "pipeline", [p for p in a["phasen"] if p["ist_pipeline"]], a["summe_pipeline"])
    pruefen("pipeline", "offen", a["phasen"], a["summe_offen"])
    assert falsch == [], "\n".join(map(str, falsch))
    assert {u: len(x) for u, x in summen.items()} == {"pipeline": 1, "offen": 1}, summen


# ---------------------------------------------------------------- P-09 / R-02


def test_abnahme_p09_r02_ampel_zaehlt_nur_sichtbare_projekte(client, testnutzer):
    """TEA hat drei überfällige Projekte bei der fremden Firma F und eines bei E. Die Prüferin (TID, Betreuerin von E,
    auswertung.alle ohne firma.lesen_alle) darf aus Anzahl, Volumen und „rot“ nichts über F erfahren."""
    e = neue_firma(client, "Ampel Eigen E", betreuer_id=benutzer("TID"))
    f = neue_firma(client, "Ampel Fremd F")
    nord = team(client, "Team Nord", "TEA")
    for i, (firma, budget) in enumerate([(f, 1000), (f, 20000), (f, 300000), (e, 4000000)]):
        p = projekt_neu(client, f"Ampel {i}", kuerzel="TGF", verantwortlich="TEA", budgetpreis=budget, wahrscheinlichkeit_pct=50, wiedervorlage_am=tag(-1))
        beteiligen(client, p["id"], [(firma["id"], "auftraggeber")], kuerzel="TGF")

    def ampel(**p) -> dict:
        a = auswertung(client, "pipeline-ampel", **p)
        assert a["schwelle_rot"] == 3
        return {z["benutzer"]["kuerzel"]: z for z in a["verkaeufer"]}

    wert = ("anzahl_pipeline", "volumen_pipeline", "volumen_pipeline_gewichtet", "anzahl_offen", "volumen", "volumen_gewichtet", "anzahl_ueberfaellig", "rot")
    als(client, "TGF")
    alle = ampel()
    assert felder(alle["TEA"], *wert) == (4, 4321000.0, 2160500.0, 4, 4321000.0, 2160500.0, 4, True)
    # mit voller Sicht gleich der Sicht v_pipeline_ampel
    with neue_sitzung() as s:
        sicht = {z["kuerzel"]: z for z in s.execute(text("SELECT * FROM v_pipeline_ampel")).mappings()}
    assert set(sicht) == set(alle)
    for k, z in alle.items():
        assert [float(x) for x in felder(z, *wert)] == [float(x or 0) for x in felder(sicht[k], *wert)], k
    rechte_setzen(client, "TID", {"firma.lesen_alle": False, "auswertung.alle": True})
    als(client, "TID")
    assert client.get(f"{API}/firmen/{f['id']}").status_code == 404 and client.get(f"{API}/firmen/{e['id']}").status_code == 200
    for p in ({}, {"team_id": nord}, {"benutzer": benutzer("TEA")}):
        assert felder(ampel(**p)["TEA"], *wert) == (1, 4000000.0, 2000000.0, 1, 4000000.0, 2000000.0, 1, False), p
    assert set(ampel(team_id=nord)) == {"TEA"}
    # gleiche Regel in Forecast und Pipeline
    assert auswertung(client, "forecast", gruppe="gesamt")["summe"]["budget"] == 4000000.0
    assert auswertung(client, "pipeline")["summe_offen"]["anzahl_ueberfaellig"] == 1
    als(client, "TVK")   # nur auswertung.eigene
    assert set(ampel()) == {"TVK"}
    assert auswertung(client, "pipeline-ampel", erwartet=403, team_id=nord)["details"]["recht"] == "auswertung.alle"


# ---------------------------------------------------------------- W-04


def test_abnahme_w04_lead_quellen(client, testnutzer):
    """Messe: 3 Leads (umgewandelt, verworfen, neu), 1 neue Firma, Projekte 2 gewonnen / 1 verloren / 1 offen -> Quote 2/3 = 66,67 %.
    Teillieferung: Bestellung 3000 am Messe-Projekt, davon 1000 an das Projekt der Quelle Planer -> 2000 und 1000."""
    k = neue_firma(client, "Quelle Kunde", lead_quelle="messe")
    l = lieferant(client, "Quelle Lieferant")

    def lead(quelle, status, eingang=None):
        als(client, "TGF")
        r = client.post(f"{API}/leads", json={"quelle": quelle, "firmenname": f"Lead {quelle} {status}"})
        assert r.status_code == 201, r.text
        sql("UPDATE lead SET status = :s, eingang_am = coalesce(CAST(:e AS timestamptz), eingang_am) WHERE id = :i", s=status, e=eingang, i=r.json()["id"])

    for st in ("umgewandelt", "verworfen", "neu"):
        lead("messe", st)
    lead("website", "in_bearbeitung")
    lead("website", "neu", eingang="2020-01-01 10:00+01")   # außerhalb des Zeitraums
    p = {}
    for name, quelle, phase in (("m1", "messe", "auftrag"), ("m2", "messe", "abgeschlossen"), ("m3", "messe", "verloren"), ("m4", "messe", "angebot"),
                                ("pl", "planer", "anfrage"), ("ohne", None, "anfrage")):
        p[name] = projekt_neu(client, name, lead_quelle=quelle)["id"]
        beteiligen(client, p[name], [(k["id"], "auftraggeber")])
        if phase != "anfrage":
            r = client.patch(f"{API}/projekte/{p[name]}", json={"phase": phase} | ({"verlustgrund": "preis"} if phase == "verloren" else {}))
            assert r.status_code == 200, r.text
    alt = projekt_neu(client, "alt", lead_quelle="messe")["id"]
    sql("UPDATE projekt SET erstellt_am = '2020-01-01' WHERE id = :i", i=alt)
    b = bestellung(client, k["id"], l["id"], vk=3000, kuerzel="TGF", bestelldatum=tag(-2), projekt_id=p["m1"], verkaeufer_id=benutzer("TVK"))
    lieferung(client, b["id"], tag(-1), projekt_id=p["pl"], vk_netto=1000)
    bestellung(client, k["id"], l["id"], vk=70000, kuerzel="TGF", bestelldatum=tag(-2), verkaeufer_id=benutzer("TVK"))   # ohne Projekt: keine Quelle
    rechnung(client, "ausgang", "Q1", k["id"], tag(-2), 1200, projekt_id=p["m1"])
    rechnung(client, "ausgang", "Q2", k["id"], tag(-1), -200, projekt_id=p["m1"])
    als(client, "TGF")
    a = auswertung(client, "lead-quellen", von=tag(-5), bis=tag(0))
    z = {x["quelle"]["code"] if x["art"] == "eintrag" else x["art"]: x for x in a["zeilen"]}
    assert set(z) == {"messe", "website", "planer", "telefonakquise", "partner", "kundentipp", "ohne_quelle"} and a["zeilen"][-1]["art"] == "ohne_quelle"
    n = ("leads", "leads_umgewandelt", "leads_verworfen", "leads_offen", "firmen_neu", "projekte_neu", "projekte_gewonnen", "projekte_verloren",
         "projekte_offen", "gewinnquote_pct", "auftragseingang", "umsatz_rechnung")
    assert felder(z["messe"], *n) == (3, 1, 1, 1, 1, 4, 2, 1, 1, 66.67, 2000.0, 1000.0)
    assert felder(z["website"], *n) == (1, 0, 0, 1, 0, 0, 0, 0, 0, None, 0.0, 0.0)
    assert felder(z["planer"], *n) == (0, 0, 0, 0, 0, 1, 0, 0, 1, None, 1000.0, 0.0)
    assert felder(z["ohne_quelle"], "leads", "firmen_neu", "projekte_neu") == (0, 1, 1)   # Lieferant ohne Quelle, Projekt „ohne“
    for feld in n:
        if feld != "gewinnquote_pct":
            assert a["summe"][feld] == sum(x[feld] for x in a["zeilen"]), feld
    assert a["summe"]["gewinnquote_pct"] == 66.67
    als(client, "TVK")
    auswertung(client, "lead-quellen", erwartet=403)


def test_abnahme_w04_verlustgruende(client, testnutzer):
    """Drei Verluste im November 2026 (180000 Budget): zweimal Preis (66,67 %), einmal Technik (33,33 %); einer im Oktober zählt nicht."""
    for c, n in (("lichtblick_x", "Mitbewerber Quarz"), ("lampenhof_y", "Mitbewerber Onyx")):
        sql("INSERT INTO auswahlwert (liste, code, bezeichnung) VALUES ('mitbewerber', :c, :n)", c=c, n=n)
    for name, verk, grund, mit, budget, preis, seit in (
            ("V1", "TVK", "preis", "lichtblick_x", 100000, 90000, "2026-11-01"), ("V2", "TEA", "preis", "lichtblick_x", 50000, None, "2026-11-30"),
            ("V3", "TVK", "technik", None, 30000, 20000, "2026-11-10"), ("V4", "TVK", "preis", "lampenhof_y", 999, 999, "2026-10-31")):
        pid = projekt_neu(client, name, verantwortlich=verk, budgetpreis=budget)["id"]
        r = client.patch(f"{API}/projekte/{pid}", json={"phase": "verloren", "verlustgrund": grund, "mitbewerber": mit, "vergabepreis": preis})
        assert r.status_code == 200, r.text
        assert r.json()["phase_seit"] == date.today().isoformat()
        sql("UPDATE projekt SET phase_seit = CAST(:d AS date) WHERE id = :i", d=seit, i=pid)
    als(client, "TGF")
    a = auswertung(client, "verlustgruende", von="2026-11-01", bis="2026-11-30")
    n = ("anzahl", "budget", "vergabepreis_summe", "anzahl_mit_vergabepreis")
    assert felder(a["summe"], *n) == (3, 180000.0, 110000.0, 2)
    assert [(z["grund"]["code"], *felder(z, *n), z["anteil_pct"]) for z in a["je_grund"]] == [
        ("preis", 2, 150000.0, 90000.0, 1, 66.67), ("technik", 1, 30000.0, 20000.0, 1, 33.33)]
    assert [(z["art"], z.get("mitbewerber", {}).get("bezeichnung"), *felder(z, *n)) for z in a["je_mitbewerber"]] == [
        ("eintrag", "Mitbewerber Quarz", 2, 150000.0, 90000.0, 1), ("unbekannt", None, 1, 30000.0, 20000.0, 1)]
    a = auswertung(client, "verlustgruende", von="2026-11-01", bis="2026-11-30", benutzer_id=benutzer("TVK"))
    assert felder(a["summe"], "anzahl", "budget") == (2, 130000.0)
    assert auswertung(client, "verlustgruende", gj=2026)["summe"]["anzahl"] == 4   # ganzes Geschäftsjahr
    als(client, "TVK")
    auswertung(client, "verlustgruende", erwartet=403)

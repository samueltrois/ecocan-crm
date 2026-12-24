"""Abnahme W-05: Automatischer Monatsbericht per E-Mail an Geschäftsführung und Verkaufsleitung, mit KI-Hinweisen zu
Auffälligkeiten. Dazu R-02 (EK-Recht, volle Sicht) nach §15.8.

NUR TESTMODUS: Mail über MAIL_ADAPTER=test (gemerkt, nicht versendet), KI über KI_ADAPTER=test (feste Regeln). Ein echter
Mailserver und ein echter KI-Dienst sind hier nicht nachgewiesen.
"""

import json
from datetime import date

import pytest

from app.integrationen.ki.test import BERICHT_EINGABEN, TestAdapter
from app.integrationen.mailversand import TestVersand
from app.worker.jobs import jobs_registrieren, monatsbericht_erstellen
from tests.abnahme._angebot_basis import gesendet, gesendet_leeren
from tests.abnahme._auswertung_basis import konzern, rechnung, soll, sql
from tests.abnahme._basis import API, als, benutzer, fehlercode, projekt_neu
from tests.abnahme._bestellung_basis import bestellung, kunde, lieferant
from tests.hilfen import als_admin

EK = {"ek_bestellung", "marge_bestellung_eur", "marge_bestellung_pct", "anzahl_ohne_ek", "ek_rechnung", "marge_rechnung_eur", "marge_rechnung_pct"}
ERSTER_DEZEMBER = date(2026, 12, 1)   # der Job läuft am 1. und berichtet über den Vormonat November 2026
MAIL = {"TGF": "gf.test@ecocan.example", "TID": "innendienst.test@ecocan.example"}
# EK 9123,45 und 1111,11 bei VK 10000 -> Marge 876,55 (8,77 %); Eingang 1111,11 bei Rechnungen 2000 -> 888,89
EK_WERTE = ("9123.45", "9123,45", "9.123,45", "876.55", "876,55", "8.77", "8,77", "1111.11", "1111,11", "1.111,11", "888.89", "888,89")


def _rechte(client, kuerzel: str, **abw: bool) -> None:
    als_admin(client)
    r = client.put(f"{API}/benutzer/{benutzer(kuerzel)}/rechte",
                   json={"abweichungen": [{"recht_code": k.replace("__", "."), "erlaubt": v} for k, v in abw.items()]})
    assert r.status_code == 200, r.text


@pytest.fixture
def november(client, testnutzer):
    """November 2026: AE 12000 (10000 mit EK 9123,45, 2000 ohne EK), Soll 40000, Vorjahr 5000; TVK mit drei überfälligen
    Projekten, ein Verlust (Preis), ein offener Lead (Telefonakquise). Empfänger-Rechte: TGF voll, TID als „Verkaufsleitung“
    ohne EK, TVK ohne auswertung.alle, TEA ohne firma.lesen_alle."""
    ka, kb = kunde(client, "Sonnwend Werk Alpha GmbH"), kunde(client, "Birkenhof Logistik KG")
    lief = lieferant(client, "Lumenta Leuchten AG")
    konzern(client, "Holding Abnahme Morgenrot", ka, kb)
    tvk = benutzer("TVK")
    bestellung(client, ka["id"], lief["id"], vk=10000, ek_netto=9123.45, kuerzel="TGF", bestelldatum="2026-11-05", verkaeufer_id=tvk)
    bestellung(client, kb["id"], lief["id"], vk=2000, kuerzel="TGF", bestelldatum="2026-11-30", verkaeufer_id=tvk)
    bestellung(client, ka["id"], lief["id"], vk=77777, kuerzel="TGF", bestelldatum="2026-12-01", verkaeufer_id=tvk)   # schon Dezember
    bestellung(client, ka["id"], lief["id"], vk=5000, kuerzel="TGF", bestelldatum="2025-11-10", verkaeufer_id=tvk)
    rechnung(client, "ausgang", "N1", ka["id"], "2026-11-06", 2000)
    rechnung(client, "eingang", "N2", lief["id"], "2026-11-07", 1111.11)
    soll(client, 2026, {"2026-11": 40000})
    for i in range(3):
        projekt_neu(client, f"Halle Geheimname {i}", budgetpreis=10000, wahrscheinlichkeit_pct=50, marge_pct=20, vergabemonat="2027-01-01",
                    wiedervorlage_am="2026-11-20")
    sql("INSERT INTO auswahlwert (liste, code, bezeichnung) VALUES ('mitbewerber', 'quarz', 'Mitbewerber Quarz')")
    v = projekt_neu(client, "Verlorenes Projekt", budgetpreis=3000)["id"]
    r = client.patch(f"{API}/projekte/{v}", json={"phase": "verloren", "verlustgrund": "preis", "mitbewerber": "quarz"})
    assert r.status_code == 200, r.text
    sql("UPDATE projekt SET phase_seit = '2026-11-12' WHERE id = :i", i=v)
    r = client.post(f"{API}/leads", json={"quelle": "telefonakquise", "firmenname": "Lead Geheimfirma"})
    assert r.status_code == 201, r.text
    sql("UPDATE lead SET eingang_am = '2026-11-15 10:00+01' WHERE id = :i", i=r.json()["id"])
    _rechte(client, "TID", bericht__empfangen=True, auswertung__alle=True, preise__ek_sehen=False)
    _rechte(client, "TVK", bericht__empfangen=True)
    _rechte(client, "TEA", bericht__empfangen=True, auswertung__alle=True, firma__lesen_alle=False)
    gesendet_leeren()
    BERICHT_EINGABEN.clear()


def _bericht(client, kuerzel="TGF") -> dict:
    als(client, kuerzel)
    liste = client.get(f"{API}/berichte")
    assert liste.status_code == 200, liste.text
    r = client.get(f"{API}/berichte/{liste.json()['eintraege'][0]['id']}")
    assert r.status_code == 200, r.text
    return r.json()


def _mails(kuerzel: str) -> list:
    return [m for m in gesendet() if m.an == MAIL[kuerzel]]


def _status(b: dict) -> dict:
    return {e["benutzer"]["kuerzel"]: (e["status"], e["grund"]) for e in b["empfaenger"]}


def test_abnahme_w05_laeuft_automatisch_am_monatsersten(client, testnutzer):
    """„Automatisch“: im Planer des Workers eingetragen, nächster Lauf am 1. des Monats um 06:30 (Ortszeit)."""
    from apscheduler.schedulers.background import BackgroundScheduler

    planer = BackgroundScheduler(timezone="Europe/Vienna")
    jobs_registrieren(planer)
    job = next(j for j in planer.get_jobs() if j.id == "monatsbericht")
    from datetime import datetime
    from zoneinfo import ZoneInfo

    # ab dem 8. gefragt: unabhängig davon, ob der Job bis zum 7. nachholt (§15.13)
    naechster = job.trigger.get_next_fire_time(None, datetime(2026, 11, 8, 12, 0, tzinfo=ZoneInfo("Europe/Vienna")))
    assert naechster.strftime("%Y-%m-%d %H:%M") == "2026-12-01 06:30" and job.func is monatsbericht_erstellen


def test_abnahme_w05_bericht_vormonat_zahlen_versand_und_auslassungen(client, november):
    monatsbericht_erstellen(ERSTER_DEZEMBER)
    b = _bericht(client)
    assert (b["monat"], b["zeitraum"], b["erstellt_von"]) == ("2026-11", {"von": "2026-11-01", "bis": "2026-11-30"}, None)
    m = b["inhalt"]["ist_soll"]["monat"]
    # 10000 + 2000 = 12000 (1.12. zählt nicht), 12000 / 40000 = 30 %, Vorjahresmonat 5000
    assert (m["ist"], m["soll"], m["erreichung_pct"], m["vorjahr_ist"], m["umsatz_rechnung"]) == (12000.0, 40000.0, 30.0, 5000.0, 2000.0)
    g = b["inhalt"]["umsatz_marge"]["gesamt_monat"]
    assert (g["ek_bestellung"], g["marge_bestellung_eur"], g["marge_bestellung_pct"], g["anzahl_ohne_ek"]) == (9123.45, 876.55, 8.77, 1)
    assert (g["ek_rechnung"], g["marge_rechnung_eur"]) == (1111.11, 888.89)
    assert [(k["kunde"]["name"], k["auftragseingang"]) for k in b["inhalt"]["umsatz_marge"]["top_kunden"]] == [
        ("Sonnwend Werk Alpha GmbH", 10000.0), ("Birkenhof Logistik KG", 2000.0)]
    assert [(k["konzern"]["name"], k["auftragseingang"]) for k in b["inhalt"]["umsatz_marge"]["top_konzerne"]] == [("Holding Abnahme Morgenrot", 12000.0)]
    f = {z["monat"]: z["gewichteter_umsatz"] for z in b["inhalt"]["forecast"]["naechste_monate"]}
    assert f == {"2026-12": 0.0, "2027-01": 15000.0, "2027-02": 0.0}   # 3 × 10000 × 50 %
    # Empfänger: volle Rechte -> Mail; fehlendes Recht -> keine Mail, Grund sichtbar
    s = _status(b)
    assert s["TGF"] == ("versendet", None) and s["TID"] == ("versendet", None)
    assert s["TVK"] == ("ausgelassen", "recht_fehlt:auswertung.alle") and s["TEA"] == ("ausgelassen", "recht_fehlt:firma.lesen_alle")
    an = [n.an for n in gesendet()]
    assert an.count(MAIL["TGF"]) == an.count(MAIL["TID"]) == 1 and not {"verkauf.test@ecocan.example", "akquise.test@ecocan.example"} & set(an)
    n = _mails("TGF")[0]
    assert n.betreff == "EcoCan CRM – Monatsbericht November 2026"
    for teil in (n.text, n.html):
        assert "Sonnwend Werk Alpha GmbH" in teil and f"/berichte/{b['id']}" in teil and "TVK" in teil   # Top-Kunde, Link, rote Ampel
    # zweiter Lauf: kein zweiter Bericht, keine zweite Mail
    monatsbericht_erstellen(ERSTER_DEZEMBER)
    assert sql("SELECT count(*) FROM bericht") == 1 and [x.an for x in gesendet()] == an


def test_abnahme_w05_r02_bericht_ohne_ek_recht(client, november):
    """TID hat bericht.empfangen, auswertung.alle und firma.lesen_alle, aber nicht preise.ek_sehen."""
    monatsbericht_erstellen(ERSTER_DEZEMBER)
    gf, vl = _bericht(client, "TGF"), _bericht(client, "TID")
    assert gf["ek_sichtbar"] is True and vl["ek_sichtbar"] is False

    def wege(x, pfad=""):
        if isinstance(x, dict):
            for k, v in x.items():
                yield f"{pfad}.{k}", k
                yield from wege(v, f"{pfad}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                yield from wege(v, f"{pfad}[{i}]")

    mit, ohne = {p for p, _ in wege(gf["inhalt"])}, {p for p, _ in wege(vl["inhalt"])}
    weg = {p.rsplit(".", 1)[1] for p in mit - ohne}
    assert weg == EK and ohne <= mit   # genau die sieben EK-Schlüssel fehlen, sonst nichts
    planwerte = {p for p, k in wege(vl) if "marge" in k or "faktor" in k or k.startswith("ek_") and k != "ek_sichtbar"}
    fremd = {p for p in planwerte if not (p.startswith((".inhalt.forecast.", ".inhalt.pipeline.")) and p.rsplit(".", 1)[1].startswith("erwartete_marge"))}
    # §15.2: Planmarge nur in Forecast und Pipeline. „umsatz_marge“ ist nur der Name des Abschnitts (W8), kein Wert.
    assert fremd == {".inhalt.umsatz_marge"} and isinstance(vl["inhalt"]["umsatz_marge"], dict)
    # Hinweise: beide ek-Regeln (Bestellmarge 8,77 % unter Mindestmarge 20 %, Bestellung ohne EK) nur mit Recht
    h_gf, h_vl = [h["text"] for h in gf["ki_hinweise"]], [h["text"] for h in vl["ki_hinweise"]]
    nur_ek = [h for h in h_gf if h not in h_vl]
    assert set(h_vl) < set(h_gf) and len(nur_ek) == 2, nur_ek
    assert any("arge" in h for h in nur_ek) and any("EK" in h or "Einkauf" in h for h in nur_ek), nur_ek
    assert all(set(h) == {"text"} for h in vl["ki_hinweise"] + gf["ki_hinweise"])
    roh = json.dumps(vl, ensure_ascii=False)
    mail_gf, mail_vl = _mails("TGF")[0], _mails("TID")[0]
    for text_ in (roh, mail_vl.text, mail_vl.html):
        assert [w for w in EK_WERTE if w in text_] == []
        assert not [h for h in nur_ek if h in text_]
    assert all(h in mail_gf.text for h in nur_ek)   # Gegenprobe: mit Recht stehen die Hinweise in der Mail


def test_abnahme_w05_ki_hinweise_zu_auffaelligkeiten_ohne_namen(client, november):
    """KI nur im Testmodus. Auffälligkeiten aus den Daten: Ist 30 % vom Soll, +140 % gegen Vorjahr, rote Ampel TVK, Verlustgrund Preis,
    Quelle Telefonakquise ohne Umwandlung. An die KI gehen keine Firmen-, Konzern-, Projekt-, Mitbewerber- oder Personennamen."""
    monatsbericht_erstellen(ERSTER_DEZEMBER)
    b = _bericht(client, "TID")
    assert b["ki_status"] == "ok"
    texte = " | ".join(h["text"] for h in b["ki_hinweise"])
    for merkmal in ("30", "140", "TVK", "Preis zu hoch", "Telefonakquise"):
        assert merkmal in texte, (merkmal, texte)
    assert len(BERICHT_EINGABEN) == 2   # allgemein (ohne EK) und Margen getrennt
    eingabe = json.dumps(list(BERICHT_EINGABEN), ensure_ascii=False, default=str)
    for name in ("Sonnwend", "Birkenhof", "Lumenta", "Morgenrot", "Geheim", "Quarz", "Probst", "Viktor", "Testfeld", "Beispielmann", "@"):
        assert name not in eingabe, name
    allgemein = next(e for e in BERICHT_EINGABEN if e["teil"] != "margen")
    assert [w for w in EK_WERTE if w in json.dumps(allgemein, default=str)] == []


def test_abnahme_w05_ki_fehler_und_aus_verhindern_den_bericht_nicht(client, november, umgebung, monkeypatch):
    def kaputt(self, *a, **k):
        raise RuntimeError("KI-Dienst nicht erreichbar")

    with monkeypatch.context() as mp:
        mp.setattr(TestAdapter, "bericht_hinweise", kaputt)
        monatsbericht_erstellen(ERSTER_DEZEMBER)
    b = _bericht(client)
    assert (b["ki_status"], b["ki_hinweise"]) == ("fehler", []) and _status(b)["TGF"][0] == "versendet"
    assert "KI-Hinweise nicht verfügbar" in _mails("TGF")[0].text
    sql("DELETE FROM bericht")
    umgebung(KI_ADAPTER="aus")
    monatsbericht_erstellen(ERSTER_DEZEMBER)
    assert _bericht(client)["ki_status"] == "aus"


def test_abnahme_w05_mailfehler_und_fehlende_adresse_nachversand(client, november, monkeypatch):
    echt = TestVersand.senden

    def teils(self, n):
        if n.an == MAIL["TID"]:
            raise RuntimeError("Postfach voll")
        return echt(self, n)

    with monkeypatch.context() as mp:
        mp.setattr(TestVersand, "senden", teils)
        monatsbericht_erstellen(ERSTER_DEZEMBER)
    b = _bericht(client)
    assert _status(b)["TGF"][0] == "versendet" and _status(b)["TID"] == ("fehler", "Postfach voll") and b["anzahl_fehler"] == 1
    # Nachversand erreicht nur, wer noch keine Mail hat; ein neu berechtigter Empfänger ohne Adresse wird ausgelassen
    _rechte(client, "TVK", bericht__empfangen=True, auswertung__alle=True)
    sql("UPDATE benutzer SET email = NULL WHERE kuerzel = 'TVK'")
    als(client, "TGF")
    r = client.post(f"{API}/berichte/{b['id']}/versenden")
    assert r.status_code == 200, r.text
    s = _status(r.json())
    assert s["TID"] == ("versendet", None) and s["TVK"] == ("ausgelassen", "keine_email") and len(_mails("TGF")) == len(_mails("TID")) == 1


def test_abnahme_w05_von_hand_erstellen_regeln_und_rechte(client, november):
    als(client, "TGF")
    r = client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "versenden": False})
    assert r.status_code == 201 and r.json()["versendet_am"] is None and r.json()["erstellt_von"]["kuerzel"] == "TGF" and gesendet() == []
    r = client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11"})
    assert r.status_code == 409 and fehlercode(r) == "bericht_vorhanden"
    r = client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "neu_berechnen": True, "versenden": True})
    assert r.status_code == 200 and r.json()["versendet_am"] and len(_mails("TGF")) == 1
    r = client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "neu_berechnen": True})
    assert r.status_code == 409 and fehlercode(r) == "bericht_versendet"   # versendeter Bericht ist Beleg
    r = client.post(f"{API}/berichte/monatsbericht", json={"monat": date.today().strftime("%Y-%m")})
    assert r.status_code == 422 and fehlercode(r) == "monat_nicht_abgeschlossen"
    bid = sql("SELECT id FROM bericht")
    for k, recht in (("TVK", "auswertung.alle"), ("TEA", "firma.lesen_alle")):
        als(client, k)
        for methode, pfad in (("GET", "/berichte"), ("GET", f"/berichte/{bid}"), ("POST", "/berichte/monatsbericht"), ("POST", f"/berichte/{bid}/versenden")):
            r = client.request(methode, API + pfad)
            assert r.status_code == 403 and r.json()["details"]["recht"] == recht, (k, pfad, r.text)


def test_abnahme_w01_w03_w05_t08_mcp_token_schreibt_nicht(client, testnutzer):
    """§15.10: Soll, Teams und Berichte sind mit MCP-Token nicht schreibbar, Auswertungen lesbar."""
    from tests.abnahme.test_abnahme_t08_mcp import _mcp_token

    h = {"Authorization": f"Bearer {_mcp_token(client, 'TGF')}"}
    for methode, pfad, body in (("PUT", "/soll-werte", {"gj": 2026, "monate": [{"monat": "2026-07", "betrag": 1}]}), ("POST", "/teams", {"name": "X"}),
                                ("PATCH", "/teams/1", {"name": "X"}), ("DELETE", "/teams/1", None),
                                ("POST", "/berichte/monatsbericht", {"monat": "2026-10"}), ("POST", "/berichte/1/versenden", None)):
        r = client.request(methode, API + pfad, json=body, headers=h)
        assert r.status_code == 403 and fehlercode(r) == "mcp_nur_ueber_entwurf", (methode, pfad, r.text)
    assert client.get(f"{API}/auswertungen/forecast", headers=h).status_code == 200

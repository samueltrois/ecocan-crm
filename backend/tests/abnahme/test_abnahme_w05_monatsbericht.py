"""Abnahme W-05: Automatischer Monatsbericht per E-Mail an Geschäftsführung und Verkaufsleitung, mit KI-Hinweisen zu
Auffälligkeiten. Dazu R-02 (EK-Recht, volle Sicht) nach §15.8.

NUR TESTMODUS: Mail über MAIL_ADAPTER=test (gemerkt, nicht versendet), KI über KI_ADAPTER=test (feste Regeln). Ein echter
Mailserver und ein echter KI-Dienst sind hier nicht nachgewiesen.
"""

import json
import threading
from datetime import date, timedelta

import pytest

from app.integrationen.ki.test import BERICHT_EINGABEN, TestAdapter
from app.integrationen.mailversand import TestVersand
from app.worker.jobs import jobs_registrieren, loeschfristen_entwuerfe, monatsbericht_erstellen
from tests.abnahme._angebot_basis import gesendet, gesendet_leeren
from tests.abnahme._auswertung_basis import konzern, rechnung, soll, sql
from tests.abnahme._basis import API, als, benutzer, fehlercode, projekt_neu
from tests.abnahme._bestellung_basis import bestellung, kunde, lieferant
from tests.hilfen import als_admin

EK = {"ek_bestellung", "marge_bestellung_eur", "marge_bestellung_pct", "anzahl_ohne_ek", "ek_rechnung", "marge_rechnung_eur", "marge_rechnung_pct",
      "marge_rechnung_anzahl_ohne_ek", "marge_rechnung_anzahl_ohne_umsatz"}   # neun seit §15.14
ERSTER_DEZEMBER = date(2026, 12, 1)   # der Job läuft am 1. und berichtet über den Vormonat November 2026
MAIL = {"TGF": "gf.test@ecocan.example", "TID": "innendienst.test@ecocan.example"}
# EK 9123,45 und 1111,11 bei VK 10000 -> Marge 876,55 (8,77 %); Eingang 1111,11 bei Rechnungen 2000 -> 888,89 (44,44 %)
EK_WERTE = ("9123.45", "9123,45", "9.123,45", "876.55", "876,55", "8.77", "8,77", "1111.11", "1111,11", "1.111,11", "888.89", "888,89", "44.44", "44,44")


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
    b = bestellung(client, ka["id"], lief["id"], vk=10000, ek_netto=9123.45, kuerzel="TGF", bestelldatum="2026-11-05", verkaeufer_id=tvk)
    bestellung(client, kb["id"], lief["id"], vk=2000, kuerzel="TGF", bestelldatum="2026-11-30", verkaeufer_id=tvk)
    bestellung(client, ka["id"], lief["id"], vk=77777, kuerzel="TGF", bestelldatum="2026-12-01", verkaeufer_id=tvk)   # schon Dezember
    bestellung(client, ka["id"], lief["id"], vk=5000, kuerzel="TGF", bestelldatum="2025-11-10", verkaeufer_id=tvk)
    rechnung(client, "ausgang", "N1", ka["id"], "2026-11-06", 2000, bestellung_id=b["id"])   # beide an derselben Bestellung: Paar (§15.14)
    rechnung(client, "eingang", "N2", lief["id"], "2026-11-07", 1111.11, bestellung_id=b["id"])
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
    # §15.13: Nachholen täglich bis zum 7., danach erst wieder im nächsten Monat
    t, laeufe = datetime(2026, 12, 1, 0, 0, tzinfo=ZoneInfo("Europe/Vienna")), []
    for _ in range(8):
        t = job.trigger.get_next_fire_time(t, t + timedelta(seconds=1))
        laeufe.append(t.strftime("%m-%d %H:%M"))
    assert laeufe == [f"12-0{i} 06:30" for i in range(1, 8)] + ["01-01 06:30"]


def test_abnahme_w05_bericht_vormonat_zahlen_versand_und_auslassungen(client, november):
    monatsbericht_erstellen(ERSTER_DEZEMBER)
    b = _bericht(client)
    assert (b["monat"], b["zeitraum"], b["erstellt_von"]) == ("2026-11", {"von": "2026-11-01", "bis": "2026-11-30"}, None)
    m = b["inhalt"]["ist_soll"]["monat"]
    # 10000 + 2000 = 12000 (1.12. zählt nicht), 12000 / 40000 = 30 %, Vorjahresmonat 5000
    assert (m["ist"], m["soll"], m["erreichung_pct"], m["vorjahr_ist"], m["umsatz_rechnung"]) == (12000.0, 40000.0, 30.0, 5000.0, 2000.0)
    g = b["inhalt"]["umsatz_marge"]["gesamt_monat"]
    assert (g["ek_bestellung"], g["marge_bestellung_eur"], g["marge_bestellung_pct"], g["anzahl_ohne_ek"]) == (9123.45, 876.55, 8.77, 1)
    assert (g["ek_rechnung"], g["marge_rechnung_eur"], g["marge_rechnung_pct"]) == (1111.11, 888.89, 44.44)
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
    assert weg == EK and ohne <= mit   # genau die neun EK-Schlüssel fehlen, sonst nichts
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


def test_abnahme_w05_w02_rechnungsmarge_im_bericht_nur_mit_gegenstueck(client, testnutzer):
    """§15.14: November mit Ausgang 2000 und Eingang 300 ohne Bezug, dazu Ausgang 1000, dessen Eingang 600 schon im Oktober liegt.
    Bericht: keine Marge, kein Prozentwert (2 ohne EK, 1 ohne Umsatz). Kumuliert im GJ zählt das Paar: 1000 - 600 = 400 = 40 %."""
    k, lief = kunde(client, "Bezug Kunde"), lieferant(client, "Bezug Lieferant")
    p = projekt_neu(client, "Bezug Projekt")["id"]
    rechnung(client, "ausgang", "O1", k["id"], "2026-11-06", 2000)
    rechnung(client, "eingang", "O2", lief["id"], "2026-11-07", 300)
    rechnung(client, "eingang", "O3", lief["id"], "2026-10-31", 600, projekt_id=p)
    rechnung(client, "ausgang", "O4", k["id"], "2026-11-01", 1000, projekt_id=p)
    monatsbericht_erstellen(ERSTER_DEZEMBER)
    u = _bericht(client)["inhalt"]["umsatz_marge"]
    n = ("umsatz_rechnung", "ek_rechnung", "marge_rechnung_eur", "marge_rechnung_pct", "marge_rechnung_anzahl_ohne_ek", "marge_rechnung_anzahl_ohne_umsatz")
    assert tuple(u["gesamt_monat"][x] for x in n) == (3000.0, 300.0, 0.0, None, 2, 1)
    assert tuple(u["gesamt_gj"][x] for x in n) == (3000.0, 900.0, 400.0, 40.0, 1, 1)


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


# ---------------------------------------------------------------- §15.13

NAMEN = ("Sonnwend", "Birkenhof", "Morgenrot", "Probst", "Viktor", "Beispielmann", "Emil")   # Kunden, Konzern, Verkäufer


def _gespeichert() -> str:
    return sql("SELECT inhalt::text FROM bericht")


def _in_betrieb_seit(zeitpunkt: str) -> None:
    sql("UPDATE benutzer SET erstellt_am = CAST(:z AS timestamptz)", z=zeitpunkt)


def _ohne_namen(x):
    """Inhalt ohne den Schlüssel name: so lassen sich Zahlen vor und nach dem Umbenennen vergleichen."""
    if isinstance(x, dict):
        return {k: _ohne_namen(v) for k, v in x.items() if k != "name"}
    return [_ohne_namen(v) for v in x] if isinstance(x, list) else x


def test_abnahme_w05_t06_keine_namen_gespeichert_umbenennen_wirkt(client, november):
    def sauber(wann: str) -> None:
        g = _gespeichert()
        assert [n for n in NAMEN if n in g] == [], wann
        assert '"TVK"' in g, wann   # Kürzel und Zahlen bleiben

    als(client, "TGF")
    r = client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "versenden": False})
    assert r.status_code == 201 and "Sonnwend" in r.text and "Morgenrot" in r.text and "Probst" in r.text   # Ausgabe nennt Namen
    sauber("erstellt")
    vor = _bericht(client)["inhalt"]
    sauber("nach GET")
    r = client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "neu_berechnen": True, "versenden": False})
    assert r.status_code == 200, r.text
    sauber("nach neu_berechnen")
    ids = {n: sql(f"SELECT id FROM {t} WHERE name LIKE :n", n=n + "%") for t, n in (("firma", "Sonnwend"), ("konzern", "Holding Abnahme"))}
    als(client, "TID")
    for pfad, neu in ((f"/firmen/{ids['Sonnwend']}", "Tannhof Werk GmbH"), (f"/konzerne/{ids['Holding Abnahme']}", "Holding Abendstern")):
        r = client.patch(API + pfad, json={"name": neu})
        assert r.status_code == 200, r.text
    als_admin(client)
    r = client.patch(f"{API}/benutzer/{benutzer('TVK')}", json={"nachname": "Neumannstein"})
    assert r.status_code == 200, r.text
    bid = sql("SELECT id FROM bericht")
    als(client, "TGF")
    r = client.post(f"{API}/berichte/{bid}/versenden")
    assert r.status_code == 200, r.text
    sauber("nach Versand")
    b = _bericht(client)
    roh = json.dumps(b["inhalt"], ensure_ascii=False)
    assert all(n in roh for n in ("Tannhof", "Abendstern", "Neumannstein")) and not any(n in roh for n in ("Sonnwend", "Morgenrot", "Probst"))
    assert _ohne_namen(b["inhalt"]) == _ohne_namen(vor)   # Zahlen unverändert
    for n in _mails("TGF") + _mails("TID"):
        assert "Tannhof" in n.text and "Tannhof" in n.html and "Sonnwend" not in n.text + n.html
    assert len(_mails("TGF")) == len(_mails("TID")) == 1
    assert not any(n in _gespeichert() for n in ("Tannhof", "Abendstern", "Neumannstein"))


def test_abnahme_w05_t06_altbericht_wird_bereinigt_zweimal(client, november):
    """Bericht von vor §15.13: Namen im Inhalt, kein ki_adapter, schon versendet."""
    monatsbericht_erstellen(ERSTER_DEZEMBER)
    vor = _bericht(client)
    sql("UPDATE bericht SET inhalt = CAST(:i AS jsonb) - 'ki_adapter'", i=json.dumps(vor["inhalt"]))
    assert all(n in _gespeichert() for n in ("Sonnwend", "Birkenhof", "Morgenrot", "Probst"))   # Vorbedingung
    zeile = "SELECT (to_jsonb(b) - 'inhalt')::text FROM bericht b"
    rest, mails = sql(zeile), len(gesendet())
    assert _bericht(client)["ki_adapter"] == "test"   # Altbestand mit ki_status ok
    loeschfristen_entwuerfe()
    einmal, stand = _gespeichert(), sql("SELECT xmin::text FROM bericht")
    assert [n for n in NAMEN if n in einmal] == []
    loeschfristen_entwuerfe()
    assert _gespeichert() == einmal and sql("SELECT xmin::text FROM bericht") == stand   # zweiter Lauf schreibt nichts
    assert sql(zeile) == rest and len(gesendet()) == mails   # Empfänger, Hinweise, Versand unberührt
    nach = _bericht(client)
    assert nach["inhalt"] == vor["inhalt"] and nach["ki_adapter"] == "test"
    for status in ("fehler", "aus"):
        sql("UPDATE bericht SET ki_status = :s", s=status)
        assert _bericht(client)["ki_adapter"] is None, status


@pytest.mark.parametrize("tag_, seit, erwartet", [
    (1, "2026-12-01 05:00+01", 1),    # am 1. auch bei neuer Installation
    (3, "2026-11-30 23:30+01", 1),    # vor dem Monatsersten in Betrieb: nachholen
    (7, "2026-01-01 08:00+01", 1),
    (8, "2026-01-01 08:00+01", 0),    # ab dem 8. nur von Hand
    (3, "2026-12-02 10:00+01", 0),    # neue Installation: kein leerer Bericht
    (3, "2026-12-01 00:30+01", 0),    # Ortszeit zählt (in UTC wäre das noch der 30.11.)
])
def test_abnahme_w05_nachholen_bis_zum_siebten(client, november, tag_, seit, erwartet):
    _in_betrieb_seit(seit)
    monatsbericht_erstellen(date(2026, 12, tag_))
    assert sql("SELECT count(*) FROM bericht") == erwartet
    assert len(_mails("TGF")) == len(_mails("TID")) == erwartet
    if erwartet:
        assert _bericht(client)["monat"] == "2026-11"


def test_abnahme_w05_job_versendet_nie_ein_zweites_mal(client, november, monkeypatch):
    _in_betrieb_seit("2026-01-01 08:00+01")
    # von Hand ohne Versand erstellt: Der Job schickt nichts hinaus
    als(client, "TGF")
    assert client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "versenden": False}).status_code == 201
    for t in range(1, 8):
        monatsbericht_erstellen(date(2026, 12, t))
    assert gesendet() == [] and _bericht(client)["versendet_am"] is None
    sql("DELETE FROM bericht")

    def kaputt(self, n):
        raise RuntimeError("Mailserver aus")

    with monkeypatch.context() as mp:
        mp.setattr(TestVersand, "senden", kaputt)
        monatsbericht_erstellen(date(2026, 12, 3))
    assert _status(_bericht(client))["TGF"] == ("fehler", "Mailserver aus")
    monatsbericht_erstellen(date(2026, 12, 4))
    assert gesendet() == []   # Nachversand nur von Hand
    als(client, "TGF")
    assert client.post(f"{API}/berichte/{sql('SELECT id FROM bericht')}/versenden").status_code == 200
    assert len(_mails("TGF")) == len(_mails("TID")) == 1


def test_abnahme_w05_gleichzeitige_laeufe_ein_bericht_eine_mail(client, november):
    start, fehler = threading.Barrier(3), []

    def lauf():
        start.wait()
        try:
            monatsbericht_erstellen(ERSTER_DEZEMBER)
        except Exception as e:  # noqa: BLE001
            fehler.append(repr(e))

    faeden = [threading.Thread(target=lauf) for _ in range(3)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    assert fehler == [] and sql("SELECT count(*) FROM bericht") == 1
    assert len(_mails("TGF")) == len(_mails("TID")) == 1


def test_abnahme_w05_t03_ki_adapter_bleibt_am_bericht(client, november, umgebung, monkeypatch):
    def neu() -> dict:
        als(client, "TGF")
        r = client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "neu_berechnen": True, "versenden": False})
        assert r.status_code in (200, 201), r.text
        return r.json()

    def stand() -> tuple:
        b = _bericht(client)
        k = client.get(f"{API}/berichte").json()["eintraege"][0]
        assert k["ki_adapter"] == b["ki_adapter"] and "ki_adapter" not in b["inhalt"]
        return b["ki_status"], b["ki_adapter"]

    neu()
    assert stand() == ("ok", "test")
    for spaeter in ("ollama", "aus"):   # Umstellen ändert einen vorhandenen Bericht nicht
        umgebung(KI_ADAPTER=spaeter)
        assert stand() == ("ok", "test"), spaeter
    # Neuberechnen hält den versuchten Adapter fest
    for adapter, erwartet in (("ollama", ("fehler", "ollama")), ("anthropic", ("fehler", "anthropic")), ("aus", ("aus", None)),
                              ("gibtesnicht", ("fehler", None))):
        umgebung(KI_ADAPTER=adapter)
        neu()
        assert stand() == erwartet, adapter
    umgebung(KI_ADAPTER="test")

    def kaputt(self, *a, **k):
        raise RuntimeError("KI-Dienst nicht erreichbar")

    with monkeypatch.context() as mp:
        mp.setattr(TestAdapter, "bericht_hinweise", kaputt)
        neu()
    assert stand() == ("fehler", "test")
    neu()
    client.post(f"{API}/berichte/{sql('SELECT id FROM bericht')}/versenden")
    assert "Auffälligkeiten (KI-Hinweise, Testmodus)" in _mails("TGF")[0].text and "Testmodus" in _mails("TGF")[0].html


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

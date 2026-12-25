"""Monatsbericht [W-05] [R-02] [T-06] (§15.8, Vertrag W8). Nur erfundene Testdaten."""

import json
from datetime import date

import pytest

from app.auswertung_dienst import EK_SCHLUESSEL
from app.config import einstellungen
from app.integrationen.ki import test as ki_test
from app.integrationen.mailversand import TestVersand
from app.worker.jobs import JOBS, monatsbericht_erstellen
from tests.hilfen import tag
from app.worker.jobs import loeschfristen_entwuerfe
from tests.hilfen_w import (
    API, als, benutzer_id, bestellung, firma, get, konzern, lead, mitbewerber, projekt_w, rechnung, rechte, soll, sql, team,
)

pytestmark = pytest.mark.anforderung("W-05")
LAUF = date(2026, 12, 1)     # Job am 1.12. -> Bericht November 2026
KUNDE, KONZERN, GEGNER, TEAM = "Lichterglanz Kunde GmbH", "Glanzkonzern Beispiel", "Rivalux Beispiel AG", "Truppe Sonnenblume"


@pytest.fixture(autouse=True)
def postfach():
    TestVersand.GESENDET.clear()
    ki_test.BERICHT_EINGABEN.clear()
    yield
    TestVersand.GESENDET.clear()


def _daten() -> dict:
    h = konzern(KONZERN)
    k = firma(KUNDE, konzern_id=h)
    l = firma("Beispiel Leuchtmittelwerk")
    team(TEAM, "TVK")
    mitbewerber("rivalux", GEGNER)
    for m in (7, 8, 9, 10, 11, 12):
        soll(2026, m, 1000)
    soll(2026, 11, 700, benutzer="TVK")
    bestellung(k, l, "2026-11-10", 900, 800, "TVK")          # Marge 11,11 % < 20 %
    bestellung(k, l, "2026-11-11", 100, None, "TVK")         # ohne EK
    bestellung(k, l, "2026-08-11", 500, 100, "TEA")
    bestellung(k, l, "2025-11-11", 2000, 1000, "TVK")        # Vorjahresmonat: -50 %
    bestellung(k, l, "2026-12-01", 7777, 1, "TVK")           # nach dem Berichtsmonat: zählt nicht
    rechnung("ausgang", k, "2026-11-20", 333)
    lead("messe", "2026-11-05")
    lead("website", "2026-11-05", "umgewandelt")
    projekt_w("Bericht verloren", phase="verloren", grund="preis", mitbewerber="rivalux", budget=50, seit="2026-11-15")
    for i in range(3):
        projekt_w(f"Bericht offen {i}", budget=1000, chance=50, marge=20, monat="2027-01", wv="2026-11-01")
    return {"k": k, "l": l, "h": h}


def _bericht_id() -> int:
    return sql("SELECT id FROM bericht")


def _empfaenger(d: dict) -> dict:
    return {e["benutzer"]["kuerzel"]: e for e in d["empfaenger"]}


def test_w05_job_erstellt_vormonat_genau_einmal_und_versendet_einmal(client, testnutzer):
    _daten()
    e = monatsbericht_erstellen(LAUF)
    assert e["erstellt"] is True and e["monat"] == "2026-11" and e["versendet"] == 2   # TGF und Start-Admin
    assert sorted(n.an for n in TestVersand.GESENDET) == ["admin@ecocan.example", "gf.test@ecocan.example"]
    e = monatsbericht_erstellen(LAUF)
    assert e["erstellt"] is False and e["versendet"] == 0 and len(TestVersand.GESENDET) == 2
    assert sql("SELECT count(*) FROM bericht") == 1
    assert monatsbericht_erstellen(date(2027, 1, 1))["monat"] == "2026-12" and sql("SELECT count(*) FROM bericht") == 2
    job = next(j for j in JOBS if j.id == "monatsbericht")
    assert job.funktion is monatsbericht_erstellen and job.platzhalter is False and job.parameter == {"day": "1-7", "hour": 6, "minute": 30}
    als(client, "TGF")
    liste = get(client, "/berichte")
    assert [b["monat"] for b in liste["eintraege"]] == ["2026-12", "2026-11"] and liste["gesamt"] == 2
    b = liste["eintraege"][1]
    assert b["zeitraum"] == {"von": "2026-11-01", "bis": "2026-11-30"} and b["erstellt_von"] is None and b["versendet_am"]
    assert (b["anzahl_versendet"], b["anzahl_ausgelassen"], b["anzahl_fehler"], b["ki_status"]) == (2, 0, 0, "ok") and "inhalt" not in b


def test_w05_inhalt_sind_die_zeilen_der_auswertungen(client, testnutzer):
    _daten()
    monatsbericht_erstellen(LAUF)
    als(client, "TGF")
    d = get(client, f"/berichte/{_bericht_id()}")
    i = d["inhalt"]
    assert (i["version"], i["monat"], i["gj"], i["stichtag"], i["ist_basis"]) == (1, "2026-11", 2026, "2026-11-30", "auftragseingang")
    st = {"stichtag": "2026-11-30"}
    mon = {"von": "2026-11-01", "bis": "2026-11-30", **st}
    gj = {"von": "2026-07-01", "bis": "2026-11-30", **st}
    w3 = get(client, "/auswertungen/ist-soll", gj=2026, **st)
    november = next(m for m in w3["monate"] if m["monat"] == "2026-11")
    assert i["ist_soll"]["monat"] == {k: november[k] for k in ("soll", "ist", "auftragseingang", "umsatz_rechnung", "vorjahr_ist", "erreichung_pct")}
    assert i["ist_soll"]["monat"]["ist"] == 1000.0 and i["ist_soll"]["monat"]["vorjahr_ist"] == 2000.0
    assert i["ist_soll"]["gj_kumuliert"] == w3["summe"] and w3["summe"]["ist"] == 1500.0 and w3["summe"]["soll_bis_stichtag"] == 5000.0
    assert i["ist_soll"]["je_verkaeufer"] == get(client, "/auswertungen/ist-soll", gj=2026, ebene="verkaeufer", **st)["zeilen"]
    assert i["ist_soll"]["je_team"] == get(client, "/auswertungen/ist-soll", gj=2026, ebene="team", **st)["zeilen"]
    um = i["umsatz_marge"]
    assert um["gesamt_monat"] == get(client, "/auswertungen/umsatz-marge", **mon)["summe"] and um["gesamt_monat"]["marge_bestellung_pct"] == 11.11
    kunden = get(client, "/auswertungen/umsatz-marge", gruppe="kunde", **gj)
    assert um["gesamt_gj"] == kunden["summe"] and um["top_kunden"] == kunden["eintraege"] and um["top_kunden"][0]["kunde"]["name"] == KUNDE
    assert um["top_konzerne"] == [z for z in get(client, "/auswertungen/umsatz-marge", gruppe="konzern", **gj)["eintraege"] if z["art"] == "eintrag"]
    assert um["je_verkaeufer"] == get(client, "/auswertungen/umsatz-marge", **mon)["eintraege"]
    drei = {"von": "2026-12", "bis": "2027-02", **st}
    assert i["forecast"]["naechste_monate"] == get(client, "/auswertungen/forecast", **drei)["zeilen"][:3]
    assert i["forecast"]["naechste_monate"][1]["budget"] == 3000.0
    assert i["forecast"]["je_verkaeufer"] == get(client, "/auswertungen/forecast", gruppe="verkaeufer", **drei)["zeilen"]
    p = get(client, "/auswertungen/pipeline", **st)
    assert i["pipeline"]["phasen"] == p["phasen"] and i["pipeline"]["summe_pipeline"] == p["summe_pipeline"]
    assert i["pipeline"]["ampel"] == get(client, "/auswertungen/pipeline-ampel")["verkaeufer"]
    assert i["lead_quellen"] == get(client, "/auswertungen/lead-quellen", **mon)["zeilen"]
    v = get(client, "/auswertungen/verlustgruende", **mon)
    assert i["verlust"] == {k: v[k] for k in ("zeitraum", "summe", "je_grund", "je_mitbewerber")}


def test_w05_top_listen_begrenzt(client, testnutzer):
    l = firma("Beispiel Leuchtmittelwerk")
    for n in range(12):
        bestellung(firma(f"Topkunde {n:02d}", konzern_id=konzern(f"Topkonzern {n:02d}")), l, "2026-11-02", 100 + n, None, "TVK")
    monatsbericht_erstellen(LAUF)
    als(client, "TGF")
    um = get(client, f"/berichte/{_bericht_id()}")["inhalt"]["umsatz_marge"]
    assert [z["kunde"]["name"] for z in um["top_kunden"]] == [f"Topkunde {n:02d}" for n in range(11, 1, -1)]
    assert [z["konzern"]["name"] for z in um["top_konzerne"]] == [f"Topkonzern {n:02d}" for n in range(11, 6, -1)]


def test_w05_testki_regeln_und_mail(client, testnutzer):
    _daten()
    monatsbericht_erstellen(LAUF)
    als(client, "TGF")
    d = get(client, f"/berichte/{_bericht_id()}")
    assert all(set(h) == {"text"} for h in d["ki_hinweise"]) and d["ki_status"] == "ok"
    hinweise = "\n".join(h["text"] for h in d["ki_hinweise"])
    for teil in ("30 % des Solls", "50 % unter dem Vorjahresmonat", "TVK", "Preis zu hoch", "Messe", "11,11 %", "ohne Einkaufspreis"):
        assert teil in hinweise, (teil, hinweise)
    assert "Website" not in hinweise   # mit Umwandlung kein Hinweis
    n = next(n for n in TestVersand.GESENDET if n.an == "gf.test@ecocan.example")
    assert n.betreff == "EcoCan CRM – Monatsbericht November 2026"
    link = f"{einstellungen().oeffentliche_url.rstrip('/')}/berichte/{d['id']}"
    for teil in (n.text, n.html):
        assert "1.000,00" in teil and "2.000,00" in teil and KUNDE in teil and "TVK" in teil and link in teil and "Jänner 2027" in teil
        assert "11,11 %" in teil and "Messe" in teil


@pytest.mark.anforderung("R-02")
def test_w05_ki_eingabe_ohne_namen_und_getrennte_aufrufe(client, testnutzer):
    d = _daten()
    monatsbericht_erstellen(LAUF)
    assert d and len(ki_test.BERICHT_EINGABEN) == 2
    allgemein, margen = ki_test.BERICHT_EINGABEN
    texte = json.dumps(list(ki_test.BERICHT_EINGABEN), ensure_ascii=False)
    for name in (KUNDE, KONZERN, GEGNER, TEAM, "Leuchtmittelwerk", "Viktor", "Probst", "Emil", "Beispielmann", "Greta", "Bericht offen"):
        assert name not in texte, name
    assert "TVK" in texte
    a = json.dumps(allgemein)
    assert "marge" not in a and not [k for k in EK_SCHLUESSEL if k in a]
    assert "marge_bestellung_pct" in json.dumps(margen) and "leads" not in json.dumps(margen)


@pytest.mark.anforderung("R-02")
def test_w05_ohne_ek_recht_fehlen_ek_schluessel_und_hinweise_in_get_und_mail(client, testnutzer):
    _daten()
    rechte(client, "TGF", **{"preise.ek_sehen": False})
    monatsbericht_erstellen(LAUF)
    als(client, "TGF")
    r = client.get(f"{API}/berichte/{_bericht_id()}")
    d = r.json()
    assert d["ek_sichtbar"] is False
    for k in EK_SCHLUESSEL:
        assert f'"{k}"' not in r.text, k
    assert "11,11" not in r.text and "11.11" not in r.text and "ohne Einkaufspreis" not in r.text and '"ek"' not in r.text
    assert "30 % des Solls" in r.text   # die übrigen Hinweise bleiben
    mails = {n.an: n for n in TestVersand.GESENDET}
    ohne, mit = mails["gf.test@ecocan.example"], mails["admin@ecocan.example"]
    for teil in (ohne.text, ohne.html):
        assert "11,11" not in teil and "Einkaufspreis" not in teil and "Marge" not in teil
    assert "11,11" in mit.text and "Marge" in mit.html


@pytest.mark.anforderung("R-02")
def test_w05_nur_berechtigte_sonst_ausgelassen_und_403(client, testnutzer):
    _daten()
    rechte(client, "TGF", **{"firma.lesen_alle": False})
    rechte(client, "TVK", **{"bericht.empfangen": True})                                # nur auswertung.eigene
    rechte(client, "TID", **{"bericht.empfangen": True, "auswertung.alle": True})       # Innendienst liest alle Firmen
    sql("UPDATE benutzer SET email = NULL WHERE kuerzel = 'TID'")
    rechte(client, "TEA", **{"bericht.empfangen": True, "auswertung.alle": True})
    sql("UPDATE benutzer SET aktiv = false WHERE kuerzel = 'TEA'")
    monatsbericht_erstellen(LAUF)
    assert [n.an for n in TestVersand.GESENDET] == ["admin@ecocan.example"]
    from tests.hilfen import als_admin

    als_admin(client)
    e = _empfaenger(get(client, f"/berichte/{_bericht_id()}"))
    assert set(e) == {"ADM", "TGF", "TVK", "TID"}
    assert (e["TGF"]["status"], e["TGF"]["grund"]) == ("ausgelassen", "recht_fehlt:firma.lesen_alle")
    assert (e["TVK"]["status"], e["TVK"]["grund"]) == ("ausgelassen", "recht_fehlt:auswertung.alle")
    assert (e["TID"]["status"], e["TID"]["grund"]) == ("ausgelassen", "keine_email")
    assert (e["ADM"]["status"], e["ADM"]["grund"]) == ("versendet", None) and e["ADM"]["zeitpunkt"]
    for k, recht in (("TGF", "firma.lesen_alle"), ("TVK", "auswertung.alle")):
        als(client, k)
        for methode, pfad in (("get", "/berichte"), ("get", f"/berichte/{_bericht_id()}"), ("post", "/berichte/monatsbericht"),
                              ("post", f"/berichte/{_bericht_id()}/versenden")):
            r = getattr(client, methode)(f"{API}{pfad}")
            assert r.status_code == 403 and r.json()["code"] == "keine_berechtigung" and r.json()["details"]["recht"] == recht
            assert KUNDE not in r.text
    # Recht nachgetragen: nur die neue Person bekommt Post
    rechte(client, "TGF")
    r = client.post(f"{API}/berichte/{_bericht_id()}/versenden")
    assert r.status_code == 200 and _empfaenger(r.json())["TGF"]["status"] == "versendet"
    assert [n.an for n in TestVersand.GESENDET] == ["admin@ecocan.example", "gf.test@ecocan.example"]


def test_w05_ki_fehler_und_ki_aus_bericht_trotzdem(client, testnutzer, monkeypatch):
    monkeypatch.setattr(einstellungen(), "ki_adapter", "anthropic")   # nicht konfiguriert
    monatsbericht_erstellen(LAUF)
    als(client, "TGF")
    d = get(client, f"/berichte/{_bericht_id()}")
    assert d["ki_status"] == "fehler" and d["ki_hinweise"] == [] and d["anzahl_versendet"] == 2
    assert "KI-Hinweise nicht verfügbar" in TestVersand.GESENDET[-1].text and "KI-Hinweise nicht verfügbar" in TestVersand.GESENDET[-1].html
    monkeypatch.setattr(einstellungen(), "ki_adapter", "test")
    monkeypatch.setattr(ki_test.TestAdapter, "bericht_hinweise", lambda *a: (_ for _ in ()).throw(TimeoutError("Zeit")))
    assert monatsbericht_erstellen(date(2026, 11, 1))["erstellt"] is True
    assert sql("SELECT ki_status FROM bericht WHERE zeitraum_von = '2026-10-01'") == "fehler"
    monkeypatch.setattr(einstellungen(), "ki_adapter", "aus")
    monatsbericht_erstellen(date(2026, 10, 1))
    assert sql("SELECT ki_status FROM bericht WHERE zeitraum_von = '2026-09-01'") == "aus"


def test_w05_mailfehler_je_empfaenger_und_nachversand(client, testnutzer, monkeypatch):
    senden = TestVersand.senden

    def kaputt(self, n):
        if n.an.startswith("admin"):
            raise ConnectionError("Postausgang nicht erreichbar")
        return senden(self, n)

    monkeypatch.setattr(TestVersand, "senden", kaputt)
    e = monatsbericht_erstellen(LAUF)
    assert e["versendet"] == 1 and e["fehler"] == 1
    als(client, "TGF")
    d = get(client, f"/berichte/{_bericht_id()}")
    assert _empfaenger(d)["ADM"]["status"] == "fehler" and "Postausgang nicht erreichbar" in _empfaenger(d)["ADM"]["grund"]
    zuerst = d["versendet_am"]
    monkeypatch.setattr(TestVersand, "senden", senden)
    assert monatsbericht_erstellen(LAUF)["versendet"] == 0 and len(TestVersand.GESENDET) == 1   # der Job versendet kein zweites Mal
    r = client.post(f"{API}/berichte/{d['id']}/versenden")
    assert r.status_code == 200 and r.json()["anzahl_versendet"] == 2 and r.json()["versendet_am"] == zuerst
    assert sorted(n.an for n in TestVersand.GESENDET) == ["admin@ecocan.example", "gf.test@ecocan.example"]
    # Adapter gar nicht eingerichtet: Bericht entsteht trotzdem, alle stehen auf fehler
    monkeypatch.setattr(einstellungen(), "mail_adapter", "graph")
    e = monatsbericht_erstellen(date(2026, 11, 1))
    assert e["erstellt"] is True and e["fehler"] == 2 and e["versendet"] == 0
    assert client.post(f"{API}/berichte/999999/versenden").status_code == 404 and client.get(f"{API}/berichte/999999").status_code == 404


def test_w05_von_hand_erstellen_neu_berechnen_und_konflikte(client, testnutzer):
    d = _daten()
    als(client, "TGF")
    url = f"{API}/berichte/monatsbericht"
    r = client.post(url, json={"monat": "2026-11", "versenden": False})
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["erstellt_von"]["kuerzel"] == "TGF" and b["empfaenger"] == [] and b["versendet_am"] is None and not TestVersand.GESENDET
    r = client.post(url, json={"monat": "2026-11"})
    assert r.status_code == 409 and r.json()["code"] == "bericht_vorhanden"
    bestellung(d["k"], d["l"], "2026-11-20", 50, None, "TVK")
    r = client.post(url, json={"monat": "2026-11", "neu_berechnen": True})
    assert r.status_code == 200 and r.json()["id"] == b["id"] and r.json()["inhalt"]["ist_soll"]["monat"]["ist"] == 1050.0
    assert r.json()["anzahl_versendet"] == 2
    r = client.post(url, json={"monat": "2026-11", "neu_berechnen": True})
    assert r.status_code == 409 and r.json()["code"] == "bericht_versendet"
    for monat in (tag(0)[:7], "2099-01"):
        r = client.post(url, json={"monat": monat})
        assert r.status_code == 422 and r.json()["code"] == "monat_nicht_abgeschlossen", monat
    for falsch in ({"monat": "2026-13"}, {"monat": "1999-05"}, {"unbekannt": 1}):
        assert client.post(url, json=falsch).json()["code"] == "validierung"
    r = client.post(url)   # Standard: Vormonat (je nach heutigem Datum schon vorhanden)
    assert r.status_code in (201, 409) and (r.status_code == 409 or r.json()["monat"] < tag(0)[:7])


@pytest.mark.anforderung("T-06")
def test_t06_w05_bericht_haelt_stand_fest_und_schreibt_kein_protokoll(client, testnutzer):
    d = _daten()
    vorher = sql("SELECT count(*) FROM aenderungsprotokoll")
    monatsbericht_erstellen(LAUF)
    bestellung(d["k"], d["l"], "2026-11-20", 5000, None, "TVK")
    als(client, "TGF")
    assert get(client, f"/berichte/{_bericht_id()}")["inhalt"]["ist_soll"]["monat"]["ist"] == 1000.0
    assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'bericht'") == 0 and vorher >= 0


@pytest.mark.anforderung("T-08")
def test_t08_w05_schreiben_mit_mcp_token_gesperrt(client, testnutzer):
    from tests.test_t08_mcp import mcp_token

    monatsbericht_erstellen(LAUF)
    kopf = {"authorization": f"Bearer {mcp_token(client, 'TGF')}"}
    for pfad in ("/berichte/monatsbericht", f"/berichte/{_bericht_id()}/versenden"):
        r = client.post(f"{API}{pfad}", headers=kopf)
        assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf"
    assert benutzer_id("TGF")


def test_w05_gleichzeitige_laeufe_ein_bericht_und_keine_doppelte_post(client, testnutzer):
    from concurrent.futures import ThreadPoolExecutor

    _daten()
    with ThreadPoolExecutor(4) as pool:
        ergebnisse = list(pool.map(lambda _: monatsbericht_erstellen(LAUF), range(4)))
    assert sum(e["erstellt"] for e in ergebnisse) == 1 and sum(e["versendet"] for e in ergebnisse) == 2
    assert sql("SELECT count(*) FROM bericht") == 1
    assert sorted(n.an for n in TestVersand.GESENDET) == ["admin@ecocan.example", "gf.test@ecocan.example"]


def test_w05_mail_html_maskiert_namen(client, testnutzer):
    bestellung(firma("Licht <b>& Co</b> Beispiel"), firma("Beispiel Leuchtmittelwerk"), "2026-11-02", 100, None, "TVK")
    monatsbericht_erstellen(LAUF)
    n = TestVersand.GESENDET[-1]
    assert "Licht <b>& Co</b> Beispiel" in n.text and "Licht &lt;b&gt;&amp; Co&lt;/b&gt; Beispiel" in n.html and "<b>" not in n.html


def test_w05_ohne_daten_kein_absturz(client, testnutzer):
    e = monatsbericht_erstellen(LAUF)
    assert e["erstellt"] is True and e["ki_status"] == "ok" and e["versendet"] == 2
    als(client, "TGF")
    d = get(client, f"/berichte/{_bericht_id()}")
    assert d["ki_hinweise"] == [] and d["inhalt"]["ist_soll"]["monat"]["soll"] is None and "Rote Ampeln\n- keine" in TestVersand.GESENDET[-1].text


# ---------------------------------------------------------------- §15.13: Namen, KI-Adapter, Nachholen

VERKAEUFER = ("Viktor", "Probst", "Emil", "Beispielmann")


def _gespeichert() -> str:
    return sql("SELECT inhalt::text FROM bericht ORDER BY zeitraum_von DESC LIMIT 1")


def _ohne_namen_gespeichert(*weitere: str) -> None:
    roh = _gespeichert()
    assert [n for n in (KUNDE, KONZERN, *VERKAEUFER, *weitere) if n in roh] == [] and TEAM in roh and '"TVK"' in roh


@pytest.mark.anforderung("T-06")
def test_t06_w05_inhalt_ohne_namen_gespeichert_get_und_mail_zeigen_sie(client, testnutzer):
    _daten()
    monatsbericht_erstellen(LAUF)
    _ohne_namen_gespeichert()
    als(client, "TGF")
    i = get(client, f"/berichte/{_bericht_id()}")["inhalt"]
    assert i["umsatz_marge"]["top_kunden"][0]["kunde"]["name"] == KUNDE and i["umsatz_marge"]["top_konzerne"][0]["konzern"]["name"] == KONZERN
    assert {"kuerzel": "TVK", "name": "Viktor Probst", "id": benutzer_id("TVK")} in [z["benutzer"] for z in i["ist_soll"]["je_verkaeufer"]]
    assert i["forecast"]["je_verkaeufer"][0]["verkaeufer"]["name"] == "Viktor Probst" and i["version"] == 1
    assert KUNDE in TestVersand.GESENDET[0].text and KUNDE in TestVersand.GESENDET[0].html


@pytest.mark.anforderung("T-06")
def test_t06_w05_umbenennen_wirkt_in_get_und_nachversand_zahlen_bleiben(client, testnutzer):
    d = _daten()
    als(client, "TGF")
    r = client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "versenden": False})
    assert r.status_code == 201 and KUNDE in r.text
    vorher = r.json()["inhalt"]
    sql("UPDATE firma SET name = 'Umbenannt Beispiel KG' WHERE id = :i", i=d["k"])
    sql("UPDATE konzern SET name = 'Neukonzern Beispiel' WHERE id = :i", i=d["h"])
    sql("UPDATE benutzer SET nachname = 'Neuname' WHERE kuerzel = 'TVK'")
    r = client.post(f"{API}/berichte/{_bericht_id()}/versenden")
    assert r.status_code == 200 and KUNDE not in r.text and KONZERN not in r.text and "Viktor Probst" not in r.text
    i = r.json()["inhalt"]
    assert i["umsatz_marge"]["top_kunden"][0] == {**vorher["umsatz_marge"]["top_kunden"][0], "kunde": {"id": d["k"], "name": "Umbenannt Beispiel KG"}}
    assert i["umsatz_marge"]["gesamt_gj"] == vorher["umsatz_marge"]["gesamt_gj"] and "Viktor Neuname" in r.text and "Neukonzern Beispiel" in r.text
    assert len(TestVersand.GESENDET) == 2
    for n in TestVersand.GESENDET:
        assert "Umbenannt Beispiel KG" in n.text and KUNDE not in n.text + n.html
    get(client, f"/berichte/{_bericht_id()}")
    _ohne_namen_gespeichert("Umbenannt", "Neukonzern", "Neuname")


@pytest.mark.anforderung("T-06")
def test_t06_w05_fehlender_datensatz_ergibt_fragezeichen(client, testnutzer):
    _daten()
    monatsbericht_erstellen(LAUF)
    sql("UPDATE bericht SET inhalt = jsonb_set(inhalt, '{umsatz_marge,top_kunden,0,kunde,id}', '999999')")
    als(client, "TGF")
    assert get(client, f"/berichte/{_bericht_id()}")["inhalt"]["umsatz_marge"]["top_kunden"][0]["kunde"] == {"id": 999999, "name": "?"}


@pytest.mark.anforderung("T-06")
def test_t06_w05_naechtlicher_job_entfernt_namen_aus_altbericht_idempotent(client, testnutzer):
    d = _daten()
    monatsbericht_erstellen(LAUF)
    sql("UPDATE bericht SET inhalt = jsonb_set(jsonb_set(inhalt, '{umsatz_marge,top_kunden,0,kunde}', jsonb_build_object('id', CAST(:k AS bigint), "
        "'name', CAST(:n AS text))), '{pipeline,ampel,0,benutzer,name}', '\"Viktor Probst\"')", k=d["k"], n=KUNDE)
    assert KUNDE in _gespeichert() and "Viktor Probst" in _gespeichert()
    protokoll = sql("SELECT count(*) FROM aenderungsprotokoll")
    vorher = sql("SELECT ki_hinweise::text || empfaenger::text || versendet_am::text || erstellt_am::text FROM bericht")
    assert loeschfristen_entwuerfe()["berichte_ohne_namen"] == 1
    _ohne_namen_gespeichert()
    assert sql("SELECT count(*) FROM aenderungsprotokoll") == protokoll   # keine Kopie der alten Namen im Protokoll
    stand = _gespeichert()
    assert loeschfristen_entwuerfe()["berichte_ohne_namen"] == 0 and _gespeichert() == stand
    assert sql("SELECT ki_hinweise::text || empfaenger::text || versendet_am::text || erstellt_am::text FROM bericht") == vorher


@pytest.mark.anforderung("T-03")
def test_w05_ki_adapter_vom_erstellen_und_altbestand(client, testnutzer, monkeypatch):
    _daten()
    monatsbericht_erstellen(LAUF)
    assert "Auffälligkeiten (KI-Hinweise, Testmodus)" in TestVersand.GESENDET[0].text
    assert "Auffälligkeiten (KI-Hinweise, Testmodus)" in TestVersand.GESENDET[0].html
    monkeypatch.setattr(einstellungen(), "ki_adapter", "ollama")
    als(client, "TGF")
    d = get(client, f"/berichte/{_bericht_id()}")
    assert d["ki_adapter"] == "test" and "ki_adapter" not in d["inhalt"]
    assert get(client, "/berichte")["eintraege"][0]["ki_adapter"] == "test"
    # Altbestand ohne Schlüssel: ok -> test, sonst unbekannt
    sql("UPDATE bericht SET inhalt = inhalt - 'ki_adapter'")
    for status, erwartet in (("ok", "test"), ("fehler", None), ("aus", None)):
        sql("UPDATE bericht SET ki_status = :s", s=status)
        assert get(client, "/berichte")["eintraege"][0]["ki_adapter"] == erwartet, status
    # Neuer Bericht: versuchter Adapter bei fehler; unbekannter Name oder abgeschaltet -> null
    for monat, wahl, erwartet in (("2026-10", "ollama", ("fehler", "ollama")), ("2026-09", "gibtsnicht", ("fehler", None)), ("2026-08", "aus", ("aus", None))):
        monkeypatch.setattr(einstellungen(), "ki_adapter", wahl)
        r = client.post(f"{API}/berichte/monatsbericht", json={"monat": monat})
        assert r.status_code == 201 and (r.json()["ki_status"], r.json()["ki_adapter"]) == erwartet
        assert "Testmodus" not in TestVersand.GESENDET[-1].text


@pytest.mark.anforderung("T-03")
def test_w05_neu_berechnen_speichert_den_neuen_ki_adapter(client, testnutzer, monkeypatch):
    als(client, "TGF")
    assert client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "versenden": False}).json()["ki_adapter"] == "test"
    monkeypatch.setattr(einstellungen(), "ki_adapter", "ollama")
    r = client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "versenden": False, "neu_berechnen": True})
    assert r.status_code == 200 and (r.json()["ki_adapter"], r.json()["ki_status"]) == ("ollama", "fehler")
    assert sql("SELECT inhalt->>'ki_adapter' FROM bericht") == "ollama"


def test_w05_job_holt_bis_zum_siebten_nach_ohne_zweiten_versand(client, testnutzer):
    sql("UPDATE benutzer SET erstellt_am = '2026-05-01'")
    e = monatsbericht_erstellen(date(2026, 12, 3))
    assert e["erstellt"] is True and e["monat"] == "2026-11" and e["versendet"] == 2
    sql("UPDATE bericht SET empfaenger = '[]', versendet_am = NULL")   # Abbruch vor dem Vermerk: der Job versucht es nicht noch einmal
    e = monatsbericht_erstellen(date(2026, 12, 4))
    assert e["erstellt"] is False and e["versendet"] == 0 and len(TestVersand.GESENDET) == 2 and sql("SELECT count(*) FROM bericht") == 1
    assert monatsbericht_erstellen(date(2027, 1, 8))["erstellt"] is False and sql("SELECT count(*) FROM bericht") == 1   # ab dem 8. nur von Hand
    assert monatsbericht_erstellen(date(2027, 1, 7))["erstellt"] is True


def test_w05_neue_installation_kein_leerer_bericht(client, testnutzer):
    sql("UPDATE benutzer SET erstellt_am = '2026-12-01 00:00'")
    e = monatsbericht_erstellen(date(2026, 12, 3))
    assert e["erstellt"] is False and e["bericht_id"] is None and sql("SELECT count(*) FROM bericht") == 0 and not TestVersand.GESENDET
    sql("UPDATE benutzer SET erstellt_am = '2026-11-30 23:59' WHERE kuerzel = 'ADM'")
    assert monatsbericht_erstellen(date(2026, 12, 3))["erstellt"] is True


def test_w05_job_versendet_von_hand_erstellten_und_fehlgeschlagenen_bericht_nicht(client, testnutzer, monkeypatch):
    als(client, "TGF")
    assert client.post(f"{API}/berichte/monatsbericht", json={"monat": "2026-11", "versenden": False}).status_code == 201
    assert monatsbericht_erstellen(LAUF)["versendet"] == 0 and not TestVersand.GESENDET
    sql("DELETE FROM bericht")
    with monkeypatch.context() as mp:
        mp.setattr(einstellungen(), "mail_adapter", "graph")
        assert monatsbericht_erstellen(LAUF)["fehler"] == 2
    assert monatsbericht_erstellen(LAUF)["versendet"] == 0 and not TestVersand.GESENDET
    r = client.post(f"{API}/berichte/{_bericht_id()}/versenden")
    assert r.json()["anzahl_versendet"] == 2 and len(TestVersand.GESENDET) == 2


def test_w05_hinweise_und_mail_in_der_einzahl(client, testnutzer):
    """H-W4: „1 Lead“, „1 überfällige Wiedervorlage“, „aus 1 Projekt“; Mehrzahl unverändert."""
    sql("UPDATE einstellung SET wert = '1' WHERE schluessel = 'ampel_rot_ab_ueberfaellig'")
    lead("messe", "2026-11-05")
    for _ in range(2):
        lead("planer", "2026-11-05")
    projekt_w("Einzahl", budget=1000, chance=50, monat="2027-01", wv="2026-11-01")
    monatsbericht_erstellen(LAUF)
    als(client, "TGF")
    h = "\n".join(x["text"] for x in get(client, f"/berichte/{_bericht_id()}")["ki_hinweise"])
    assert "„Messe“: 1 Lead, noch keine Umwandlung" in h and "„Planer“: 2 Leads, noch keine Umwandlung" in h
    assert "(1 überfällige Wiedervorlage)" in h
    t = TestVersand.GESENDET[0].text
    assert "TVK: 1 überfällige Wiedervorlage\n" in t and "aus 1 Projekt\n" in t and "aus 0 Projekten\n" in t


@pytest.mark.anforderung("W-02")
def test_w05_rechnungsmarge_im_bericht_nur_mit_gegenstueck_im_monat(client, testnutzer):
    """15.14: Eingang im Oktober, Ausgang im November: kein Prozentwert im Novemberbericht, im Geschäftsjahr zählt das Paar."""
    k = firma("Berichtspaar Kunde GmbH")
    p = projekt_w("Berichtspaar", kunde_id=k)
    rechnung("eingang", firma("Berichtspaar Lieferant AG"), "2026-10-20", 60, projekt_id=p)
    rechnung("ausgang", k, "2026-11-10", 100, projekt_id=p)
    monatsbericht_erstellen(LAUF)
    als(client, "TGF")
    um = get(client, f"/berichte/{_bericht_id()}")["inhalt"]["umsatz_marge"]
    felder = ("umsatz_rechnung", "marge_rechnung_eur", "marge_rechnung_pct", "marge_rechnung_anzahl_ohne_ek", "marge_rechnung_anzahl_ohne_umsatz")
    assert [um["gesamt_monat"][f] for f in felder] == [100.0, 0.0, None, 1, 0]
    assert [um["gesamt_gj"][f] for f in felder] == [100.0, 40.0, 40.0, 0, 0]
    rechte(client, "TGF", **{"preise.ek_sehen": False})
    als(client, "TGF")
    assert "marge_rechnung" not in client.get(f"{API}/berichte/{_bericht_id()}").text

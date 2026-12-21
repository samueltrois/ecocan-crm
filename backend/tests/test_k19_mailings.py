"""Mailings und Serien-E-Mails an Zielgruppen [K-19] [K-14] [T-06]. Nur synthetische Adressen (*.example)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, table, text

from app.config import einstellungen
from app.db import neue_sitzung
from app.integrationen.mailversand import TestVersand
from app.mailing_dienst import faellige_versenden
from tests.hilfen import API, als, firma_anlegen

pytestmark = pytest.mark.anforderung("K-19")

INHALT = "{{briefanrede}},\n\nwir haben neue LED-Leuchten für {{firma.name}} in {{firma.ort}}.\n\nIhr EcoCan-Team"


def ansprechpartner(client, firma_id, nachname, email, anrede="Frau", titel=None, werbung=True, haupt=False, funktion="Einkauf"):
    als(client, "TID")
    daten = {"anrede": anrede, "titel": titel, "nachname": nachname,
             "beschaeftigung": {"firma_id": firma_id, "email": email, "funktion": funktion, "ist_hauptkontakt": haupt}}
    r = client.post(f"{API}/personen", json=daten)
    assert r.status_code == 201, r.text
    p = r.json()
    if werbung:
        r = client.patch(f"{API}/personen/{p['id']}", json={"werbung_erlaubt": True})
        assert r.status_code == 200 and r.json()["werbung_einwilligung_am"], r.text
    return p


@pytest.fixture
def daten(client, testnutzer):
    wien = firma_anlegen(client, "Mailing Wien GmbH", plz="1010", ort="Wien", typen=["kunde"], klassifizierung="a")
    graz = firma_anlegen(client, "Mailing Graz GmbH", plz="8010", ort="Graz", typen=["interessent"], klassifizierung="b")
    a = ansprechpartner(client, wien["id"], "Erlaubt", "erlaubt@mailing-wien.example", titel="Dr.", haupt=True)
    b = ansprechpartner(client, wien["id"], "Ohne", "ohne@mailing-wien.example", anrede="Herr", werbung=False)
    c = ansprechpartner(client, graz["id"], "Grazer", "grazer@mailing-graz.example", anrede="Herr")
    # Person bei zwei Firmen: nur einmal (Hauptkontakt zuerst)
    als(client, "TID")
    r = client.post(f"{API}/personen/{a['id']}/beschaeftigungen", json={"firma_id": graz["id"], "email": "erlaubt@mailing-graz.example"})
    assert r.status_code == 201, r.text
    TestVersand.GESENDET.clear()
    return {"wien": wien, "graz": graz, "a": a, "b": b, "c": c}


def mailing_anlegen(client, zielgruppe, inhalt=INHALT, **weitere):
    als(client, "TID")
    r = client.post(f"{API}/mailings", json={"name": "Frühjahr", "betreff": "Neuheiten für {{firma.name}}", "inhalt": inhalt,
                                             "zielgruppe": zielgruppe, **weitere})
    assert r.status_code == 201, r.text
    return r.json()


def test_k19_vorschau_mit_zielgruppe_und_ausschluss(client, daten):
    m = mailing_anlegen(client, {"plz_beginnt_mit": ["1"]})
    assert m["status"] == "entwurf" and m["zielgruppe"]["plz_beginnt_mit"] == ["1"]
    r = client.get(f"{API}/mailings/{m['id']}/empfaenger-vorschau")
    assert r.status_code == 200, r.text
    v = r.json()
    zeilen = {z["person"]["id"]: z for z in v["empfaenger"]}
    assert set(zeilen) == {daten["a"]["id"], daten["b"]["id"]}
    assert zeilen[daten["a"]["id"]]["status"] == "offen" and zeilen[daten["a"]["id"]]["email"] == "erlaubt@mailing-wien.example"
    assert zeilen[daten["b"]["id"]]["status"] == "ausgeschlossen" and zeilen[daten["b"]["id"]]["grund"] == "kein_einverstaendnis"
    assert v["anzahl_empfaenger"] == 1 and v["anzahl_ausgeschlossen"] == 1
    b = v["beispiel"]
    assert b["betreff"] == "Neuheiten für Mailing Wien GmbH"
    assert b["text"].startswith("Sehr geehrte Frau Dr. Erlaubt,") and "Mailing Wien GmbH in Wien" in b["text"]
    assert "/api/v1/abmelden/" in b["text"]  # Abmelde-Link wird immer angehängt
    # Filter Firmentyp / Klassifizierung
    m2 = mailing_anlegen(client, {"firmentypen": ["interessent"]})
    ids = {z["person"]["id"] for z in client.get(f"{API}/mailings/{m2['id']}/empfaenger-vorschau").json()["empfaenger"]}
    assert ids == {daten["a"]["id"], daten["c"]["id"]}  # a einmal, über die Grazer Beschäftigung


def test_k19_senden_einmal_je_person_mit_mail_und_verlauf(client, daten):
    m = mailing_anlegen(client, {})
    r = client.post(f"{API}/mailings/{m['id']}/senden")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "versendet" and r.json()["zaehler"] == {"offen": 0, "gesendet": 2, "fehler": 0, "ausgeschlossen": 1}
    an = sorted(n.an for n in TestVersand.GESENDET)
    assert an == ["erlaubt@mailing-wien.example", "grazer@mailing-graz.example"]  # Hauptkontakt-Adresse, je Person einmal
    n = next(x for x in TestVersand.GESENDET if x.an.startswith("grazer"))
    assert n.text.startswith("Sehr geehrter Herr Grazer,") and n.kopfzeilen["List-Unsubscribe"].startswith("<http")
    with neue_sitzung() as s:
        mails = s.execute(text("SELECT herkunft, richtung, internet_message_id FROM email_nachricht")).all()
        assert len(mails) == 2 and all(x.herkunft == "crm" and x.richtung == "ausgehend" for x in mails)
    verlauf = client.get(f"{API}/firmen/{daten['graz']['id']}/verlauf").json()["eintraege"]
    assert len(verlauf) == 1 and verlauf[0]["art"]["code"] == "email" and verlauf[0]["betreff"] == "Mailing: Frühjahr"
    assert verlauf[0]["email_nachricht_id"] is not None
    # Kein zweiter Versand
    r = client.post(f"{API}/mailings/{m['id']}/senden")
    assert r.status_code == 409 and r.json()["code"] == "mailing_nicht_offen"
    assert len(TestVersand.GESENDET) == 2
    v = client.get(f"{API}/mailings/{m['id']}/empfaenger-vorschau").json()
    assert sorted(z["status"] for z in v["empfaenger"]) == ["ausgeschlossen", "gesendet", "gesendet"]


def test_k19_abmelden_ohne_login_setzt_widerspruch(client, daten):
    with neue_sitzung() as s:
        token = s.execute(text("SELECT abmelde_token::text FROM person WHERE id = :p"), {"p": daten["c"]["id"]}).scalar()
    client.cookies.clear()
    r = client.get(f"{API}/abmelden/{token}")
    assert r.status_code == 200 and "Abmeldung bestätigt" in r.text
    assert client.get(f"{API}/abmelden/{token}").status_code == 200  # mehrfach aufrufbar
    assert client.get(f"{API}/abmelden/00000000-0000-0000-0000-000000000000").status_code == 404
    assert client.get(f"{API}/abmelden/kein-token").status_code == 404
    with neue_sitzung() as s:
        z = s.execute(text("SELECT werbung_erlaubt, werbung_widerspruch_am FROM person WHERE id = :p"), {"p": daten["c"]["id"]}).one()
        assert z.werbung_erlaubt is False and z.werbung_widerspruch_am is not None
        kanal = s.execute(text("SELECT kanal FROM aenderungsprotokoll WHERE tabelle = 'person' AND datensatz_id = :p ORDER BY id DESC LIMIT 1"),
                          {"p": str(daten["c"]["id"])}).scalar()
        assert kanal == "abmeldung"  # [T-06]
    m = mailing_anlegen(client, {"plz_beginnt_mit": ["8"]})
    z = {x["person"]["id"]: x for x in client.get(f"{API}/mailings/{m['id']}/empfaenger-vorschau").json()["empfaenger"]}
    assert z[daten["c"]["id"]]["grund"] == "widerspruch"


def test_k19_platzhalter_und_zielgruppe_werden_geprueft(client, daten):
    als(client, "TID")
    r = client.post(f"{API}/mailings", json={"name": "x", "betreff": "Hallo {{kunde.geheim}}", "inhalt": "x", "zielgruppe": {}})
    assert r.status_code == 422 and r.json()["code"] == "platzhalter_unbekannt" and r.json()["details"]["platzhalter"] == ["kunde.geheim"]
    r = client.post(f"{API}/mailings", json={"name": "x", "betreff": "b", "inhalt": "x", "zielgruppe": {"status": ["gibtsnicht"]}})
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"
    r = client.post(f"{API}/mailings", json={"name": "x", "betreff": "b", "inhalt": "x", "zielgruppe": {"unbekannt": 1}})
    assert r.status_code == 422
    assert "briefanrede" in client.get(f"{API}/mailings/platzhalter").json()


def test_k19_vorlage_mit_platzhaltern_und_abmelde_link(client, daten):
    als(client, "TID")
    t = client.post(f"{API}/textvorlagen", json={"name": "Newsletter", "betreff": "News für {{person.name}}",
                                                 "inhalt": "{{briefanrede}}\nAbmelden: {{abmelde_link}}"})
    assert t.status_code == 201, t.text
    r = client.post(f"{API}/mailings", json={"name": "Aus Vorlage", "textvorlage_id": t.json()["id"], "zielgruppe": {"firma_ids": [daten["wien"]["id"]]}})
    assert r.status_code == 201, r.text
    b = client.get(f"{API}/mailings/{r.json()['id']}/empfaenger-vorschau").json()["beispiel"]
    assert b["betreff"] == "News für Dr. Erlaubt"
    assert b["text"].count("/api/v1/abmelden/") == 1  # Platzhalter vorhanden: kein zweiter Link


def test_k19_recht_mailing_versenden(client, daten):
    als(client, "TVK")
    assert client.get(f"{API}/mailings").status_code == 403
    assert client.post(f"{API}/mailings", json={"name": "x", "betreff": "b", "inhalt": "x", "zielgruppe": {}}).status_code == 403
    m = mailing_anlegen(client, {})
    als(client, "TVK")
    assert client.post(f"{API}/mailings/{m['id']}/senden").status_code == 403


def test_k19_geplantes_mailing_versendet_der_worker(client, daten):
    m = mailing_anlegen(client, {"plz_beginnt_mit": ["1"]}, geplant_fuer=(datetime.now(UTC) - timedelta(minutes=1)).isoformat())
    assert m["status"] == "geplant"
    zukunft = mailing_anlegen(client, {}, geplant_fuer=(datetime.now(UTC) + timedelta(days=1)).isoformat())
    with neue_sitzung(kanal="job") as s:
        assert faellige_versenden(s) == 1
    assert client.get(f"{API}/mailings/{m['id']}").json()["status"] == "versendet"
    assert client.get(f"{API}/mailings/{zukunft['id']}").json()["status"] == "geplant"
    assert [n.an for n in TestVersand.GESENDET] == ["erlaubt@mailing-wien.example"]
    r = client.post(f"{API}/mailings/{zukunft['id']}/abbrechen")
    assert r.json()["status"] == "abgebrochen"
    assert client.patch(f"{API}/mailings/{zukunft['id']}", json={"name": "y"}).status_code == 409


def test_k19_mailversand_nicht_konfiguriert(client, daten, monkeypatch):
    m = mailing_anlegen(client, {})
    for adapter, code in (("graph", "mailversand_nicht_konfiguriert"), ("smtp", "mailversand_nicht_konfiguriert")):
        monkeypatch.setenv("MAIL_ADAPTER", adapter)
        einstellungen.cache_clear()
        try:
            r = client.post(f"{API}/mailings/{m['id']}/senden")
        finally:
            monkeypatch.delenv("MAIL_ADAPTER")
            einstellungen.cache_clear()
        assert r.status_code == 503 and r.json()["code"] == code
    assert client.get(f"{API}/mailings/{m['id']}").json()["status"] == "entwurf"
    with neue_sitzung() as s:
        assert s.scalar(select(func.count()).select_from(table("mailing_empfaenger"))) == 0


def test_k19_einwilligung_und_widerspruch_ueber_person(client, daten):
    als(client, "TID")
    p = client.patch(f"{API}/personen/{daten['a']['id']}", json={"werbung_erlaubt": False}).json()
    assert p["werbung_erlaubt"] is False and p["werbung_widerspruch_am"] is not None
    p = client.patch(f"{API}/personen/{daten['a']['id']}", json={"werbung_erlaubt": True}).json()
    assert p["werbung_erlaubt"] is True and p["werbung_widerspruch_am"] is None and p["werbung_einwilligung_am"]


def test_k19_zweiter_lauf_beschickt_niemanden_doppelt(client, daten):
    """Auch wenn ein zweiter Versand denselben Stand sieht (gleichzeitiger Klick/Worker), wird je Empfänger
    vor dem Senden gesperrt und neu gelesen: bereits gesendete werden übersprungen."""
    from app.mailing_dienst import angemeldet_fuer, versenden
    from app.modelle import Mailing

    m = mailing_anlegen(client, {})
    assert client.post(f"{API}/mailings/{m['id']}/senden").status_code == 200
    with neue_sitzung(kanal="job") as s:
        mailing = s.get(Mailing, m["id"])
        mailing.status = "entwurf"  # Zustand, den ein paralleler Lauf vor dem Statuswechsel gesehen hätte
        s.commit()
        versenden(s, mailing, angemeldet_fuer(s, mailing.erstellt_von))
    assert len(TestVersand.GESENDET) == 2
    with neue_sitzung() as s:
        assert s.scalar(select(func.count()).select_from(table("email_nachricht"))) == 2

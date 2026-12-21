"""E-Mails aus Outlook automatisch der Firma zuordnen, gesendete und empfangene [K-14] [R-02].
Nur synthetische Beispielmails (Domains *.example) über den Test-Adapter."""

import pytest
from sqlalchemy import func, select, table

from app.config import einstellungen
from app.db import neue_sitzung
from app.email_dienst import alle_abgleichen
from app.integrationen.m365 import TestPostfach
from tests.hilfen import API, als, firma_anlegen, recht_entziehen

pytestmark = pytest.mark.anforderung("K-14")


def anzahl(t: str) -> int:
    with neue_sitzung() as s:
        return s.scalar(select(func.count()).select_from(table(t)))


@pytest.fixture
def postfach():
    TestPostfach.MAILS = None
    yield TestPostfach
    TestPostfach.MAILS = None


@pytest.fixture
def ablage_alle(monkeypatch):
    monkeypatch.setenv("EMAIL_ABLAGE", "alle")
    einstellungen.cache_clear()
    yield
    monkeypatch.delenv("EMAIL_ABLAGE")
    einstellungen.cache_clear()


def firmen(client):
    leuchten = firma_anlegen(client, "Beispiel Leuchten GmbH", website="https://www.beispiel-leuchten.example")
    hallen = firma_anlegen(client, "Musterhallen Bau GmbH", email="info@musterhallen.example")
    als(client, "TID")
    p = client.post(f"{API}/personen", json={"anrede": "Frau", "nachname": "Einkauf",
                                              "beschaeftigung": {"firma_id": leuchten["id"], "email": "einkauf@beispiel-leuchten.example"}})
    assert p.status_code == 201
    return leuchten, hallen, p.json()


def verbinden_und_abgleichen(client, kuerzel="TVK"):
    als(client, kuerzel)
    r = client.post(f"{API}/integrationen/outlook/verbinden")
    assert r.status_code == 201, r.text
    r = client.post(f"{API}/integrationen/outlook/abgleichen")
    assert r.status_code == 200, r.text
    return r.json()


def test_k14_alle_mails_werden_zugeordnet_gesendet_und_empfangen(client, testnutzer, postfach, ablage_alle):
    leuchten, hallen, person = firmen(client)
    e = verbinden_und_abgleichen(client)
    assert e == {"neu": 3, "doppelt": 0, "nicht_zugeordnet": 1, "nicht_aus_crm": 0, "verlaufseintraege": 3}
    mails = client.get(f"{API}/emails", params={"firma_id": leuchten["id"]}).json()["eintraege"]
    assert [m["richtung"] for m in mails] == ["ausgehend", "eingehend"]  # gesendet und empfangen, neueste zuerst
    assert all(m["herkunft"] == "outlook_sync" for m in mails)
    assert mails[1]["absender"] == "einkauf@beispiel-leuchten.example" and mails[1]["firmen"] == [{"id": leuchten["id"], "name": leuchten["name"]}]
    verlauf = client.get(f"{API}/firmen/{leuchten['id']}/verlauf").json()["eintraege"]
    assert {v["art"]["code"] for v in verlauf} == {"email"} and {v["quelle"] for v in verlauf} == {"outlook"}
    assert verlauf[-1]["person"]["id"] == person["id"]  # über die Adresse des Ansprechpartners
    hallen_mail = client.get(f"{API}/emails", params={"firma_id": hallen["id"]}).json()["eintraege"]
    assert [m["betreff"] for m in hallen_mail] == ["Neue Halle Graz"]  # über firma.email
    # Mail ohne Firma (Freemail) wird nicht gespeichert
    assert anzahl("email_nachricht") == 3


def test_k14_keine_doppelten_mails(client, testnutzer, postfach, ablage_alle):
    firmen(client)
    verbinden_und_abgleichen(client, "TVK")
    # zweites Postfach mit denselben Mails (z. B. Kollegin in CC) und erneuter Lauf
    e = verbinden_und_abgleichen(client, "TID")
    assert e["neu"] == 0 and e["doppelt"] == 3
    with neue_sitzung(kanal="job") as s:
        alle_abgleichen(s)  # Worker: Delta-Stand -> nichts Neues
    assert anzahl("email_nachricht") == 3 and anzahl("verlaufseintrag") == 3


def test_k14_eine_mail_an_zwei_firmen_ein_datensatz_zwei_verlaufseintraege(client, testnutzer, postfach, ablage_alle):
    leuchten, hallen, _ = firmen(client)
    postfach.MAILS = [{"internet_message_id": "<zwei@ecocan.example>", "richtung": "ausgehend", "absender": "verkauf@ecocan.example",
                       "empfaenger": ["einkauf@beispiel-leuchten.example", "Info <info@musterhallen.example>"],
                       "betreff": "Einladung Hausmesse", "text": "Wir laden ein.", "gesendet_am": "2026-12-10T10:00:00+01:00"}]
    e = verbinden_und_abgleichen(client)
    assert e["neu"] == 1 and e["verlaufseintraege"] == 2
    m = client.get(f"{API}/emails").json()["eintraege"]
    assert len(m) == 1 and {f["id"] for f in m[0]["firmen"]} == {leuchten["id"], hallen["id"]}


def test_k14_domain_nur_wenn_eindeutig_nie_freemail_oder_eigene(client, testnutzer, postfach, ablage_alle):
    leuchten, _, _ = firmen(client)
    postfach.MAILS = [
        {"internet_message_id": "<d1@x>", "richtung": "eingehend", "absender": "neu@beispiel-leuchten.example", "empfaenger": [],
         "betreff": "Domain", "text": "", "gesendet_am": "2026-12-10T10:00:00+01:00"},
        {"internet_message_id": "<d2@x>", "richtung": "eingehend", "absender": "kollege@ecocan.example", "empfaenger": [],
         "betreff": "Intern", "text": "", "gesendet_am": "2026-12-10T10:00:00+01:00"},
        {"internet_message_id": "<d3@x>", "richtung": "eingehend", "absender": "x@gmx.at", "empfaenger": [],
         "betreff": "Freemail", "text": "", "gesendet_am": "2026-12-10T10:00:00+01:00"},
    ]
    e = verbinden_und_abgleichen(client)
    assert e["neu"] == 1 and e["nicht_zugeordnet"] == 2
    assert [m["betreff"] for m in client.get(f"{API}/emails", params={"firma_id": leuchten["id"]}).json()["eintraege"]] == ["Domain"]


def test_k14_schalter_nur_crm_legt_nur_antworten_auf_crm_mails_ab(client, testnutzer, postfach):
    assert einstellungen().email_ablage == "nur_crm"
    leuchten, _, _ = firmen(client)
    # eine aus dem CRM gesendete Mail (z. B. Mailing, K-19)
    with neue_sitzung(kanal="job") as s:
        from datetime import UTC, datetime

        from app.modelle import EmailNachricht

        s.add(EmailNachricht(internet_message_id="<crm-1@ecocan.example>", richtung="ausgehend", herkunft="crm",
                             absender="crm@ecocan.example", empfaenger=["einkauf@beispiel-leuchten.example"], betreff="Angebot",
                             gesendet_am=datetime.now(UTC), oeffnungen=0))
        s.commit()
    postfach.MAILS = [
        {"internet_message_id": "<antwort@beispiel-leuchten.example>", "richtung": "eingehend", "absender": "einkauf@beispiel-leuchten.example",
         "empfaenger": ["crm@ecocan.example"], "betreff": "AW: Angebot", "text": "Passt.", "gesendet_am": "2026-12-11T10:00:00+01:00",
         "in_reply_to": "<crm-1@ecocan.example>"},
        {"internet_message_id": "<sonst@beispiel-leuchten.example>", "richtung": "eingehend", "absender": "einkauf@beispiel-leuchten.example",
         "empfaenger": ["verkauf@ecocan.example"], "betreff": "Andere Mail", "text": "x", "gesendet_am": "2026-12-11T11:00:00+01:00"},
        {"internet_message_id": "<crm-1@ecocan.example>", "richtung": "ausgehend", "absender": "crm@ecocan.example",
         "empfaenger": ["einkauf@beispiel-leuchten.example"], "betreff": "Angebot", "text": "x", "gesendet_am": "2026-12-11T09:00:00+01:00"},
    ]
    e = verbinden_und_abgleichen(client)
    assert e == {"neu": 1, "doppelt": 1, "nicht_zugeordnet": 0, "nicht_aus_crm": 1, "verlaufseintraege": 1}
    assert client.get(f"{API}/integrationen/outlook").json()["ablage"] == "nur_crm"
    betreffe = [m["betreff"] for m in client.get(f"{API}/emails", params={"firma_id": leuchten["id"]}).json()["eintraege"]]
    assert betreffe == ["AW: Angebot"]


def test_k14_r02_mails_nur_zu_sichtbaren_firmen(client, testnutzer, postfach, ablage_alle):
    leuchten, _, _ = firmen(client)
    verbinden_und_abgleichen(client, "TID")
    mail_id = client.get(f"{API}/emails").json()["eintraege"][0]["id"]
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.get(f"{API}/emails").json()["gesamt"] == 0
    assert client.get(f"{API}/emails/{mail_id}").status_code == 404
    assert client.get(f"{API}/emails", params={"firma_id": leuchten["id"]}).status_code == 404


@pytest.mark.anforderung("K-15")
def test_k14_k15_mail_im_verlauf_zusammenfassen(client, testnutzer, postfach, ablage_alle):
    leuchten, _, _ = firmen(client)
    verbinden_und_abgleichen(client)
    v = client.get(f"{API}/firmen/{leuchten['id']}/verlauf").json()["eintraege"][-1]
    r = client.post(f"{API}/verlauf/{v['id']}/zusammenfassen")
    assert r.status_code == 200 and "Anfrage Hallenbeleuchtung" in r.json()["ki_zusammenfassung"]


def test_k14_graph_nicht_konfiguriert_und_nicht_verbunden(client, testnutzer, monkeypatch):
    als(client, "TVK")
    r = client.post(f"{API}/integrationen/outlook/abgleichen")
    assert r.status_code == 409 and r.json()["code"] == "nicht_verbunden"
    monkeypatch.setenv("M365_ADAPTER", "graph")
    einstellungen.cache_clear()
    try:
        r = client.post(f"{API}/integrationen/outlook/verbinden")
    finally:
        monkeypatch.delenv("M365_ADAPTER")
        einstellungen.cache_clear()
    assert r.status_code == 503 and r.json()["code"] == "m365_nicht_konfiguriert"
    assert client.get(f"{API}/integrationen/outlook").json()["verbunden"] is False

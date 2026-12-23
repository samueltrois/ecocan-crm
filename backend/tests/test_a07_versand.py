"""Angebotsversand aus Vorlage über den Mail-Adapter [A-07] [A-08] [A-03] [R-02] [T-06] (Architektur 12.12).

Mail-Adapter im Testmodus (MAIL_ADAPTER=test). Nur synthetische Testdaten.
"""

from tests.hilfen import oeffnungsverfolgung_an

import email

import pytest

from app.integrationen.mailversand import TestVersand, als_email
from tests.hilfen import API, als, benutzer_id
from tests.hilfen_angebote import angebot_anlegen, grunddaten, pos, positionen, rechte_entziehen, sql

pytestmark = pytest.mark.anforderung("A-07")

GUT = [pos("LED-Panel 60x60", 10, ek_einzel=100, vk_einzel=154.8)]


@pytest.fixture(autouse=True)
def postausgang():
    TestVersand.GESENDET.clear()
    yield


def _person(firma_id: int, email_: str | None = "maria@kunde-beispiel.test", anrede: str = "Frau") -> int:
    p = sql("INSERT INTO person (anrede, vorname, nachname) VALUES (:a, 'Maria', 'Beispiel') RETURNING id", a=anrede)
    return sql("INSERT INTO beschaeftigung (person_id, firma_id, email, funktion) VALUES (:p, :f, :e, 'Einkauf') RETURNING id",
               p=p, f=firma_id, e=email_)


def _bereit(client, liste=GUT, **weitere) -> dict:
    """Angebot mit Ansprechpartner und Positionen (über der Mindestmarge)."""
    d = grunddaten(client)
    bs = _person(d["firma"]["id"])
    a = angebot_anlegen(client, d["firma"]["id"], ansprechpartner_id=bs, gueltig_bis="2099-12-31", **weitere)
    positionen(client, a["id"], liste)
    return a


def _senden(client, angebot_id, **daten):
    return client.post(f"{API}/angebote/{angebot_id}/versenden", json=daten)


def test_a07_a08_versand_aus_standardvorlage(client, testnutzer, startvorlagen):
    oeffnungsverfolgung_an()   # [A-08] Startwert ab 0010 false
    a = _bereit(client)
    r = _senden(client, a["id"])
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["status"] == "versendet" and g["versendet_am"] is not None and g["bearbeitbar"] is False
    assert g["annahme"]["link"].endswith("/annahme/" + sql("SELECT annahme_token::text FROM angebot WHERE id = :a", a=a["id"]))
    assert g["nachfass"]["stufe"] == 0 and g["nachfass"]["naechstes_am"] is not None   # heute + 7 (nachfass_tage[0])
    assert sql("SELECT naechstes_nachfassen_am - current_date FROM angebot WHERE id = :a", a=a["id"]) == 7
    # genau eine Mail im Adapter, Text- und HTML-Teil, Reply-To = Ersteller
    assert len(TestVersand.GESENDET) == 1
    n = TestVersand.GESENDET[0]
    assert n.an == "maria@kunde-beispiel.test" and n.betreff == f"Ihr Angebot {a['nummer']}"
    assert n.text.startswith("Sehr geehrte Frau Beispiel,") and g["annahme"]["link"] in n.text and "{{" not in n.text
    assert "gültig bis 31.12.2099" in n.text
    assert n.antwort_an == sql("SELECT email FROM benutzer WHERE kuerzel = 'TVK'")
    m = email.message_from_bytes(als_email(n).as_bytes())
    assert m.get_content_type() == "multipart/alternative"
    assert [t.get_content_type() for t in m.get_payload()] == ["text/plain", "text/html"]
    # email_nachricht mit angebot_id, textvorlage_id und tracking_token; Pixel im HTML-Teil (Einstellung an)
    zeile = sql("SELECT json_build_object('vorlage', textvorlage_id, 'token', tracking_token::text, 'herkunft', herkunft, "
                "'richtung', richtung) FROM email_nachricht WHERE angebot_id = :a", a=a["id"])
    assert zeile["vorlage"] == startvorlagen["email"] and zeile["herkunft"] == "crm" and zeile["richtung"] == "ausgehend"
    assert f'/api/v1/t/{zeile["token"]}.gif' in n.html and f'<a href="{g["annahme"]["link"]}">' in n.html
    # Verlaufseintrag Art email an Firma
    assert sql("SELECT count(*) FROM verlaufseintrag v JOIN email_nachricht e ON e.id = v.email_nachricht_id "
               "WHERE e.angebot_id = :a AND v.firma_id = :f", a=a["id"], f=g["firma"]["id"]) == 1


@pytest.mark.anforderung("A-08")
def test_a07_a08_ohne_oeffnungsverfolgung_kein_pixel(client, testnutzer, startvorlagen):
    sql("UPDATE einstellung SET wert = 'false' WHERE schluessel = 'angebot_oeffnung_verfolgen'")
    a = _bereit(client)
    assert _senden(client, a["id"]).status_code == 200
    n = TestVersand.GESENDET[0]
    assert n.html is not None and "/api/v1/t/" not in n.html


def test_a07_eigener_text_platzhalter_und_link_wird_angehaengt(client, testnutzer):
    a = _bereit(client, einleitung="x")
    r = _senden(client, a["id"], betreff="Angebot {{angebot.nummer}} für {{firma.name}}",
                inhalt="{{briefanrede}},\nSumme {{angebot.summe_netto}} vom {{angebot.datum}}.\n{{verkaeufer.name}}")
    assert r.status_code == 200, r.text
    n = TestVersand.GESENDET[0]
    assert n.betreff == f"Angebot {a['nummer']} für Angebot Kunde GmbH"
    assert "Summe 1.548,00 € vom 22.12.2026." in n.text
    assert n.text.rstrip().endswith(r.json()["annahme"]["link"])   # Link fehlte -> angehängt
    assert sql("SELECT textvorlage_id FROM email_nachricht WHERE angebot_id = :a", a=a["id"]) is None
    r = _senden(client, a["id"], betreff="B", inhalt="{{abmelde_link}}", erneut=True)
    assert r.status_code == 422 and r.json()["code"] == "platzhalter_unbekannt"


@pytest.mark.anforderung("A-03")
def test_a07_a03_ohne_gueltige_freigabe_kein_versand(client, testnutzer, startvorlagen):
    a = _bereit(client, [pos("Billig", 10, ek_einzel=100, vk_einzel=110)])
    r = _senden(client, a["id"])
    assert r.status_code == 409 and r.json()["code"] == "mindestmarge_freigabe_noetig" and r.json()["details"]["gruende"]
    assert len(TestVersand.GESENDET) == 0
    assert sql("SELECT count(*) FROM email_nachricht WHERE angebot_id = :a", a=a["id"]) == 0
    assert sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == "entwurf"
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    als(client, "TGF")
    client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"})
    als(client, "TVK")
    r = _senden(client, a["id"])
    assert r.status_code == 200 and r.json()["status"] == "versendet"


@pytest.mark.anforderung("R-02")
def test_a07_r02_ohne_ek_recht_keine_gruende(client, testnutzer, startvorlagen):
    a = _bereit(client, [pos("Billig", 10, ek_einzel=100, vk_einzel=110)])
    rechte_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    r = _senden(client, a["id"])
    assert r.status_code == 409 and r.json()["code"] == "mindestmarge_freigabe_noetig" and "gruende" not in r.json()["details"]


@pytest.mark.anforderung("A-08")
def test_a07_a08_gueltig_bis_pflicht_und_nicht_abgelaufen(client, testnutzer, startvorlagen):
    a = _bereit(client)
    sql("UPDATE angebot SET gueltig_bis = NULL WHERE id = :a", a=a["id"])
    r = _senden(client, a["id"])
    assert r.status_code == 422 and r.json()["details"][0]["feld"] == "gueltig_bis"
    sql("UPDATE angebot SET gueltig_bis = current_date - 1, datum = current_date - 10 WHERE id = :a", a=a["id"])
    r = _senden(client, a["id"])
    assert r.status_code == 409 and r.json()["code"] == "abgelaufen"
    assert len(TestVersand.GESENDET) == 0


def test_a07_status_erneut_und_keine_positionen(client, testnutzer, startvorlagen):
    a = _bereit(client)
    assert _senden(client, a["id"]).status_code == 200
    token = sql("SELECT annahme_token::text FROM angebot WHERE id = :a", a=a["id"])
    plan = sql("SELECT naechstes_nachfassen_am FROM angebot WHERE id = :a", a=a["id"])
    r = _senden(client, a["id"])
    assert r.status_code == 409 and r.json()["code"] == "bereits_versendet"
    # zweite Person derselben Firma, erneut=true: Token und Nachfass bleiben, neuer Tracking-Token
    zweite = _person(a["firma"]["id"], "zweite@kunde-beispiel.test", anrede="Herr")
    r = _senden(client, a["id"], an_beschaeftigung_id=zweite, erneut=True)
    assert r.status_code == 200, r.text
    assert TestVersand.GESENDET[-1].an == "zweite@kunde-beispiel.test" and TestVersand.GESENDET[-1].text.startswith("Sehr geehrter Herr")
    assert sql("SELECT annahme_token::text FROM angebot WHERE id = :a", a=a["id"]) == token
    assert sql("SELECT naechstes_nachfassen_am FROM angebot WHERE id = :a", a=a["id"]) == plan
    assert sql("SELECT count(DISTINCT tracking_token) FROM email_nachricht WHERE angebot_id = :a", a=a["id"]) == 2
    # storniert: kein Versand
    assert client.patch(f"{API}/angebote/{a['id']}", json={"status": "storniert"}).status_code == 200
    r = _senden(client, a["id"], erneut=True)
    assert r.status_code == 409 and r.json()["code"] == "angebot_status"
    # ohne Pflichtposition
    b = angebot_anlegen(client, a["firma"]["id"], ansprechpartner_id=zweite)
    r = _senden(client, b["id"])
    assert r.status_code == 422 and r.json()["code"] == "keine_positionen"


def test_a07_empfaenger_pruefungen(client, testnutzer, startvorlagen):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], GUT)
    r = _senden(client, a["id"])
    assert r.status_code == 422 and r.json()["code"] == "empfaenger_fehlt"
    ohne_mail = _person(d["firma"]["id"], None)
    r = _senden(client, a["id"], an_beschaeftigung_id=ohne_mail)
    assert r.status_code == 422 and r.json()["code"] == "empfaenger_fehlt"
    from tests.hilfen import firma_anlegen

    fremd = _person(firma_anlegen(client, "Andere Firma GmbH")["id"])
    als(client, "TVK")
    r = _senden(client, a["id"], an_beschaeftigung_id=fremd)
    assert r.status_code == 422 and r.json()["code"] == "ansprechpartner_falsche_firma"
    anonym = _person(d["firma"]["id"], "anonym@kunde-beispiel.test")
    sql("UPDATE person SET anonymisiert_am = now() WHERE id = (SELECT person_id FROM beschaeftigung WHERE id = :b)", b=anonym)
    r = _senden(client, a["id"], an_beschaeftigung_id=anonym)
    assert r.status_code == 422 and r.json()["code"] == "empfaenger_fehlt"
    assert len(TestVersand.GESENDET) == 0


def test_a07_anhang_lexware_pdf_aus_dokumenten_des_angebots(client, testnutzer, startvorlagen):
    a = _bereit(client)
    r = client.post(f"{API}/dokumente", data={"angebot_id": a["id"], "kategorie": "angebot_pdf"},
                    files={"datei": ("Angebot AG3459.pdf", b"%PDF-1.4 synthetisch", "application/pdf")})
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["angebot_id"] == a["id"] and doc["firma_id"] == a["firma"]["id"] and doc["kategorie"]["code"] == "angebot_pdf"
    liste = client.get(f"{API}/dokumente", params={"angebot_id": a["id"]}).json()
    assert [x["id"] for x in liste["eintraege"]] == [doc["id"]]
    # fremdes Dokument (nur an der Firma) ist kein Anhang des Angebots
    als(client, "TID")
    fremd = client.post(f"{API}/dokumente", data={"firma_id": a["firma"]["id"]},
                        files={"datei": ("plan.pdf", b"%PDF-1.4 anderes", "application/pdf")}).json()
    als(client, "TVK")
    r = _senden(client, a["id"], anhaenge=[doc["id"], fremd["id"]])
    assert r.status_code == 422 and r.json()["code"] == "anhang_unbekannt" and r.json()["details"]["dokument_ids"] == [fremd["id"]]
    r = _senden(client, a["id"], anhaenge=[doc["id"]])
    assert r.status_code == 200, r.text
    n = TestVersand.GESENDET[0]
    assert n.anhaenge == [("Angebot AG3459.pdf", "application/pdf", b"%PDF-1.4 synthetisch")]
    m = email.message_from_bytes(als_email(n).as_bytes())
    assert m.get_content_type() == "multipart/mixed"
    assert [t.get_filename() for t in m.walk() if t.get_filename()] == ["Angebot AG3459.pdf"]


@pytest.mark.anforderung("R-01")
def test_a07_r01_dokument_am_angebot_nur_mit_angebot_bearbeiten(client, testnutzer):
    a = _bereit(client)
    als(client, "TEA")
    r = client.post(f"{API}/dokumente", data={"angebot_id": a["id"]}, files={"datei": ("x.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 403


def test_a07_mailadapter_fehler_rollt_alles_zurueck(client, testnutzer, startvorlagen, monkeypatch):
    a = _bereit(client)

    def kaputt(self, n):
        raise OSError("SMTP weg")

    monkeypatch.setattr(TestVersand, "senden", kaputt)
    r = _senden(client, a["id"])
    assert r.status_code == 503 and r.json()["code"] == "mailversand_fehlgeschlagen"
    assert sql("SELECT status || '|' || coalesce(annahme_token::text, '-') FROM angebot WHERE id = :a", a=a["id"]) == "entwurf|-"
    assert sql("SELECT count(*) FROM email_nachricht WHERE angebot_id = :a", a=a["id"]) == 0
    assert sql("SELECT count(*) FROM verlaufseintrag WHERE firma_id = :f", f=a["firma"]["id"]) == 0


def test_a07_mailversand_nicht_konfiguriert(client, testnutzer, startvorlagen, monkeypatch):
    from app.config import einstellungen

    a = _bereit(client)
    monkeypatch.setenv("MAIL_ADAPTER", "graph")
    einstellungen.cache_clear()
    try:
        r = _senden(client, a["id"])
    finally:
        monkeypatch.delenv("MAIL_ADAPTER")
        einstellungen.cache_clear()
    assert r.status_code == 503 and r.json()["code"] == "mailversand_nicht_konfiguriert"
    assert sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == "entwurf"


def test_a07_versand_vorschau(client, testnutzer, startvorlagen):
    a = _bereit(client)
    r = client.get(f"{API}/angebote/{a['id']}/versand-vorschau")
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["an"] == "maria@kunde-beispiel.test" and v["betreff"] == f"Ihr Angebot {a['nummer']}"
    assert "Link zur Annahmeseite" in v["text"] and "/api/v1/t/" not in v["html"]
    assert sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == "entwurf" and len(TestVersand.GESENDET) == 0
    assert client.get(f"{API}/angebote/{a['id']}/versand-vorschau", params={"textvorlage_id": 999999}).status_code == 404


@pytest.mark.anforderung("T-06")
def test_a07_t06_versand_im_protokoll(client, testnutzer, startvorlagen):
    a = _bereit(client)
    _senden(client, a["id"])
    assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'angebot' AND datensatz_id = :i AND kanal = 'web' "
               "AND alt->>'status' = 'entwurf' AND neu->>'status' = 'versendet' AND benutzer_id = :b",
               i=str(a["id"]), b=benutzer_id("TVK")) == 1


# ---------------------------------------------------------------- POST /emails [A-07]


def _mail(client, **daten):
    return client.post(f"{API}/emails", json=daten)


def test_a07_allgemeine_mail_aus_vorlage_ohne_angebot(client, testnutzer):
    d = grunddaten(client)
    bs = _person(d["firma"]["id"])
    als(client, "TID")
    t = client.post(f"{API}/textvorlagen", json={"art": "email", "name": "Termin", "betreff": "Termin bei {{firma.name}}",
                                                 "inhalt": "{{briefanrede}},\nwir melden uns.\n"}).json()
    r = _mail(client, beschaeftigung_id=bs, textvorlage_id=t["id"])
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["betreff"] == "Termin bei Angebot Kunde GmbH" and m["inhalt_text"].startswith("Sehr geehrte Frau Beispiel,")
    assert m["firmen"] == [{"id": d["firma"]["id"], "name": "Angebot Kunde GmbH"}] and len(m["verlauf_ids"]) == 1
    assert sql("SELECT textvorlage_id = :t AND tracking_token IS NULL AND angebot_id IS NULL FROM email_nachricht WHERE id = :i",
               t=t["id"], i=m["id"]) is True
    assert "/api/v1/t/" not in TestVersand.GESENDET[0].html   # Pixel nur mit angebot_id
    # Angebots-Platzhalter ohne Angebot -> 422
    r = _mail(client, beschaeftigung_id=bs, betreff="x", inhalt="{{angebot.nummer}}")
    assert r.status_code == 422 and r.json()["code"] == "platzhalter_unbekannt"


def test_a07_allgemeine_mail_mit_angebot_und_pixel(client, testnutzer, startvorlagen):
    oeffnungsverfolgung_an()   # [A-08] Startwert ab 0010 false
    a = _bereit(client)
    assert _senden(client, a["id"]).status_code == 200
    bs = sql("SELECT ansprechpartner_id FROM angebot WHERE id = :a", a=a["id"])
    r = _mail(client, beschaeftigung_id=bs, angebot_id=a["id"], betreff="Rückfrage zu {{angebot.nummer}}",
              inhalt="{{briefanrede}},\nhier nochmals der Link: {{angebot.annahme_link}}")
    assert r.status_code == 201, r.text
    n = TestVersand.GESENDET[-1]
    assert n.betreff == f"Rückfrage zu {a['nummer']}" and "/annahme/" in n.text
    token = sql("SELECT tracking_token::text FROM email_nachricht WHERE id = :i", i=r.json()["id"])
    assert token and f"/api/v1/t/{token}.gif" in n.html


def test_a07_allgemeine_mail_rechte_und_annahme_link_vor_versand(client, testnutzer):
    d = grunddaten(client)
    bs = _person(d["firma"]["id"])
    a = angebot_anlegen(client, d["firma"]["id"], ansprechpartner_id=bs)
    r = _mail(client, beschaeftigung_id=bs, angebot_id=a["id"], betreff="x", inhalt="{{angebot.annahme_link}}")
    assert r.status_code == 409 and r.json()["code"] == "angebot_status"
    als(client, "TEA")   # ohne firma.bearbeiten
    assert _mail(client, beschaeftigung_id=bs, betreff="x", inhalt="y").status_code == 403
    rechte_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    r = _mail(client, beschaeftigung_id=bs, betreff="x", inhalt="y")
    assert r.status_code == 404
    assert len(TestVersand.GESENDET) == 0


@pytest.mark.anforderung("T-08")
def test_a07_t08_mcp_token_darf_nicht_versenden_exportieren_oder_anlegen(client, testnutzer, startvorlagen):
    a = _bereit(client)
    als(client, "TGF")
    r = client.post(f"{API}/auth/token", json={"name": "Claude Desktop", "art": "mcp"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    for methode, pfad, body in (
        ("POST", f"{API}/angebote/{a['id']}/versenden", {}),
        ("POST", f"{API}/angebote/{a['id']}/export", {}),
        ("POST", f"{API}/artikel", {"bezeichnung": "x"}),
        ("POST", f"{API}/textvorlagen", {"name": "x", "inhalt": "y"}),
        ("PATCH", f"{API}/textvorlagen/{startvorlagen['email']}", {"name": "y"}),
        ("POST", f"{API}/lexware-exportprofile", {"name": "x", "spalten": [{"ueberschrift": "a", "quelle": "position.text"}]}),
        ("POST", f"{API}/emails", {"beschaeftigung_id": 1, "betreff": "x", "inhalt": "y"}),
    ):
        r = client.request(methode, pfad, json=body, headers=h)
        assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf", (pfad, r.text)
    assert client.get(f"{API}/lexware-exportprofile", headers=h).status_code == 200   # lesen geht
    assert len(TestVersand.GESENDET) == 0 and sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == "entwurf"

"""Automatischer Nachfass (Worker-Job) und Nachfass von Hand stoppen/fortsetzen [A-08] [A-07] [T-06] [T-08] (Architektur 12.12).

Mail-Adapter im Testmodus. Der Job bekommt einen Stichtag, damit die Tests nicht vom Kalender abhängen.
Nur synthetische Testdaten.
"""

from tests.hilfen import oeffnungsverfolgung_an

import email
from datetime import date, timedelta

import pytest

from app.integrationen.mailversand import TestVersand, als_email
from app.worker.jobs import JOBS, nachfass_versenden
from tests.hilfen import API, als, benutzer_id
from tests.test_a08_oeffnung_annahme import versendet
from tests.hilfen_angebote import sql

pytestmark = pytest.mark.anforderung("A-08")


@pytest.fixture(autouse=True)
def postausgang():
    TestVersand.GESENDET.clear()
    yield


def tag(n: int) -> date:
    return sql("SELECT current_date") + timedelta(days=n)


def _angebot(aid: int) -> dict:
    return sql("SELECT row_to_json(a) FROM (SELECT status, nachfass_stufe, naechstes_nachfassen_am FROM angebot WHERE id = :a) a", a=aid)


def _nachfass_mails(aid: int) -> list[str]:
    ids = sql("SELECT coalesce(string_agg(internet_message_id, ' ' ORDER BY id), '') FROM email_nachricht "
              "WHERE angebot_id = :a AND internet_message_id LIKE '%nachfass%'", a=aid)
    return ids.split() if ids else []


def _benachrichtigungen(art: str) -> int:
    return sql("SELECT count(*) FROM benachrichtigung WHERE art = :a AND benutzer_id = :b", a=art, b=benutzer_id("TVK"))


def test_a08_nachfass_job_ist_taeglich_um_8_und_umgesetzt():
    j = next(j for j in JOBS if j.id == "nachfass")
    assert j.platzhalter is False and j.parameter == {"hour": 8, "minute": 0} and j.kennungen == "A-08"


def test_a08_nachfass_zwei_stufen_mit_vorlage_pixel_und_ende(client, testnutzer, startvorlagen):
    oeffnungsverfolgung_an()   # [A-08] Startwert ab 0010 false
    a = versendet(client)
    TestVersand.GESENDET.clear()
    # vor dem Termin: nichts
    assert nachfass_versenden(tag(6))["gesendet"] == 0 and len(TestVersand.GESENDET) == 0
    # Stufe 1 an Tag 7
    e = nachfass_versenden(tag(7))
    assert e["gesendet"] == 1, e
    z = _angebot(a["id"])
    assert z["nachfass_stufe"] == 1 and z["naechstes_nachfassen_am"] == tag(14).isoformat()
    assert _nachfass_mails(a["id"]) == [f"<angebot-{a['id']}-nachfass-1@ecocan.example>"]
    n = TestVersand.GESENDET[-1]
    assert n.an == "maria@kunde-beispiel.test" and a["nummer"] in n.betreff
    assert n.text.startswith("Sehr geehrte Frau Beispiel,") and "/annahme/" + a["token"] in n.text and "{{" not in n.text
    assert n.antwort_an == "verkauf.test@ecocan.example"
    tracking = sql("SELECT tracking_token::text FROM email_nachricht WHERE internet_message_id LIKE '%nachfass-1%'")
    assert tracking != a["tracking"] and f"/api/v1/t/{tracking}.gif" in n.html
    m = email.message_from_bytes(als_email(n).as_bytes())
    assert m["Message-ID"] == f"<angebot-{a['id']}-nachfass-1@ecocan.example>"
    assert sql("SELECT textvorlage_id FROM email_nachricht WHERE internet_message_id LIKE '%nachfass-1%'") == startvorlagen["nachfass"]
    # zweiter Lauf am selben Tag: keine zweite Mail
    assert nachfass_versenden(tag(7))["gesendet"] == 0 and len(TestVersand.GESENDET) == 1
    # Stufe 2 an Tag 14, danach keine weitere; Ersteller bekommt angebot_nachfass_ende
    assert nachfass_versenden(tag(14))["gesendet"] == 1
    z = _angebot(a["id"])
    assert z["nachfass_stufe"] == 2 and z["naechstes_nachfassen_am"] is None
    assert _benachrichtigungen("angebot_nachfass_ende") == 1
    assert nachfass_versenden(tag(21))["gesendet"] == 0 and nachfass_versenden(tag(60))["gesendet"] == 0
    assert len(_nachfass_mails(a["id"])) == 2 and len(TestVersand.GESENDET) == 2
    # Anzeige im Angebot: Mails und Stufe
    als(client, "TVK")
    g = client.get(f"{API}/angebote/{a['id']}").json()
    assert len(g["mails"]) == 3 and g["nachfass"] == {"stufe": 2, "naechstes_am": None, "stufen_gesamt": 2, "gestoppt_grund": "alle_stufen"}


def test_a08_nachfass_nie_zwei_stufen_am_selben_tag(client, testnutzer, startvorlagen):
    """Lief der Job länger nicht, holt er nur eine Stufe nach; die nächste kommt frühestens am Folgetag."""
    a = versendet(client)
    TestVersand.GESENDET.clear()
    assert nachfass_versenden(tag(20))["gesendet"] == 1
    assert _angebot(a["id"])["naechstes_nachfassen_am"] == tag(21).isoformat()
    assert nachfass_versenden(tag(20))["gesendet"] == 0
    assert nachfass_versenden(tag(21))["gesendet"] == 1 and len(TestVersand.GESENDET) == 2


def test_a08_nachfass_stufe_schon_vorhanden_keine_zweite_mail(client, testnutzer, startvorlagen):
    """Deterministische internet_message_id: gibt es die Stufe schon (paralleler Lauf), wird nicht erneut gesendet."""
    a = versendet(client)
    TestVersand.GESENDET.clear()
    sql("INSERT INTO email_nachricht (internet_message_id, richtung, herkunft, absender, empfaenger, gesendet_am, angebot_id) "
        "VALUES (:m, 'ausgehend', 'crm', 'crm@ecocan.example', '[]', now(), :a)",
        m=f"<angebot-{a['id']}-nachfass-1@ecocan.example>", a=a["id"])
    e = nachfass_versenden(tag(7))
    assert e["gesendet"] == 0 and e["uebersprungen"] == 1 and len(TestVersand.GESENDET) == 0
    assert _angebot(a["id"])["nachfass_stufe"] == 0


@pytest.mark.parametrize("status", ["angenommen", "abgelehnt", "storniert"])
def test_a08_nachfass_stoppt_bei_angenommen_abgelehnt_storniert(client, testnutzer, startvorlagen, status):
    a = versendet(client)
    TestVersand.GESENDET.clear()
    if status == "angenommen":
        client.cookies.clear()
        assert client.post(f"{API}/annahme/{a['token']}", json={"name": "Maria Beispiel", "bestaetigt": True}).status_code == 200
    else:
        sql("UPDATE angebot SET status = :s WHERE id = :a", s=status, a=a["id"])
    assert _angebot(a["id"])["naechstes_nachfassen_am"] is None   # Trigger
    assert nachfass_versenden(tag(7))["gesendet"] == 0 and nachfass_versenden(tag(14))["gesendet"] == 0
    assert len(TestVersand.GESENDET) == 0 and _nachfass_mails(a["id"]) == []


def test_a08_nachfass_stoppt_nach_gueltig_bis(client, testnutzer, startvorlagen):
    a = versendet(client)
    TestVersand.GESENDET.clear()
    sql("UPDATE angebot SET gueltig_bis = current_date + 5 WHERE id = :a", a=a["id"])
    e = nachfass_versenden(tag(7))
    assert e["abgelaufen"] == 1 and e["gesendet"] == 0 and len(TestVersand.GESENDET) == 0
    assert _angebot(a["id"])["naechstes_nachfassen_am"] is None
    assert _benachrichtigungen("angebot_abgelaufen") == 1


def test_a08_nachfass_ohne_empfaenger_oder_vorlage_meldet_fehler_einmal(client, testnutzer, startvorlagen):
    a = versendet(client)
    TestVersand.GESENDET.clear()
    sql("UPDATE person SET anonymisiert_am = now() WHERE id = (SELECT person_id FROM beschaeftigung WHERE id = :b)",
        b=a["ansprechpartner"]["id"])
    e = nachfass_versenden(tag(7))
    assert e["fehler_empfaenger"] == 1 and len(TestVersand.GESENDET) == 0
    assert _angebot(a["id"])["naechstes_nachfassen_am"] is None
    assert sql("SELECT schluessel FROM benachrichtigung WHERE art = 'angebot_nachfass_fehler'") == f"angebot_nachfass_fehler:{a['id']}:1"


def test_a08_nachfass_ohne_standardvorlage_meldet_fehler(client, testnutzer, startvorlagen):
    a = versendet(client)
    TestVersand.GESENDET.clear()
    sql("UPDATE textvorlage SET ist_standard = false WHERE art = 'nachfass'")
    e = nachfass_versenden(tag(7))
    assert e["fehler_empfaenger"] == 1 and len(TestVersand.GESENDET) == 0
    assert _benachrichtigungen("angebot_nachfass_fehler") == 1


def test_a08_nachfass_adapterfehler_bricht_lauf_nicht_ab(client, testnutzer, startvorlagen, monkeypatch):
    a = versendet(client)
    # zweites Angebot derselben Firma, an eine andere Adresse
    fid = a["firma"]["id"]
    p2 = sql("INSERT INTO person (anrede, vorname, nachname) VALUES ('Herr', 'Paul', 'Probe') RETURNING id")
    bs2 = sql("INSERT INTO beschaeftigung (person_id, firma_id, email) VALUES (:p, :f, 'paul@kunde-beispiel.test') RETURNING id", p=p2, f=fid)
    als(client, "TVK")
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={})
    assert r.status_code == 201, r.text
    a2 = r.json()
    assert client.patch(f"{API}/angebote/{a2['id']}", json={"ansprechpartner_id": bs2, "gueltig_bis": "2099-12-31"}).status_code == 200
    assert client.post(f"{API}/angebote/{a2['id']}/versenden", json={}).status_code == 200
    TestVersand.GESENDET.clear()
    echt = TestVersand.senden

    def senden(self, n):
        if n.an == "maria@kunde-beispiel.test":
            raise RuntimeError("SMTP nicht erreichbar")
        return echt(self, n)

    monkeypatch.setattr(TestVersand, "senden", senden)
    e = nachfass_versenden(tag(7))
    assert e["gesendet"] == 1 and e["fehler"] == 1, e
    assert [n.an for n in TestVersand.GESENDET] == ["paul@kunde-beispiel.test"]
    # das gescheiterte Angebot bleibt fällig (nichts gespeichert), beim nächsten Lauf neuer Versuch
    assert _angebot(a["id"])["nachfass_stufe"] == 0 and _nachfass_mails(a["id"]) == []
    monkeypatch.setattr(TestVersand, "senden", echt)
    assert nachfass_versenden(tag(7))["gesendet"] == 1 and _angebot(a["id"])["nachfass_stufe"] == 1


# ---------------------------------------------------------------- von Hand


def test_a08_nachfass_von_hand_stoppen_und_fortsetzen(client, testnutzer, startvorlagen):
    a = versendet(client)
    als(client, "TVK")
    r = client.post(f"{API}/angebote/{a['id']}/nachfass-stoppen")
    assert r.status_code == 200, r.text
    assert r.json()["nachfass"]["naechstes_am"] is None
    assert sql("SELECT count(*) FROM verlaufseintrag WHERE betreff LIKE 'Nachfass zu Angebot % gestoppt'") == 1
    assert nachfass_versenden(tag(7))["gesendet"] == 0
    # fortsetzen: Stufe 1 ab heute + 7 (Abstand zur vorigen Stufe = nachfass_tage[0])
    r = client.post(f"{API}/angebote/{a['id']}/nachfass-fortsetzen")
    assert r.status_code == 200 and r.json()["nachfass"]["naechstes_am"] == tag(7).isoformat()
    assert nachfass_versenden(tag(7))["gesendet"] == 1
    # nach Stufe 1 stoppen und fortsetzen: heute + (14 - 7)
    client.post(f"{API}/angebote/{a['id']}/nachfass-stoppen")
    r = client.post(f"{API}/angebote/{a['id']}/nachfass-fortsetzen")
    assert r.json()["nachfass"]["naechstes_am"] == tag(7).isoformat()
    sql("UPDATE angebot SET naechstes_nachfassen_am = current_date WHERE id = :a", a=a["id"])
    assert nachfass_versenden(tag(0))["gesendet"] == 1
    r = client.post(f"{API}/angebote/{a['id']}/nachfass-fortsetzen")
    assert r.status_code == 409 and r.json()["code"] == "nachfass_ende"


def test_a08_nachfass_von_hand_nur_bei_versendet(client, testnutzer, startvorlagen):
    a = versendet(client)
    sql("UPDATE angebot SET status = 'abgelehnt' WHERE id = :a", a=a["id"])
    als(client, "TVK")
    for pfad in ("nachfass-stoppen", "nachfass-fortsetzen"):
        r = client.post(f"{API}/angebote/{a['id']}/{pfad}")
        assert r.status_code == 409 and r.json()["code"] == "angebot_status"
    # fremde Firma bzw. unbekannt: 404
    assert client.post(f"{API}/angebote/999999/nachfass-stoppen").status_code == 404


@pytest.mark.anforderung("T-08")
def test_a08_t08_mcp_token_darf_nachfass_nicht_steuern(client, testnutzer, startvorlagen):
    a = versendet(client)
    als(client, "TGF")
    r = client.post(f"{API}/auth/token", json={"name": "Claude Desktop", "art": "mcp"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    for pfad in ("nachfass-stoppen", "nachfass-fortsetzen"):
        r = client.post(f"{API}/angebote/{a['id']}/{pfad}", headers=h)
        assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf"
    assert _angebot(a["id"])["naechstes_nachfassen_am"] is not None


# ---------------------------------------------------------------- Nachfass-Mail im Firmenverlauf (12.16, Befund B-A2)


def _system_eintraege(aid: int) -> list[dict]:
    return sql("SELECT coalesce(json_agg(v ORDER BY v.id), '[]') FROM (SELECT v.id, v.firma_id, v.projekt_id, v.person_id, "
               "w.code AS art, v.betreff, v.quelle, v.email_nachricht_id, v.erfasst_von, v.zeitpunkt = m.gesendet_am AS zeit_ok "
               "FROM verlaufseintrag v JOIN auswahlwert w ON w.id = v.art_id JOIN email_nachricht m ON m.id = v.email_nachricht_id "
               "WHERE m.angebot_id = :a AND m.internet_message_id LIKE '%nachfass%') v", a=aid)


@pytest.mark.anforderung("K-14")
def test_k14_a08_nachfass_mail_steht_im_firmenverlauf_und_in_emails(client, testnutzer, startvorlagen):
    a = versendet(client, mit_projekt=True)
    fid = a["firma"]["id"]
    person_id = sql("SELECT person_id FROM beschaeftigung WHERE id = :b", b=a["ansprechpartner"]["id"])
    assert nachfass_versenden(tag(7))["gesendet"] == 1
    mail_id = sql("SELECT id FROM email_nachricht WHERE internet_message_id LIKE '%nachfass-1%'")
    betreff_mail = sql("SELECT betreff FROM email_nachricht WHERE id = :m", m=mail_id)
    projekt_id = sql("SELECT projekt_id FROM angebot WHERE id = :a", a=a["id"])
    assert projekt_id is not None
    [e] = _system_eintraege(a["id"])
    assert e == {"id": e["id"], "firma_id": fid, "projekt_id": projekt_id, "person_id": person_id, "art": "email",
                 "betreff": f"Angebot {a['nummer']} Nachfass (Stufe 1): {betreff_mail}", "quelle": "system",
                 "email_nachricht_id": mail_id, "erfasst_von": benutzer_id("TVK"), "zeit_ok": True}
    # [T-06] protokolliert mit Kanal job
    assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'verlaufseintrag' AND kanal = 'job' "
               "AND (neu ->> 'quelle') = 'system'") == 1
    # sichtbar über die API: GET /emails?firma_id= und Firmenverlauf
    als(client, "TVK")
    mails = client.get(f"{API}/emails", params={"firma_id": fid}).json()["eintraege"]
    assert mail_id in [m["id"] for m in mails]
    verlauf = client.get(f"{API}/firmen/{fid}/verlauf").json()["eintraege"]
    v = next(e for e in verlauf if e["email_nachricht_id"] == mail_id)
    assert v["quelle"] == "system" and v["art"]["code"] == "email" and v["person"]["id"] == person_id
    assert v["erfasst_von"]["kuerzel"] == "TVK"
    # der automatische Eintrag stoppt den Nachfass nicht (gestoppt_grund bleibt leer)
    g = client.get(f"{API}/angebote/{a['id']}").json()
    assert g["nachfass"]["gestoppt_grund"] is None and g["nachfass"]["stufe"] == 1


@pytest.mark.anforderung("K-14")
def test_k14_a08_nachfass_doppelter_lauf_ergibt_einen_eintrag(client, testnutzer, startvorlagen):
    a = versendet(client)
    assert nachfass_versenden(tag(7))["gesendet"] == 1
    assert nachfass_versenden(tag(7))["gesendet"] == 0
    assert len(_system_eintraege(a["id"])) == 1
    # Stufe 2: genau ein weiterer Eintrag, mit eigener Stufe im Betreff
    assert nachfass_versenden(tag(14))["gesendet"] == 1
    assert [e["betreff"].split(":")[0] for e in _system_eintraege(a["id"])] == [
        f"Angebot {a['nummer']} Nachfass (Stufe 1)", f"Angebot {a['nummer']} Nachfass (Stufe 2)"]
    assert sql("SELECT count(*) FROM verlaufseintrag WHERE quelle = 'system'") == 2


@pytest.mark.anforderung("K-14")
def test_k14_a08_nachfass_fehlversand_ergibt_weder_mail_noch_eintrag(client, testnutzer, startvorlagen, monkeypatch):
    a = versendet(client)
    TestVersand.GESENDET.clear()

    def senden(self, n):
        raise RuntimeError("SMTP nicht erreichbar")

    monkeypatch.setattr(TestVersand, "senden", senden)
    e = nachfass_versenden(tag(7))
    assert e["fehler"] == 1 and e["gesendet"] == 0
    assert _nachfass_mails(a["id"]) == [] and sql("SELECT count(*) FROM verlaufseintrag WHERE quelle = 'system'") == 0
    assert _angebot(a["id"])["nachfass_stufe"] == 0

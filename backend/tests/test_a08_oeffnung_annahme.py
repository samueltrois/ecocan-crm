"""Öffnung verfolgen und digitale Angebotsannahme ohne Login [A-08] [T-06] [R-02] (Architektur 12.12).

Mail-Adapter im Testmodus. Nur synthetische Testdaten.
"""

from tests.hilfen import oeffnungsverfolgung_an

import logging
import uuid

import pytest

from app.angebot_annahme import PIXEL_GIF
from app.integrationen.mailversand import TestVersand
from tests.hilfen import API, als, benutzer_id, projekt_anlegen_api
from tests.hilfen_angebote import angebot_anlegen, ek_schluessel_in, grunddaten, pos, positionen, sql

pytestmark = pytest.mark.anforderung("A-08")

GUT = [pos("LED-Panel 60x60", 10, ek_einzel=100, vk_einzel=154.8),
       pos("Bewegungsmelder", 2, ek_einzel=20, vk_einzel=40, ist_optional=True)]


@pytest.fixture(autouse=True)
def postausgang():
    TestVersand.GESENDET.clear()
    yield


def _person(firma_id: int, email_: str = "maria@kunde-beispiel.test") -> int:
    p = sql("INSERT INTO person (anrede, vorname, nachname) VALUES ('Frau', 'Maria', 'Beispiel') RETURNING id")
    return sql("INSERT INTO beschaeftigung (person_id, firma_id, email, funktion) VALUES (:p, :f, :e, 'Einkauf') RETURNING id",
               p=p, f=firma_id, e=email_)


def versendet(client, mit_projekt: bool = False, **weitere) -> dict:
    """Angebot über POST /versenden verschicken (echter Ablauf aus Scheibe B). Ergebnis: Angebot, Tokens."""
    d = grunddaten(client)
    fid = d["firma"]["id"]
    bs = _person(fid)
    if mit_projekt:
        p = projekt_anlegen_api(client, "Halle Annahme", kuerzel="TVK", verantwortlich_kuerzel="TID", firma_id=fid)
        weitere["projekt_id"] = p["id"]
    a = angebot_anlegen(client, fid, ansprechpartner_id=bs, gueltig_bis="2099-12-31",
                        einleitung="{{briefanrede}}, anbei Angebot {{angebot.nummer}} für {{firma.name}}.", **weitere)
    positionen(client, a["id"], GUT)
    r = client.post(f"{API}/angebote/{a['id']}/versenden", json={})
    assert r.status_code == 200, r.text
    return {**r.json(),
            "token": sql("SELECT annahme_token::text FROM angebot WHERE id = :a", a=a["id"]),
            "tracking": sql("SELECT tracking_token::text FROM email_nachricht WHERE angebot_id = :a", a=a["id"])}


def _schluessel(daten) -> set[str]:
    if isinstance(daten, dict):
        return set(daten) | set().union(*(_schluessel(v) for v in daten.values()))
    if isinstance(daten, list):
        return set().union(*(_schluessel(v) for v in daten)) if daten else set()
    return set()


def _ohne_login(client):
    client.cookies.clear()


# ---------------------------------------------------------------- Öffnungspixel


def test_a08_pixel_zaehlt_ohne_login_und_meldet_erste_oeffnung_einmal(client, testnutzer, startvorlagen):
    oeffnungsverfolgung_an()   # [A-08] Startwert ab 0010 false
    a = versendet(client)
    _ohne_login(client)
    protokoll_vorher = sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'email_nachricht'")
    for _ in range(3):
        r = client.get(f"{API}/t/{a['tracking']}.gif")
        assert r.status_code == 200 and r.content == PIXEL_GIF
        assert r.headers["content-type"] == "image/gif" and "no-store" in r.headers["cache-control"]
    assert sql("SELECT oeffnungen FROM email_nachricht WHERE tracking_token = CAST(:t AS uuid)", t=a["tracking"]) == 3
    assert sql("SELECT erste_oeffnung_am IS NOT NULL FROM email_nachricht WHERE tracking_token = CAST(:t AS uuid)", t=a["tracking"])
    # Benachrichtigung an den Ersteller genau einmal
    assert sql("SELECT count(*) FROM benachrichtigung WHERE art = 'angebot_geoeffnet' AND benutzer_id = :b",
               b=benutzer_id("TVK")) == 1
    # [T-06] Kein Eintrag im Änderungsprotokoll (Spalten ausgeblendet)
    assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'email_nachricht'") == protokoll_vorher
    # Anzeige im Angebot
    als(client, "TVK")
    g = client.get(f"{API}/angebote/{a['id']}").json()
    assert g["oeffnung"]["oeffnungen"] == 3 and g["mails"][0]["erste_oeffnung_am"] is not None


def test_a08_pixel_antwortet_immer_gleich_auch_bei_unbekanntem_token(client, testnutzer, startvorlagen):
    versendet(client)
    _ohne_login(client)
    antworten = [client.get(f"{API}/t/{t}.gif") for t in (uuid.uuid4(), "kein-token", "x" * 300, "' OR 1=1 --")]
    for r in antworten:
        assert r.status_code == 200 and r.content == PIXEL_GIF and "no-store" in r.headers["cache-control"]
    assert {tuple(sorted((k, v) for k, v in r.headers.items() if k != "date")) for r in antworten}.__len__() == 1
    assert sql("SELECT sum(oeffnungen) FROM email_nachricht") == 0


def test_a08_pixel_zaehlt_nicht_wenn_verfolgung_aus(client, testnutzer, startvorlagen):
    a = versendet(client)
    sql("UPDATE einstellung SET wert = 'false' WHERE schluessel = 'angebot_oeffnung_verfolgen'")
    _ohne_login(client)
    r = client.get(f"{API}/t/{a['tracking']}.gif")
    assert r.status_code == 200 and r.content == PIXEL_GIF
    assert sql("SELECT oeffnungen FROM email_nachricht WHERE angebot_id = :a", a=a["id"]) == 0
    assert sql("SELECT count(*) FROM benachrichtigung WHERE art = 'angebot_geoeffnet'") == 0


def test_a08_pixel_speichert_keine_ip_und_zugriffslog_ohne_ip():
    """Keine Spalte für IP oder User-Agent; das Zugriffslog ersetzt die Adresse bei /t/ und /annahme/ durch „-“."""
    spalten = sql("SELECT string_agg(column_name, ',') FROM information_schema.columns WHERE table_name = 'email_nachricht'")
    assert not any(x in spalten for x in ("ip", "user_agent", "agent"))
    from app.main import OeffentlichOhneIp

    f = OeffentlichOhneIp()
    for pfad, erwartet in (("/api/v1/t/abc.gif", "-"), ("/api/v1/annahme/abc", "-"), ("/api/v1/angebote/1", "203.0.113.7:5555")):
        rec = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                                ("203.0.113.7:5555", "GET", pfad, "1.1", 200), None)
        assert f.filter(rec) is True
        assert rec.args[0] == erwartet
        assert ("203.0.113.7" in rec.getMessage()) is (erwartet != "-")
    assert any(isinstance(x, OeffentlichOhneIp) for x in logging.getLogger("uvicorn.access").filters)


# ---------------------------------------------------------------- Annahmeseite


def test_a08_annahmeseite_ohne_login_ohne_ek_faktor_marge(client, testnutzer, startvorlagen):
    a = versendet(client, mit_projekt=True)
    _ohne_login(client)
    r = client.get(f"{API}/annahme/{a['token']}")
    assert r.status_code == 200, r.text
    s = r.json()
    assert set(s) == {"firma", "angebot", "einleitung", "schlusstext", "positionen", "summe_netto", "hinweis_preise",
                      "kontakt", "status", "angenommen_am", "angenommen_name"}
    assert ek_schluessel_in(s) == []
    assert not (_schluessel(s) & {"id", "artikel_id", "artikel", "projekt", "projekt_id", "notiz", "ersteller_id",
                                  "produktgruppe", "zusatzfelder", "annahme_token", "tracking_token"})
    assert s["firma"] == {"name": "Angebot Kunde GmbH"} and s["angebot"]["nummer"] == a["nummer"]
    assert s["einleitung"] == f"Sehr geehrte Frau Beispiel, anbei Angebot {a['nummer']} für Angebot Kunde GmbH."
    assert [p["pos_nr"] for p in s["positionen"]] == [1, 2]
    assert set(s["positionen"][0]) == {"pos_nr", "text", "menge", "einheit", "vk_einzel", "rabatt_pct", "vk_gesamt", "ist_optional"}
    assert s["positionen"][1]["ist_optional"] is True
    assert s["summe_netto"] == 1548.0 and s["hinweis_preise"] == "Alle Preise netto zuzüglich USt."
    assert s["kontakt"] == {"name": "Viktor Probst", "email": "verkauf.test@ecocan.example"}
    assert s["status"] == "offen" and s["angenommen_am"] is None


def test_a08_annahmeseite_unbekanntes_token_404(client, testnutzer, startvorlagen):
    versendet(client)
    _ohne_login(client)
    for t in (str(uuid.uuid4()), "kein-token"):
        r = client.get(f"{API}/annahme/{t}")
        assert r.status_code == 404 and r.json()["code"] == "nicht_gefunden"
        r = client.post(f"{API}/annahme/{t}", json={"name": "X", "bestaetigt": True})
        assert r.status_code == 404 and r.json()["code"] == "nicht_gefunden"


def test_a08_annahme_einmal_mit_verlauf_benachrichtigung_protokoll_kunde(client, testnutzer, startvorlagen):
    a = versendet(client, mit_projekt=True)
    phase_vorher = sql("SELECT phase_id FROM projekt WHERE id = :p", p=a["projekt"]["id"])
    _ohne_login(client)
    r = client.post(f"{API}/annahme/{a['token']}", json={"name": " Maria Beispiel ", "bestaetigt": True,
                                                         "bemerkung": "bitte inkl. Option 2"})
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["status"] == "angenommen" and s["angenommen_name"] == "Maria Beispiel" and s["angenommen_am"] is not None
    z = sql("SELECT row_to_json(a)::text FROM (SELECT status, angenommen_name, annahme_bemerkung, naechstes_nachfassen_am "
            "FROM angebot WHERE id = :a) a", a=a["id"])
    assert z == ('{"status":"angenommen","angenommen_name":"Maria Beispiel","annahme_bemerkung":"bitte inkl. Option 2",'
                 '"naechstes_nachfassen_am":null}')
    # Verlauf an Firma und Projekt, Quelle kunde
    v = sql("SELECT row_to_json(v)::text FROM (SELECT quelle, betreff, firma_id, projekt_id, erfasst_von FROM verlaufseintrag "
            "WHERE quelle = 'kunde') v")
    assert v == (f'{{"quelle":"kunde","betreff":"Angebot {a["nummer"]} digital angenommen","firma_id":{a["firma"]["id"]},'
                 f'"projekt_id":{a["projekt"]["id"]},"erfasst_von":null}}')
    # Benachrichtigung an Ersteller (TVK) und Projektverantwortlichen (TID), je einmal
    empf = sql("SELECT string_agg(b.kuerzel, ',' ORDER BY b.kuerzel) FROM benachrichtigung n JOIN benutzer b ON b.id = n.benutzer_id "
               "WHERE n.art = 'angebot_angenommen'")
    assert empf == "TID,TVK"
    # [T-06] Protokoll mit Kanal kunde, ohne Benutzer
    assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'angebot' AND datensatz_id = CAST(:a AS text) AND kanal = 'kunde' "
               "AND benutzer_id IS NULL", a=a["id"]) == 1
    # Frage 32: Projektphase bleibt
    assert sql("SELECT phase_id FROM projekt WHERE id = :p", p=a["projekt"]["id"]) == phase_vorher
    # Zweiter POST ändert nichts
    r = client.post(f"{API}/annahme/{a['token']}", json={"name": "Jemand Anders", "bestaetigt": True})
    assert r.status_code == 409 and r.json()["code"] == "bereits_angenommen"
    assert sql("SELECT angenommen_name FROM angebot WHERE id = :a", a=a["id"]) == "Maria Beispiel"
    assert sql("SELECT count(*) FROM verlaufseintrag WHERE quelle = 'kunde'") == 1
    g = client.get(f"{API}/annahme/{a['token']}").json()
    assert g["status"] == "angenommen" and g["angenommen_name"] == "Maria Beispiel"
    # Editor zeigt die Annahme
    als(client, "TVK")
    e = client.get(f"{API}/angebote/{a['id']}").json()
    assert e["status"] == "angenommen" and e["annahme"]["bemerkung"] == "bitte inkl. Option 2"


def test_a08_annahme_validierung(client, testnutzer, startvorlagen):
    a = versendet(client)
    _ohne_login(client)
    for body in ({"name": "", "bestaetigt": True}, {"name": "   ", "bestaetigt": True}, {"name": "X", "bestaetigt": False},
                 {"name": "X"}, {"bestaetigt": True}, {"name": "X", "bestaetigt": True, "status": "abgelehnt"}):
        r = client.post(f"{API}/annahme/{a['token']}", json=body)
        assert r.status_code == 422 and r.json()["code"] == "validierung", body
    assert sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == "versendet"


def test_a08_annahme_nach_gueltig_bis_abgelaufen(client, testnutzer, startvorlagen):
    a = versendet(client, datum="2026-01-05")
    sql("UPDATE angebot SET gueltig_bis = current_date - 1 WHERE id = :a", a=a["id"])
    _ohne_login(client)
    assert client.get(f"{API}/annahme/{a['token']}").json()["status"] == "abgelaufen"
    r = client.post(f"{API}/annahme/{a['token']}", json={"name": "Maria Beispiel", "bestaetigt": True})
    assert r.status_code == 409 and r.json()["code"] == "abgelaufen"
    assert sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == "versendet"
    # bis einschließlich gueltig_bis (heute) geht es
    sql("UPDATE angebot SET gueltig_bis = current_date WHERE id = :a", a=a["id"])
    r = client.post(f"{API}/annahme/{a['token']}", json={"name": "Maria Beispiel", "bestaetigt": True})
    assert r.status_code == 200 and r.json()["status"] == "angenommen"


@pytest.mark.parametrize("status", ["abgelehnt", "storniert"])
def test_a08_annahme_nicht_annehmbar_nach_ablehnung_oder_storno(client, testnutzer, startvorlagen, status):
    a = versendet(client)
    sql("UPDATE angebot SET status = :s WHERE id = :a", s=status, a=a["id"])
    _ohne_login(client)
    assert client.get(f"{API}/annahme/{a['token']}").json()["status"] == "nicht_mehr_gueltig"
    r = client.post(f"{API}/annahme/{a['token']}", json={"name": "Maria Beispiel", "bestaetigt": True})
    assert r.status_code == 409 and r.json()["code"] == "nicht_annehmbar"
    assert sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == status


def test_a08_annahmeseite_ohne_ansprechpartner_neutrale_anrede(client, testnutzer, startvorlagen):
    """Wird die Person später anonymisiert, bleibt die Seite lesbar (keine Personendaten, kein Fehler)."""
    a = versendet(client)
    sql("UPDATE person SET anonymisiert_am = now() WHERE id = (SELECT person_id FROM beschaeftigung WHERE id = :b)",
        b=a["ansprechpartner"]["id"])
    _ohne_login(client)
    s = client.get(f"{API}/annahme/{a['token']}").json()
    assert s["einleitung"].startswith("Sehr geehrte Damen und Herren, anbei Angebot")
    assert "Beispiel" not in s["einleitung"]

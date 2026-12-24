"""MCP-Server mit den Rechten des Nutzers, Schreiben nur über Entwurf und Bestätigung [T-08] [K-21].

Der MCP-Server ruft die REST-API auf; in den Tests über einen httpx-ASGI-Transport direkt auf die
FastAPI-App (kein Netz, keine laufende API)."""

import json
from datetime import date

import httpx
import pytest
from starlette.testclient import TestClient

from app.protokoll import eintraege
from app.db import neue_sitzung
from mcp_server import server as mcp_modul
from tests.hilfen import API, als, firma_anlegen, recht_entziehen

pytestmark = pytest.mark.anforderung("T-08")


@pytest.fixture
def mcp(client):
    from app.main import app

    mcp_modul.transport_setzen(httpx.ASGITransport(app=app))
    with TestClient(mcp_modul.app_erzeugen(), base_url="http://localhost") as c:
        yield c
    mcp_modul.transport_setzen(None)


def mcp_token(client, kuerzel: str) -> str:
    als(client, kuerzel)
    r = client.post(f"{API}/auth/token", json={"name": "Claude Desktop", "art": "mcp"})
    assert r.status_code == 201, r.text
    client.cookies.clear()
    return r.json()["token"]


def _antwort(r) -> dict:
    assert r.status_code == 200, r.text
    if r.headers.get("content-type", "").startswith("text/event-stream"):
        daten = [z[5:].strip() for z in r.text.splitlines() if z.startswith("data:")]
        return json.loads(daten[-1])
    return r.json()


def werkzeug(c: TestClient, token: str | None, name: str, argumente: dict) -> tuple[bool, dict | str]:
    headers = {"accept": "application/json, text/event-stream"}
    if token:
        headers["authorization"] = f"Bearer {token}"
    r = c.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": argumente}},
    )
    ergebnis = _antwort(r)["result"]
    fehler = bool(ergebnis.get("isError"))
    if fehler:
        return True, ergebnis["content"][0]["text"]
    return False, ergebnis.get("structuredContent") or json.loads(ergebnis["content"][0]["text"])


def test_t08_mcp_werkzeuge_aufgelistet_mit_hinweisen(mcp):
    r = mcp.post(
        "/mcp",
        headers={"accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    tools = {t["name"]: t for t in _antwort(r)["result"]["tools"]}
    lesend = {"firma_suchen", "verlauf_lesen", "faellige_kunden", "projekt_suchen", "meine_wiedervorlagen", "projekt_details",  # P-08, P-03, P-19 ab Block P
              "angebote_suchen", "angebot_lesen",  # A-01 ab Block A
              "bestellungen_suchen", "bestellung_lesen", "bestellungen_vergleich",  # B-01, B-03 ab Block B
              "ist_soll_lesen", "forecast_lesen"}  # W-01, W-03 ab Block W
    schreibend = {
        "notiz_anlegen", "ansprechpartner_vorschlagen", "lead_anlegen", "naechsten_kontakt_setzen", "besuch_erfassen",
        "entwurf_bestaetigen", "entwurf_verwerfen", "entwurf_korrigieren",
    }
    assert set(tools) == lesend | schreibend
    for n in lesend:
        assert tools[n]["annotations"]["readOnlyHint"] is True
    for n in schreibend:
        assert tools[n]["annotations"]["destructiveHint"] is True


def test_t08_direktes_schreiben_mit_mcp_token_403(client, testnutzer):
    firma = firma_anlegen(client, "Testbau Nord GmbH")
    token = mcp_token(client, "TVK")
    h = {"Authorization": f"Bearer {token}"}
    versuche = [
        ("POST", f"{API}/verlauf", {"firma_id": firma["id"], "text": "direkt"}),
        ("PATCH", f"{API}/firmen/{firma['id']}", {"naechster_kontakt": "2027-03-01"}),
        ("POST", f"{API}/personen", {"nachname": "Direkt"}),
        ("POST", f"{API}/firmenvorschlaege", {"name": "Direkt GmbH", "status": "interesse", "naechster_kontakt": "2027-01-01"}),
        ("POST", f"{API}/leads", {"quelle": "kundentipp", "firmenname": "Direkt"}),
        ("POST", f"{API}/freigaben/1/entscheiden", {"entscheidung": "ablehnen"}),
        ("POST", f"{API}/auth/token", {"art": "mcp"}),
    ]
    for methode, pfad, body in versuche:
        r = client.request(methode, pfad, json=body, headers=h)
        assert r.status_code == 403, (pfad, r.text)
        assert r.json()["code"] == "mcp_nur_ueber_entwurf"
    # lesen geht, schreiben über Entwurf geht
    assert client.get(f"{API}/firmen/{firma['id']}", headers=h).status_code == 200
    r = client.post(f"{API}/entwuerfe", json={"aktionen": [{"typ": "notiz", "firma_id": firma["id"], "text": "über Entwurf"}]}, headers=h)
    assert r.status_code == 201 and r.json()["kanal"] == "mcp"
    r = client.post(f"{API}/entwuerfe/{r.json()['id']}/bestaetigen", headers=h)
    assert r.status_code == 200, r.text
    verlauf = client.get(f"{API}/firmen/{firma['id']}/verlauf", headers=h).json()["eintraege"]
    assert [(v["text"], v["quelle"]) for v in verlauf] == [("über Entwurf", "mcp")]
    with neue_sitzung() as s:
        protokoll = eintraege(s, "verlaufseintrag")
    assert protokoll[0]["kanal"] == "mcp" and protokoll[0]["aktion"] == "INSERT"
    # ein normales API-Token (art api) ist davon nicht betroffen
    als(client, "TVK")
    api_token = client.post(f"{API}/auth/token", json={"art": "api"}).json()["token"]
    client.cookies.clear()
    r = client.post(f"{API}/verlauf", json={"firma_id": firma["id"], "text": "API"}, headers={"Authorization": f"Bearer {api_token}"})
    assert r.status_code == 201


@pytest.mark.anforderung("K-21")
def test_t08_k21_mcp_besuch_erfassen_mit_token_und_rechten_des_nutzers(client, testnutzer, mcp):
    firma = firma_anlegen(client, "Testbau Nord GmbH")
    token = mcp_token(client, "TVK")

    # ohne Token: Werkzeugfehler
    fehler, text_ = werkzeug(mcp, None, "firma_suchen", {"text": "Testbau"})
    assert fehler and "Nicht angemeldet" in text_

    fehler, daten = werkzeug(mcp, token, "firma_suchen", {"text": "Testbau Nord"})
    assert not fehler and daten["treffer"][0]["id"] == firma["id"]

    fehler, e = werkzeug(
        mcp, token, "besuch_erfassen",
        {"freitext": "War gerade bei Firma Testbau Nord, Tipp: Nachbarfirma Musterhallen GmbH baut neue Halle, "
                     "Herr Beispielmann ist neuer Einkaufsleiter, nächster Besuch im März. Er war im Krankenstand."},
    )
    assert not fehler, e
    assert e["status"] == "entwurf" and "entwurf_bestaetigen" in e["anweisung"] and "Testbau Nord" in e["zusammenfassung"]
    assert e["nicht_uebernommen"] == ["Angabe zur Gesundheit"]
    # vor der Bestätigung nichts gespeichert
    als(client, "TVK")
    assert client.get(f"{API}/firmen/{firma['id']}/verlauf").json()["gesamt"] == 0

    fehler, fertig = werkzeug(mcp, token, "entwurf_bestaetigen", {"entwurf_id": e["entwurf_id"]})
    assert not fehler, fertig
    assert fertig["status"] == "ausgefuehrt"
    als(client, "TVK")
    verlauf = client.get(f"{API}/firmen/{firma['id']}/verlauf").json()["eintraege"]
    assert len(verlauf) == 1 and verlauf[0]["quelle"] == "mcp" and verlauf[0]["erfasst_von"]["kuerzel"] == "TVK"
    lead = client.get(f"{API}/leads").json()["eintraege"][0]
    assert lead["kanal"] == "mcp" and lead["quelle"]["code"] == "kundentipp" and lead["tippgeber_firma"]["id"] == firma["id"]
    assert client.get(f"{API}/freigaben", params={"typ": "person_anlage"}).json()["gesamt"] == 1
    assert date.fromisoformat(client.get(f"{API}/firmen/{firma['id']}").json()["naechster_kontakt"]).month == 3

    fehler, v = werkzeug(mcp, token, "verlauf_lesen", {"firma_id": firma["id"], "anzahl": 5})
    assert not fehler and v["gesamt"] == 1 and "Krankenstand" not in json.dumps(v)


def test_t08_mcp_werkzeuge_haben_nur_die_rechte_des_nutzers(client, testnutzer, mcp):
    firma = firma_anlegen(client, "Geheimbau Süd GmbH")
    recht_entziehen(client, "TEA", "firma.lesen_alle")
    token = mcp_token(client, "TEA")  # Externe Akquise ohne firma.lesen_alle und ohne firma.bearbeiten
    fehler, daten = werkzeug(mcp, token, "firma_suchen", {"text": "Geheimbau"})
    assert not fehler and daten["treffer"] == [] and daten["aehnliche"] == []
    fehler, text_ = werkzeug(mcp, token, "verlauf_lesen", {"firma_id": firma["id"]})
    assert fehler and "nicht_gefunden" in text_
    fehler, text_ = werkzeug(mcp, token, "notiz_anlegen", {"firma_id": firma["id"], "text": "x"})
    assert fehler and "nicht_gefunden" in text_

    # sichtbare Firma, aber ohne firma.bearbeiten: Entwurf ja, Bestätigung 403
    eigene = firma_anlegen(client, "Eigenbau West GmbH")
    token_tgf = mcp_token(client, "TGF")
    fehler, e = werkzeug(mcp, token_tgf, "naechsten_kontakt_setzen", {"firma_id": eigene["id"], "datum": "2027-05-04"})
    assert not fehler and "4. Mai 2027" in e["zusammenfassung"]
    token_tea2 = mcp_token(client, "TEA")
    fehler, text_ = werkzeug(mcp, token_tea2, "entwurf_bestaetigen", {"entwurf_id": e["entwurf_id"]})
    assert fehler and "nicht_gefunden" in text_  # fremder Entwurf
    fehler, fertig = werkzeug(mcp, token_tgf, "entwurf_bestaetigen", {"entwurf_id": e["entwurf_id"]})
    assert not fehler and fertig["status"] == "ausgefuehrt"


def test_t08_mcp_korrigieren_verwerfen_lead_ansprechpartner_faellige(client, testnutzer, mcp):
    firma = firma_anlegen(client, "Testbau Nord GmbH")
    token = mcp_token(client, "TVK")
    fehler, e = werkzeug(mcp, token, "lead_anlegen", {"beschreibung": "plant neue Halle", "firmenname": "Hallenbau Ost", "tippgeber_firma_id": firma["id"]})
    assert not fehler and "Kundentipp" in e["zusammenfassung"]
    fehler, e2 = werkzeug(mcp, token, "entwurf_korrigieren", {"entwurf_id": e["entwurf_id"], "aktionen": [
        {"typ": "lead", "firmenname": "Hallenbau Ost GmbH", "nachricht": "plant zwei Hallen", "tippgeber_firma_id": firma["id"]}]})
    assert not fehler and "zwei Hallen" in e2["zusammenfassung"]
    fehler, v = werkzeug(mcp, token, "entwurf_verwerfen", {"entwurf_id": e["entwurf_id"]})
    assert not fehler and v["status"] == "verworfen"
    fehler, a = werkzeug(mcp, token, "ansprechpartner_vorschlagen", {"firma_id": firma["id"], "nachname": "Neumann", "anrede": "Frau", "funktion": "Technik"})
    assert not fehler and "Neumann" in a["zusammenfassung"] and "Freigabe" in a["zusammenfassung"]
    fehler, n = werkzeug(mcp, token, "notiz_anlegen", {"firma_id": firma["id"], "text": "Rückruf erbeten"})
    assert not fehler and n["status"] == "entwurf"
    fehler, f = werkzeug(mcp, token, "faellige_kunden", {})
    assert not fehler and [x["id"] for x in f["firmen"]] == [firma["id"]]
    fehler, f = werkzeug(mcp, token, "faellige_kunden", {"datum": "2000-01-01"})
    assert not fehler and f["firmen"] == []


@pytest.mark.anforderung("P-08")
def test_t08_p08_mcp_projekt_suchen_und_meine_wiedervorlagen_mit_rechten_des_nutzers(client, testnutzer, mcp):
    from tests.hilfen import projekt_anlegen_api, tag

    eigen = projekt_anlegen_api(client, "MCP Halle Nord", wiedervorlage_am=tag(-2), wiedervorlage_notiz="Angebot nachfassen")
    projekt_anlegen_api(client, "MCP Halle Süd", wiedervorlage_am=tag(4))
    fremd = projekt_anlegen_api(client, "MCP Halle Fremd", kuerzel="TID", verantwortlich_kuerzel="TID", wiedervorlage_am=tag(-1))
    token = mcp_token(client, "TVK")
    fehler, daten = werkzeug(mcp, token, "projekt_suchen", {"text": "MCP Halle"})
    assert not fehler and {p["name"] for p in daten["treffer"]} == {"MCP Halle Nord", "MCP Halle Süd", "MCP Halle Fremd"}
    nord = next(p for p in daten["treffer"] if p["id"] == eigen["id"])
    assert nord["nummer"] == eigen["nummer"] and nord["phase"] == "Anfrage" and nord["verantwortlich"] == "TVK"
    fehler, daten = werkzeug(mcp, token, "meine_wiedervorlagen", {})
    assert not fehler and daten["gesamt"] == 1
    assert daten["wiedervorlagen"][0] == {"projekt_id": eigen["id"], "nummer": eigen["nummer"], "name": "MCP Halle Nord",
                                          "wiedervorlage_am": tag(-2), "notiz": "Angebot nachfassen", "ueberfaellig_tage": 2}
    fehler, daten = werkzeug(mcp, token, "meine_wiedervorlagen", {"datum": tag(4)})
    assert not fehler and daten["gesamt"] == 2
    # Rechte des Nutzers (R-02): ohne firma.lesen_alle kein fremdes Projekt
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    token = mcp_token(client, "TVK")
    fehler, daten = werkzeug(mcp, token, "projekt_suchen", {"text": "MCP Halle"})
    assert not fehler and fremd["id"] not in {p["id"] for p in daten["treffer"]} and len(daten["treffer"]) == 2
    # ohne Token kein Zugriff
    fehler, text_ = werkzeug(mcp, None, "meine_wiedervorlagen", {})
    assert fehler and "Nicht angemeldet" in text_


@pytest.mark.anforderung("P-19")
@pytest.mark.anforderung("P-06")
def test_t08_p19_mcp_projekt_details_mit_forecast_und_ki_schaetzung(client, testnutzer, mcp):
    from tests.hilfen import API, als, firma_anlegen, projekt_anlegen_api

    f = firma_anlegen(client, "MCP Details GmbH")
    p = projekt_anlegen_api(client, "MCP Details", phase="angebot", budgetpreis=100000, wahrscheinlichkeit_pct=40, marge_pct=20,
                            firma_id=f["id"], verbrauch_alt_kwh_jahr=1000, verbrauch_neu_kwh_jahr=400)
    als(client, "TVK")
    assert client.post(f"{API}/projekte/{p['id']}/ki-bewertung").status_code == 200
    fremd = projekt_anlegen_api(client, "MCP Details Fremd", kuerzel="TID", verantwortlich_kuerzel="TID")
    token = mcp_token(client, "TVK")
    fehler, d = werkzeug(mcp, token, "projekt_details", {"projekt_id": p["id"]})
    assert not fehler, d
    assert d["nummer"] == p["nummer"] and d["phase"] == "Angebot" and d["verantwortlich"] == "TVK"
    assert d["wahrscheinlichkeit_pct"] == 40 and d["gewichteter_umsatz"] == 40000.0 and d["erwartete_marge"] == 20000.0
    assert d["ki_wahrscheinlichkeit_pct"] is not None and d["ki_begruendung"] and d["ki_wahrscheinlichkeit_pct"] != 40
    assert d["beteiligte"] == [{"firma": "MCP Details GmbH", "rolle": "Auftraggeber"}] and d["einsparung_kwh_jahr"] == 600.0
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    token = mcp_token(client, "TVK")
    fehler, _ = werkzeug(mcp, token, "projekt_details", {"projekt_id": fremd["id"]})
    assert fehler  # R-02: nicht sichtbar


@pytest.mark.anforderung("A-01")
@pytest.mark.anforderung("R-02")
def test_t08_a01_mcp_angebote_suchen_und_lesen_mit_rechten_des_nutzers(client, testnutzer, mcp):
    from tests.hilfen_angebote import angebot_anlegen, ek_schluessel_in, grunddaten, pos, positionen

    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos("LED-Panel", 2, ek_einzel=84.5, produktgruppe="leuchten")])
    token = mcp_token(client, "TVK")
    fehler, daten = werkzeug(mcp, token, "angebote_suchen", {"firma": "Angebot Kunde", "status": "entwurf"})
    assert not fehler and daten["gesamt"] == 1 and daten["treffer"][0]["nummer"] == a["nummer"]
    assert daten["treffer"][0]["summe_netto"] == 245.06
    fehler, daten = werkzeug(mcp, token, "angebot_lesen", {"angebot_id": a["id"]})
    assert not fehler and daten["positionen"][0]["ek_einzel"] == 84.5 and daten["kalkulation"]["marge_pct"] == 31.04
    recht_entziehen(client, "TVK", "preise.ek_sehen")
    token = mcp_token(client, "TVK")
    fehler, daten = werkzeug(mcp, token, "angebot_lesen", {"angebot_id": a["id"]})
    assert not fehler and ek_schluessel_in(daten) == [] and daten["positionen"][0]["vk_einzel"] == 122.53
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    token = mcp_token(client, "TVK")
    fehler, daten = werkzeug(mcp, token, "angebote_suchen", {})
    assert not fehler and daten["gesamt"] == 0
    fehler, text_ = werkzeug(mcp, token, "angebot_lesen", {"angebot_id": a["id"]})
    assert fehler and "404" in text_

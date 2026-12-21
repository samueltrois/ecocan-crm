"""Abnahme T-08 (und MCP-Seite von K-21): MCP-Server auf der API.

Wortlaut T-08: Claude kann direkt lesen und schreiben: Firma suchen, Verlauf lesen, Notiz anlegen,
Ansprechpartner vorschlagen, Lead anlegen, nächsten Kontakt setzen, fällige Kunden abfragen. Schreibende
Aktionen nur nach Bestätigung durch den Nutzer, mit den Rechten des angemeldeten Nutzers.

Protokollebene: Der MCP-Server läuft echt (Streamable HTTP, uvicorn auf einem freien Port in einem Thread);
er ruft die REST-API über den in mcp_server/server.py vorgesehenen Test-Transport (httpx.ASGITransport)
auf. Der MCP-Client ist der offizielle `mcp.Client`. Nur synthetische Daten.
"""

import asyncio
import json
import socket
import threading
import time

import httpx
import httpx2
import pytest
import uvicorn
from mcp import Client

from tests.abnahme._basis import API, als, fehlercode, heute, neue_firma, tag

SIEBEN = {"firma_suchen", "verlauf_lesen", "notiz_anlegen", "ansprechpartner_vorschlagen", "lead_anlegen",
          "naechsten_kontakt_setzen", "faellige_kunden"}
LESEND = {"firma_suchen", "verlauf_lesen", "faellige_kunden"}


def _mcp_token(client, kuerzel="TVK") -> str:
    als(client, kuerzel)
    r = client.post(f"{API}/auth/token", json={"name": "Abnahme Claude", "art": "mcp", "gueltig_tage": 1})
    assert r.status_code == 201, r.text
    client.cookies.clear()
    return r.json()["token"]


# ---------------------------------------------------------------- REST-Ebene


def test_abnahme_t08_mcp_token_schreibt_nur_ueber_entwurf(client, testnutzer):
    f = neue_firma(client, "Abnahme Mcp Firma")
    token = _mcp_token(client)
    h = {"Authorization": f"Bearer {token}"}
    verboten = [
        ("POST", f"{API}/verlauf", {"firma_id": f["id"], "art": "notiz", "text": "direkt"}),
        ("PATCH", f"{API}/firmen/{f['id']}", {"naechster_kontakt": tag(5)}),
        ("POST", f"{API}/personen", {"nachname": "Direkt", "beschaeftigung": {"firma_id": f["id"]}}),
        ("POST", f"{API}/leads", {"quelle": "kundentipp", "firmenname": "Direkt GmbH"}),
        ("POST", f"{API}/firmenvorschlaege", {"name": "Direktvorschlag", "status": "interesse", "naechster_kontakt": heute()}),
        ("POST", f"{API}/auth/token", {"art": "mcp"}),
    ]
    for methode, pfad, body in verboten:
        r = client.request(methode, pfad, json=body, headers=h)
        assert r.status_code == 403 and fehlercode(r) == "mcp_nur_ueber_entwurf", (methode, pfad, r.text)
    # lesen geht
    assert client.get(f"{API}/firmen/{f['id']}", headers=h).status_code == 200
    # Entwurf anlegen geht, gespeichert wird erst nach Bestätigung
    r = client.post(f"{API}/entwuerfe", headers=h, json={"werkzeug": "notiz_anlegen", "aktionen": [
        {"typ": "notiz", "firma_id": f["id"], "art": "notiz", "text": "Über MCP"}]})
    assert r.status_code == 201, r.text
    assert r.json()["kanal"] == "mcp"
    assert client.get(f"{API}/firmen/{f['id']}/verlauf", headers=h).json()["gesamt"] == 0
    r = client.post(f"{API}/entwuerfe/{r.json()['id']}/bestaetigen", headers=h)
    assert r.status_code == 200, r.text
    v = client.get(f"{API}/firmen/{f['id']}/verlauf", headers=h).json()["eintraege"]
    assert len(v) == 1 and v[0]["quelle"] == "mcp" and v[0]["erfasst_von"]["kuerzel"] == "TVK"


def test_abnahme_t08_mcp_mit_rechten_des_nutzers(client, testnutzer):
    f = neue_firma(client, "Abnahme Mcp Rechte")
    token = _mcp_token(client, "TEA")  # Externe Akquise: kein firma.bearbeiten
    h = {"Authorization": f"Bearer {token}"}
    r = client.post(f"{API}/entwuerfe", headers=h, json={"aktionen": [{"typ": "notiz", "firma_id": f["id"], "text": "x"}]})
    assert r.status_code == 201
    r = client.post(f"{API}/entwuerfe/{r.json()['id']}/bestaetigen", headers=h)
    assert r.status_code == 403 and fehlercode(r) == "keine_berechtigung"


def test_abnahme_t08_mcp_sichtbarkeit_des_nutzers(client, testnutzer):
    from tests.hilfen import recht_entziehen

    f = neue_firma(client, "Abnahme Mcp Unsichtbar")
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    token = _mcp_token(client, "TVK")
    h = {"Authorization": f"Bearer {token}"}
    assert client.get(f"{API}/firmen/{f['id']}", headers=h).status_code == 404
    r = client.post(f"{API}/entwuerfe", headers=h, json={"aktionen": [{"typ": "notiz", "firma_id": f["id"], "text": "x"}]})
    assert r.status_code == 404


def test_abnahme_t08_ohne_token_kein_zugriff(client, testnutzer):
    client.cookies.clear()
    assert client.get(f"{API}/firmen").status_code == 401
    assert client.get(f"{API}/firmen", headers={"Authorization": "Bearer falsch"}).status_code == 401


# ---------------------------------------------------------------- Protokollebene


def _freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def mcp_url():
    from app.main import app as api_app
    from mcp_server import server as mcp_server

    mcp_server.transport_setzen(httpx.ASGITransport(app=api_app, raise_app_exceptions=False))
    port = _freier_port()
    srv = uvicorn.Server(uvicorn.Config(mcp_server.app_erzeugen(), host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    assert srv.started
    yield f"http://127.0.0.1:{port}/mcp"
    srv.should_exit = True
    t.join(timeout=5)
    mcp_server.transport_setzen(None)


class _Bearer(httpx2.Auth):
    def __init__(self, token: str):
        self.token = token

    def auth_flow(self, request):
        request.headers["Authorization"] = f"Bearer {self.token}"
        yield request


def _ergebnis(res):
    if getattr(res, "structured_content", None):
        sc = res.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    return json.loads(res.content[0].text)


async def _mit_client(url, token, ablauf):
    async with Client(url, auth=_Bearer(token)) as c:
        return await ablauf(c)


def _lauf(url, token, ablauf):
    return asyncio.run(_mit_client(url, token, ablauf))


def test_abnahme_t08_mcp_werkzeuge_vorhanden(client, testnutzer, mcp_url):
    token = _mcp_token(client)

    async def ablauf(c):
        return (await c.list_tools()).tools

    tools = {t.name: t for t in _lauf(mcp_url, token, ablauf)}
    assert SIEBEN <= set(tools), set(tools)
    for name in LESEND:
        assert tools[name].annotations.read_only_hint is True, name
    for name in SIEBEN - LESEND:
        assert not tools[name].annotations.read_only_hint, name


def test_abnahme_t08_mcp_lesen(client, testnutzer, mcp_url):
    f = neue_firma(client, "Abnahme Mcp Lesefirma GmbH", status="angebot", naechster_kontakt=tag(-1))
    client.post(f"{API}/verlauf", json={"firma_id": f["id"], "art": "notiz", "text": "Alte Notiz"})
    token = _mcp_token(client)

    async def ablauf(c):
        suche = _ergebnis(await c.call_tool("firma_suchen", {"text": "Mcp Lesefirma"}))
        verlauf = _ergebnis(await c.call_tool("verlauf_lesen", {"firma_id": f["id"]}))
        faellig = _ergebnis(await c.call_tool("faellige_kunden", {}))
        return suche, verlauf, faellig

    suche, verlauf, faellig = _lauf(mcp_url, token, ablauf)
    assert [t["id"] for t in suche["treffer"]] == [f["id"]]
    assert [e["text"] for e in verlauf["eintraege"]] == ["Alte Notiz"]
    assert [x["id"] for x in faellig["firmen"]] == [f["id"]]


def test_abnahme_t08_mcp_schreiben_erst_nach_bestaetigung(client, testnutzer, mcp_url):
    f = neue_firma(client, "Abnahme Mcp Schreibfirma", naechster_kontakt=heute())
    token = _mcp_token(client)

    async def ablauf(c):
        out = {}
        n = _ergebnis(await c.call_tool("notiz_anlegen", {"firma_id": f["id"], "text": "Notiz per Claude"}))
        a = _ergebnis(await c.call_tool("ansprechpartner_vorschlagen", {"firma_id": f["id"], "nachname": "Mcpmann", "funktion": "Technik"}))
        lead = _ergebnis(await c.call_tool("lead_anlegen", {"beschreibung": "plant Neubau", "firmenname": "Nachbar Mcp GmbH",
                                                             "tippgeber_firma_id": f["id"]}))
        k = _ergebnis(await c.call_tool("naechsten_kontakt_setzen", {"firma_id": f["id"], "datum": tag(20)}))
        out["entwuerfe"] = [n, a, lead, k]
        # vor der Bestätigung: nichts gespeichert
        out["verlauf_vorher"] = _ergebnis(await c.call_tool("verlauf_lesen", {"firma_id": f["id"]}))["gesamt"]
        out["bestaetigt"] = [_ergebnis(await c.call_tool("entwurf_bestaetigen", {"entwurf_id": e["entwurf_id"]})) for e in out["entwuerfe"]]
        return out

    out = _lauf(mcp_url, token, ablauf)
    for e in out["entwuerfe"]:
        assert e["status"] == "entwurf" and e["zusammenfassung"] and "anweisung" in e
    assert out["verlauf_vorher"] == 0
    for b in out["bestaetigt"]:
        assert b["status"] == "ausgefuehrt", b
    als(client, "TID")
    v = client.get(f"{API}/firmen/{f['id']}/verlauf").json()["eintraege"]
    assert [x["text"] for x in v] == ["Notiz per Claude"] and v[0]["quelle"] == "mcp"
    assert client.get(f"{API}/firmen/{f['id']}").json()["naechster_kontakt"] == tag(20)
    leads = client.get(f"{API}/leads", params={"tippgeber_firma_id": f["id"]}).json()["eintraege"]
    assert len(leads) == 1 and leads[0]["kanal"] == "mcp" and leads[0]["quelle"]["code"] == "kundentipp"
    fr = client.get(f"{API}/freigaben", params={"status": "offen", "typ": "person_anlage"}).json()["eintraege"]
    assert [x["daten"]["nachname"] for x in fr] == ["Mcpmann"]
    assert client.get(f"{API}/firmen/{f['id']}/ansprechpartner").json() == []


def test_abnahme_t08_k21_besuch_erfassen_per_claude(client, testnutzer, mcp_url):
    """K-21 über MCP: Beispielsatz, Zusammenfassung zum Vorlesen, Verwerfen speichert nichts, Bestätigen speichert."""
    x = neue_firma(client, "Testbau Nord GmbH")
    token = _mcp_token(client)
    satz = ("War gerade bei Firma Testbau Nord, kein Projekt, aber Tipp: Nachbarfirma Musterhallen baut neue Halle, "
            "Herr Beispielmann ist neuer Einkaufsleiter, nächster Besuch im März")

    async def ablauf(c):
        e1 = _ergebnis(await c.call_tool("besuch_erfassen", {"freitext": satz}))
        v1 = _ergebnis(await c.call_tool("entwurf_verwerfen", {"entwurf_id": e1["entwurf_id"]}))
        e2 = _ergebnis(await c.call_tool("besuch_erfassen", {"freitext": satz}))
        b2 = _ergebnis(await c.call_tool("entwurf_bestaetigen", {"entwurf_id": e2["entwurf_id"]}))
        return e1, v1, e2, b2

    e1, v1, e2, b2 = _lauf(mcp_url, token, ablauf)
    assert e1["erkannte_firma"]["id"] == x["id"]
    assert "Musterhallen" in e1["zusammenfassung"] and "Beispielmann" in e1["zusammenfassung"]
    assert "bestätig" in e1["anweisung"].lower() or "zugestimmt" in e1["anweisung"].lower()
    assert v1["status"] == "verworfen"
    assert b2["status"] == "ausgefuehrt"
    als(client, "TID")
    assert client.get(f"{API}/firmen/{x['id']}/verlauf").json()["gesamt"] == 1
    assert client.get(f"{API}/leads").json()["gesamt"] == 1


def test_abnahme_t08_mcp_fehler_der_api_als_werkzeugfehler(client, testnutzer, mcp_url):
    f = neue_firma(client, "Abnahme Mcp Fehler")
    token = _mcp_token(client, "TEA")

    async def ablauf(c):
        e = _ergebnis(await c.call_tool("notiz_anlegen", {"firma_id": f["id"], "text": "darf ich nicht"}))
        return await c.call_tool("entwurf_bestaetigen", {"entwurf_id": e["entwurf_id"]})

    res = _lauf(mcp_url, token, ablauf)
    assert res.is_error
    assert "keine_berechtigung" in res.content[0].text or "Berechtigung" in res.content[0].text
    als(client, "TID")
    assert client.get(f"{API}/firmen/{f['id']}/verlauf").json()["gesamt"] == 0


def test_abnahme_t08_mcp_token_entscheidet_keine_freigaben(client, testnutzer):
    """Auch wer freigeben darf (Innendienst), kann es mit einem MCP-Token nicht direkt."""
    from tests.abnahme._basis import firma_daten

    als(client, "TVK")
    fid = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Abnahme Mcp Vorschlag", aehnliche_bestaetigt=True)).json()["id"]
    token = _mcp_token(client, "TID")
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", headers={"Authorization": f"Bearer {token}"},
                    json={"entscheidung": "freigeben", "aehnliche_bestaetigt": True})
    assert r.status_code == 403 and fehlercode(r) == "mcp_nur_ueber_entwurf", r.text

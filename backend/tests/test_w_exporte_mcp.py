"""Exporte csv/xlsx der Auswertungen und MCP-Werkzeuge [W-01] bis [W-04] [T-08] [R-02] (§15.10, Vertrag W0, W9)."""

import pytest

from app import auswertung_export
from tests.hilfen_w import (
    API, als, bestellung, csv_zeilen, firma, get, mitbewerber, nur_sichtbare, projekt_w, rechnung, soll, xlsx_blaetter,
)
from tests.test_t08_mcp import _antwort, mcp, mcp_token, werkzeug  # noqa: F401 – Fixture mcp

EXPORTE = ("ist-soll", "umsatz-marge", "forecast", "lead-quellen", "verlustgruende")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _datei(client, art: str, fmt: str, erwartet: int = 200, **p):
    r = client.get(f"{API}/auswertungen/{art}", params={"format": fmt, **p})
    assert r.status_code == erwartet, r.text
    return r


def _daten() -> dict:
    k = firma("Export Kunde Eigen", betreuer="TVK")
    f = firma("Export Kunde Fremd")
    l = firma("Export Lieferant")
    bestellung(k, l, "2026-09-01", 1234.5, 777.77, "TVK")
    bestellung(f, l, "2026-09-01", 4321, 888.88, "TEA")
    rechnung("eingang", l, "2026-09-05", 555.55)
    mitbewerber("exportlicht", "Exportlicht Beispiel")
    projekt_w("Export verloren", phase="verloren", grund="preis", mitbewerber="exportlicht", budget=100, seit="2026-09-01", kunde_id=k)
    projekt_w("Export offen", budget=2000, chance=50, marge=20, monat="2026-12", quelle="messe", erstellt="2026-09-01", kunde_id=k)
    soll(2026, 7, 1000)
    return {"k": k, "f": f}


@pytest.mark.anforderung("W-01")
@pytest.mark.anforderung("W-02")
@pytest.mark.anforderung("W-03")
@pytest.mark.anforderung("W-04")
def test_w_export_xlsx_und_csv_gleiche_zeilen_wie_json(client, testnutzer):
    _daten()
    als(client, "TGF")
    r = _datei(client, "umsatz-marge", "csv", gruppe="kunde", gj=2026, pro_seite=1)   # ohne Blättern
    assert r.headers["content-type"].startswith("text/csv")
    assert r.headers["content-disposition"] == 'attachment; filename="auswertung-umsatz-marge-2026.csv"'
    z = csv_zeilen(r.content)
    assert z[0][:2] == ["art", "kunde.name"] and "marge_bestellung_eur" in z[0] and "ek_rechnung" in z[0]
    assert [x[1] for x in z[1:]] == ["Export Kunde Fremd", "Export Kunde Eigen", ""]
    assert z[2][z[0].index("auftragseingang")] == "1234,50" and z[2][z[0].index("anzahl_bestellungen")] == "1"
    r = _datei(client, "umsatz-marge", "xlsx", gruppe="kunde", gj=2026)
    assert r.headers["content-type"] == XLSX
    b = next(iter(xlsx_blaetter(r.content).values()))
    assert b[0][:2] == ["Art", "Kunde"] and "Marge Bestellungen (EUR)" in b[0]
    assert b[2][b[0].index("Auftragseingang")] == 1234.5
    r = _datei(client, "forecast", "xlsx", stichtag="2026-12-10")
    assert 'filename="auswertung-forecast-2026-12_2027-11.xlsx"' in r.headers["content-disposition"]
    b = next(iter(xlsx_blaetter(r.content).values()))
    assert len(b) == 1 + 12 + 3 and b[1][:4] == ["Eintrag", "2026-12", 1, 2000]
    b = next(iter(xlsx_blaetter(_datei(client, "ist-soll", "xlsx", gj=2026).content).values()))
    assert len(b) == 13 and b[1][0] == "2026-07" and b[1][b[0].index("Soll")] == 1000
    z = csv_zeilen(_datei(client, "ist-soll", "csv", gj=2026, ebene="verkaeufer").content)
    assert z[0][:2] == ["benutzer.kuerzel", "benutzer.name"] and {x[0] for x in z[1:]} == {"TVK", "TEA"}
    z = csv_zeilen(_datei(client, "lead-quellen", "csv", von="2026-09-01", bis="2026-09-30").content)
    assert z[0][:3] == ["art", "quelle.code", "quelle.bezeichnung"] and z[1][1] == "messe" and z[-1][0] == "ohne_quelle"
    b = xlsx_blaetter(_datei(client, "verlustgruende", "xlsx", gj=2026).content)
    assert list(b) == ["Gründe", "Mitbewerber"] and "Preis zu hoch" in b["Gründe"][1] and "Exportlicht Beispiel" in b["Mitbewerber"][1]
    z = csv_zeilen(_datei(client, "verlustgruende", "csv", gj=2026).content)
    assert z[0][0] == "art_tabelle" and [x[0] for x in z[1:]] == ["je_grund", "je_mitbewerber"]
    assert client.get(f"{API}/auswertungen/forecast", params={"format": "pdf"}).status_code == 422


@pytest.mark.anforderung("R-02")
def test_r02_export_ohne_ek_spalten_und_ohne_fremde_firmen(client, testnutzer):
    _daten()
    nur_sichtbare(client)
    for art in EXPORTE:
        for fmt in ("csv", "xlsx"):
            r = _datei(client, art, fmt)
            blaetter = xlsx_blaetter(r.content) if fmt == "xlsx" else {"csv": csv_zeilen(r.content)}
            zellen = " | ".join(str(c) for b in blaetter.values() for z in b for c in z if c is not None)
            for wert in ("Fremd", "4321", "777", "888", "555", "456"):   # fremder Kunde, EK, Marge
                assert wert not in zellen, (art, fmt, wert)
            for b in blaetter.values():
                kopf = [str(c).lower() for c in b[0]]
                assert not [k for k in kopf if k.startswith("ek") or "einkauf" in k or "ohne_ek" in k or "ohne ek" in k], kopf
                assert art == "forecast" or not [k for k in kopf if "marge" in k], kopf
    for g in ("verkaeufer", "team", "konzern", "lieferant", "monat"):
        kopf = csv_zeilen(_datei(client, "umsatz-marge", "csv", gruppe=g).content)[0]
        assert not [k for k in kopf if k.startswith("ek_") or "marge" in k or k == "anzahl_ohne_ek"], (g, kopf)


@pytest.mark.anforderung("W-02")
def test_w_export_leer_formelschutz_und_zeilengrenze(client, testnutzer, monkeypatch):
    als(client, "TGF")
    z = csv_zeilen(_datei(client, "umsatz-marge", "csv", gruppe="kunde").content)
    assert len(z) == 1 and "marge_bestellung_eur" in z[0]   # leere Datei behält die Spalten
    k, l = firma("=HYPERLINK(1) Beispiel"), firma("Export Lieferant")
    k2 = firma("Zweiter Beispielkunde")
    bestellung(k, l, "2026-09-01", 10, None, "TVK")
    bestellung(k2, l, "2026-09-01", 5, None, "TVK")
    z = csv_zeilen(_datei(client, "umsatz-marge", "csv", gruppe="kunde", gj=2026).content)
    assert z[1][1] == "'=HYPERLINK(1) Beispiel"
    monkeypatch.setattr(auswertung_export, "MAX_ZEILEN", 1)
    r = _datei(client, "umsatz-marge", "xlsx", 422, gruppe="kunde", gj=2026)
    assert r.json()["code"] == "zu_viele_zeilen" and r.json()["details"] == {"zeilen": 2, "maximal": 1}


# ---------------------------------------------------------------- MCP


@pytest.mark.anforderung("T-08")
def test_t08_werkzeuge_ist_soll_und_forecast_lesen(client, testnutzer, mcp):  # noqa: F811
    _daten()
    gf, vk, ea = (mcp_token(client, k) for k in ("TGF", "TVK", "TEA"))
    r = mcp.post("/mcp", headers={"accept": "application/json, text/event-stream", "authorization": f"Bearer {gf}"},
                 json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    tools = {t["name"]: t for t in _antwort(r)["result"]["tools"]}
    for n in ("ist_soll_lesen", "forecast_lesen"):
        assert tools[n]["annotations"]["readOnlyHint"] is True
    fehler, d = werkzeug(mcp, gf, "ist_soll_lesen", {"gj": 2026})
    assert not fehler and d["ebene"] == "gesamt" and d["gj"] == 2026
    fehler, d = werkzeug(mcp, gf, "forecast_lesen", {"gruppe": "verkaeufer"})
    assert not fehler and d["zeilen"][0]["verkaeufer"]["kuerzel"] == "TVK"
    fehler, d = werkzeug(mcp, vk, "ist_soll_lesen", {})   # Rechte des Token-Inhabers
    assert not fehler and d["ebene"] == "verkaeufer" and d["nur_eigene"] is True
    fehler, d = werkzeug(mcp, vk, "forecast_lesen", {})
    assert not fehler and d["nur_eigene"] is True and d["gruppe"] == "monat"
    fehler, d = werkzeug(mcp, ea, "forecast_lesen", {})
    assert fehler and "keine_berechtigung" in d
    fehler, d = werkzeug(mcp, vk, "forecast_lesen", {"gruppe": "team"})
    assert fehler and "keine_berechtigung" in d
    assert get(client, "/auswertungen/forecast", 401)["code"] == "nicht_angemeldet"

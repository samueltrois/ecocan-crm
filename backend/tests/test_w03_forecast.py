"""Forecast, Pipeline je Phase und Ampel [W-03] [P-06] [P-09] [R-02] (§15.6, Vertrag W5). Nur erfundene Testdaten."""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen_w import API, als, benutzer_id, firma, get, nur_sichtbare, projekt_w, team

pytestmark = pytest.mark.anforderung("W-03")
STICHTAG = "2026-12-10"
WERTE = ("anzahl", "budget", "gewichteter_umsatz", "erwartete_marge", "erwartete_marge_gewichtet")
PHASEN = ["anfrage", "lichtplanung", "angebot", "verhandlung", "auftrag", "lieferung"]


def _fc(client, erwartet: int = 200, **p):
    return get(client, "/auswertungen/forecast", erwartet, stichtag=STICHTAG, **p)


def _daten() -> dict:
    k = firma("Forecast Kunde Eigen", betreuer="TVK")
    f = firma("Forecast Kunde Fremd")
    return {
        "k": k, "f": f,
        "dez": projekt_w("Halle Dezember", "TVK", "angebot", 1000, 50, 20, "2026-12", kunde_id=k),
        "feb": projekt_w("Halle Februar", "TEA", "anfrage", 2000, 10, 30, "2027-02", kunde_id=f),
        "alt": projekt_w("Halle Oktober", "TVK", "verhandlung", 400, 75, 10, "2026-10", wv="2026-12-01"),
        "spaet": projekt_w("Halle spaeter", "TVK", "lichtplanung", 800, 25, None, "2028-01"),
        "ohne": projekt_w("Halle offen", "TEA", "anfrage", None, None, None, None, kunde_id=f),
        "auftrag": projekt_w("Halle Auftrag", "TVK", "auftrag", 5000, 100, 25, "2026-12"),
        "verloren": projekt_w("Halle verloren", "TVK", "verloren", 9999, 0, 25, "2026-12", grund="preis"),
    }


def _summe_stimmt(d: dict) -> None:
    for w in WERTE:
        assert round(sum(z[w] for z in d["zeilen"]), 2) == d["summe"][w], w


def test_w03_monatsreihe_mit_sonderzeilen_und_summe(client, testnutzer):
    _daten()
    als(client, "TGF")
    d = _fc(client)
    assert d["gruppe"] == "monat" and d["umfang"] == "pipeline" and d["von"] == "2026-12" and d["bis"] == "2027-11"
    assert d["stichtag"] == STICHTAG and d["nur_eigene"] is False and d["nur_sichtbare_firmen"] is False and d["ist_basis"] == "auftragseingang"
    monate = [z for z in d["zeilen"] if z["art"] == "eintrag"]
    assert [z["monat"] for z in monate] == ["2026-12"] + [f"2027-{m:02d}" for m in range(1, 12)]
    assert {k: monate[0][k] for k in WERTE} == {"anzahl": 1, "budget": 1000.0, "gewichteter_umsatz": 500.0, "erwartete_marge": 200.0,
                                                "erwartete_marge_gewichtet": 100.0}
    assert monate[1]["anzahl"] == 0 and monate[1]["budget"] == 0.0
    sonder = {z["art"]: z for z in d["zeilen"] if z["art"] != "eintrag"}
    assert [z["art"] for z in d["zeilen"][12:]] == ["ueberfaellig", "spaeter", "ohne_monat"]
    assert sonder["ueberfaellig"]["budget"] == 400.0 and sonder["spaeter"]["budget"] == 800.0 and sonder["ohne_monat"]["anzahl"] == 1
    assert "monat" not in sonder["spaeter"]
    assert d["summe"]["anzahl"] == 5 and d["summe"]["budget"] == 4200.0
    _summe_stimmt(d)


def test_w03_umfang_offen_mit_auftrag_und_lieferung(client, testnutzer):
    _daten()
    als(client, "TGF")
    d = _fc(client, umfang="offen")
    assert d["umfang"] == "offen" and d["zeilen"][0]["budget"] == 6000.0 and d["summe"]["anzahl"] == 6   # ohne verloren
    _summe_stimmt(d)


def test_w03_eigener_zeitraum_jedes_projekt_genau_einmal(client, testnutzer):
    _daten()
    als(client, "TGF")
    d = _fc(client, von="2026-10", bis="2026-12")   # Oktober liegt im Bereich: Monatszeile, nicht zusätzlich überfällig
    z = {x.get("monat", x["art"]): x["anzahl"] for x in d["zeilen"]}
    assert z == {"2026-10": 1, "2026-11": 0, "2026-12": 1, "ueberfaellig": 0, "spaeter": 2, "ohne_monat": 1}
    _summe_stimmt(d)
    d = _fc(client, von="2027-02", bis="2027-02")   # Dezember liegt vor "von", ist aber nicht überfällig: nicht enthalten
    z = {x.get("monat", x["art"]): x["anzahl"] for x in d["zeilen"]}
    assert z == {"2027-02": 1, "ueberfaellig": 1, "spaeter": 1, "ohne_monat": 1} and d["summe"]["anzahl"] == 4
    _summe_stimmt(d)
    d = _fc(client, von="2027-03")
    assert d["bis"] == "2028-02"
    for p in ({"von": "2027-03", "bis": "2027-02"}, {"von": "2027-13"}, {"von": "1999-12"}, {"von": "2000-01", "bis": "2099-12"}):
        assert _fc(client, 422, **p)["code"] == "validierung"


def test_w03_je_verkaeufer_team_und_gesamt(client, testnutzer):
    _daten()
    t = team("Team Leuchtkraft", "TVK")
    als(client, "TGF")
    d = _fc(client, gruppe="verkaeufer")
    assert [(z["verkaeufer"]["kuerzel"], z["anzahl"], z["budget"]) for z in d["zeilen"]] == [("TEA", 2, 2000.0), ("TVK", 3, 2200.0)]
    assert d["von"] is None and d["bis"] is None
    _summe_stimmt(d)
    d = _fc(client, gruppe="team")
    assert d["zeilen"][0]["team"] == {"id": t, "name": "Team Leuchtkraft"} and d["zeilen"][0]["anzahl"] == 3
    assert d["zeilen"][1]["art"] == "ohne_team" and d["zeilen"][1]["anzahl"] == 2
    _summe_stimmt(d)
    d = _fc(client, gruppe="gesamt")
    assert len(d["zeilen"]) == 1 and set(d["zeilen"][0]) == {"art", *WERTE} and d["zeilen"][0]["anzahl"] == 5
    d = _fc(client, gruppe="verkaeufer", von="2026-12", bis="2027-02")   # mit Zeitraum nur Projekte mit Vergabemonat darin
    assert [(z["verkaeufer"]["kuerzel"], z["anzahl"]) for z in d["zeilen"]] == [("TEA", 1), ("TVK", 1)]
    assert _fc(client, benutzer_id=benutzer_id("TVK"))["summe"]["anzahl"] == 3
    assert _fc(client, team_id=t)["summe"]["anzahl"] == 3


def test_w03_pipeline_je_phase_in_reihenfolge_p03(client, testnutzer):
    _daten()
    als(client, "TGF")
    d = get(client, "/auswertungen/pipeline", stichtag=STICHTAG)
    assert [p["phase"]["code"] for p in d["phasen"]] == PHASEN
    assert [p["ist_pipeline"] for p in d["phasen"]] == [True] * 4 + [False] * 2
    p = {x["phase"]["code"]: x for x in d["phasen"]}
    assert p["anfrage"]["anzahl"] == 2 and p["anfrage"]["budget"] == 2000.0 and p["lieferung"]["anzahl"] == 0
    assert p["verhandlung"]["anzahl_ueberfaellig"] == 1 and p["angebot"]["erwartete_marge_gewichtet"] == 100.0
    assert d["summe_pipeline"]["anzahl"] == 5 and d["summe_offen"]["anzahl"] == 6 and d["summe_offen"]["budget"] == 9200.0
    assert d["summe_pipeline"]["anzahl_ueberfaellig"] == 1
    assert get(client, "/auswertungen/pipeline", benutzer_id=benutzer_id("TEA"))["summe_offen"]["anzahl"] == 2


@pytest.mark.anforderung("R-02")
def test_w03_nur_eigene_projekte_und_403(client, testnutzer):
    _daten()
    t = team("Team Leuchtkraft", "TVK")
    als(client, "TVK")   # auswertung.eigene
    d = _fc(client)
    assert d["nur_eigene"] is True and d["summe"]["anzahl"] == 3
    assert [z["verkaeufer"]["kuerzel"] for z in _fc(client, gruppe="verkaeufer")["zeilen"]] == ["TVK"]
    assert get(client, "/auswertungen/pipeline")["summe_offen"]["anzahl"] == 4
    for p in ({"gruppe": "team"}, {"team_id": t}, {"benutzer_id": benutzer_id("TEA")}):
        f = _fc(client, 403, **p)
        assert f["code"] == "keine_berechtigung" and f["details"]["recht"] == "auswertung.alle"
    for p in ({"team_id": t}, {"benutzer_id": benutzer_id("TEA")}):
        assert get(client, "/auswertungen/pipeline", 403, **p)["code"] == "keine_berechtigung"
    assert get(client, "/auswertungen/pipeline-ampel", 403, team_id=t)["details"]["recht"] == "auswertung.alle"
    als(client, "TEA")   # keine Auswertung
    assert _fc(client, 403)["details"]["recht"] == "auswertung.eigene"
    assert get(client, "/auswertungen/pipeline", 403)["code"] == "keine_berechtigung"


@pytest.mark.anforderung("R-02")
def test_w03_summen_nur_ueber_sichtbare_projekte(client, testnutzer):
    d0 = _daten()
    nur_sichtbare(client)
    d = _fc(client)
    assert d["nur_sichtbare_firmen"] is True and d["ek_sichtbar"] is False
    assert d["summe"]["anzahl"] == 3 and d["summe"]["budget"] == 2200.0   # ohne die zwei Projekte des fremden Kunden
    assert [z["verkaeufer"]["kuerzel"] for z in _fc(client, gruppe="verkaeufer")["zeilen"]] == ["TVK"]
    p = get(client, "/auswertungen/pipeline")
    assert p["summe_pipeline"]["anzahl"] == 3 and len(p["phasen"]) == 6
    # Planwerte bleiben sichtbar (Frage 41, Startwert); sonst kein Margenschlüssel
    assert "erwartete_marge" in d["summe"] and not [k for k in d["summe"] if k.startswith("ek_") or k.startswith("marge")]
    assert d0["f"]


@pytest.mark.anforderung("P-09")
@pytest.mark.anforderung("R-02")
def test_p09_ampel_nur_sichtbare_projekte_sonst_wie_sicht(client, testnutzer):
    _daten()
    als(client, "TGF")
    voll = get(client, "/auswertungen/pipeline-ampel")
    with neue_sitzung() as s:
        sicht = {z["benutzer_id"]: dict(z) for z in s.execute(text("SELECT * FROM v_pipeline_ampel")).mappings()}
    assert {z["benutzer"]["id"] for z in voll["verkaeufer"]} == set(sicht)
    for z in voll["verkaeufer"]:
        v = sicht[z["benutzer"]["id"]]
        for k in ("anzahl_pipeline", "volumen_pipeline", "volumen_pipeline_gewichtet", "anzahl_offen", "volumen", "volumen_gewichtet",
                  "anzahl_ueberfaellig", "rot"):
            assert z[k] == (v[k] if isinstance(v[k], (bool, int)) else float(v[k])), k
    t = team("Team Leuchtkraft", "TEA")
    assert [z["benutzer"]["kuerzel"] for z in get(client, "/auswertungen/pipeline-ampel", team_id=t)["verkaeufer"]] == ["TEA"]
    nur_sichtbare(client)
    z = {x["benutzer"]["kuerzel"]: x for x in get(client, "/auswertungen/pipeline-ampel")["verkaeufer"]}
    assert z["TEA"]["anzahl_offen"] == 0 and z["TEA"]["volumen"] == 0.0   # Zeile bleibt, fremde Projekte zählen nicht
    assert z["TVK"]["anzahl_offen"] == 4


@pytest.mark.anforderung("R-02")
def test_w03_planmargen_nur_in_forecast_und_pipeline(client, testnutzer, monkeypatch):
    """§15.2: In den Schemas aus Teil 2 gibt es keine anderen EK-/Margenfelder als die Planwerte, und die hängen an einer Stelle."""
    import re

    from app import auswertung_dienst
    from app import schemas_auswertungen as sch
    from app.auswertung_projekte import PLANMARGEN

    muster = re.compile(r"^ek_|marge|faktor|gruende|anzahl_ohne_ek")
    for modell in (sch.QuelleZeile, sch.LeadQuellen, sch.Verlust, sch.VerlustGrundZeile, sch.VerlustMitbewerberZeile):
        assert not [f for f in modell.model_fields if muster.search(f) and f != "ek_sichtbar"], modell
    for modell in (sch.ForecastZeile, sch.PipelinePhase):
        assert {f for f in modell.model_fields if muster.search(f)} == set(PLANMARGEN)
    # Entscheidet Samuel Frage 41 mit „verbergen“, fehlen beide Schlüssel ganz
    monkeypatch.setattr(auswertung_dienst, "planwerte_sichtbar", lambda a: False)
    _daten()
    als(client, "TGF")
    assert "marge" not in str(_fc(client)) and "marge" not in str(get(client, "/auswertungen/pipeline"))

"""W-02 Umsatz und Marge je Verkäufer/Team/Kunde/Konzern/Lieferant/Monat, K-06 Konzernumsatz, R-02 Basisfilter,
R-01/T-06 Teams [W-02] [K-06] [R-01] [R-02] [T-06] (docs/architektur.md 15.2, 15.3, 15.5, 15.9; Vertrag W0, W1, W4).
Nur erfundene Testdaten."""

import pytest

from app.auswertung_dienst import EK_SCHLUESSEL, verteilt_runden
from tests.hilfen_w import (
    API, als, benutzer_id, bestellung, firma, get, konzern, projekt, provision, rechnung, rechte, sql, team,
)

pytestmark = pytest.mark.anforderung("W-02")
GJ = 2026


def _daten() -> dict:
    h = konzern("Nordlicht Holding")
    k1 = firma("Nordlicht Nord GmbH", konzern_id=h, betreuer="TVK")
    k2 = firma("Nordlicht Süd GmbH", konzern_id=h)
    k3 = firma("Einzelstrahl KG")
    l1 = firma("Lampenquelle Eins AG")
    l2 = firma("Lampenquelle Zwei AG")
    partner = firma("Partnerbüro Funke")
    p1 = projekt("Halle Nord", "TVK", k1)
    provision(p1, [("TVK", 60), ("TEA", 40)])
    p2 = projekt("Halle Süd", "TEA", k2)
    p3 = projekt("Halle Einzel", "TVK", k3)
    provision(p3, [("TVK", 50), (partner, 50)])
    p4 = projekt("Halle ohne Verantwortung", None, k3)
    bestellung(k1, l1, "2026-08-03", 1000, ek=600, verkaeufer="TVK")
    bestellung(k2, l1, "2026-09-03", 2000, ek=None, verkaeufer="TEA")
    b3 = bestellung(k3, l2, "2026-10-03", 300, ek=200, verkaeufer="TID")
    bestellung(k3, l2, "2026-10-04", 70, ek=50)
    rechnung("ausgang", k1, "2026-08-01", 100.01, projekt_id=p1)
    rechnung("ausgang", k2, "2026-09-01", 500, projekt_id=p2)
    rechnung("ausgang", k3, "2026-10-01", 200, projekt_id=p3)
    rechnung("ausgang", k3, "2026-10-02", 300, bestellung_id=b3)
    rechnung("ausgang", k3, "2026-11-01", 50)
    rechnung("ausgang", k3, "2026-11-02", 25, projekt_id=p4)
    rechnung("eingang", l1, "2026-08-15", 40, projekt_id=p1)
    rechnung("eingang", l2, "2026-11-15", 10)
    return {"h": h, "k1": k1, "k2": k2, "k3": k3, "l1": l1, "l2": l2, "partner": partner, "p1": p1}


def _um(client, erwartet=200, **params):
    params.setdefault("gj", GJ)
    params.setdefault("stichtag", "2026-12-23")
    return get(client, "/auswertungen/umsatz-marge", erwartet, **params)


def _summen_stimmen(d: dict) -> None:
    for schl in ("ist", "auftragseingang", "umsatz_rechnung", "ek_bestellung", "ek_rechnung", "marge_bestellung_eur", "marge_rechnung_eur"):
        if schl in d["summe"]:
            assert round(sum(z[schl] for z in d["eintraege"]), 2) == d["summe"][schl], (d["gruppe"], schl)


def _rm(z: dict) -> tuple:
    return z["marge_rechnung_eur"], z["marge_rechnung_pct"], z["marge_rechnung_anzahl_ohne_ek"], z["marge_rechnung_anzahl_ohne_umsatz"]


def _ek_schluessel(daten) -> list[str]:
    funde = []
    if isinstance(daten, dict):
        for k, v in daten.items():
            if k != "ek_sichtbar" and (k in EK_SCHLUESSEL or k.startswith("ek_") or "marge" in k):
                funde.append(k)
            funde += _ek_schluessel(v)
    elif isinstance(daten, list):
        for v in daten:
            funde += _ek_schluessel(v)
    return funde


def test_w02_verkaeufer_zuordnung_provision_verantwortlicher_bestellung_partner_nicht_zugeordnet(client, testnutzer):
    _daten()
    als(client, "TGF")
    d = _um(client)
    assert d["gruppe"] == "verkaeufer" and d["zeitraum"] == {"von": "2026-07-01", "bis": "2027-06-30"}
    s = d["summe"]
    assert s["auftragseingang"] == 3370.0 and s["anzahl_bestellungen"] == 4
    assert s["umsatz_rechnung"] == 1175.01 and s["anzahl_rechnungen"] == 6
    assert s["ek_bestellung"] == 850.0 and s["marge_bestellung_eur"] == 520.0 and s["marge_bestellung_pct"] == 37.96
    assert s["anzahl_ohne_ek"] == 1
    # Rechnungsmarge nur mit Gegenstück (15.14): nur Halle Nord hat beide Seiten: 100,01 - 40 = 60,01 = 60,00 %
    assert s["ek_rechnung"] == 50.0 and _rm(s) == (60.01, 60.0, 5, 1)
    assert s["ist"] == s["auftragseingang"]
    zeilen = {(z["verkaeufer"]["kuerzel"] if z["art"] == "eintrag" else z["art"]): z for z in d["eintraege"]}
    assert zeilen["TVK"]["umsatz_rechnung"] == 160.01      # 60 % von 100,01 + 50 % von 200
    assert zeilen["TEA"]["umsatz_rechnung"] == 540.0       # 40 % von 100,01 + Verantwortlicher von Halle Süd
    assert zeilen["TID"]["umsatz_rechnung"] == 300.0       # ohne Projekt -> Verkäufer der Bestellung
    assert zeilen["partneranteile"]["umsatz_rechnung"] == 100.0 and "verkaeufer" not in zeilen["partneranteile"]
    assert zeilen["nicht_zugeordnet"]["umsatz_rechnung"] == 75.0 and zeilen["nicht_zugeordnet"]["auftragseingang"] == 70.0
    assert [z["art"] for z in d["eintraege"]][-2:] == ["nicht_zugeordnet", "partneranteile"]   # Sonderzeilen am Ende
    assert [z["verkaeufer"]["kuerzel"] for z in d["eintraege"][:3]] == ["TEA", "TVK", "TID"]   # ist absteigend
    # Bestellmarge nur über Bestellungen mit EK
    assert zeilen["TEA"]["marge_bestellung_eur"] == 0.0 and zeilen["TEA"]["marge_bestellung_pct"] is None
    assert zeilen["TEA"]["anzahl_ohne_ek"] == 1 and zeilen["TVK"]["marge_bestellung_pct"] == 40.0
    # 60 % : 60,006 -> 60,01 - 24; 40 %: 40,004 -> 40,00 - 16
    assert _rm(zeilen["TVK"]) == (36.01, 60.01, 1, 0) and _rm(zeilen["TEA"]) == (24.0, 60.0, 1, 0)
    assert _rm(zeilen["TID"]) == (0.0, None, 1, 0) and _rm(zeilen["partneranteile"]) == (0.0, None, 1, 0)
    assert _rm(zeilen["nicht_zugeordnet"]) == (0.0, None, 2, 1)
    _summen_stimmen(d)


def test_w02_provision_60_40_ungerader_betrag_summe_gleich_betrag(client, testnutzer):
    g = _daten()
    als(client, "TGF")
    d = _um(client, kunde_id=g["k1"])
    werte = sorted(z["umsatz_rechnung"] for z in d["eintraege"])
    assert werte == [40.0, 60.01] and d["summe"]["umsatz_rechnung"] == 100.01
    # DB-Invariante: Σ Anteile = Rechnungsbetrag je Rechnung (ungerundet)
    assert sql("SELECT count(*) FROM (SELECT rechnung_id FROM v_rechnung_zuordnung GROUP BY rechnung_id, betrag_netto "
               "HAVING sum(betrag_anteil) <> betrag_netto) x") == 0
    assert sql("SELECT count(DISTINCT rechnung_id) FROM v_rechnung_zuordnung") == 8
    assert sorted(str(x) for x in verteilt_runden([50.005, 50.005])) == ["50.00", "50.01"]
    assert sum(verteilt_runden([0.333, 0.333, 0.334])) == 1


def test_w02_je_gruppe_summe_der_zeilen_gleich_summe(client, testnutzer):
    g = _daten()
    team("Team Funke", "TVK", "TEA")
    als(client, "TGF")
    for gruppe in ("verkaeufer", "team", "kunde", "konzern", "lieferant", "monat"):
        d = _um(client, gruppe=gruppe)
        assert d["summe"]["umsatz_rechnung"] == 1175.01 and d["summe"]["auftragseingang"] == 3370.0, gruppe
        _summen_stimmen(d)
        assert d["gesamt"] == len(d["eintraege"])
    t = {z["team"]["name"] if "team" in z else z["art"]: z for z in _um(client, gruppe="team")["eintraege"]}
    assert t["Team Funke"]["auftragseingang"] == 3000.0 and t["ohne_team"]["umsatz_rechnung"] == 475.0
    k = {z["kunde"]["id"] if "kunde" in z else z["art"]: z for z in _um(client, gruppe="kunde")["eintraege"]}
    assert k[g["k1"]]["ek_rechnung"] == 40.0 and k["ohne_kunde"]["ek_rechnung"] == 10.0 and k[g["k3"]]["umsatz_rechnung"] == 575.0
    kz = {z["konzern"]["name"] if "konzern" in z else z["art"]: z for z in _um(client, gruppe="konzern")["eintraege"]}
    assert set(kz) == {"Nordlicht Holding", "ohne_konzern"} and kz["Nordlicht Holding"]["umsatz_rechnung"] == 600.01
    lf = _um(client, gruppe="lieferant")["eintraege"]
    zeile = {z["lieferant"]["id"] if "lieferant" in z else z["art"]: z for z in lf}
    assert set(zeile[g["l1"]]["lieferant"]) == {"id", "name", "sichtbar"} and zeile[g["l1"]]["lieferant"]["sichtbar"] is True
    assert zeile[g["l1"]]["auftragseingang"] == 3000.0 and zeile[g["l1"]]["ek_rechnung"] == 40.0
    assert zeile[g["l2"]]["umsatz_rechnung"] == 300.0 and zeile["ohne_lieferant"]["umsatz_rechnung"] == 875.01
    m = _um(client, gruppe="monat")
    assert [z["monat"] for z in m["eintraege"]][:2] == ["2026-07", "2026-08"] and len(m["eintraege"]) == 12
    assert next(z for z in m["eintraege"] if z["monat"] == "2026-11")["umsatz_rechnung"] == 75.0
    # Blättern, Sortierung, Zeitraum
    s1 = _um(client, gruppe="kunde", pro_seite=1, sortierung="name")
    assert s1["gesamt"] == 4 and len(s1["eintraege"]) == 1 and s1["eintraege"][0]["kunde"]["name"] == "Einzelstrahl KG"
    s2 = _um(client, gruppe="kunde", sortierung="-umsatz_rechnung")
    assert [z["kunde"]["name"] for z in s2["eintraege"][:3]] == ["Einzelstrahl KG", "Nordlicht Süd GmbH", "Nordlicht Nord GmbH"]
    assert _um(client, 422, sortierung="unbekannt")["code"] == "validierung"
    assert _um(client, 422, von="2026-08-01")["code"] == "validierung"   # gj und von zugleich
    assert client.get(f"{API}/auswertungen/umsatz-marge", params={"von": "2026-09-01", "bis": "2026-08-01"}).status_code == 422
    r = client.get(f"{API}/auswertungen/umsatz-marge", params={"von": "2026-08-01", "bis": "2026-08-31"})
    assert r.json()["summe"]["auftragseingang"] == 1000.0 and r.json()["summe"]["umsatz_rechnung"] == 100.01


def test_w02_gutschrift_und_ist_basis_rechnung(client, testnutzer):
    g = _daten()
    rechnung("ausgang", g["k3"], "2026-11-20", -50)
    als(client, "TGF")
    assert client.patch(f"{API}/einstellungen/auswertung_ist_basis", json={"wert": "rechnung"}).status_code == 200
    d = _um(client, gruppe="konzern")
    assert d["ist_basis"] == "rechnung" and d["summe"]["ist"] == d["summe"]["umsatz_rechnung"] == 1125.01
    assert d["eintraege"][0]["art"] == "eintrag" and d["eintraege"][0]["ist"] == 600.01


@pytest.mark.anforderung("R-02")
def test_w02_ohne_ek_recht_fehlen_alle_ek_schluessel_und_sortierung_403(client, testnutzer):
    _daten()
    rechte(client, "TGF", **{"preise.ek_sehen": False})
    als(client, "TGF")
    for gruppe in ("verkaeufer", "team", "kunde", "konzern", "lieferant", "monat"):
        d = _um(client, gruppe=gruppe)
        assert d["ek_sichtbar"] is False
        assert _ek_schluessel(d) == [], gruppe
        for schl in EK_SCHLUESSEL:
            assert schl not in d["summe"]
    # Eingangsrechnungen sind ohne EK-Recht nicht sichtbar -> keine Zeile ohne_kunde
    assert "ohne_kunde" not in [z["art"] for z in _um(client, gruppe="kunde")["eintraege"]]
    for s in ("marge_bestellung_eur", "-marge_rechnung_eur"):
        r = client.get(f"{API}/auswertungen/umsatz-marge", params={"sortierung": s})
        assert r.status_code == 403 and r.json()["code"] == "ek_recht_noetig"


@pytest.mark.anforderung("R-02")
def test_w02_ek_schluesselliste_deckt_ausgabeschema(client, testnutzer):
    """§15.2: EK_SCHLUESSEL enthält jedes Feld der Ausgabe-Schemas, das auf die Muster aus 14.7 passt."""
    import re

    from app.schemas_auswertungen import IstSoll, UmsatzMarge

    muster = re.compile(r"^ek_|marge|anzahl_ohne_ek")

    def felder(modell, gesehen=set()):
        aus = set()
        for name, f in modell.model_fields.items():
            aus.add(name)
            for typ in getattr(f.annotation, "__args__", (f.annotation,)):
                for t in getattr(typ, "__args__", (typ,)):
                    if hasattr(t, "model_fields") and t not in gesehen:
                        gesehen.add(t)
                        aus |= felder(t, gesehen)
        return aus

    passend = {f for m in (UmsatzMarge, IstSoll) for f in felder(m) if muster.search(f) and f != "ek_sichtbar"}
    assert passend == set(EK_SCHLUESSEL)


@pytest.mark.anforderung("R-02")
def test_w02_nur_eigene_anteile(client, testnutzer):
    g = _daten()
    team("Team Eigen", "TVK")
    als(client, "TVK")   # auswertung.eigene
    d = _um(client)
    assert d["nur_eigene"] is True and [z["verkaeufer"]["kuerzel"] for z in d["eintraege"]] == ["TVK"]
    assert d["summe"]["auftragseingang"] == 1000.0 and d["summe"]["umsatz_rechnung"] == 160.01
    k = _um(client, gruppe="kunde")
    assert {z["kunde"]["id"] for z in k["eintraege"]} == {g["k1"], g["k3"]} and k["summe"]["umsatz_rechnung"] == 160.01
    for params in ({"gruppe": "team"}, {"team_id": 1}, {"benutzer_id": benutzer_id("TEA")}):
        r = client.get(f"{API}/auswertungen/umsatz-marge", params=params)
        assert r.status_code == 403 and r.json()["details"]["recht"] == "auswertung.alle", params
    assert client.get(f"{API}/auswertungen/umsatz-marge", params={"benutzer_id": benutzer_id("TVK")}).status_code == 200


@pytest.mark.anforderung("R-02")
def test_r02_basisfilter_eigene_bestellung_mit_nicht_sichtbarem_kunden_zaehlt_nicht(client, testnutzer):
    g = _daten()
    bestellung(g["k2"], g["l1"], "2026-11-11", 4444, verkaeufer="TVK")   # Kunde K2 für TVK ohne lesen_alle nicht sichtbar
    rechte(client, "TVK", **{"firma.lesen_alle": False})
    als(client, "TVK")
    d = _um(client)
    assert d["nur_sichtbare_firmen"] is True and d["summe"]["auftragseingang"] == 1000.0
    assert "4444" not in client.get(f"{API}/auswertungen/umsatz-marge", params={"gruppe": "monat", "gj": GJ}).text
    i = get(client, "/auswertungen/ist-soll", stichtag="2026-12-23")
    assert i["summe"]["auftragseingang"] == 1000.0
    lf = {z["lieferant"]["id"]: z["lieferant"] for z in _um(client, gruppe="lieferant")["eintraege"] if "lieferant" in z}
    assert lf[g["l1"]]["sichtbar"] is False and set(lf[g["l1"]]) == {"id", "name", "sichtbar"}


# ---------------------------------------------------------------- K-06


@pytest.mark.anforderung("K-06")
def test_k06_konzernumsatz_summe_der_gesellschaften(client, testnutzer):
    g = _daten()
    als(client, "TGF")
    d = _um(client, gruppe="konzern", konzern_id=g["h"])
    assert len(d["eintraege"]) == 1 and d["eintraege"][0]["konzern"] == {"id": g["h"], "name": "Nordlicht Holding"}
    assert d["eintraege"][0]["auftragseingang"] == 3000.0 and d["eintraege"][0]["umsatz_rechnung"] == 600.01
    assert d["summe"]["auftragseingang"] == 3000.0
    je = _um(client, gruppe="kunde", konzern_id=g["h"])
    assert {z["kunde"]["name"]: z["auftragseingang"] for z in je["eintraege"]} == {"Nordlicht Nord GmbH": 1000.0, "Nordlicht Süd GmbH": 2000.0}
    assert round(sum(z["umsatz_rechnung"] for z in je["eintraege"]), 2) == 600.01
    leer = _um(client, gruppe="konzern", konzern_id=konzern("Leer Holding"))
    assert leer["eintraege"] == [] and leer["summe"]["auftragseingang"] == 0.0


@pytest.mark.anforderung("K-06")
@pytest.mark.anforderung("R-02")
def test_k06_ohne_lesen_alle_nur_sichtbare_gesellschaften(client, testnutzer):
    g = _daten()
    sql("UPDATE firma SET betreuer_id = (SELECT id FROM benutzer WHERE kuerzel = 'TGF') WHERE id = :k", k=g["k1"])
    rechte(client, "TGF", **{"firma.lesen_alle": False})
    als(client, "TGF")
    r = client.get(f"{API}/auswertungen/umsatz-marge", params={"gruppe": "konzern", "konzern_id": g["h"], "gj": GJ})
    d = r.json()
    assert d["nur_sichtbare_firmen"] is True
    assert d["eintraege"][0]["auftragseingang"] == 1000.0 and d["eintraege"][0]["umsatz_rechnung"] == 100.01
    assert "Nordlicht Süd" not in r.text and "2000" not in r.text and "500.0" not in r.text
    je = _um(client, gruppe="kunde", konzern_id=g["h"])
    assert [z["kunde"]["name"] for z in je["eintraege"]] == ["Nordlicht Nord GmbH"]


@pytest.mark.anforderung("K-06")
def test_k06_ohne_auswertungsrecht_403(client, testnutzer):
    als(client, "TEA")   # externe Akquise: kein Auswertungsrecht
    r = client.get(f"{API}/auswertungen/umsatz-marge", params={"gruppe": "konzern"})
    assert r.status_code == 403


# ---------------------------------------------------------------- Teams [R-01] [T-06]


@pytest.mark.anforderung("R-01")
@pytest.mark.anforderung("W-03")
@pytest.mark.anforderung("T-06")
def test_r01_teams_nur_mit_benutzer_verwalten_und_loeschen_benutzt_409(client, testnutzer):
    als(client, "TVK")
    assert client.post(f"{API}/teams", json={"name": "Team Ost"}).status_code == 403
    als(client, "TGF")
    r = client.post(f"{API}/teams", json={"name": "  Team Ost  "})
    assert r.status_code == 201 and r.json() == {"id": r.json()["id"], "name": "Team Ost", "mitglieder": []}
    tid = r.json()["id"]
    assert client.post(f"{API}/teams", json={"name": "team ost"}).json()["code"] == "team_vorhanden"
    assert client.post(f"{API}/teams", json={"name": "  "}).status_code == 422
    assert client.post(f"{API}/teams", json={"name": "x" * 101}).status_code == 422
    r = client.patch(f"{API}/benutzer/{benutzer_id('TVK')}", json={"team_id": tid})
    assert r.status_code == 200, r.text
    assert client.patch(f"{API}/benutzer/{benutzer_id('TVK')}", json={"team_id": 99999}).json()["code"] == "team_unbekannt"
    als(client, "TVK")
    teams = get(client, "/teams")
    assert teams == [{"id": tid, "name": "Team Ost", "mitglieder": [{"id": benutzer_id("TVK"), "kuerzel": "TVK", "name": "Viktor Probst"}]}]
    assert client.patch(f"{API}/teams/{tid}", json={"name": "Team Nordost"}).status_code == 403
    assert client.delete(f"{API}/teams/{tid}").status_code == 403
    als(client, "TGF")
    client.put(f"{API}/soll-werte", json={"gj": GJ, "team_id": tid, "monate": [{"monat": "2026-07", "betrag": 5}]})
    r = client.delete(f"{API}/teams/{tid}")
    assert r.status_code == 409 and r.json()["code"] == "team_in_verwendung" and r.json()["details"] == {"benutzer": 1, "soll_werte": 1}
    r = client.patch(f"{API}/teams/{tid}", json={"name": "Team Nordost"})
    assert r.status_code == 200 and r.json()["name"] == "Team Nordost"
    assert client.patch(f"{API}/teams/99999", json={"name": "X"}).status_code == 404
    client.post(f"{API}/teams", json={"name": "Team West"})
    assert client.patch(f"{API}/teams/{tid}", json={"name": "TEAM WEST"}).json()["code"] == "team_vorhanden"
    client.patch(f"{API}/benutzer/{benutzer_id('TVK')}", json={"team_id": None})
    client.put(f"{API}/soll-werte", json={"gj": GJ, "team_id": tid, "monate": [{"monat": "2026-07", "betrag": None}]})
    assert client.delete(f"{API}/teams/{tid}").status_code == 204
    assert sql("SELECT string_agg(aktion, ',' ORDER BY id) FROM aenderungsprotokoll WHERE tabelle = 'team' AND datensatz_id = :i",
               i=str(tid)) == "INSERT,UPDATE,DELETE"


@pytest.mark.anforderung("T-08")
def test_t08_mcp_token_schreibt_keine_teams_und_soll(client, testnutzer):
    from tests.abnahme.test_abnahme_t08_mcp import _mcp_token

    token = _mcp_token(client, "TGF")
    client.cookies.clear()
    kopf = {"Authorization": f"Bearer {token}"}
    for methode, pfad, daten in (("post", "/teams", {"name": "MCP"}),
                                 ("put", "/soll-werte", {"gj": GJ, "monate": [{"monat": "2026-07", "betrag": 1}]})):
        r = getattr(client, methode)(f"{API}{pfad}", json=daten, headers=kopf)
        assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf"
    assert client.get(f"{API}/auswertungen/umsatz-marge", headers=kopf).status_code == 200


def test_w02_bw1_summe_getrennt_gerundet_und_gleich_ist_soll(client, testnutzer):
    """Befund B-W1: Die Summe ist der exakte Wert, kaufmännisch gerundet, und nimmt nicht an der Restverteilung der Zeilen teil.

    Zwei Rechnungen zu 100,03 mit 60/40: TEA 40,012 + 40,012 = 80,024 -> 80,02; TVK 60,018 + 60,018 = 120,036 -> 120,04.
    Eingangsrechnungen (EK) 50,03 und 50,03: TEA 20,012 + 20,012 = 40,024 -> 40,02."""
    k1, k2, l = firma("Centgenau Eins GmbH"), firma("Centgenau Zwei GmbH"), firma("Centgenau Lieferant AG")
    for k in (k1, k2):
        p = projekt(f"Cent {k}", "TVK", k)
        provision(p, [("TVK", 60), ("TEA", 40)])
        rechnung("ausgang", k, "2026-10-01", 100.03, projekt_id=p)
        rechnung("eingang", l, "2026-10-01", 50.03, projekt_id=p)
    als(client, "TGF")
    for kuerzel, umsatz, ek in (("TEA", 80.02, 40.02), ("TVK", 120.04, 60.04)):
        wer = benutzer_id(kuerzel)
        soll = get(client, "/auswertungen/ist-soll", gj=GJ, benutzer_id=wer)["summe"]["umsatz_rechnung"]
        for gruppe in ("verkaeufer", "kunde", "konzern", "lieferant", "monat"):
            d = _um(client, gruppe=gruppe, benutzer_id=wer)
            s = d["summe"]
            assert (s["umsatz_rechnung"], s["ek_rechnung"], s["marge_rechnung_eur"]) == (umsatz, ek, round(umsatz - ek, 2)), (kuerzel, gruppe)
            assert s["umsatz_rechnung"] == soll
            for feld in ("umsatz_rechnung", "ek_rechnung", "marge_rechnung_eur"):
                assert round(sum(z[feld] for z in d["eintraege"]), 2) == s[feld], (kuerzel, gruppe, feld)


@pytest.mark.anforderung("W-04")
def test_w04_w03_bw1_andere_auswertungen_ohne_dasselbe_muster(client, testnutzer):
    """Lead-Quellen: Σ Zeilen = Summe = exakter gerundeter Wert, auch wenn Anteile Bruchteile von Cent haben (nur sichtbare Zeilen)."""
    k = firma("Centgenau Drei GmbH")
    for quelle in ("messe", "website", "planer"):
        p = projekt(f"Cent {quelle}", "TVK", k)
        sql("UPDATE projekt SET lead_quelle_id = (SELECT id FROM auswahlwert WHERE liste = 'lead_quelle' AND code = :c) WHERE id = :p", c=quelle, p=p)
        provision(p, [("TVK", 33.33), ("TEA", 66.67)])
        rechnung("ausgang", k, "2026-10-01", 100.01, projekt_id=p)
    als(client, "TGF")
    d = get(client, "/auswertungen/lead-quellen", gj=GJ)
    assert d["summe"]["umsatz_rechnung"] == 300.03 == round(sum(z["umsatz_rechnung"] for z in d["zeilen"]), 2)


# ---------------------------------------------------------------- Rechnungsmarge nur mit Gegenstück (15.14)

ALLE_GRUPPEN = ("verkaeufer", "team", "kunde", "konzern", "lieferant", "monat")


def _summe(client, **p) -> dict:
    return _um(client, **p)["summe"]


def test_w02_rechnungsmarge_ohne_eingangsrechnung_keine_100_prozent(client, testnutzer):
    k = firma("Gegenstück Kunde GmbH")
    rechnung("ausgang", k, "2026-10-01", 25000, projekt_id=projekt("Ohne Einkauf", "TVK", k))
    als(client, "TGF")
    for gruppe in ALLE_GRUPPEN:
        d = _um(client, gruppe=gruppe)
        assert d["summe"]["umsatz_rechnung"] == 25000.0 and _rm(d["summe"]) == (0.0, None, 1, 0), gruppe
        assert [_rm(z) for z in d["eintraege"] if z["umsatz_rechnung"]] == [(0.0, None, 1, 0)], gruppe


def test_w02_rechnungsmarge_bezug_ueber_projekt_oder_bestellung_nicht_ueber_bestellung_projekt(client, testnutzer):
    k, l = firma("Gegenstück Kunde GmbH"), firma("Gegenstück Lieferant AG")
    als(client, "TGF")
    # ohne Bezug auf beiden Seiten
    rechnung("ausgang", k, "2026-10-01", 1000)
    rechnung("eingang", l, "2026-10-01", 400)
    assert _rm(_summe(client)) == (0.0, None, 1, 1)
    # Bezug über das Projekt: 200 - 50 = 150 = 75 %
    p = projekt("Bezug Projekt", "TVK", k)
    rechnung("ausgang", k, "2026-10-01", 200, projekt_id=p)
    rechnung("eingang", l, "2026-10-01", 50, projekt_id=p)
    assert _rm(_summe(client)) == (150.0, 75.0, 1, 1)
    # Bezug über die Bestellung: + 300 - 210 = 240 von 500 = 48 %
    b = bestellung(k, l, "2026-09-01", 300, ek=210, verkaeufer="TVK")
    rechnung("ausgang", k, "2026-10-02", 300, bestellung_id=b)
    rechnung("eingang", l, "2026-10-02", 210, bestellung_id=b)
    assert _rm(_summe(client)) == (240.0, 48.0, 1, 1)
    # Bestellung gehört zum Projekt, die Rechnungen nennen aber einmal nur das Projekt, einmal nur die Bestellung: kein Bezug
    q = projekt("Nur über die Bestellung", "TVK", k)
    c = bestellung(k, l, "2026-09-02", 70, ek=30, verkaeufer="TVK")
    sql("UPDATE bestellung SET projekt_id = :p WHERE id = :b", p=q, b=c)
    rechnung("ausgang", k, "2026-10-03", 70, projekt_id=q)
    rechnung("eingang", l, "2026-10-03", 30, bestellung_id=c)
    s = _summe(client)
    assert _rm(s) == (240.0, 48.0, 2, 2) and (s["umsatz_rechnung"], s["ek_rechnung"]) == (1570.0, 690.0)


def test_w02_rechnungsmarge_gutschrift_ist_kein_gegenstueck_mindert_aber_mit(client, testnutzer):
    k, l = firma("Gutschrift Kunde GmbH"), firma("Gutschrift Lieferant AG")
    als(client, "TGF")
    p1, p2, p3 = (projekt(f"Gutschrift {i}", "TVK", k) for i in range(3))
    rechnung("ausgang", k, "2026-10-01", 1000, projekt_id=p1)
    rechnung("eingang", l, "2026-10-01", -50, projekt_id=p1)
    assert _rm(_summe(client)) == (0.0, None, 1, 1)
    rechnung("eingang", l, "2026-10-01", 500, projekt_id=p2)
    rechnung("ausgang", k, "2026-10-01", -500, projekt_id=p2)
    assert _rm(_summe(client)) == (0.0, None, 2, 2)
    # vollständiges Projekt: Gutschriften beider Seiten zählen mit: (600 - 100) - (300 - 50) = 250 von 500 = 50 %
    for art, f, betrag in (("ausgang", k, 600), ("ausgang", k, -100), ("eingang", l, 300), ("eingang", l, -50)):
        rechnung(art, f, "2026-10-05", betrag, projekt_id=p3)
    assert _rm(_summe(client)) == (250.0, 50.0, 2, 2)
    # Umsatz mit Gegenstück wird negativ: 500 - 700 = -200; -200 - 250 = -450, kein Prozentwert
    rechnung("ausgang", k, "2026-10-06", -700, projekt_id=p3)
    assert _rm(_summe(client)) == (-450.0, None, 2, 2)


def test_w02_rechnungsmarge_alle_gruppen_summe_auf_den_cent_und_nie_100_prozent(client, testnutzer):
    """Anteile mit Bruchteilen von Cent, Paar über Monate und Lieferanten verteilt. Σ Zeilen = Summe auch für die Marge (B-W1)."""
    h = konzern("Gegenstück Holding")
    k1, k2, l1, l2 = firma("Paar Eins GmbH", konzern_id=h), firma("Paar Zwei GmbH"), firma("Paar Lieferant Eins AG"), firma("Paar Lieferant Zwei AG")
    team("Team Paar", "TVK")
    for i, k in enumerate((k1, k2)):
        p = projekt(f"Paar {i}", "TVK", k)
        provision(p, [("TVK", 60), ("TEA", 40)])
        rechnung("ausgang", k, "2026-10-01", 100.03, projekt_id=p)
        rechnung("eingang", l1, "2026-09-01", 50.03, projekt_id=p)
        rechnung("eingang", l2, "2026-11-01", 10.01, projekt_id=p)
    rechnung("ausgang", k2, "2026-10-09", 999.99)
    als(client, "TGF")
    for filter_ in ({}, {"benutzer_id": benutzer_id("TEA")}, {"kunde_id": k1}, {"lieferant_id": l1}):
        for gruppe in ALLE_GRUPPEN:
            d = _um(client, gruppe=gruppe, **filter_)
            _summen_stimmen(d)
            for z in d["eintraege"]:
                assert z["marge_rechnung_pct"] is None or 0 < z["marge_rechnung_pct"] < 100, (gruppe, z)
    # 200,06 - 120,08 = 79,98 = 39,98 %; TEA 80,024 -> 80,02 - 48,032 -> 48,03 = 31,99; nur Lieferant 1: 0 - 100,06
    assert _rm(_summe(client)) == (79.98, 39.98, 1, 0)
    assert _rm(_summe(client, benutzer_id=benutzer_id("TEA")))[0] == 31.99
    assert _rm(_summe(client, kunde_id=k1)) == (39.99, 39.98, 0, 0)
    assert _rm(_summe(client, lieferant_id=l1)) == (-100.06, None, 0, 0)
    ohne = {z["art"]: z for z in _um(client, gruppe="lieferant")["eintraege"]}["ohne_lieferant"]
    assert _rm(ohne) == (200.06, None, 1, 0)
    m = {z["monat"]: _rm(z) for z in _um(client, gruppe="monat")["eintraege"]}
    assert m["2026-09"] == (-100.06, None, 0, 0) and m["2026-10"] == (200.06, None, 1, 0) and m["2026-11"] == (-20.02, None, 0, 0)
    # eigene Sicht: das Gegenstück wird nicht auf eigene Anteile beschränkt
    rechte(client, "TVK", **{"preise.ek_sehen": True})
    als(client, "TVK")
    assert _rm(_summe(client)) == (47.99, 39.98, 0, 0)   # 120,036 -> 120,04 - 72,048 -> 72,05


def test_w02_rechnungsmarge_filter_auf_person_ohne_anteil_an_der_gegenseite(client, testnutzer):
    """Ausgang mit Projekt und Bestellung von TVK, Eingang nur mit der Bestellung von TEA: beim Filter TVK bleibt der Bezug bestehen."""
    k, l = firma("Filter Kunde GmbH"), firma("Filter Lieferant AG")
    p, b = projekt("Filter", "TVK", k), bestellung(k, l, "2026-09-01", 100, ek=60, verkaeufer="TEA")
    rechnung("ausgang", k, "2026-10-01", 100, projekt_id=p, bestellung_id=b)
    rechnung("eingang", l, "2026-10-01", 60, bestellung_id=b)
    als(client, "TGF")
    assert _rm(_summe(client)) == (40.0, 40.0, 0, 0)
    assert _rm(_summe(client, benutzer_id=benutzer_id("TVK"))) == (100.0, None, 0, 0)
    assert _rm(_summe(client, benutzer_id=benutzer_id("TEA"))) == (-60.0, None, 0, 0)
    rechte(client, "TVK", **{"preise.ek_sehen": True})
    als(client, "TVK")
    assert _rm(_summe(client)) == (100.0, None, 0, 0)


def test_w02_rechnungsmarge_sonderzeile_mit_ek_null_aber_marge_bleibt_stehen(client, testnutzer):
    """ohne_konzern: Eingang +50 mit Gegenstück und -50 ohne Bezug ergeben EK 0, aber Marge -50. Fehlte die Zeile, ginge Σ nicht auf."""
    kk, k, l = firma("Zeile Konzernfirma GmbH", konzern_id=konzern("Zeilen Holding")), firma("Zeile Einzeln KG"), firma("Zeile Lieferant AG")
    p = projekt("Zeile", "TVK", k)
    rechnung("ausgang", kk, "2026-10-01", 100, projekt_id=p)
    rechnung("eingang", l, "2026-10-01", 50, projekt_id=p)
    rechnung("eingang", l, "2026-10-01", -50)
    als(client, "TGF")
    d = _um(client, gruppe="konzern")
    zeile = {z["art"]: z for z in d["eintraege"]}["ohne_konzern"]
    assert zeile["ek_rechnung"] == 0.0 and _rm(zeile) == (-50.0, None, 0, 1) and _rm(d["summe"]) == (50.0, 50.0, 0, 1)
    _summen_stimmen(d)


def test_w02_rechnungsmarge_zeitraum_der_ganzen_abfrage_und_sortierung(client, testnutzer):
    k, l = firma("Zeitraum Kunde GmbH"), firma("Zeitraum Lieferant AG")
    p = projekt("Zeitraum", "TVK", k)
    rechnung("eingang", l, "2026-10-31", 60, projekt_id=p)
    rechnung("ausgang", k, "2026-11-01", 100, projekt_id=p)
    als(client, "TGF")
    assert _rm(_summe(client)) == (40.0, 40.0, 0, 0)

    def spanne(von, bis):
        return _rm(get(client, "/auswertungen/umsatz-marge", von=von, bis=bis, stichtag="2026-12-23")["summe"])

    assert spanne("2026-11-01", "2026-11-30") == (0.0, None, 1, 0) and spanne("2026-10-01", "2026-10-31") == (0.0, None, 0, 1)
    assert spanne("2026-10-31", "2026-11-01") == (40.0, 40.0, 0, 0)
    ohne = firma("Aaa ohne Gegenstück GmbH")
    rechnung("ausgang", ohne, "2026-11-02", 9000)
    d = _um(client, gruppe="kunde", sortierung="-marge_rechnung_eur")
    assert [z["kunde"]["id"] for z in d["eintraege"] if z["art"] == "eintrag"] == [k, ohne]
    for feld in ("marge_rechnung_anzahl_ohne_ek", "marge_rechnung_anzahl_ohne_umsatz"):
        assert _um(client, 422, sortierung=feld)["code"] == "validierung"


@pytest.mark.anforderung("R-02")
def test_r02_rechnungsmarge_nicht_sichtbares_gegenstueck_zaehlt_nicht_und_export(client, testnutzer):
    k, l, fremd = firma("Sicht Kunde GmbH", betreuer="TVK"), firma("Sicht Lieferant AG"), firma("Sicht Fremdkunde KG")
    b = bestellung(k, l, "2026-09-01", 100, ek=60, verkaeufer="TVK")
    rechnung("ausgang", k, "2026-10-01", 100, bestellung_id=b)
    rechnung("eingang", l, "2026-10-01", 60, bestellung_id=b)
    rechnung("ausgang", fremd, "2026-10-01", 777)
    rechte(client, "TVK", **{"preise.ek_sehen": True, "auswertung.alle": True})
    als(client, "TVK")
    assert _rm(_summe(client)) == (40.0, 40.0, 1, 0)
    neu = ["marge_rechnung_anzahl_ohne_ek", "marge_rechnung_anzahl_ohne_umsatz"]

    def spalten() -> list[str]:
        r = client.get(f"{API}/auswertungen/umsatz-marge", params={"gj": GJ, "format": "csv", "gruppe": "kunde"})
        assert r.status_code == 200
        return r.content.decode("utf-8-sig").splitlines()[0].split(";")

    s = spalten()
    assert s[s.index("marge_rechnung_pct") + 1:] == neu
    # Lieferant nicht sichtbar: Eingangsrechnung weder als EK noch als Gegenstück erkennbar, auch nicht in den Anzahlen
    rechte(client, "TVK", **{"preise.ek_sehen": True, "auswertung.alle": True, "firma.lesen_alle": False})
    als(client, "TVK")
    assert _summe(client)["ek_rechnung"] == 0.0 and _rm(_summe(client)) == (0.0, None, 1, 0)
    rechte(client, "TVK", **{"preise.ek_sehen": False, "auswertung.alle": True})
    als(client, "TVK")
    assert not set(EK_SCHLUESSEL) & set(spalten()) and not set(neu) & set(_summe(client)) and set(neu) < set(EK_SCHLUESSEL) and len(EK_SCHLUESSEL) == 9

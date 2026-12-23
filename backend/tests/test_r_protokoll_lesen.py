"""Änderungsprotokoll lesen: GET /protokoll [T-06] [R-01] [R-02] (docs/architektur.md 14.6, Vertrag Block R, R5).

Nur synthetische Testdaten. Lesende Person ist TGF (protokoll.lesen aus der Vorlage), für die Rechte-Fälle bekommt
TID protokoll.lesen als Zusatzrecht.
"""

import json

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.protokoll import BENUTZER_TABELLEN, EK_FELDER_JE_TABELLE, EK_TABELLEN_GANZ
from tests.hilfen import API, als, als_admin, benutzer_id, firma_anlegen, projekt_anlegen_api
from tests.hilfen_angebote import angebot_anlegen, gruppen_und_faktoren, pos, positionen
from tests.hilfen_bestellungen import bestellung_anlegen, lieferant_anlegen, lieferung_anlegen

P = f"{API}/protokoll"


def _abweichungen(client, kuerzel: str, rechte: dict[str, bool]) -> None:
    """Alle Abweichungen in EINEM PUT (der PUT ersetzt die Abweichungen)."""
    als_admin(client)
    r = client.put(f"{API}/benutzer/{benutzer_id(kuerzel)}/rechte",
                   json={"abweichungen": [{"recht_code": c, "erlaubt": e} for c, e in rechte.items()]})
    assert r.status_code == 200, r.text


def _sql(befehl: str, **p):
    with neue_sitzung(kanal="job") as s:
        e = s.execute(text(befehl), p)
        try:
            w = e.scalar()
        except Exception:  # noqa: BLE001 – Anweisung ohne Ergebnis
            w = None
        s.commit()
        return w


def _eintrag(tabelle: str, datensatz_id, aktion: str, alt=None, neu=None, zeitpunkt=None, kanal="web", benutzer=None) -> int:
    """Synthetischer Protokolleintrag (INSERT ist erlaubt; der Trigger schreibt sonst nur mit now())."""
    return _sql(
        "INSERT INTO aenderungsprotokoll (zeitpunkt, benutzer_id, kanal, tabelle, datensatz_id, aktion, alt, neu) VALUES "
        "(coalesce(CAST(:z AS timestamptz), now()), :b, :k, :t, :d, :a, CAST(:alt AS jsonb), CAST(:neu AS jsonb)) RETURNING id",
        z=zeitpunkt, b=benutzer, k=kanal, t=tabelle, d=None if datensatz_id is None else str(datensatz_id), a=aktion,
        alt=None if alt is None else json.dumps(alt), neu=None if neu is None else json.dumps(neu),
    )


def _alle(client, **params) -> dict:
    r = client.get(P, params={"pro_seite": 200, **params})
    assert r.status_code == 200, r.text
    return r.json()


def _schluessel(obj) -> set[str]:
    aus = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            aus.add(k)
            aus |= _schluessel(v)
    elif isinstance(obj, list):
        for v in obj:
            aus |= _schluessel(v)
    return aus


# ---------------------------------------------------------------- [T-06] Filter, Seiten, geaenderte_felder, Unterdaten


@pytest.mark.anforderung("T-06")
def test_t06_protokoll_filter_tabelle_datensatz_benutzer_kanal_aktion_und_seiten(client, testnutzer):
    a = firma_anlegen(client, "Protokoll Alpha Test GmbH")            # TID, Kanal web
    b = firma_anlegen(client, "Protokoll Beta Test GmbH")
    als(client, "TID")
    assert client.patch(f"{API}/firmen/{a['id']}", json={"ort": "Linz"}).status_code == 200
    tid, tvk = benutzer_id("TID"), benutzer_id("TVK")
    _eintrag("firma", a["id"], "UPDATE", {"id": a["id"], "ort": "Linz"}, {"id": a["id"], "ort": "Wels"}, kanal=None)
    _eintrag("firma", a["id"], "UPDATE", {"id": a["id"], "ort": "Wels"}, {"id": a["id"], "ort": "Steyr"}, kanal="mcp", benutzer=tvk)
    als(client, "TGF")

    firma = _alle(client, tabelle="firma")
    ids = [e["id"] for e in firma["eintraege"]]
    assert ids == sorted(ids, reverse=True) and firma["gesamt"] == len(ids) >= 5
    assert {e["tabelle"] for e in firma["eintraege"]} == {"firma"}
    nur_a = _alle(client, tabelle="firma", datensatz_id=str(a["id"]))
    assert {e["datensatz_id"] for e in nur_a["eintraege"]} == {str(a["id"])} and nur_a["gesamt"] == 4
    assert str(b["id"]) not in {e["datensatz_id"] for e in nur_a["eintraege"]}

    mit_b = _alle(client, tabelle="firma", benutzer_id=tvk)
    assert mit_b["gesamt"] == 1 and all(e["benutzer"] == {"id": tvk, "kuerzel": "TVK", "name": e["benutzer"]["name"]}
                                        for e in mit_b["eintraege"])
    assert {e["benutzer"]["id"] for e in _alle(client, tabelle="firma", datensatz_id=str(a["id"]), kanal="web")["eintraege"]} == {tid}

    mcp = _alle(client, kanal="mcp")
    assert mcp["gesamt"] == 1 and mcp["eintraege"][0]["kanal"] == "mcp"
    ohne = _alle(client, kanal="ohne")
    assert ohne["gesamt"] == 1 and ohne["eintraege"][0]["kanal"] is None and ohne["eintraege"][0]["benutzer"] is None
    beide = _alle(client, kanal=["mcp", "ohne"], tabelle="firma")
    assert beide["gesamt"] == 2
    assert client.get(P, params={"kanal": "fax"}).status_code == 422

    upd = _alle(client, tabelle="firma", aktion="UPDATE")
    assert upd["gesamt"] == 3 and {e["aktion"] for e in upd["eintraege"]} == {"UPDATE"}
    assert _alle(client, tabelle="firma", aktion="INSERT")["gesamt"] == 2

    # Seitenblättern: neueste zuerst, gesamt bleibt, Seiten überschneiden sich nicht
    s1 = client.get(P, params={"tabelle": "firma", "pro_seite": 2, "seite": 1}).json()
    s2 = client.get(P, params={"tabelle": "firma", "pro_seite": 2, "seite": 2}).json()
    s9 = client.get(P, params={"tabelle": "firma", "pro_seite": 2, "seite": 9}).json()
    assert s1["gesamt"] == s2["gesamt"] == firma["gesamt"] and (s1["seite"], s1["pro_seite"]) == (1, 2)
    assert [e["id"] for e in s1["eintraege"] + s2["eintraege"]] == ids[:4] and s9["eintraege"] == []
    assert client.get(P, params={"pro_seite": 201}).status_code == 422
    assert client.get(P, params={"seite": 0}).status_code == 422


@pytest.mark.anforderung("T-06")
def test_t06_protokoll_zeitraum_europe_vienna_inklusiv(client, testnutzer):
    # 2026-03-01 23:30 UTC ist in Wien schon der 2. März (00:30); 2026-03-02 22:59 UTC ist noch der 2. März (23:59)
    frueh = _eintrag("firma", 1, "INSERT", neu={"id": 1}, zeitpunkt="2026-03-01T22:59:00Z")   # 1. März 23:59 Wien
    a = _eintrag("firma", 1, "UPDATE", {"id": 1, "ort": "A"}, {"id": 1, "ort": "B"}, zeitpunkt="2026-03-01T23:30:00Z")
    b = _eintrag("firma", 1, "UPDATE", {"id": 1, "ort": "B"}, {"id": 1, "ort": "C"}, zeitpunkt="2026-03-02T22:59:00Z")
    spaet = _eintrag("firma", 1, "UPDATE", {"id": 1, "ort": "C"}, {"id": 1, "ort": "D"}, zeitpunkt="2026-03-02T23:00:00Z")
    als(client, "TGF")
    tag = _alle(client, tabelle="firma", von="2026-03-02", bis="2026-03-02")
    assert [e["id"] for e in tag["eintraege"]] == [b, a] and tag["gesamt"] == 2
    assert [e["id"] for e in _alle(client, tabelle="firma", von="2026-03-02", bis="2026-12-31")["eintraege"]] == [spaet, b, a]
    assert [e["id"] for e in _alle(client, tabelle="firma", bis="2026-03-01")["eintraege"]] == [frueh]
    assert client.get(P, params={"von": "2026-03-03", "bis": "2026-03-02"}).status_code == 422
    r = client.get(P, params={"von": "1999-12-31"})
    assert r.status_code == 422 and r.json()["details"]["feld"] == "von"
    assert client.get(P, params={"bis": "2100-01-01"}).status_code == 422


@pytest.mark.anforderung("T-06")
def test_t06_protokoll_geaenderte_felder_ohne_geaendert_am_und_von(client, testnutzer):
    f = firma_anlegen(client, "Felder Test GmbH")
    als(client, "TID")
    r = client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Graz", "plz": "8010"})
    assert r.status_code == 200, r.text
    als(client, "TGF")
    e = _alle(client, tabelle="firma", datensatz_id=str(f["id"]))["eintraege"]
    upd = [x for x in e if x["aktion"] == "UPDATE"][0]
    erwartet = sorted(k for k in upd["neu"] if k not in ("geaendert_am", "geaendert_von") and upd["alt"].get(k) != upd["neu"][k])
    assert upd["geaenderte_felder"] == erwartet and {"ort", "plz"} <= set(upd["geaenderte_felder"])
    assert "geaendert_am" not in upd["geaenderte_felder"] and upd["alt"]["ort"] != "Graz" and upd["neu"]["ort"] == "Graz"
    ins = [x for x in e if x["aktion"] == "INSERT"][0]
    assert ins["geaenderte_felder"] is None and ins["alt"] is None and ins["neu"]["name"] == "Felder Test GmbH"
    assert ins["benutzer"]["kuerzel"] == "TID" and ins["kanal"] == "web"


@pytest.mark.anforderung("T-06")
def test_t06_protokoll_objekt_mit_unterdaten_angebot_positionen_bestellung_lieferungen(client, testnutzer):
    kunde = firma_anlegen(client, "Objekt Kunde Test GmbH", typen=["kunde"])
    lieferant = lieferant_anlegen(client, "Objekt Lieferant Test AG")
    andere = firma_anlegen(client, "Objekt Andere Test GmbH")
    projekt = projekt_anlegen_api(client, "Objekt Projekt Test", firma_id=kunde["id"])
    a = angebot_anlegen(client, kunde["id"])
    positionen(client, a["id"], [pos("Panel A", 2, ek_einzel=10, vk_einzel=20), pos("Panel B", 1, vk_einzel=5)])
    anderes = angebot_anlegen(client, andere["id"])
    positionen(client, anderes["id"], [pos("Fremd", 1, vk_einzel=1)])
    positionen(client, a["id"], [pos("Panel A", 3, ek_einzel=10, vk_einzel=20)])   # B gelöscht
    best = bestellung_anlegen(client, {"kunde": kunde, "lieferant": lieferant, "projekt": projekt})
    l1 = lieferung_anlegen(client, best["id"], ek_netto=100)
    assert client.delete(f"{API}/lieferungen/{l1['id']}").status_code == 204
    lieferung_anlegen(client, best["id"])

    als(client, "TGF")
    ang = _alle(client, objekt="angebot", objekt_id=a["id"])
    tabellen = {(e["tabelle"], e["aktion"]) for e in ang["eintraege"]}
    assert ("angebot", "INSERT") in tabellen and ("angebot_position", "INSERT") in tabellen and ("angebot_position", "DELETE") in tabellen
    pos_eintraege = [e for e in ang["eintraege"] if e["tabelle"] == "angebot_position"]
    assert all((e["neu"] or e["alt"])["angebot_id"] == a["id"] for e in pos_eintraege)
    assert "Fremd" not in json.dumps(ang) and ang["gesamt"] == len(ang["eintraege"])

    be = _alle(client, objekt="bestellung", objekt_id=best["id"])
    lief = [e for e in be["eintraege"] if e["tabelle"] == "lieferung"]
    assert {e["aktion"] for e in lief} == {"INSERT", "DELETE"} and len(lief) == 3
    assert any(e["tabelle"] == "bestellung" for e in be["eintraege"])

    fi = _alle(client, objekt="firma", objekt_id=kunde["id"])
    assert {e["tabelle"] for e in fi["eintraege"]} == {"firma", "firma_typ"}
    assert all(e["datensatz_id"] is None for e in fi["eintraege"] if e["tabelle"] == "firma_typ")
    pr = _alle(client, objekt="projekt", objekt_id=projekt["id"])
    assert {"projekt", "projekt_beteiligung"} <= {e["tabelle"] for e in pr["eintraege"]}

    r = client.get(P, params={"objekt": "angebot", "objekt_id": a["id"], "tabelle": "angebot"})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    assert client.get(P, params={"objekt": "angebot"}).status_code == 422
    assert client.get(P, params={"objekt": "rechnung", "objekt_id": 1}).status_code == 422
    assert client.get(P, params={"objekt": "angebot", "objekt_id": 999999}).status_code == 404


@pytest.mark.anforderung("T-06")
def test_t06_protokoll_person_lead_und_geloeschter_datensatz(client, testnutzer):
    f = firma_anlegen(client, "Person Firma Test GmbH")
    r = client.post(f"{API}/personen", json={"nachname": "Protokoll", "vorname": "Pia", "beschaeftigung": {"firma_id": f["id"]}})
    assert r.status_code == 201, r.text
    person = r.json()
    als(client, "TVK")
    lead = client.post(f"{API}/leads", json={"quelle": "messe", "firmenname": "Lead Protokoll Test KG"}).json()
    als(client, "TGF")
    pe = _alle(client, objekt="person", objekt_id=person["id"])
    assert {e["tabelle"] for e in pe["eintraege"]} == {"person", "beschaeftigung"}
    le = _alle(client, objekt="lead", objekt_id=lead["id"])
    assert le["gesamt"] == 1 and le["eintraege"][0]["tabelle"] == "lead"
    # gelöschter Datensatz: Verlauf bleibt lesbar (mit firma.lesen_alle)
    _sql("DELETE FROM lead WHERE id = :i", i=lead["id"])
    weg = _alle(client, objekt="lead", objekt_id=lead["id"])
    assert [e["aktion"] for e in weg["eintraege"]] == ["DELETE", "INSERT"]


# ---------------------------------------------------------------- [R-01] Rechte


@pytest.mark.anforderung("R-01")
def test_r01_protokoll_ohne_protokoll_lesen_403(client, testnutzer):
    f = firma_anlegen(client, "Ohne Recht Test GmbH")
    for kuerzel in ("TVK", "TID", "TEA"):
        als(client, kuerzel)
        for params in ({}, {"objekt": "firma", "objekt_id": f["id"]}, {"tabelle": "firma"}):
            r = client.get(P, params=params)
            assert r.status_code == 403, (kuerzel, params, r.text)
            assert r.json()["code"] == "keine_berechtigung" and r.json()["details"]["recht"] == "protokoll.lesen"
            assert "Ohne Recht" not in r.text
    client.cookies.clear()
    assert client.get(P).status_code == 401
    # GF ohne protokoll.lesen (Entzug) ebenfalls 403
    _abweichungen(client, "TGF", {"protokoll.lesen": False})
    als(client, "TGF")
    assert client.get(P).status_code == 403


@pytest.mark.anforderung("R-01")
def test_r01_protokoll_benutzer_und_rechte_nur_mit_benutzer_verwalten(client, testnutzer):
    firma_anlegen(client, "Benutzer Filter Test GmbH")
    _abweichungen(client, "TID", {"protokoll.lesen": True})   # benutzer_recht-Eintrag entsteht hier
    _eintrag("rollenvorlage_recht", None, "INSERT", neu={"rollenvorlage_id": 2, "recht_code": "protokoll.lesen"})
    _eintrag("zugangstoken", 1, "INSERT", neu={"id": 1, "benutzer_id": 1})
    als(client, "TGF")   # Vorlage GF: benutzer.verwalten
    gf = _alle(client)
    gf_tabellen = {e["tabelle"] for e in gf["eintraege"]}
    assert {"benutzer", "benutzer_recht", "rollenvorlage_recht", "zugangstoken"} <= gf_tabellen
    assert _alle(client, tabelle="benutzer_recht")["gesamt"] >= 1

    als(client, "TID")   # protokoll.lesen und firma.lesen_alle, aber nicht benutzer.verwalten
    tid = _alle(client)
    assert not ({e["tabelle"] for e in tid["eintraege"]} & set(BENUTZER_TABELLEN))
    anzahl_benutzer = sum(1 for e in gf["eintraege"] if e["tabelle"] in BENUTZER_TABELLEN)
    assert tid["gesamt"] == gf["gesamt"] - anzahl_benutzer and tid["gesamt"] == len(tid["eintraege"]) > 0
    r = _alle(client, tabelle="benutzer_recht")
    assert r["gesamt"] == 0 and r["eintraege"] == []
    assert _alle(client, tabelle="benutzer")["gesamt"] == 0


# ---------------------------------------------------------------- [R-02] Zeilen- und Feldfilter


@pytest.mark.anforderung("R-02")
def test_r02_protokoll_gesamtliste_ohne_firma_lesen_alle_403_reiter_nur_sichtbare(client, testnutzer):
    fremd = firma_anlegen(client, "Fremd Protokoll Test GmbH")                    # TID, Betreuer leer
    eigen = firma_anlegen(client, "Eigen Protokoll Test GmbH", betreuer_id=benutzer_id("TID"))
    fremd_angebot = angebot_anlegen(client, fremd["id"])
    _abweichungen(client, "TID", {"protokoll.lesen": True, "firma.lesen_alle": False})
    als(client, "TID")
    for params in ({}, {"tabelle": "firma"}, {"tabelle": "firma", "datensatz_id": str(fremd["id"])}, {"kanal": "web"}):
        r = client.get(P, params=params)
        assert r.status_code == 403, (params, r.text)
        assert r.json()["code"] == "keine_berechtigung" and r.json()["details"]["recht"] == "firma.lesen_alle"
    # Reiter: eigene Firma ja, fremde 404, ohne den Namen im Text
    ok = _alle(client, objekt="firma", objekt_id=eigen["id"])
    assert ok["gesamt"] >= 1 and "Fremd Protokoll" not in json.dumps(ok)
    for objekt, oid in (("firma", fremd["id"]), ("angebot", fremd_angebot["id"])):
        r = client.get(P, params={"objekt": objekt, "objekt_id": oid})
        assert r.status_code == 404 and r.json()["code"] == "nicht_gefunden" and "Fremd Protokoll" not in r.text
    # gelöschter Datensatz: ohne firma.lesen_alle nicht prüfbar -> 404, auch wenn es Einträge gibt
    _sql("DELETE FROM firma_typ WHERE firma_id = :i", i=fremd["id"])
    _sql("DELETE FROM angebot WHERE id = :i", i=fremd_angebot["id"])
    assert client.get(P, params={"objekt": "angebot", "objekt_id": fremd_angebot["id"]}).status_code == 404


def _ek_daten(client) -> dict:
    """Je Tabelle aus EK_FELDER_JE_TABELLE und EK_TABELLEN_GANZ ein Eintrag, dazu Rechnungen und eine Freigabe."""
    gruppen_und_faktoren(client)   # TGF: produktgruppe, aufschlagsfaktor
    kunde = firma_anlegen(client, "EK Kunde Test GmbH")
    lieferant = lieferant_anlegen(client, "EK Lieferant Test AG")
    projekt = projekt_anlegen_api(client, "EK Projekt Test", firma_id=kunde["id"])
    als(client, "TGF")
    r = client.put(f"{API}/projekte/{projekt['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.6}])
    assert r.status_code == 200, r.text
    a = angebot_anlegen(client, kunde["id"])
    positionen(client, a["id"], [pos("Panel EK", 10, ek_einzel=100, vk_einzel=110)])
    fr = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={"kommentar": "Großkunde"})
    assert fr.status_code == 201, fr.text
    best = bestellung_anlegen(client, {"kunde": kunde, "lieferant": lieferant, "projekt": projekt})
    lieferung_anlegen(client, best["id"], ek_netto=50)
    als(client, "TGF")
    assert client.patch(f"{API}/bestellungen/{best['id']}", json={"ek_netto": 13000}).status_code == 200
    _sql("INSERT INTO artikel (artikelnummer, bezeichnung, ek_listenpreis, einheit) VALUES ('EK-1', 'EK Artikel', 9.5, 'Stk')")
    als(client, "TID")
    for art, firma, nummer in (("ausgang", kunde, "AR-EK-1"), ("eingang", lieferant, "LR-EK-1")):
        r = client.post(f"{API}/rechnungen", json={"art": art, "nummer": nummer, "firma_id": firma["id"], "projekt_id": projekt["id"],
                                                   "rechnungsdatum": "2026-12-01", "betrag_netto": 1000})
        assert r.status_code == 201, r.text
    eingang = _sql("SELECT id FROM rechnung WHERE art = 'eingang'")
    als(client, "TGF")
    assert client.patch(f"{API}/rechnungen/{eingang}", json={"betrag_netto": 1200}).status_code == 200
    # Eintrag, in dem nur alt die Eingangsrechnung zeigt (z. B. Änderung der Art): fehlt ebenfalls
    _eintrag("rechnung", eingang, "UPDATE", {"id": eingang, "art": "eingang"}, {"id": eingang, "art": "ausgang"})
    return {"angebot": a, "bestellung": best, "projekt": projekt, "eingang": eingang}


@pytest.mark.anforderung("R-02")
def test_r02_protokoll_ohne_ek_recht_felder_fehlen_ganze_eintraege_fehlen_gesamt_stimmt(client, testnutzer):
    d = _ek_daten(client)
    als(client, "TGF")
    mit = _alle(client)
    tabellen_mit = {e["tabelle"] for e in mit["eintraege"]}
    # Vorbedingung: jede EK-Tabelle hat mindestens einen Eintrag mit ihren EK-Feldern
    for tabelle, felder in EK_FELDER_JE_TABELLE.items():
        assert tabelle in tabellen_mit, tabelle
        assert any(set(felder) & set(e["neu"] or e["alt"]) for e in mit["eintraege"] if e["tabelle"] == tabelle), tabelle
    assert set(EK_TABELLEN_GANZ) <= tabellen_mit
    ausgeblendet = [e for e in mit["eintraege"] if e["tabelle"] in EK_TABELLEN_GANZ
                    or (e["tabelle"] == "rechnung" and "eingang" in ((e["alt"] or {}).get("art"), (e["neu"] or {}).get("art")))]
    assert sum(1 for e in ausgeblendet if e["tabelle"] == "rechnung") == 3
    frei_mit = [e for e in mit["eintraege"] if e["tabelle"] == "freigabe"][0]
    assert "gruende" in frei_mit["neu"]["daten"]

    _abweichungen(client, "TGF", {"preise.ek_sehen": False})
    als(client, "TGF")
    ohne = _alle(client)
    # gesamt stimmt: alle Einträge auf einer Seite; neu dazu kommt nur der benutzer_recht-Eintrag des Entzugs
    letzte = max(e["id"] for e in mit["eintraege"])
    assert ohne["gesamt"] == len(ohne["eintraege"]) < 200
    assert {e["tabelle"] for e in ohne["eintraege"] if e["id"] > letzte} == {"benutzer_recht"}
    assert sum(1 for e in ohne["eintraege"] if e["id"] <= letzte) == mit["gesamt"] - len(ausgeblendet)
    assert not ({e["tabelle"] for e in ohne["eintraege"]} & set(EK_TABELLEN_GANZ))
    assert not [e for e in ohne["eintraege"] if e["tabelle"] == "rechnung"
                and "eingang" in ((e["alt"] or {}).get("art"), (e["neu"] or {}).get("art"))]
    assert [e for e in ohne["eintraege"] if e["tabelle"] == "rechnung"], "Kundenrechnung bleibt sichtbar"
    for e in ohne["eintraege"]:
        verboten = set(EK_FELDER_JE_TABELLE.get(e["tabelle"], ()))
        for seite in ("alt", "neu"):
            assert not (verboten & set(e[seite] or {})), (e["tabelle"], seite)
        assert not (verboten & set(e["geaenderte_felder"] or [])), e["tabelle"]
    frei = [e for e in ohne["eintraege"] if e["tabelle"] == "freigabe"]
    assert frei and all(set((e["neu"] or e["alt"])["daten"]) <= {"angebot_nummer", "begruendung"} for e in frei)
    assert not ({"marge_pct", "gruende", "mindestmarge_pct", "stand"} & _schluessel([e["neu"] for e in frei]))
    # Bestellung: die Änderung nur von ek_netto bleibt als Eintrag, aber ohne das Feld
    best_upd = [e for e in ohne["eintraege"] if e["tabelle"] == "bestellung" and e["aktion"] == "UPDATE"]
    assert best_upd and all("ek_netto" not in e["geaenderte_felder"] for e in best_upd)
    # Reiter Projekt: projekt_faktor fehlt; Reiter Angebot: Positionen ohne EK/Faktor
    pr = _alle(client, objekt="projekt", objekt_id=d["projekt"]["id"])
    assert "projekt_faktor" not in {e["tabelle"] for e in pr["eintraege"]} and pr["gesamt"] == len(pr["eintraege"])
    an = _alle(client, objekt="angebot", objekt_id=d["angebot"]["id"])
    assert not ({"ek_einzel", "ek_gesamt", "faktor", "faktor_quelle"} & _schluessel(an["eintraege"]))
    # Seitenblättern ohne EK: gesamt stimmt mit den gezählten Einträgen über alle Seiten
    gesehen = []
    for seite in range(1, 100):
        s = client.get(P, params={"pro_seite": 7, "seite": seite}).json()
        assert s["gesamt"] == ohne["gesamt"]
        if not s["eintraege"]:
            break
        gesehen += [e["id"] for e in s["eintraege"]]
    assert gesehen == [e["id"] for e in ohne["eintraege"]]
    # gezielte Filter auf ausgeblendete Tabellen liefern 0
    assert _alle(client, tabelle="aufschlagsfaktor")["gesamt"] == 0
    assert _alle(client, tabelle="rechnung", datensatz_id=str(d["eingang"]))["gesamt"] == 0


@pytest.mark.anforderung("R-02")
def test_r02_protokoll_ek_filterliste_deckt_alle_ek_spalten_der_datenbank_ab(client):
    """Abdeckungstest (14.6): jede Spalte einer Tabelle, deren Name mit ek_ beginnt oder faktor/marge enthält, steht in
    EK_FELDER_JE_TABELLE oder ihre Tabelle ist ganz ausgeblendet. Eine neue EK-Spalte ohne Eintrag macht den Test rot."""
    ausnahmen = {
        ("projekt", "co2_faktor_g_kwh"): "P-16, kein Preis",
        ("projekt", "marge_pct"): "Planwert P-05/P-06, ohne preise.ek_sehen sichtbar (14.7, Frage 41)",
    }
    with neue_sitzung() as s:
        spalten = s.execute(text(
            "SELECT c.table_name, c.column_name FROM information_schema.columns c JOIN information_schema.tables t "
            "ON t.table_schema = c.table_schema AND t.table_name = c.table_name "
            "WHERE c.table_schema = 'public' AND t.table_type = 'BASE TABLE' "
            "AND (c.column_name LIKE 'ek\\_%' OR c.column_name LIKE '%\\_ek' OR c.column_name LIKE '%faktor%' "
            "OR c.column_name LIKE '%marge%' OR c.column_name LIKE 'einkauf%')"
        )).all()
        protokolliert = {z[0] for z in s.execute(text(
            "SELECT DISTINCT event_object_table FROM information_schema.triggers WHERE action_statement LIKE '%protokoll_schreiben%'"))}
    assert ("angebot_position", "ek_einzel") in spalten and ("bestellung", "ek_netto") in spalten   # Abfrage greift
    fehlend = [
        (t, c) for t, c in spalten
        if (t, c) not in ausnahmen and t not in EK_TABELLEN_GANZ and c not in EK_FELDER_JE_TABELLE.get(t, ())
    ]
    assert fehlend == [], f"EK-Spalten ohne Feldfilter im Protokoll: {fehlend}"
    # Jede Tabelle der Filterliste gibt es und sie wird protokolliert (sonst ist die Liste veraltet)
    for t, felder in EK_FELDER_JE_TABELLE.items():
        assert t in protokolliert, t
        assert all((t, f) in spalten for f in felder), t
    assert set(EK_TABELLEN_GANZ) <= protokolliert


@pytest.mark.anforderung("R-01")
def test_r01_protokoll_benutzer_verbindung_und_recht_nur_mit_benutzer_verwalten(client, testnutzer):
    tid = benutzer_id("TID")
    _sql("INSERT INTO benutzer_verbindung (benutzer_id, dienst, konto) VALUES (:b, 'microsoft365', 'tid@ecocan.example')", b=tid)
    _eintrag("recht", "x.lesen", "UPDATE", {"code": "x.lesen", "bezeichnung": "A"}, {"code": "x.lesen", "bezeichnung": "B"})
    _abweichungen(client, "TID", {"protokoll.lesen": True})
    als(client, "TGF")
    gf = {e["tabelle"] for e in _alle(client)["eintraege"]}
    assert {"benutzer_verbindung", "recht"} <= gf
    assert {"benutzer_verbindung", "recht", "benutzer"} <= set(client.get(f"{P}/tabellen").json())
    als(client, "TID")
    tid_sicht = _alle(client)
    assert not ({e["tabelle"] for e in tid_sicht["eintraege"]} & {"benutzer_verbindung", "recht"})
    assert "tid@ecocan.example" not in json.dumps(tid_sicht)
    assert _alle(client, tabelle="benutzer_verbindung")["gesamt"] == 0
    assert not (set(client.get(f"{P}/tabellen").json()) & set(BENUTZER_TABELLEN))


@pytest.mark.anforderung("T-06")
def test_t06_protokoll_tabellen_aus_den_triggern_nach_rechten(client, testnutzer):
    als(client, "TGF")
    r = client.get(f"{P}/tabellen")
    assert r.status_code == 200, r.text
    alle = r.json()
    assert alle == sorted(alle) and {"firma", "angebot_position", "aufschlagsfaktor", "benutzer_recht", "rechnung"} <= set(alle)
    assert "aenderungsprotokoll" not in alle and "zugangstoken" not in alle
    _abweichungen(client, "TGF", {"preise.ek_sehen": False})
    als(client, "TGF")
    ohne_ek = client.get(f"{P}/tabellen").json()
    assert not (set(ohne_ek) & set(EK_TABELLEN_GANZ)) and "rechnung" in ohne_ek and "angebot_position" in ohne_ek
    als(client, "TVK")
    assert client.get(f"{P}/tabellen").status_code == 403
    _abweichungen(client, "TID", {"protokoll.lesen": True, "firma.lesen_alle": False})
    als(client, "TID")
    r = client.get(f"{P}/tabellen")
    assert r.status_code == 403 and r.json()["details"]["recht"] == "firma.lesen_alle"

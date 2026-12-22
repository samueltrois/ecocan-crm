"""Abnahme Block B, Querschnitt: P-18 (Garantieablauf je Lieferung, Erinnerung, Reklamation mit Lieferung),
R-02 (EK-Schutz und Sichtbarkeit bei Bestellungen), T-08 (MCP nur lesend), nie 500 bei Regelverstößen [T-07].

Wortlaut:
- P-18 Reklamationen und Garantiefälle, Garantieablauf je Lieferung
- R-02 Vorerst sehen alle alle Kunden lesend und auch die Einkaufspreise. Beides lässt sich je Person abschalten.
- T-08 MCP-Server: Claude kann direkt lesen und schreiben … Schreibende Aktionen nur nach Bestätigung (Block B: nur lesend)

Auslöser außerhalb der API: der Worker-Job `fristen_erinnern(stichtag)` (wie in Block P). Gespeicherte Werte einer
Reklamation (Erben statt Kopie, §13.1) werden direkt in der Datenbank nachgesehen. Nur erfundene Testdaten.
"""

from datetime import date

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.worker.jobs import fristen_erinnern
from tests.abnahme._basis import (
    API,
    als,
    benachrichtigungen,
    benutzer,
    fehlercode,
    projekt_neu,
    rechte_setzen,
    tag,
)
from tests.abnahme._bestellung_basis import (
    beteiligen,
    bestellung,
    einstellung,
    kunde,
    lesen,
    lieferant,
    lieferung,
    liste,
    nie_500,
    vergleich,
)
from tests.abnahme.test_abnahme_t08_mcp import _ergebnis, _lauf, _mcp_token, mcp_url  # noqa: F401

# ---------------------------------------------------------------- P-18 Garantieende je Lieferung


def test_abnahme_p18_garantieende_je_lieferung(client, testnutzer):
    k = kunde(client, "Abnahme Garantie Kunde GmbH")
    l = lieferant(client, "Abnahme Garantie Lieferant AG")
    b = bestellung(client, k["id"], l["id"], vk=5000, bestelldatum="2026-12-01")
    # Standard aus der Einstellung (24 Monate)
    l24 = lieferung(client, b["id"], "2026-12-10", lieferschein_nr="LS-G1")
    assert l24["garantie_monate"] == 24 and l24["garantie_bis"] == "2028-12-10" and l24["in_garantie"] is True
    # Monatsende: 31.1. + 1 Monat = 28.2. bzw. 29.2. im Schaltjahr
    m1 = lieferung(client, b["id"], "2031-01-31", garantie_monate=1)
    m2 = lieferung(client, b["id"], "2032-01-31", garantie_monate=1)  # 2032 Schaltjahr
    assert (m1["garantie_bis"], m2["garantie_bis"]) == ("2031-02-28", "2032-02-29")
    # 0 = keine Garantie
    null = lieferung(client, b["id"], "2026-12-11", garantie_monate=0)
    assert null["garantie_bis"] == "2026-12-11" and null["in_garantie"] is False
    # Ende ist abgeleitet, nicht eingebbar
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2026-12-12", "garantie_bis": "2030-01-01"})
    assert r.status_code == 422 and fehlercode(r) == "validierung", r.text
    for body in ({"garantie_monate": -1}, {"garantie_monate": 1.5}, {"lieferdatum": None}):
        r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2026-12-12", **body})
        assert r.status_code == 422, (body, r.text)
    for body in ({"garantie_bis": "2030-01-01"}, {"garantie_monate": None}, {"lieferdatum": None}):
        r = client.patch(f"{API}/lieferungen/{l24['id']}", json=body)
        assert r.status_code == 422, (body, r.text)
    # Änderung von Lieferdatum oder Monaten rechnet das Ende neu
    r = client.patch(f"{API}/lieferungen/{l24['id']}", json={"lieferdatum": "2026-12-20", "garantie_monate": 36})
    assert r.status_code == 200 and r.json()["garantie_bis"] == "2029-12-20", r.text
    # Garantieende je Lieferung in der Bestellung
    ende = {x["id"]: x["garantie_bis"] for x in lesen(client, b["id"])["lieferungen"]}
    assert ende == {l24["id"]: "2029-12-20", m1["id"]: "2031-02-28", m2["id"]: "2032-02-29", null["id"]: "2026-12-11"}
    # abgelaufene Garantie, Filter in_garantie
    alt = bestellung(client, k["id"], l["id"], vk=100, bestelldatum="2023-01-10")
    abgelaufen = lieferung(client, alt["id"], "2023-01-15", garantie_monate=12)
    assert abgelaufen["garantie_bis"] == "2024-01-15" and abgelaufen["in_garantie"] is False
    r = client.get(f"{API}/lieferungen", params={"firma_id": k["id"], "in_garantie": "true", "pro_seite": 200})
    assert {x["id"] for x in r.json()["eintraege"]} == {l24["id"], m1["id"], m2["id"]}
    r = client.get(f"{API}/lieferungen", params={"firma_id": k["id"], "in_garantie": "false", "pro_seite": 200})
    assert {x["id"] for x in r.json()["eintraege"]} == {null["id"], abgelaufen["id"]}
    # Standard einstellbar; leer -> Angabe nötig
    einstellung(client, "garantie_monate_standard", 12)
    als(client, "TVK")
    assert lieferung(client, b["id"], "2026-12-13")["garantie_bis"] == "2027-12-13"
    einstellung(client, "garantie_monate_standard", None)
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2026-12-14"})
    assert r.status_code == 422 and fehlercode(r) == "garantie_monate_fehlt", r.text
    assert lieferung(client, b["id"], "2026-12-14", garantie_monate=6)["garantie_bis"] == "2027-06-14"


def test_abnahme_p18_erinnerung_vor_garantieablauf_je_lieferung(client, testnutzer):
    k = kunde(client, "Abnahme Erinnerung Kunde GmbH")
    l = lieferant(client, "Abnahme Erinnerung Lieferant AG")
    p_tid = projekt_neu(client, "Abnahme Garantie Projekt Innendienst", verantwortlich="TID")
    p_tgf = projekt_neu(client, "Abnahme Garantie Projekt Leitung", verantwortlich="TGF")
    for p in (p_tid, p_tgf):
        beteiligen(client, p["id"], [(k["id"], "auftraggeber")], kuerzel="TGF")
    b1 = bestellung(client, k["id"], l["id"], vk=1000, bestelldatum="2026-12-01", projekt_id=p_tid["id"], verkaeufer_id=benutzer("TVK"))
    b2 = bestellung(client, k["id"], l["id"], vk=1000, bestelldatum="2026-12-01", verkaeufer_id=benutzer("TVK"))
    li_proj = lieferung(client, b1["id"], "2026-12-10", garantie_monate=24)                         # -> TID (Projekt)
    li_abw = lieferung(client, b1["id"], "2026-12-10", garantie_monate=24, projekt_id=p_tgf["id"])  # -> TGF (abweichend)
    li_ohne = lieferung(client, b2["id"], "2026-12-10", garantie_monate=24)                         # -> TVK (Verkäufer)
    li_null = lieferung(client, b2["id"], "2026-12-20", garantie_monate=0)                          # keine Garantie
    assert {li_proj["garantie_bis"], li_abw["garantie_bis"], li_ohne["garantie_bis"]} == {"2028-12-10"}

    def erinnerungen(kuerzel):
        return [(x["bezug_tabelle"], x["bezug_id"]) for x in benachrichtigungen(client, kuerzel, "garantie_ablauf")]

    # 0 Monate: keine Erinnerung, auch wenn das „Ende“ in weniger als 30 Tagen liegt
    fristen_erinnern(date(2026, 12, 1))
    assert erinnerungen("TVK") == [] and erinnerungen("TID") == [] and erinnerungen("TGF") == []
    # 31 Tage vorher: noch nichts (Vorlauf 30 Tage)
    fristen_erinnern(date(2028, 11, 9))
    assert erinnerungen("TVK") == [] and erinnerungen("TID") == [] and erinnerungen("TGF") == []
    # 30 Tage vorher: genau eine Erinnerung je Lieferung an den richtigen Empfänger; zweiter Lauf ändert nichts
    fristen_erinnern(date(2028, 11, 10))
    fristen_erinnern(date(2028, 11, 10))
    fristen_erinnern(date(2028, 11, 11))
    assert erinnerungen("TID") == [("lieferung", li_proj["id"])]
    assert erinnerungen("TGF") == [("lieferung", li_abw["id"])]
    assert erinnerungen("TVK") == [("lieferung", li_ohne["id"])]
    # Vorlauf einstellbar
    b3 = bestellung(client, k["id"], l["id"], vk=10, bestelldatum="2026-12-01", verkaeufer_id=benutzer("TVK"))
    li_v = lieferung(client, b3["id"], "2026-12-15", garantie_monate=12)  # Ende 15.12.2027
    einstellung(client, "garantie_erinnerung_tage", 60)
    fristen_erinnern(date(2027, 10, 15))  # 61 Tage vorher
    assert ("lieferung", li_v["id"]) not in erinnerungen("TVK")
    fristen_erinnern(date(2027, 10, 16))  # 60 Tage vorher
    assert erinnerungen("TVK").count(("lieferung", li_v["id"])) == 1


def _reklamation(client, erwartet=201, **daten):
    daten.setdefault("art", "garantiefall")
    daten.setdefault("beschreibung", "Treiber defekt")
    r = client.post(f"{API}/reklamationen", json=daten)
    nie_500(r)
    assert r.status_code == erwartet, r.text
    return r


def _gespeichert(reklamation_id):
    with neue_sitzung() as s:
        return dict(s.execute(text("SELECT projekt_id, lieferant_firma_id, lieferung_id FROM reklamation WHERE id = :i"),
                              {"i": reklamation_id}).mappings().one())


def test_abnahme_p18_reklamation_mit_lieferung(client, testnutzer):
    elektriker = kunde(client, "Abnahme Elektro Bestellt KG", typen=["partner_elektriker"])
    endkunde = kunde(client, "Abnahme Endkunde Halle GmbH")
    fremd = kunde(client, "Abnahme Unbeteiligt GmbH")
    l = lieferant(client, "Abnahme Reklamation Leuchten AG")
    l_anders = lieferant(client, "Abnahme Anderer Hersteller AG")
    p = projekt_neu(client, "Abnahme Reklamation Halle")
    p2 = projekt_neu(client, "Abnahme Reklamation Erweiterung")
    for pr in (p, p2):
        beteiligen(client, pr["id"], [(endkunde["id"], "auftraggeber"), (elektriker["id"], "elektriker")])
    b = bestellung(client, elektriker["id"], l["id"], vk=8000, projekt_id=p["id"], bestelldatum="2026-12-01")
    li = lieferung(client, b["id"], "2026-12-05", lieferschein_nr="LS-R1", garantie_monate=24)
    # Auswahl der Lieferung für den Endkunden (über das Projekt beteiligt) und für den Elektriker (Kunde der Bestellung)
    als(client, "TVK")
    for fid in (endkunde["id"], elektriker["id"]):
        r = client.get(f"{API}/lieferungen", params={"firma_id": fid})
        assert li["id"] in [x["id"] for x in r.json()["eintraege"]], fid
    r = client.get(f"{API}/lieferungen", params={"firma_id": fremd["id"]})
    assert r.json()["eintraege"] == []
    # Endkunde meldet Garantiefall zur Lieferung: Projekt und Lieferant kommen aus der Lieferung
    g = _reklamation(client, firma_id=endkunde["id"], lieferung_id=li["id"]).json()
    assert g["aus_lieferung"] is True and g["lieferung_id"] == li["id"]
    assert g["projekt"]["id"] == p["id"] and g["lieferant"]["id"] == l["id"]
    assert g["lieferung"]["bestellung"]["nummer"] == b["nummer"] and g["lieferung"]["garantie_bis"] == "2028-12-05"
    assert g["lieferung"]["lieferschein_nr"] == "LS-R1" and g["in_garantie"] is True
    assert _gespeichert(g["id"]) == {"projekt_id": None, "lieferant_firma_id": None, "lieferung_id": li["id"]}
    # gleiche Werte mitgesendet: verworfen (keine Doppelinformation)
    g2 = _reklamation(client, firma_id=elektriker["id"], lieferung_id=li["id"], projekt_id=p["id"],
                      lieferant_firma_id=l["id"], art="reklamation").json()
    assert _gespeichert(g2["id"])["projekt_id"] is None and _gespeichert(g2["id"])["lieferant_firma_id"] is None
    # abweichende Werte: 422 mit Feld
    for daten, feld in [({"projekt_id": p2["id"]}, "projekt_id"), ({"lieferant_firma_id": l_anders["id"]}, "lieferant_firma_id")]:
        r = _reklamation(client, 422, firma_id=endkunde["id"], lieferung_id=li["id"], **daten)
        assert fehlercode(r) == "lieferung_passt_nicht" and r.json()["details"]["feld"] == feld, r.text
    r = _reklamation(client, 422, firma_id=fremd["id"], lieferung_id=li["id"])
    assert fehlercode(r) == "lieferung_passt_nicht" and r.json()["details"]["feld"] == "firma_id", r.text
    r = _reklamation(client, 422, firma_id=endkunde["id"], lieferung_id=999999)
    assert fehlercode(r) == "lieferung_unbekannt", r.text
    # Lieferung hängt an Reklamation: nicht löschbar
    r = client.delete(f"{API}/lieferungen/{li['id']}")
    assert r.status_code == 409 and fehlercode(r) == "lieferung_in_reklamation", r.text
    assert lesen(client, b["id"])["lieferungen"][0]["reklamationen"] == 2
    # Teillieferung wechselt das Projekt: die Reklamation folgt (Filter nach wirksamem Projekt)
    r = client.patch(f"{API}/lieferungen/{li['id']}", json={"projekt_id": p2["id"]})
    assert r.status_code == 200, r.text
    assert client.get(f"{API}/reklamationen/{g['id']}").json()["projekt"]["id"] == p2["id"]
    ids = [x["id"] for x in client.get(f"{API}/reklamationen", params={"projekt_id": p2["id"]}).json()["eintraege"]]
    assert g["id"] in ids
    assert g["id"] not in [x["id"] for x in client.get(f"{API}/reklamationen", params={"projekt_id": p["id"]}).json()["eintraege"]]
    # Lieferung entfernen: bisher geerbte Werte bleiben erhalten
    r = client.patch(f"{API}/reklamationen/{g['id']}", json={"lieferung_id": None})
    assert r.status_code == 200, r.text
    x = r.json()
    assert x["aus_lieferung"] is False and x["projekt"]["id"] == p2["id"] and x["lieferant"]["id"] == l["id"]
    assert x["in_garantie"] is None


def test_abnahme_p18_garantiefall_innerhalb_und_ausserhalb_der_garantie(client, testnutzer):
    k = kunde(client, "Abnahme Garantiegrenze Kunde GmbH")
    l = lieferant(client, "Abnahme Garantiegrenze Lieferant AG")
    b = bestellung(client, k["id"], l["id"], vk=100, bestelldatum="2024-01-10")
    li = lieferung(client, b["id"], "2024-01-15", garantie_monate=12)  # Ende 15.01.2025
    li0 = lieferung(client, b["id"], "2024-01-16", garantie_monate=0)
    als(client, "TVK")
    am_ende = _reklamation(client, firma_id=k["id"], lieferung_id=li["id"], gemeldet_am="2025-01-15").json()
    danach = _reklamation(client, firma_id=k["id"], lieferung_id=li["id"], gemeldet_am="2025-01-16").json()
    ohne = _reklamation(client, firma_id=k["id"], lieferung_id=li0["id"], gemeldet_am="2024-01-16").json()
    assert am_ende["in_garantie"] is True  # letzter Garantietag zählt
    assert danach["in_garantie"] is False and danach["art"] == "garantiefall"  # nicht abgelehnt, nur gekennzeichnet
    assert ohne["in_garantie"] is False
    keine = _reklamation(client, firma_id=k["id"], art="reklamation").json()
    assert keine["in_garantie"] is None and keine["lieferung"] is None


# ---------------------------------------------------------------- R-02


VERBOTENE_WERTE = {12345.67, 2345.67, 7654.33, 38.27, 4321.09}


def _ek_frei(obj, pfad="$"):
    """Kein EK- oder Margen-Schlüssel und keiner der EK-Werte irgendwo in der Antwort."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert not (k.startswith("ek_") or k.startswith("marge") or k == "anzahl_ohne_ek"), f"{pfad}.{k}"
            _ek_frei(v, f"{pfad}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _ek_frei(v, f"{pfad}[{i}]")
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        assert round(float(obj), 2) not in VERBOTENE_WERTE, f"{pfad}={obj}"


def test_abnahme_r02_block_b_kein_ek_ohne_recht_in_keiner_antwort(client, testnutzer, umgebung, startvorlagen):
    from tests.abnahme.test_abnahme_b01_b03_bestellungen import _angenommenes_angebot

    k = kunde(client, "Abnahme Ekschutz Kunde GmbH")
    l = lieferant(client, "Abnahme Ekschutz Lieferant AG")
    p = projekt_neu(client, "Abnahme Ekschutz Projekt")
    p2 = projekt_neu(client, "Abnahme Ekschutz Projekt Zwei")
    for pr in (p, p2):
        beteiligen(client, pr["id"], [(k["id"], "auftraggeber")])
    # angelegt von der GF mit EK: VK 20.000, EK 12.345,67 -> Marge 7.654,33 = 38,27 %
    b = bestellung(client, k["id"], l["id"], vk=20000, ek_netto=12345.67, kuerzel="TGF", projekt_id=p["id"],
                   bestelldatum="2026-12-01", verkaeufer_id=benutzer("TVK"))
    assert b["marge_eur"] == 7654.33 and b["marge_pct"] == 38.27
    li = lieferung(client, b["id"], "2026-12-05", projekt_id=p2["id"], vk_netto=5000, ek_netto=2345.67)
    bestellung(client, k["id"], l["id"], vk=9000, ek_netto=4321.09, kuerzel="TGF", bestelldatum="2025-12-01",
               verkaeufer_id=benutzer("TVK"))
    r = client.post(f"{API}/rechnungen", json={"art": "eingang", "nummer": "LR-4711", "firma_id": l["id"], "bestellung_id": b["id"],
                                               "rechnungsdatum": "2026-12-06", "betrag_netto": 3333.33})
    assert r.status_code == 201, r.text
    eingang = r.json()
    assert eingang["bestellung"]["id"] == b["id"] and eingang["projekt"]["id"] == p["id"]  # Projekt aus der Bestellung
    r = client.post(f"{API}/rechnungen", json={"art": "ausgang", "nummer": "RE-4711", "firma_id": k["id"], "bestellung_id": b["id"],
                                               "rechnungsdatum": "2026-12-06", "betrag_netto": 6000})
    assert r.status_code == 201, r.text
    r = client.post(f"{API}/rechnungen", json={"art": "ausgang", "nummer": "RE-4712", "firma_id": l["id"], "bestellung_id": b["id"],
                                               "rechnungsdatum": "2026-12-06", "betrag_netto": 6000})
    assert r.status_code == 422 and fehlercode(r) == "bestellung_passt_nicht", r.text
    a, af, la, lb = _angenommenes_angebot(client, umgebung)
    als(client, "TVK")
    r = client.patch(f"{API}/angebote/{a['id']}", json={"status": "angenommen", "angenommen_name": "Telefonisch"})
    assert r.status_code == 200, r.text

    rechte_setzen(client, "TVK", {"preise.ek_sehen": False})
    als(client, "TVK")
    antworten = {}
    antworten["detail"] = lesen(client, b["id"])
    antworten["liste"] = liste(client)
    antworten["liste_projekt"] = liste(client, projekt_id=p2["id"])
    antworten["liste_firma"] = liste(client, firma_id=l["id"])
    antworten["lieferung"] = client.get(f"{API}/lieferungen/{li['id']}").json()
    antworten["lieferungen"] = client.get(f"{API}/lieferungen", params={"bestellung_id": b["id"]}).json()
    antworten["vergleich"] = vergleich(client, gj=2026, stichtag="2026-12-15")
    antworten["vergleich_jahr"] = vergleich(client, gj=2026, vergleich="ganzes_jahr", stichtag="2026-12-15")
    antworten["vorschlag"] = client.get(f"{API}/angebote/{a['id']}/bestellvorschlag").json()
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"konditionen": "geändert ohne EK-Recht", "vk_netto": 20500})
    assert r.status_code == 200, r.text
    antworten["patch"] = r.json()
    r = client.patch(f"{API}/lieferungen/{li['id']}", json={"umfang": "Teil 1"})
    assert r.status_code == 200, r.text
    antworten["patch_lieferung"] = r.json()
    antworten["post_lieferung"] = lieferung(client, b["id"], "2026-12-06", vk_netto=1000)
    neu = bestellung(client, k["id"], l["id"], vk=10, ek_netto=None)
    antworten["post"] = neu
    aus_a = bestellung(client, None, la["id"], vk=None, aus_angebot={"angebot_id": a["id"], "gruppe_lieferant_id": la["id"], "optionen": []})
    antworten["aus_angebot"] = aus_a
    angebot_tvk = client.get(f"{API}/angebote/{a['id']}").json()
    assert aus_a["id"] in [x["id"] for x in angebot_tvk["bestellungen"]]
    antworten["angebot_bestellungen"] = angebot_tvk["bestellungen"]
    antworten["rechnungen"] = client.get(f"{API}/rechnungen", params={"bestellung_id": b["id"]}).json()
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"vk_netto": 100})
    assert r.status_code == 422 and fehlercode(r) == "anteil_zu_hoch", r.text
    antworten["anteil_vk"] = r.json()
    # kein Grün durch leere Antworten
    assert b["id"] in [x["id"] for x in antworten["liste"]] and antworten["liste_projekt"][0]["id"] == b["id"]
    assert antworten["lieferungen"]["eintraege"][0]["id"] in (li["id"], antworten["post_lieferung"]["id"])
    assert antworten["vergleich_jahr"]["aktuell"]["anzahl"] >= 1 and antworten["vergleich"]["vorjahr_werte"]["anzahl"] == 1
    assert antworten["vorschlag"]["gruppen"] and antworten["detail"]["lieferungen"]
    assert antworten["liste_projekt"][0]["projektwert"]["vk_netto"] == 5000.0
    for name, antwort in antworten.items():
        _ek_frei(antwort, name)
    # Eingangsrechnung (Lieferantenpreis) nicht in der Bestellung sichtbar
    assert [x["nummer"] for x in antworten["detail"]["rechnungen"]] == ["RE-4711"]
    # keine Sortierung nach EK/Marge (kein Orakel)
    for s in ("ek_netto", "-ek_netto", "-marge_eur", "-marge_pct"):
        r = client.get(f"{API}/bestellungen", params={"sortierung": s})
        assert r.status_code == 403 and fehlercode(r) == "ek_recht_noetig", (s, r.text)
    # keine EK-Eingabe
    for methode, pfad, body in [
        ("POST", f"{API}/bestellungen", {"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1, "ek_netto": 1}),
        ("PATCH", f"{API}/bestellungen/{b['id']}", {"ek_netto": 1}),
        ("PATCH", f"{API}/bestellungen/{b['id']}", {"ek_netto": None}),
        ("POST", f"{API}/bestellungen/{b['id']}/lieferungen", {"lieferdatum": "2026-12-07", "ek_netto": 1}),
        ("PATCH", f"{API}/lieferungen/{li['id']}", {"ek_netto": 1}),
    ]:
        r = client.request(methode, pfad, json=body)
        assert r.status_code == 403 and fehlercode(r) == "ek_recht_noetig", (methode, pfad, body, r.text)
    # verborgener EK bleibt erhalten; EK aus dem Angebot serverseitig übernommen
    als(client, "TGF")
    x = lesen(client, b["id"])
    assert x["ek_netto"] == 12345.67 and x["vk_netto"] == 20500.0
    assert client.get(f"{API}/lieferungen/{li['id']}").json()["ek_netto"] == 2345.67
    assert lesen(client, aus_a["id"])["ek_netto"] == 1000.0
    assert {r["nummer"] for r in x["rechnungen"]} == {"RE-4711", "LR-4711"}


def test_abnahme_r02_block_b_sichtbarkeit_ohne_firma_lesen_alle(client, testnutzer):
    k = kunde(client, "Abnahme Verborgen Kunde GmbH")
    l = lieferant(client, "Abnahme Verborgen Lieferant AG")
    eigen = bestellung(client, k["id"], l["id"], vk=100, kuerzel="TGF", verkaeufer_id=benutzer("TVK"), bestelldatum="2026-12-01")
    fremd = bestellung(client, k["id"], l["id"], vk=200, kuerzel="TGF", verkaeufer_id=benutzer("TEA"), bestelldatum="2026-12-01")
    rechte_setzen(client, "TVK", {"firma.lesen_alle": False})
    als(client, "TVK")
    assert client.get(f"{API}/firmen/{k['id']}").status_code == 404  # Voraussetzung: Kunde nicht sichtbar
    x = lesen(client, eigen["id"])  # selbst Verkäufer
    assert x["lieferant"] == {"id": l["id"], "name": "Abnahme Verborgen Lieferant AG", "sichtbar": False}
    r = client.get(f"{API}/bestellungen/{fremd['id']}")
    assert r.status_code == 404, r.text
    assert [y["id"] for y in liste(client)] == [eigen["id"]]
    v = vergleich(client, gj=2026, vergleich="ganzes_jahr", stichtag="2026-12-15")
    assert v["aktuell"]["anzahl"] == 1 and v["aktuell"]["vk_netto"] == 100.0  # Zeilenfilter auch im Vergleich
    r = client.post(f"{API}/bestellungen/{fremd['id']}/lieferungen", json={"lieferdatum": "2026-12-02"})
    assert r.status_code == 404, r.text
    # Lieferanten-Auswahl ohne Zeilenfilter, unsichtbarer Kunde nicht wählbar
    assert l["id"] in [y["id"] for y in client.get(f"{API}/lieferanten").json()]
    r = client.post(f"{API}/bestellungen", json={"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1})
    assert r.status_code == 422 and fehlercode(r) == "firma_unbekannt", r.text


# ---------------------------------------------------------------- T-08


def test_abnahme_t08_mcp_block_b_schreiben_gesperrt(client, testnutzer):
    k = kunde(client, "Abnahme Mcp Bestellkunde GmbH")
    l = lieferant(client, "Abnahme Mcp Lieferant AG")
    b = bestellung(client, k["id"], l["id"], vk=100, bestelldatum="2026-12-01")
    li = lieferung(client, b["id"], "2026-12-02")
    h = {"Authorization": f"Bearer {_mcp_token(client)}"}
    for methode, pfad, body in [
        ("POST", f"{API}/bestellungen", {"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1}),
        ("PATCH", f"{API}/bestellungen/{b['id']}", {"konditionen": "per Claude"}),
        ("POST", f"{API}/bestellungen/{b['id']}/stornieren", {"grund": "per Claude"}),
        ("POST", f"{API}/bestellungen/{b['id']}/lieferungen", {"lieferdatum": "2026-12-03"}),
        ("PATCH", f"{API}/lieferungen/{li['id']}", {"umfang": "per Claude"}),
        ("DELETE", f"{API}/lieferungen/{li['id']}", None),
    ]:
        r = client.request(methode, pfad, json=body, headers=h)
        assert r.status_code == 403 and fehlercode(r) == "mcp_nur_ueber_entwurf", (methode, pfad, r.text)
    assert client.get(f"{API}/bestellungen/{b['id']}", headers=h).status_code == 200
    als(client, "TVK")
    x = lesen(client, b["id"])
    assert x["konditionen"] is None and x["status"] == "offen" and x["anzahl_lieferungen"] == 1


def test_abnahme_t08_mcp_block_b_werkzeuge_lesend_ohne_ek(client, testnutzer, mcp_url):
    k = kunde(client, "Abnahme Mcp Leser Kunde GmbH")
    l = lieferant(client, "Abnahme Mcp Leser Lieferant AG")
    b = bestellung(client, k["id"], l["id"], vk=20000, ek_netto=12345.67, kuerzel="TGF", verkaeufer_id=benutzer("TVK"),
                   bestelldatum=tag(0))
    lieferung(client, b["id"], tag(0), garantie_monate=24, vk_netto=5000, ek_netto=2345.67)
    rechte_setzen(client, "TVK", {"preise.ek_sehen": False})
    token = _mcp_token(client, "TVK")

    async def ablauf(c):
        tools = {t.name: t for t in (await c.list_tools()).tools}
        suche = _ergebnis(await c.call_tool("bestellungen_suchen", {"text": "Mcp Leser"}))
        einzel = _ergebnis(await c.call_tool("bestellung_lesen", {"bestellung_id": b["id"]}))
        vgl = _ergebnis(await c.call_tool("bestellungen_vergleich", {"firma_id": k["id"]}))
        return tools, suche, einzel, vgl

    tools, suche, einzel, vgl = _lauf(mcp_url, token, ablauf)
    for name in ("bestellungen_suchen", "bestellung_lesen", "bestellungen_vergleich"):
        assert name in tools and tools[name].annotations.read_only_hint is True, name
    treffer = suche if isinstance(suche, list) else suche["treffer"]  # Hülle {gesamt, treffer} (Hinweis H-B)
    assert [x["id"] for x in treffer] == [b["id"]]
    assert einzel["nummer"] == b["nummer"] and einzel["lieferungen"][0]["garantie_bis"]
    assert vgl["aktuell"]["anzahl"] == 1 and vgl["aktuell"]["vk_netto"] == 20000.0
    for name, antwort in (("suchen", suche), ("lesen", einzel), ("vergleich", vgl)):
        _ek_frei(antwort, name)
    # mit EK-Recht liefert dasselbe Werkzeug den EK
    token_gf = _mcp_token(client, "TGF")

    async def ablauf_gf(c):
        return _ergebnis(await c.call_tool("bestellung_lesen", {"bestellung_id": b["id"]}))

    assert _lauf(mcp_url, token_gf, ablauf_gf)["ek_netto"] == 12345.67


# ---------------------------------------------------------------- nie 500


def _ohne_500(client, faelle) -> list:
    """Jeden Fall wie ein Browser senden: Serverfehler als Antwort 500 zählen, nicht als Ausnahme im Test."""
    from fastapi.testclient import TestClient

    from app.main import app

    roh = TestClient(app, raise_server_exceptions=False)
    roh.cookies = client.cookies
    fehler = []
    for methode, pfad, daten in faelle:
        if methode == "GET":
            r = roh.get(f"{API}{pfad}", params=daten)
            if r.status_code >= 500:
                fehler.append((methode, pfad, daten, r.status_code))
            continue
        r = roh.request(methode, f"{API}{pfad}", json=daten)
        if not 400 <= r.status_code < 500:
            fehler.append((methode, pfad, daten, r.status_code, r.text[:200]))
    return fehler


def test_abnahme_b01_b02_regelverstoesse_nie_500(client, testnutzer):
    k = kunde(client, "Abnahme Robust Kunde GmbH")
    l = lieferant(client, "Abnahme Robust Lieferant AG")
    b = bestellung(client, k["id"], l["id"], vk=1000, ek_netto=500, bestelldatum="2026-12-01")
    li = lieferung(client, b["id"], "2026-12-02", vk_netto=900, ek_netto=400)
    faelle = [
        ("POST", "/bestellungen", {"kunde_firma_id": "abc", "lieferant_firma_id": l["id"], "vk_netto": 1}),
        ("POST", "/bestellungen", {"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1e15}),
        ("POST", "/bestellungen", {"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1, "bestelldatum": "2026-02-30"}),
        ("POST", "/bestellungen", {"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1, "angebot_id": 999999}),
        ("POST", "/bestellungen", {"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1,
                                   "aus_angebot": {"angebot_id": 999999, "gruppe_lieferant_id": None, "optionen": []}}),
        ("POST", "/bestellungen", []),
        ("PATCH", f"/bestellungen/{b['id']}", {"vk_netto": 899.99}),
        ("PATCH", f"/bestellungen/{b['id']}", {"ek_netto": 399.99}),
        ("PATCH", f"/bestellungen/{b['id']}", {"ek_netto": None}),
        ("PATCH", f"/bestellungen/{b['id']}", {"bestelldatum": "2027-07-01"}),
        ("PATCH", f"/bestellungen/{b['id']}", {"kunde_firma_id": None}),
        ("PATCH", f"/bestellungen/{b['id']}", {"status": None}),
        ("PATCH", f"/bestellungen/{b['id']}", {"status": "teilgeliefert"}),
        ("PATCH", "/bestellungen/999999", {"notiz": "x"}),
        ("GET", "/bestellungen/999999", None),
        ("GET", "/bestellungen/abc", None),
        ("POST", "/bestellungen/999999/stornieren", {"grund": "x"}),
        ("POST", f"/bestellungen/{b['id']}/lieferungen", {"lieferdatum": "2026-12-03", "vk_netto": 100.01}),
        ("POST", f"/bestellungen/{b['id']}/lieferungen", {"lieferdatum": "2026-12-03", "ek_netto": 100.01}),
        ("POST", f"/bestellungen/{b['id']}/lieferungen", {"lieferdatum": "2026-12-03", "garantie_monate": 100000}),
        ("POST", "/bestellungen/999999/lieferungen", {"lieferdatum": "2026-12-03"}),
        ("PATCH", f"/lieferungen/{li['id']}", {"lieferdatum": "2026-11-01"}),
        ("PATCH", f"/lieferungen/{li['id']}", {"vk_netto": 1000.01}),
        ("DELETE", "/lieferungen/999999", None),
        ("GET", "/bestellungen", {"gj": "abc"}),
        ("GET", "/bestellungen", {"datum_von": "gestern"}),
        ("GET", "/bestellungen", {"pro_seite": 100000}),
        ("GET", "/bestellungen/vergleich", {"gj": "abc"}),
        ("GET", "/bestellungen/vergleich", {"stichtag": "morgen"}),
        ("GET", "/lieferungen", {"in_garantie": "vielleicht"}),
    ]
    als(client, "TVK")
    fehler = _ohne_500(client, faelle)
    assert fehler == [], fehler
    # Ausgangszustand unverändert
    x = lesen(client, b["id"])
    assert (x["vk_netto"], x["ek_netto"], x["anzahl_lieferungen"], x["status"]) == (1000.0, 500.0, 1, "offen")


def test_abnahme_b03_p18_unplausible_jahre_nie_500(client, testnutzer):
    """Nie 500, auch bei unplausiblen Jahreszahlen: erwartet wird 422 (oder ein leeres Ergebnis)."""
    k = kunde(client, "Abnahme Jahrtausend Kunde GmbH")
    l = lieferant(client, "Abnahme Jahrtausend Lieferant AG")
    b = bestellung(client, k["id"], l["id"], vk=1000, bestelldatum="2026-12-01")
    faelle = [
        ("GET", "/bestellungen/vergleich", {"gj": "1"}),
        ("GET", "/bestellungen/vergleich", {"gj": "-5"}),
        ("GET", "/bestellungen/vergleich", {"gj": "9999"}),
        ("GET", "/bestellungen/vergleich", {"gj": "99999999999"}),
        ("GET", "/bestellungen/vergleich", {"stichtag": "0001-01-01"}),
        ("GET", "/bestellungen/vergleich", {"stichtag": "9999-12-31"}),
        ("GET", "/bestellungen", {"gj": "99999999999"}),
        ("POST", f"/bestellungen/{b['id']}/lieferungen", {"lieferdatum": "9999-12-31", "garantie_monate": 24}),
    ]
    als(client, "TVK")
    fehler = _ohne_500(client, faelle)
    assert fehler == [], fehler
    # Nachprüfung B-B1: jeder Fall ist jetzt 422 validierung (nicht nur „kein 500“)
    roh_faelle = [(m, p, d) for m, p, d in faelle]
    for methode, pfad, daten in roh_faelle:
        r = client.get(f"{API}{pfad}", params=daten) if methode == "GET" else client.request(methode, f"{API}{pfad}", json=daten)
        assert r.status_code == 422 and fehlercode(r) == "validierung", (methode, pfad, daten, r.text)


def test_abnahme_b01_b03_p18_jahresgrenzen_nummer_eindeutig(client, testnutzer):
    """Befund B-B2 (Nachprüfung): Die Nummer trägt das GJ zweistellig. Erlaubt sind genau die GJ 2000–2098, sonst 422;
    an den Grenzen gilt die Nummer wie gewohnt, ein Tippfehler-Jahr bekommt keine Nummer."""
    k = kunde(client, "Abnahme Jahresgrenze Kunde GmbH")
    l = lieferant(client, "Abnahme Jahresgrenze Lieferant AG")
    erste = bestellung(client, k["id"], l["id"], vk=10, bestelldatum="2000-07-01")
    letzte = bestellung(client, k["id"], l["id"], vk=10, bestelldatum="2099-06-30")
    assert (erste["nummer"], erste["geschaeftsjahr"]) == ("B-0001-001", 2000)
    assert (letzte["nummer"], letzte["geschaeftsjahr"]) == ("B-9899-001", 2098)
    als(client, "TVK")
    for d in ("2000-06-30", "2099-07-01", "9999-12-31", "1999-12-31", "2062-13-01"):
        r = client.post(f"{API}/bestellungen", json={"kunde_firma_id": k["id"], "lieferant_firma_id": l["id"], "vk_netto": 1,
                                                     "bestelldatum": d})
        assert r.status_code == 422 and fehlercode(r) == "validierung", (d, r.text)
    for d in ("2000-06-30", "2099-07-01"):
        r = client.patch(f"{API}/bestellungen/{letzte['id']}", json={"bestelldatum": d})
        assert r.status_code == 422, (d, r.text)
    assert len(liste(client)) == 2  # keine Nummer für ein Tippfehler-Jahr
    # gj und stichtag an den Grenzen
    for gj, ok in ((1999, False), (2000, True), (2098, True), (2099, False)):
        r = client.get(f"{API}/bestellungen", params={"gj": gj})
        assert (r.status_code == 200) is ok, (gj, r.text)
        r = client.get(f"{API}/bestellungen/vergleich", params={"gj": gj, "stichtag": "2026-12-15"})
        assert (r.status_code == 200) is ok, (gj, r.text)
        if not ok:
            assert fehlercode(r) == "validierung" and r.json()["details"][0]["feld"] == "query.gj", r.text
    assert vergleich(client, gj=2000, vergleich="ganzes_jahr", stichtag="2026-12-15")["aktuell"]["anzahl"] == 1
    assert vergleich(client, gj=2098, vergleich="ganzes_jahr", stichtag="2026-12-15")["aktuell"]["anzahl"] == 1
    for st, ok in (("1999-12-31", False), ("2000-01-01", True), ("2099-12-31", True), ("2100-01-01", False)):
        r = client.get(f"{API}/bestellungen/vergleich", params={"stichtag": st, "gj": 2026})
        assert (r.status_code == 200) is ok, (st, r.text)
    # Lieferdatum bis 2099-12-31 (Garantieende danach wird trotzdem berechnet)
    li = lieferung(client, letzte["id"], "2099-12-31", garantie_monate=24)
    assert li["garantie_bis"] == "2101-12-31"
    r = client.post(f"{API}/bestellungen/{letzte['id']}/lieferungen", json={"lieferdatum": "2100-01-01"})
    assert r.status_code == 422 and fehlercode(r) == "validierung", r.text
    r = client.patch(f"{API}/lieferungen/{li['id']}", json={"lieferdatum": "2100-01-01"})
    assert r.status_code == 422 and fehlercode(r) == "validierung", r.text

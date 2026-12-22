"""Garantieablauf je Lieferung und Reklamation mit Lieferung [P-18] (Architektur 13.9, Vertrag „# Block B“).

Nur synthetische Testdaten.
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.worker.jobs import fristen_erinnern
from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen
from tests.hilfen_bestellungen import bestellung_anlegen, grunddaten, lieferung_anlegen, sql

pytestmark = pytest.mark.anforderung("P-18")


def test_p18_garantie_bis_aus_lieferdatum_und_monaten(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d, bestelldatum="2027-01-02")
    l = lieferung_anlegen(client, b["id"], lieferdatum="2027-01-31", garantie_monate=1)
    assert l["garantie_monate"] == 1 and l["garantie_bis"] == "2027-02-28"   # Monatsende (PostgreSQL-Regel)
    # ohne Angabe: Standard aus der Einstellung (Startwert 24)
    l2 = lieferung_anlegen(client, b["id"], lieferdatum="2027-03-15")
    assert l2["garantie_monate"] == 24 and l2["garantie_bis"] == "2029-03-15"
    # Ändern rechnet neu (generierte Spalte)
    r = client.patch(f"{API}/lieferungen/{l2['id']}", json={"garantie_monate": 36})
    assert r.status_code == 200 and r.json()["garantie_bis"] == "2030-03-15"
    r = client.patch(f"{API}/lieferungen/{l2['id']}", json={"garantie_monate": None})
    assert r.status_code == 422
    r = client.patch(f"{API}/lieferungen/{l2['id']}", json={"garantie_bis": "2031-01-01"})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    # 0 Monate = keine Garantie: Ende = Lieferdatum, nicht in Garantie
    l0 = lieferung_anlegen(client, b["id"], lieferdatum="2027-04-01", garantie_monate=0)
    assert l0["garantie_bis"] == "2027-04-01" and l0["in_garantie"] is False
    # Einstellung leer -> 422 garantie_monate_fehlt
    sql("UPDATE einstellung SET wert = NULL WHERE schluessel = 'garantie_monate_standard'")
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-05-01"})
    assert r.status_code == 422 and r.json()["code"] == "garantie_monate_fehlt"
    # die Datenbank nimmt garantie_bis nicht an
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="garantie_bis"):
        s.execute(text("INSERT INTO lieferung (bestellung_id, lieferdatum, garantie_monate, garantie_bis) VALUES (:b, '2027-05-01', 1, '2027-06-01')"),
                  {"b": b["id"]})


def test_p18_in_garantie_und_filter(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d, bestelldatum="2026-07-01")
    heute = date.today()
    alt = lieferung_anlegen(client, b["id"], lieferdatum="2026-07-02", garantie_monate=1, lieferschein_nr="LS-alt")
    neu = lieferung_anlegen(client, b["id"], lieferdatum=heute.isoformat(), garantie_monate=24, lieferschein_nr="LS-neu")
    assert alt["in_garantie"] is (date.fromisoformat(alt["garantie_bis"]) >= heute) and neu["in_garantie"] is True
    ids = [x["id"] for x in client.get(f"{API}/lieferungen", params={"in_garantie": "true", "bestellung_id": b["id"]}).json()["eintraege"]]
    assert ids == [neu["id"]]
    ids = [x["id"] for x in client.get(f"{API}/lieferungen", params={"in_garantie": "false", "bestellung_id": b["id"]}).json()["eintraege"]]
    assert ids == [alt["id"]]
    # Detail der Bestellung zeigt Garantieende je Lieferung
    det = client.get(f"{API}/bestellungen/{b['id']}").json()
    assert [(x["lieferschein_nr"], x["garantie_bis"]) for x in det["lieferungen"]] == [("LS-alt", alt["garantie_bis"]), ("LS-neu", neu["garantie_bis"])]


def _reklamation(client, **daten):
    basis = {"art": "garantiefall", "beschreibung": "Leuchte flackert"}
    basis.update(daten)
    return client.post(f"{API}/reklamationen", json=basis)


def test_p18_reklamation_waehlt_lieferung_und_erbt(client, testnutzer):
    d = grunddaten(client)
    endkunde = firma_anlegen(client, "Endkunde Test GmbH")
    fremd = firma_anlegen(client, "Fremde Firma Test")
    p2 = projekt_anlegen_api(client, "Zweites Projekt Test", firma_id=d["kunde"]["id"])
    r = client.put(f"{API}/projekte/{p2['id']}/beteiligte", json={"beteiligte": [
        {"firma_id": d["kunde"]["id"], "rolle": "elektriker"}, {"firma_id": endkunde["id"], "rolle": "auftraggeber"}]})
    assert r.status_code == 200, r.text
    b = bestellung_anlegen(client, d)
    l = lieferung_anlegen(client, b["id"], projekt_id=p2["id"], lieferschein_nr="LS-4711")
    # Auswahl: Lieferungen der Firma (Kunde der Bestellung oder am wirksamen Projekt beteiligt)
    assert [x["id"] for x in client.get(f"{API}/lieferungen", params={"firma_id": endkunde["id"]}).json()["eintraege"]] == [l["id"]]
    assert [x["id"] for x in client.get(f"{API}/lieferungen", params={"firma_id": d["kunde"]["id"]}).json()["eintraege"]] == [l["id"]]
    assert client.get(f"{API}/lieferungen", params={"firma_id": fremd["id"]}).json()["gesamt"] == 0
    # Endkunde am Projekt meldet: Projekt und Lieferant kommen aus der Lieferung
    r = _reklamation(client, firma_id=endkunde["id"], lieferung_id=l["id"], projekt_id=p2["id"], lieferant_firma_id=d["lieferant"]["id"])
    assert r.status_code == 201, r.text
    rk = r.json()
    assert rk["aus_lieferung"] is True and rk["projekt"]["id"] == p2["id"] and rk["lieferant"]["id"] == d["lieferant"]["id"]
    assert rk["lieferung"] == {"id": l["id"], "lieferdatum": "2027-01-10", "lieferschein_nr": "LS-4711",
                               "bestellung": {"id": b["id"], "nummer": b["nummer"]}, "garantie_bis": "2029-01-10"}
    assert rk["in_garantie"] is True
    assert sql("SELECT projekt_id IS NULL AND lieferant_firma_id IS NULL FROM reklamation WHERE id = :r", r=rk["id"]) is True
    # abweichende Werte -> 422 lieferung_passt_nicht
    r = _reklamation(client, firma_id=endkunde["id"], lieferung_id=l["id"], projekt_id=d["projekt"]["id"])
    assert r.status_code == 422 and r.json()["code"] == "lieferung_passt_nicht" and r.json()["details"]["feld"] == "projekt_id"
    r = _reklamation(client, firma_id=endkunde["id"], lieferung_id=l["id"], lieferant_firma_id=fremd["id"])
    assert r.status_code == 422 and r.json()["details"]["feld"] == "lieferant_firma_id"
    # fremde Firma darf nicht über diese Lieferung melden
    r = _reklamation(client, firma_id=fremd["id"], lieferung_id=l["id"])
    assert r.status_code == 422 and r.json()["code"] == "lieferung_passt_nicht" and r.json()["details"]["feld"] == "firma_id"
    r = _reklamation(client, firma_id=d["kunde"]["id"], lieferung_id=999999)
    assert r.status_code == 422 and r.json()["code"] == "lieferung_unbekannt"
    # Datenbank: CHECK reklamation_lieferung_ck
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="reklamation_lieferung_ck"):
        s.execute(text("UPDATE reklamation SET projekt_id = :p WHERE id = :r"), {"p": p2["id"], "r": rk["id"]})
    # Filter projekt_id über das wirksame Projekt; Projektwechsel der Lieferung -> Reklamation folgt
    assert [x["id"] for x in client.get(f"{API}/reklamationen", params={"projekt_id": p2["id"]}).json()["eintraege"]] == [rk["id"]]
    r = client.patch(f"{API}/lieferungen/{l['id']}", json={"projekt_id": None})
    assert r.status_code == 200
    assert client.get(f"{API}/reklamationen/{rk['id']}").json()["projekt"]["id"] == d["projekt"]["id"]
    assert [x["id"] for x in client.get(f"{API}/reklamationen", params={"projekt_id": d["projekt"]["id"]}).json()["eintraege"]] == [rk["id"]]
    # Lieferung mit Reklamation nicht löschbar
    r = client.delete(f"{API}/lieferungen/{l['id']}")
    assert r.status_code == 409 and r.json()["code"] == "lieferung_in_reklamation"
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="reklamation_lieferung_id_fkey"):
        s.execute(text("DELETE FROM lieferung WHERE id = :l"), {"l": l["id"]})
    # Lieferung entfernen: bisher geerbte Werte werden übernommen
    r = client.patch(f"{API}/reklamationen/{rk['id']}", json={"lieferung_id": None})
    assert r.status_code == 200, r.text
    assert r.json()["aus_lieferung"] is False and r.json()["in_garantie"] is None and r.json()["lieferung"] is None
    assert r.json()["projekt"]["id"] == d["projekt"]["id"] and r.json()["lieferant"]["id"] == d["lieferant"]["id"]
    assert client.delete(f"{API}/lieferungen/{l['id']}").status_code == 204


def test_p18_in_garantie_nach_meldedatum_garantiefall_ausserhalb_nicht_abgelehnt(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d, bestelldatum="2026-07-01")
    l = lieferung_anlegen(client, b["id"], lieferdatum="2026-07-02", garantie_monate=1)   # bis 2.8.2026
    r = _reklamation(client, firma_id=d["kunde"]["id"], lieferung_id=l["id"], gemeldet_am="2026-08-02")
    assert r.status_code == 201 and r.json()["in_garantie"] is True
    r = _reklamation(client, firma_id=d["kunde"]["id"], lieferung_id=l["id"], gemeldet_am="2026-08-03")
    assert r.status_code == 201 and r.json()["in_garantie"] is False   # Hinweis in der Oberfläche, keine Ablehnung
    ohne = lieferung_anlegen(client, b["id"], lieferdatum="2026-07-03", garantie_monate=0)
    r = _reklamation(client, firma_id=d["kunde"]["id"], lieferung_id=ohne["id"], gemeldet_am="2026-07-03")
    assert r.json()["in_garantie"] is False
    assert client.get(f"{API}/lieferungen/{l['id']}").json()["reklamationen"] == 2


def test_p18_r02_reklamation_lieferung_muss_sichtbar_sein(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d, verkaeufer_id=benutzer_id("TGF"))
    l = lieferung_anlegen(client, b["id"])
    eigener = firma_anlegen(client, "Eigener Kunde von TID", betreuer_id=benutzer_id("TID"))
    recht_entziehen(client, "TID", "firma.lesen_alle")
    als(client, "TID")
    r = _reklamation(client, firma_id=eigener["id"], lieferung_id=l["id"])
    assert r.status_code == 422 and r.json()["code"] == "lieferung_unbekannt"
    assert client.get(f"{API}/lieferungen").json()["gesamt"] == 0


def _zurueck(d: date, monate: int) -> date:
    jahr, monat = divmod(d.year * 12 + d.month - 1 - monate, 12)
    return date(jahr, monat + 1, min(d.day, 28))


def test_p18_garantie_job_null_monate_und_storniert_ohne_erinnerung(client, testnutzer):
    d = grunddaten(client)
    heute = date.today()
    ziel = heute + timedelta(days=10)
    # 24 Monate: Erinnerung; 0 Monate: keine
    b = bestellung_anlegen(client, d, bestelldatum=_zurueck(ziel, 24).isoformat())
    mit = lieferung_anlegen(client, b["id"], lieferdatum=_zurueck(ziel, 24).isoformat(), garantie_monate=24)
    b0 = bestellung_anlegen(client, d, bestelldatum=(ziel - timedelta(days=5)).isoformat())
    lieferung_anlegen(client, b0["id"], lieferdatum=(ziel - timedelta(days=5)).isoformat(), garantie_monate=0)
    stichtag = date.fromisoformat(mit["garantie_bis"]) - timedelta(days=10)
    assert fristen_erinnern(stichtag)["garantie"] == 1
    with neue_sitzung() as s:
        bezug = s.execute(text("SELECT bezug_id FROM benachrichtigung WHERE art = 'garantie_ablauf'")).scalars().all()
    assert bezug == [mit["id"]]
    # stornierte Bestellung: als Sicherung im Job ausgeschlossen (direkt in der DB, die API lässt Storno mit Lieferung nicht zu)
    sql("DELETE FROM benachrichtigung")
    with neue_sitzung(kanal="job") as s:
        s.execute(text("ALTER TABLE bestellung DISABLE TRIGGER bestellung_regeln_trg"))
        s.execute(text("UPDATE bestellung SET status = 'storniert', storno_grund = 'Test' WHERE id = :b"), {"b": b["id"]})
        s.execute(text("ALTER TABLE bestellung ENABLE TRIGGER bestellung_regeln_trg"))
        s.commit()
    assert fristen_erinnern(stichtag)["garantie"] == 0

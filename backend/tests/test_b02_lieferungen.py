"""Projektnummer optional, Nachbestellungen ohne Projekt, Teillieferungen beim richtigen Projekt [B-02]
(Architektur 13.1–13.3, 13.6, 13.8, Vertrag „# Block B“). Nur synthetische Testdaten.
"""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.protokoll import eintraege
from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen
from tests.hilfen_bestellungen import bestellung_anlegen, bestellung_daten, grunddaten, lieferung_anlegen, sql

pytestmark = pytest.mark.anforderung("B-02")

VERLOREN = ("UPDATE projekt SET phase_id = (SELECT id FROM auswahlwert WHERE liste = 'projektphase' AND code = 'verloren'), "
            "verlustgrund_id = (SELECT id FROM auswahlwert WHERE liste = 'verlustgrund' ORDER BY sortierung LIMIT 1) WHERE id = :p")


def _zweites_projekt(client, d, beteiligt=True, name="Lager Süd Test") -> dict:
    return projekt_anlegen_api(client, name, **({"firma_id": d["kunde"]["id"], "firma_rolle": "auftraggeber"} if beteiligt else {}))


def test_b02_nachbestellung_ohne_projekt_und_lieferung_mit_projekt(client, testnutzer):
    d = grunddaten(client)
    p2 = _zweites_projekt(client, d)
    fremd = _zweites_projekt(client, d, beteiligt=False, name="Fremdes Projekt Test")
    b = bestellung_anlegen(client, d, projekt_id=None)
    assert b["projekt"] is None
    l = lieferung_anlegen(client, b["id"], projekt_id=p2["id"], lieferschein_nr="LS-1")
    assert l["projekt"]["id"] == p2["id"] and l["projekt_abweichend"] is True
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-01-11", "projekt_id": fremd["id"]})
    assert r.status_code == 422 and r.json()["code"] == "kunde_nicht_beteiligt"
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-01-11", "projekt_id": 999999})
    assert r.status_code == 422 and r.json()["code"] == "projekt_unbekannt"
    sql(VERLOREN, p=p2["id"])
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-01-11", "projekt_id": p2["id"]})
    assert r.status_code == 422 and r.json()["code"] == "projekt_verloren"


def test_b02_projekt_der_bestellung_pruefen_und_beteiligen(client, testnutzer):
    d = grunddaten(client)
    fremd = _zweites_projekt(client, d, beteiligt=False, name="Ohne Kunde Test")
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, projekt_id=fremd["id"]))
    assert r.status_code == 422 and r.json()["code"] == "kunde_nicht_beteiligt"
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, projekt_id=fremd["id"], kunde_beteiligen={"rolle": "gibtsnicht"}))
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"
    b = bestellung_anlegen(client, d, projekt_id=fremd["id"], kunde_beteiligen={"rolle": "elektriker"})
    assert b["projekt"]["id"] == fremd["id"] and "projekt_phase_pruefen" in b["hinweise"]   # Projekt in Phase anfrage
    rollen = client.get(f"{API}/projekte/{fremd['id']}").json()["beteiligte"]
    assert [(x["firma"]["id"], x["rolle"]["code"]) for x in rollen] == [(d["kunde"]["id"], "elektriker")]
    # kunde_beteiligen verlangt projekt.bearbeiten
    p3 = _zweites_projekt(client, d, beteiligt=False, name="Drittes Projekt Test")
    recht_entziehen(client, "TID", "projekt.bearbeiten")
    als(client, "TID")
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, projekt_id=p3["id"], kunde_beteiligen={"rolle": "auftraggeber"}))
    assert r.status_code == 403 and r.json()["code"] == "keine_berechtigung"
    # verloren
    sql(VERLOREN, p=d["projekt"]["id"])
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d))
    assert r.status_code == 422 and r.json()["code"] == "projekt_verloren"
    # Phase ändert sich nicht automatisch
    assert client.get(f"{API}/projekte/{fremd['id']}").json()["phase"]["code"] == "anfrage"


def test_b02_projekt_der_bestellung_wird_vererbt(client, testnutzer):
    d = grunddaten(client)
    p2 = _zweites_projekt(client, d)
    b = bestellung_anlegen(client, d)
    # gleiches Projekt wie die Bestellung -> NULL gespeichert
    l = lieferung_anlegen(client, b["id"], projekt_id=d["projekt"]["id"])
    assert l["projekt"]["id"] == d["projekt"]["id"] and l["projekt_abweichend"] is False
    assert sql("SELECT projekt_id FROM lieferung WHERE id = :l", l=l["id"]) is None
    # Projektwechsel der Bestellung: Lieferung folgt
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"projekt_id": p2["id"]})
    assert r.status_code == 200, r.text
    assert client.get(f"{API}/lieferungen/{l['id']}").json()["projekt"]["id"] == p2["id"]
    # auch die Datenbank setzt ein gleiches Projekt auf NULL (Trigger lieferung_regeln)
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE lieferung SET projekt_id = :p WHERE id = :l"), {"p": p2["id"], "l": l["id"]})
        s.commit()
    assert sql("SELECT projekt_id FROM lieferung WHERE id = :l", l=l["id"]) is None
    # Bestellung ohne Projekt ist erlaubt (auch nachträglich)
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"projekt_id": None})
    assert r.status_code == 200 and r.json()["projekt"] is None
    # Lieferung zurück auf "wie Bestellung"
    l2 = lieferung_anlegen(client, b["id"], projekt_id=p2["id"], lieferdatum="2027-01-12")
    r = client.patch(f"{API}/lieferungen/{l2['id']}", json={"projekt_id": None})
    assert r.status_code == 200 and r.json()["projekt"] is None and r.json()["projekt_abweichend"] is False


def test_b02_projektfilter_findet_teillieferung_anderer_bestellung(client, testnutzer):
    d = grunddaten(client)
    p2 = _zweites_projekt(client, d)
    b1 = bestellung_anlegen(client, d)                       # Projekt 1
    b2 = bestellung_anlegen(client, d, projekt_id=p2["id"])  # Projekt 2
    lieferung_anlegen(client, b1["id"], projekt_id=p2["id"], vk_netto=5000)
    zeilen = client.get(f"{API}/bestellungen", params={"projekt_id": p2["id"]}).json()["eintraege"]
    assert {x["id"] for x in zeilen} == {b1["id"], b2["id"]}
    # Wert für dieses Projekt je Zeile (v_bestellung_projekt): b1 nur der Anteil der Teillieferung, b2 der ganze Rest
    werte = {x["id"]: x["projektwert"] for x in zeilen}
    assert werte == {b1["id"]: {"vk_netto": 5000.0, "ek_netto": None}, b2["id"]: {"vk_netto": 18450.0, "ek_netto": 12900.0}}
    b1_p1 = client.get(f"{API}/bestellungen", params={"projekt_id": d["projekt"]["id"]}).json()["eintraege"][0]["projektwert"]
    assert b1_p1 == {"vk_netto": 13450.0, "ek_netto": 12900.0}
    assert "projektwert" not in client.get(f"{API}/bestellungen").json()["eintraege"][0]
    ids = {x["id"] for x in client.get(f"{API}/bestellungen", params={"projekt_id": d["projekt"]["id"]}).json()["eintraege"]}
    assert ids == {b1["id"]}
    ohne = bestellung_anlegen(client, d, projekt_id=None)
    assert [x["id"] for x in client.get(f"{API}/bestellungen", params={"ohne_projekt": "true"}).json()["eintraege"]] == [ohne["id"]]
    # Lieferungen je wirksamem Projekt (Reiter Projekt-Detail)
    lp2 = client.get(f"{API}/lieferungen", params={"projekt_id": p2["id"]}).json()
    assert lp2["gesamt"] == 1 and lp2["eintraege"][0]["bestellung"]["id"] == b1["id"]


def test_b02_anteile_und_rest_je_projekt(client, testnutzer):
    d = grunddaten(client)
    p2 = _zweites_projekt(client, d)
    b = bestellung_anlegen(client, d, vk_netto=10000, ek_netto=7000)
    lieferung_anlegen(client, b["id"], projekt_id=p2["id"], vk_netto=4000, ek_netto=2800, lieferschein_nr="LS-1")
    lieferung_anlegen(client, b["id"], vk_netto=1000, lieferschein_nr="LS-2")
    lieferung_anlegen(client, b["id"], lieferschein_nr="LS-3", lieferdatum="2027-01-15")   # nicht aufgeteilt
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-01-20", "vk_netto": 5000.01})
    assert r.status_code == 422 and r.json()["code"] == "anteil_zu_hoch"
    assert r.json()["details"] == {"feld": "vk_netto", "summe": 10000.01, "bestellwert": 10000.0}
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-01-20", "ek_netto": 4200.01})
    assert r.status_code == 422 and r.json()["details"]["feld"] == "ek_netto"
    det = client.get(f"{API}/bestellungen/{b['id']}").json()
    assert det["vk_aufgeteilt"] == 5000.0 and det["ek_aufgeteilt"] == 2800.0 and det["anzahl_lieferungen"] == 3
    werte = {(w["projekt"]["id"] if w["projekt"] else None, w["herkunft"]): (w["vk_netto"], w["ek_netto"]) for w in det["projektwerte"]}
    assert werte == {(p2["id"], "anteil"): (4000.0, 2800.0), (d["projekt"]["id"], "anteil"): (1000.0, None),
                     (d["projekt"]["id"], "rest"): (5000.0, 4200.0)}
    # Bestellwert unter die Summe senken: 422 (API) ...
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"vk_netto": 4999})
    assert r.status_code == 422 and r.json()["code"] == "anteil_zu_hoch"
    # ... und die Datenbank (verzögerter Constraint-Trigger) am Ende der Transaktion
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="anteil_zu_hoch"):
        s.execute(text("UPDATE bestellung SET vk_netto = 4999 WHERE id = :b"), {"b": b["id"]})
        s.commit()
    # Anteil ohne Bestellwert (EK fehlt) ist nicht erlaubt
    ohne_ek = bestellung_anlegen(client, d, ek_netto=...)
    r = client.post(f"{API}/bestellungen/{ohne_ek['id']}/lieferungen", json={"lieferdatum": "2027-01-20", "ek_netto": 1})
    assert r.status_code == 422 and r.json()["code"] == "anteil_zu_hoch" and r.json()["details"]["bestellwert"] is None
    # PATCH einer Lieferung über den Bestellwert
    l = client.get(f"{API}/bestellungen/{b['id']}/lieferungen").json()[2]
    r = client.patch(f"{API}/lieferungen/{l['id']}", json={"vk_netto": 5000.01})
    assert r.status_code == 422 and r.json()["code"] == "anteil_zu_hoch"
    r = client.patch(f"{API}/lieferungen/{l['id']}", json={"vk_netto": 5000})
    assert r.status_code == 200 and r.json()["vk_netto"] == 5000.0


def test_b02_anteil_zu_hoch_aus_dem_commit_wird_422(client, testnutzer, monkeypatch):
    """Die API prüft vorher; fällt die Vorprüfung weg, meldet der verzögerte Trigger beim COMMIT – das ergibt 422, nie 500."""
    from app import bestellung_dienst

    d = grunddaten(client)
    b = bestellung_anlegen(client, d, vk_netto=100, ek_netto=50)
    monkeypatch.setattr(bestellung_dienst, "anteile_pruefen", lambda *a, **k: None)
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-01-10", "vk_netto": 101})
    assert r.status_code == 422 and r.json()["code"] == "anteil_zu_hoch"
    assert client.get(f"{API}/bestellungen/{b['id']}").json()["anzahl_lieferungen"] == 0


def test_b02_lieferstatus_und_letzte_lieferung(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d)
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"status": "geliefert"})
    assert r.status_code == 409 and r.json()["code"] == "keine_lieferung"
    l1 = lieferung_anlegen(client, b["id"], lieferschein_nr="LS-1")
    det = client.get(f"{API}/bestellungen/{b['id']}").json()
    assert det["status"] == "offen" and det["lieferstatus"] == "teilgeliefert" and det["letzte_lieferung"] == "2027-01-10"
    l2 = lieferung_anlegen(client, b["id"], lieferschein_nr="LS-2", lieferdatum="2027-02-01", letzte_lieferung=True)
    det = client.get(f"{API}/bestellungen/{b['id']}").json()
    assert det["status"] == "geliefert" and det["lieferstatus"] == "geliefert" and det["letzte_lieferung"] == "2027-02-01"
    # Nachlieferung zu gelieferter Bestellung erlaubt, Status bleibt
    l3 = lieferung_anlegen(client, b["id"], lieferschein_nr="LS-3", lieferdatum="2027-03-01")
    assert client.get(f"{API}/bestellungen/{b['id']}").json()["status"] == "geliefert"
    # Löschen: die letzte Lieferung einer gelieferten Bestellung nicht
    assert client.delete(f"{API}/lieferungen/{l3['id']}").status_code == 204
    assert client.delete(f"{API}/lieferungen/{l2['id']}").status_code == 204
    r = client.delete(f"{API}/lieferungen/{l1['id']}")
    assert r.status_code == 409 and r.json()["code"] == "bestellung_geliefert"
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="bestellung_geliefert"):
        s.execute(text("DELETE FROM lieferung WHERE id = :l"), {"l": l1["id"]})
    # zurück auf offen, dann löschbar
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"status": "offen"})
    assert r.status_code == 200 and r.json()["lieferstatus"] == "teilgeliefert"
    assert client.delete(f"{API}/lieferungen/{l1['id']}").status_code == 204
    assert client.get(f"{API}/bestellungen/{b['id']}").json()["lieferstatus"] == "offen"
    assert client.get(f"{API}/lieferungen/{l1['id']}").status_code == 404
    # [T-06] das Protokoll behält die gelöschte Lieferung
    with neue_sitzung() as s:
        assert [e["aktion"] for e in eintraege(s, "lieferung", l1["id"])][0] == "DELETE"
    # Datenbank: Lieferung hält die Bestellung fest (ON DELETE RESTRICT)
    lieferung_anlegen(client, b["id"], lieferschein_nr="LS-9")
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="lieferung_bestellung_id_fkey"):
        s.execute(text("DELETE FROM bestellung WHERE id = :b"), {"b": b["id"]})


def test_b02_kunde_und_lieferant_nach_erster_lieferung_fest(client, testnutzer):
    d = grunddaten(client)
    anderer = firma_anlegen(client, "Anderer Lieferant Test AG", typen=["lieferant"])
    b = bestellung_anlegen(client, d)
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"lieferant_firma_id": anderer["id"]})
    assert r.status_code == 200 and r.json()["lieferant"]["id"] == anderer["id"]
    lieferung_anlegen(client, b["id"])
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"lieferant_firma_id": d["lieferant"]["id"]})
    assert r.status_code == 409 and r.json()["code"] == "bestellung_hat_lieferungen"
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"kunde_firma_id": anderer["id"]})
    assert r.status_code == 409 and r.json()["code"] == "bestellung_hat_lieferungen"
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="bestellung_hat_lieferungen"):
        s.execute(text("UPDATE bestellung SET lieferant_firma_id = :l WHERE id = :b"), {"l": d["lieferant"]["id"], "b": b["id"]})


def test_b02_lieferung_pruefungen(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d)
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2026-12-21"})
    assert r.status_code == 422 and r.json()["code"] == "lieferdatum_vor_bestellung"
    lieferung_anlegen(client, b["id"], lieferschein_nr="LS-4711", umfang="1. Teil: 40 Hallenstrahler")
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-01-11", "lieferschein_nr": " LS-4711 "})
    assert r.status_code == 409 and r.json()["code"] == "lieferschein_doppelt"
    with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="lieferung_lieferschein_uk"):
        s.execute(text("INSERT INTO lieferung (bestellung_id, lieferdatum, lieferschein_nr, garantie_monate) VALUES (:b, '2027-01-11', 'LS-4711', 0)"),
                  {"b": b["id"]})
    # gleiche Lieferscheinnummer bei einer anderen Bestellung ist erlaubt
    lieferung_anlegen(client, bestellung_anlegen(client, d)["id"], lieferschein_nr="LS-4711")
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-01-11", "garantie_bis": "2030-01-01"})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    r = client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={})
    assert r.status_code == 422
    # Bestelldatum nicht nach eine vorhandene Lieferung
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"bestelldatum": "2027-01-11"})
    assert r.status_code == 422 and r.json()["code"] == "lieferdatum_vor_bestellung"
    assert client.post(f"{API}/bestellungen/999999/lieferungen", json={"lieferdatum": "2027-01-11"}).status_code == 404


def test_b02_r02_sichtbar_ueber_kunde_verkaeufer_oder_projekt_einer_teillieferung(client, testnutzer):
    """Ohne firma.lesen_alle (13.10): sichtbar, wenn Kunde sichtbar, man Verkäufer ist oder das wirksame Projekt einer
    Lieferung sichtbar ist; sonst 404."""
    d = grunddaten(client)
    kunde3 = firma_anlegen(client, "Fremdkunde Test AG")
    betreut = firma_anlegen(client, "Planer von Innendienst Test", betreuer_id=benutzer_id("TID"))
    p3 = projekt_anlegen_api(client, "Halle mit Planer", firma_id=kunde3["id"])   # TVK verantwortlich
    r = client.put(f"{API}/projekte/{p3['id']}/beteiligte", json={"beteiligte": [
        {"firma_id": kunde3["id"], "rolle": "auftraggeber"}, {"firma_id": betreut["id"], "rolle": "planer"}]})
    assert r.status_code == 200, r.text
    b = bestellung_anlegen(client, d, kunde_firma_id=kunde3["id"], projekt_id=None, verkaeufer_id=benutzer_id("TGF"))
    eigene = bestellung_anlegen(client, d, kunde_firma_id=kunde3["id"], projekt_id=None, verkaeufer_id=benutzer_id("TID"))
    recht_entziehen(client, "TID", "firma.lesen_alle")
    als(client, "TID")
    assert client.get(f"{API}/firmen/{kunde3['id']}").status_code == 404          # Kunde nicht sichtbar
    assert client.get(f"{API}/bestellungen/{b['id']}").status_code == 404
    assert client.get(f"{API}/bestellungen/{b['id']}/lieferungen").status_code == 404
    assert client.get(f"{API}/bestellungen/{eigene['id']}").status_code == 200    # selbst Verkäufer
    assert [x["id"] for x in client.get(f"{API}/bestellungen").json()["eintraege"]] == [eigene["id"]]
    # Teillieferung an ein Projekt, das TID über die betreute Firma sieht
    als(client, "TVK")
    l = lieferung_anlegen(client, b["id"], projekt_id=p3["id"])
    als(client, "TID")
    assert client.get(f"{API}/bestellungen/{b['id']}").status_code == 200
    assert client.get(f"{API}/lieferungen/{l['id']}").status_code == 200
    assert client.get(f"{API}/bestellungen/{b['id']}").json()["kunde"]["id"] == kunde3["id"]

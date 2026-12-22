"""Bestellung aus einem angenommenen Angebot, Rechnungen und Dokumente zur Bestellung [A-01] [B-01] [P-10]
(Architektur 13.11, Vertrag „# Block B“). Nur synthetische Testdaten.
"""

import pytest

from tests.hilfen import API, als
from tests.hilfen_angebote import angebot_anlegen, als_versendet, gruppen_und_faktoren, positionen
from tests.hilfen_bestellungen import bestellung_anlegen, grunddaten, lieferant_anlegen, sql
from tests.hilfen import firma_anlegen

pytestmark = [pytest.mark.anforderung("B-01"), pytest.mark.anforderung("A-01")]


def _artikel(bezeichnung: str, lieferant_id: int) -> int:
    return sql("INSERT INTO artikel (bezeichnung, lieferant_firma_id) VALUES (:b, :l) RETURNING id", b=bezeichnung, l=lieferant_id)


def _angenommenes_angebot(client, d) -> dict:
    gruppen_und_faktoren(client)
    l2 = firma_anlegen(client, "Lieferant ohne Typ Test GmbH")
    a1, a2, a3 = _artikel("Hallenstrahler", d["lieferant"]["id"]), _artikel("Sensor", d["lieferant"]["id"]), _artikel("Kabel", l2["id"])
    a = angebot_anlegen(client, d["kunde"]["id"], projekt_id=d["projekt"]["id"])
    p = positionen(client, a["id"], [
        {"artikel_id": a1, "text": "Hallenstrahler", "menge": 2, "ek_einzel": 100, "produktgruppe": "leuchten"},
        {"artikel_id": a2, "text": "Sensor", "menge": 1, "ek_einzel": 50, "produktgruppe": "leuchten", "ist_optional": True},
        {"text": "Montagematerial", "menge": 1, "ek_einzel": 60, "produktgruppe": "zubehoer"},
        {"artikel_id": a3, "text": "Kabel", "menge": 3, "ek_einzel": 10, "produktgruppe": "leuchten"},
    ])
    return {"angebot": a, "positionen": p["positionen"], "l2": l2}


def _annehmen(client, angebot_id: int) -> None:
    als_versendet(angebot_id)
    r = client.patch(f"{API}/angebote/{angebot_id}", json={"status": "angenommen", "angenommen_name": "Maria Beispiel"})
    assert r.status_code == 200, r.text


def test_b01_a01_bestellvorschlag_und_bestellung_aus_angebot(client, testnutzer):
    d = grunddaten(client)
    x = _angenommenes_angebot(client, d)
    a = x["angebot"]
    als(client, "TVK")
    r = client.get(f"{API}/angebote/{a['id']}/bestellvorschlag")
    assert r.status_code == 409 and r.json()["code"] == "angebot_status"
    r = client.post(f"{API}/bestellungen", json={"aus_angebot": {"angebot_id": a["id"], "gruppe_lieferant_id": d["lieferant"]["id"]},
                                                 "lieferant_firma_id": d["lieferant"]["id"]})
    assert r.status_code == 409 and r.json()["code"] == "angebot_status"
    _annehmen(client, a["id"])
    v = client.get(f"{API}/angebote/{a['id']}/bestellvorschlag").json()
    assert v["vorschlag"] == {"kunde_firma_id": d["kunde"]["id"], "projekt_id": d["projekt"]["id"], "verkaeufer_id": v["vorschlag"]["verkaeufer_id"]}
    gruppen = {(g["lieferant"] or {}).get("id"): g for g in v["gruppen"]}
    g1 = gruppen[d["lieferant"]["id"]]
    assert (g1["vk_netto"], g1["ek_netto"], g1["anzahl_positionen"], g1["anzahl_ohne_ek"]) == (290.0, 200.0, 1, 0)
    assert g1["lieferant"]["ist_lieferant"] is True and [o["text"] for o in g1["optionen"]] == ["Sensor"]
    assert g1["optionen"][0]["vk_gesamt"] == 72.5 and g1["optionen"][0]["ek_gesamt"] == 50.0
    assert gruppen[x["l2"]["id"]]["lieferant"]["ist_lieferant"] is False and gruppen[x["l2"]["id"]]["vk_netto"] == 43.5
    assert gruppen[None]["lieferant"] is None and gruppen[None]["vk_netto"] == 90.0
    assert v["bestehende_bestellungen"] == []
    # Anlegen mit Option: Vorschläge Kunde, Projekt, Verkäufer, VK, EK
    option = g1["optionen"][0]["position_id"]
    r = client.post(f"{API}/bestellungen", json={"aus_angebot": {"angebot_id": a["id"], "gruppe_lieferant_id": d["lieferant"]["id"],
                                                                  "optionen": [option]}, "lieferant_firma_id": d["lieferant"]["id"]})
    assert r.status_code == 201, r.text
    b = r.json()
    assert (b["vk_netto"], b["ek_netto"]) == (362.5, 250.0)
    assert b["kunde"]["id"] == d["kunde"]["id"] and b["projekt"]["id"] == d["projekt"]["id"] and b["verkaeufer"]["kuerzel"] == "TVK"
    assert b["angebot"]["id"] == a["id"] and b["angebot"]["nummer"] == a["nummer"]
    # zweite Bestellung gleicher Lieferant: 409, mit trotzdem 201
    body = {"aus_angebot": {"angebot_id": a["id"], "gruppe_lieferant_id": d["lieferant"]["id"]}, "lieferant_firma_id": d["lieferant"]["id"]}
    r = client.post(f"{API}/bestellungen", json=body)
    assert r.status_code == 409 and r.json()["code"] == "bestellung_vorhanden" and r.json()["details"] == {"bestellung_id": b["id"], "nummer": b["nummer"]}
    r = client.post(f"{API}/bestellungen", json={**body, "trotzdem": True})
    assert r.status_code == 201 and r.json()["vk_netto"] == 290.0
    # fremde Option, abweichender Lieferant, Gruppe ohne Lieferant mit frei gewähltem Lieferanten
    r = client.post(f"{API}/bestellungen", json={**body, "aus_angebot": {**body["aus_angebot"], "optionen": [999999]}, "trotzdem": True})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    anderer = lieferant_anlegen(client, "Freier Lieferant Test AG")
    r = client.post(f"{API}/bestellungen", json={**body, "lieferant_firma_id": anderer["id"], "trotzdem": True})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    als(client, "TVK")
    r = client.post(f"{API}/bestellungen", json={"aus_angebot": {"angebot_id": a["id"], "gruppe_lieferant_id": None},
                                                 "lieferant_firma_id": anderer["id"]})
    assert r.status_code == 201 and r.json()["vk_netto"] == 90.0 and r.json()["ek_netto"] == 60.0
    # Gruppe mit Firma ohne Typ lieferant -> 422 kein_lieferant
    r = client.post(f"{API}/bestellungen", json={"aus_angebot": {"angebot_id": a["id"], "gruppe_lieferant_id": x["l2"]["id"]},
                                                 "lieferant_firma_id": x["l2"]["id"]})
    assert r.status_code == 422 and r.json()["code"] == "kein_lieferant"
    # Angebotsseite und Vorschlag zeigen die Bestellungen; das Angebot selbst ändert sich nicht
    ang = client.get(f"{API}/angebote/{a['id']}").json()
    assert len(ang["bestellungen"]) == 3 and ang["status"] == "angenommen"
    assert set(ang["bestellungen"][0]) == {"id", "nummer", "lieferant", "lieferstatus"}
    assert len(client.get(f"{API}/angebote/{a['id']}/bestellvorschlag").json()["bestehende_bestellungen"]) == 3


def test_b01_a01_angebot_verknuepfen_und_r02_ek_aus_angebot(client, testnutzer):
    d = grunddaten(client)
    x = _angenommenes_angebot(client, d)
    a = x["angebot"]
    _annehmen(client, a["id"])
    fremd = firma_anlegen(client, "Fremd Kunde Angebot Test")
    als(client, "TVK")
    # Verknüpfung ohne aus_angebot: Kunde muss passen
    r = client.post(f"{API}/bestellungen", json={"kunde_firma_id": fremd["id"], "lieferant_firma_id": d["lieferant"]["id"], "vk_netto": 1,
                                                 "angebot_id": a["id"]})
    assert r.status_code == 422 and r.json()["code"] == "angebot_passt_nicht"
    b = bestellung_anlegen(client, d, angebot_id=a["id"])
    assert b["angebot"]["id"] == a["id"]
    r = client.post(f"{API}/bestellungen", json={"aus_angebot": {"angebot_id": a["id"]}, "angebot_id": a["id"] + 1,
                                                 "lieferant_firma_id": d["lieferant"]["id"]})
    assert r.status_code == 422
    # [R-02] ohne preise.ek_sehen: Vorschlag ohne EK, Bestellung speichert den EK trotzdem unsichtbar
    from tests.hilfen import recht_entziehen
    from tests.hilfen_bestellungen import ek_schluessel

    recht_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    v = client.get(f"{API}/angebote/{a['id']}/bestellvorschlag").json()
    assert ek_schluessel(v) == []
    r = client.post(f"{API}/bestellungen", json={"aus_angebot": {"angebot_id": a["id"], "gruppe_lieferant_id": None},
                                                 "lieferant_firma_id": d["lieferant"]["id"], "trotzdem": True})
    assert r.status_code == 201 and ek_schluessel(r.json()) == []
    assert sql("SELECT ek_netto FROM bestellung WHERE id = :b", b=r.json()["id"]) == 60


@pytest.mark.anforderung("P-10")
def test_p10_b01_rechnung_mit_bestellung(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d)
    als(client, "TGF")
    basis = {"nummer": "RE-1", "rechnungsdatum": "2027-01-15", "betrag_netto": 18450}
    r = client.post(f"{API}/rechnungen", json={**basis, "art": "ausgang", "firma_id": d["lieferant"]["id"], "bestellung_id": b["id"]})
    assert r.status_code == 422 and r.json()["code"] == "bestellung_passt_nicht"
    r = client.post(f"{API}/rechnungen", json={**basis, "art": "ausgang", "firma_id": d["kunde"]["id"], "bestellung_id": 999999})
    assert r.status_code == 422 and r.json()["code"] == "bestellung_unbekannt"
    r = client.post(f"{API}/rechnungen", json={**basis, "art": "ausgang", "firma_id": d["kunde"]["id"], "bestellung_id": b["id"]})
    assert r.status_code == 201, r.text
    assert r.json()["projekt"]["id"] == d["projekt"]["id"] and r.json()["bestellung"] == {"id": b["id"], "nummer": b["nummer"]}
    r = client.post(f"{API}/rechnungen", json={**basis, "nummer": "LR-1", "art": "eingang", "firma_id": d["lieferant"]["id"],
                                               "bestellung_id": b["id"], "projekt_id": None, "betrag_netto": 12900})
    assert r.status_code == 201 and r.json()["projekt"] is None   # eigene Angabe (kein Projekt) bleibt
    assert client.get(f"{API}/rechnungen", params={"bestellung_id": b["id"]}).json()["gesamt"] == 2
    det = client.get(f"{API}/bestellungen/{b['id']}").json()
    assert sorted(x["art"] for x in det["rechnungen"]) == ["ausgang", "eingang"]
    from tests.hilfen import recht_entziehen

    recht_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    assert [x["art"] for x in client.get(f"{API}/bestellungen/{b['id']}").json()["rechnungen"]] == ["ausgang"]


def test_b01_dokument_zur_bestellung(client, testnutzer):
    d = grunddaten(client)
    b = bestellung_anlegen(client, d)
    datei = {"datei": ("auftrag.pdf", b"%PDF-1.4 test", "application/pdf")}
    r = client.post(f"{API}/dokumente", data={"bestellung_id": str(b["id"])}, files=datei)
    assert r.status_code == 201, r.text
    assert r.json()["bestellung_id"] == b["id"] and r.json()["firma_id"] is None
    r = client.post(f"{API}/dokumente", data={"bestellung_id": str(b["id"]), "firma_id": str(d["kunde"]["id"])}, files=datei)
    assert r.status_code == 422
    assert client.get(f"{API}/dokumente", params={"bestellung_id": b["id"]}).json()["gesamt"] == 1
    assert client.get(f"{API}/bestellungen/{b['id']}").json()["dokumente"] == 1
    als(client, "TEA")   # ohne bestellung.bearbeiten
    r = client.post(f"{API}/dokumente", data={"bestellung_id": str(b["id"])}, files={"datei": ("x.txt", b"x", "text/plain")})
    assert r.status_code == 403
    assert client.post(f"{API}/dokumente", data={"bestellung_id": "999999"}, files={"datei": ("x.txt", b"x", "text/plain")}).status_code == 403

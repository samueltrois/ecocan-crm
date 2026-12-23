"""Rechnungen und Nachkalkulation [P-10] [P-11] [R-02].

Kundenrechnungen minus Lieferantenrechnungen = Materialmarge, Aufteilung je Verkäufer/Partner
(v_nachkalkulation_verkaeufer, Rückfall auf den Verantwortlichen). Vertrag: API-VERTRAG.md „Block P, Scheibe B“.
"""

import pytest

from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen

pytestmark = pytest.mark.anforderung("P-10")


@pytest.fixture
def daten(client, testnutzer):
    kunde = firma_anlegen(client, "Nachkalk Kunde GmbH")
    lieferant = firma_anlegen(client, "Nachkalk Leuchten AG")
    projekt = projekt_anlegen_api(client, "Nachkalk Halle", firma_id=kunde["id"])
    return {"kunde": kunde["id"], "lieferant": lieferant["id"], "projekt": projekt["id"]}


def _rechnung(client, art, firma_id, nummer, betrag, projekt_id=None, datum="2026-12-01"):
    return client.post(
        f"{API}/rechnungen",
        json={"art": art, "nummer": nummer, "firma_id": firma_id, "projekt_id": projekt_id, "rechnungsdatum": datum, "betrag_netto": betrag},
    )


def test_p10_materialmarge_kunde_minus_lieferant_mit_gutschrift_100_prozent_beim_verantwortlichen(client, daten):
    als(client, "TID")
    r = _rechnung(client, "ausgang", daten["kunde"], "AR-1", 20000, daten["projekt"])
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["art"] == "ausgang" and a["betrag_netto"] == 20000.0 and a["quelle"] == "manuell" and a["geschaeftsjahr"] == 2026
    assert a["projekt"]["id"] == daten["projekt"] and a["firma"]["name"] == "Nachkalk Kunde GmbH" and a["ist_gutschrift"] is False
    assert _rechnung(client, "eingang", daten["lieferant"], "LR-77", 12000, daten["projekt"]).status_code == 201
    assert _rechnung(client, "eingang", daten["lieferant"], "LR-78", 2500.5, daten["projekt"]).status_code == 201
    g = _rechnung(client, "eingang", daten["lieferant"], "GS-1", -500.5, daten["projekt"])  # Gutschrift
    assert g.status_code == 201 and g.json()["ist_gutschrift"] is True
    _rechnung(client, "ausgang", daten["kunde"], "AR-ohne-Projekt", 999)
    r = client.get(f"{API}/projekte/{daten['projekt']}/nachkalkulation")
    assert r.status_code == 200, r.text
    n = r.json()
    assert n["kundenrechnungen"] == 20000.0 and n["lieferantenrechnungen"] == 14000.0 and n["materialmarge"] == 6000.0
    assert n["ek_sichtbar"] is True and len(n["rechnungen"]) == 4
    assert n["aufteilung"] == [
        {"benutzer": {"id": benutzer_id("TVK"), "kuerzel": "TVK", "name": "Viktor Probst"}, "partner_firma": None,
         "anteil_pct": 100.0, "materialmarge_anteil": 6000.0, "zuordnung": "verantwortlich"}
    ]


@pytest.mark.anforderung("P-11")
def test_p10_p11_aufteilung_nach_provision(client, daten):
    als(client, "TID")
    _rechnung(client, "ausgang", daten["kunde"], "AR-2", 10000, daten["projekt"])
    _rechnung(client, "eingang", daten["lieferant"], "LR-2", 4000, daten["projekt"])
    als(client, "TGF")
    r = client.put(
        f"{API}/projekte/{daten['projekt']}/provisionen",
        json={"provisionen": [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 60}, {"partner_firma_id": daten["kunde"], "anteil_pct": 40}]},
    )
    assert r.status_code == 200, r.text
    n = client.get(f"{API}/projekte/{daten['projekt']}/nachkalkulation").json()
    aufteilung = sorted(n["aufteilung"], key=lambda z: -z["anteil_pct"])
    assert [(z["anteil_pct"], z["materialmarge_anteil"], z["zuordnung"]) for z in aufteilung] == [(60.0, 3600.0, "provision"), (40.0, 2400.0, "provision")]
    assert aufteilung[1]["partner_firma"]["id"] == daten["kunde"] and aufteilung[0]["benutzer"]["kuerzel"] == "TVK"


def test_p10_rechnung_doppelt_409_und_gleiche_nummer_anderer_art_erlaubt(client, daten):
    als(client, "TID")
    erste = _rechnung(client, "ausgang", daten["kunde"], "R-100", 100, daten["projekt"]).json()
    r = _rechnung(client, "ausgang", daten["kunde"], "R-100", 200)
    assert r.status_code == 409 and r.json()["code"] == "rechnung_doppelt" and r.json()["details"]["rechnung_id"] == erste["id"]
    assert _rechnung(client, "eingang", daten["kunde"], "R-100", 100).status_code == 201
    assert _rechnung(client, "ausgang", daten["lieferant"], "R-100", 100).status_code == 201
    # PATCH auf eine vorhandene Nummer -> 409
    zweite = _rechnung(client, "ausgang", daten["kunde"], "R-101", 100).json()
    r = client.patch(f"{API}/rechnungen/{zweite['id']}", json={"nummer": "R-100"})
    assert r.status_code == 409 and r.json()["code"] == "rechnung_doppelt"


def test_p10_validierung_und_aendern_loeschen(client, daten):
    als(client, "TID")
    assert _rechnung(client, "ausgang", daten["kunde"], "R-0", 0).json()["code"] == "validierung"
    assert _rechnung(client, "ausgang", 999999, "R-1", 10).json()["code"] == "firma_unbekannt"
    assert _rechnung(client, "ausgang", daten["kunde"], "R-1", 10, projekt_id=999999).json()["code"] == "projekt_unbekannt"
    assert _rechnung(client, "sonstig", daten["kunde"], "R-1", 10).status_code == 422
    r = client.post(f"{API}/rechnungen", json={"art": "ausgang", "nummer": "R-1", "firma_id": daten["kunde"], "rechnungsdatum": "2026-12-01", "betrag_netto": 1, "quelle": "lexware"})
    assert r.status_code == 422
    rid = _rechnung(client, "ausgang", daten["kunde"], "R-2", 10).json()["id"]
    r = client.patch(f"{API}/rechnungen/{rid}", json={"betrag_netto": 15.25, "projekt_id": daten["projekt"], "rechnungsdatum": "2027-07-01"})
    assert r.status_code == 200 and r.json()["betrag_netto"] == 15.25 and r.json()["geschaeftsjahr"] == 2027
    assert client.patch(f"{API}/rechnungen/{rid}", json={"art": "eingang"}).status_code == 422
    assert client.patch(f"{API}/rechnungen/{rid}", json={"betrag_netto": 0}).json()["code"] == "validierung"
    lst = client.get(f"{API}/rechnungen", params={"projekt_id": daten["projekt"]}).json()
    assert lst["gesamt"] == 1 and lst["eintraege"][0]["id"] == rid
    assert client.get(f"{API}/rechnungen", params={"gj": 2027}).json()["gesamt"] == 1
    assert client.delete(f"{API}/rechnungen/{rid}").status_code == 204
    assert client.get(f"{API}/rechnungen/{rid}").status_code == 404


@pytest.mark.anforderung("R-01")
def test_p10_recht_rechnung_bearbeiten(client, daten):
    als(client, "TVK")  # Verkauf: kein rechnung.bearbeiten (Startwert 11.9)
    r = _rechnung(client, "ausgang", daten["kunde"], "R-V", 10, daten["projekt"])
    assert r.status_code == 403 and r.json()["details"]["recht"] == "rechnung.bearbeiten"
    als(client, "TGF")
    rid = _rechnung(client, "ausgang", daten["kunde"], "R-G", 10, daten["projekt"]).json()["id"]
    als(client, "TVK")
    assert client.get(f"{API}/rechnungen/{rid}").status_code == 200  # lesen darf, wer sie sieht
    assert client.patch(f"{API}/rechnungen/{rid}", json={"betrag_netto": 11}).status_code == 403
    assert client.delete(f"{API}/rechnungen/{rid}").status_code == 403


@pytest.mark.anforderung("R-02")
def test_p10_r02_ohne_ek_keine_lieferantenrechnungen_und_keine_marge(client, daten):
    als(client, "TID")
    _rechnung(client, "ausgang", daten["kunde"], "AR-9", 10000, daten["projekt"])
    lr = _rechnung(client, "eingang", daten["lieferant"], "LR-9", 7000, daten["projekt"]).json()
    recht_entziehen(client, "TID", "preise.ek_sehen")
    als(client, "TID")
    r = _rechnung(client, "eingang", daten["lieferant"], "LR-10", 1)
    assert r.status_code == 403 and r.json()["details"]["recht"] == "preise.ek_sehen"
    assert client.get(f"{API}/rechnungen/{lr['id']}").status_code == 404
    assert client.patch(f"{API}/rechnungen/{lr['id']}", json={"betrag_netto": 1}).status_code == 404
    lst = client.get(f"{API}/rechnungen").json()
    assert {x["art"] for x in lst["eintraege"]} == {"ausgang"} and lst["gesamt"] == 1
    assert client.get(f"{API}/rechnungen", params={"art": "eingang"}).json()["gesamt"] == 0
    n = client.get(f"{API}/projekte/{daten['projekt']}/nachkalkulation").json()
    assert n["ek_sichtbar"] is False and n["kundenrechnungen"] == 10000.0
    assert "lieferantenrechnungen" not in n and "materialmarge" not in n  # [R-02] §14.13 E1: Schlüssel fehlen ganz
    assert all("materialmarge_anteil" not in z for z in n["aufteilung"]) and n["aufteilung"][0]["anteil_pct"] == 100.0
    assert [x["art"] for x in n["rechnungen"]] == ["ausgang"]
    # alle übrigen Schlüssel bleiben (exclude_unset betrifft nur die drei EK-Felder)
    assert set(n["rechnungen"][0]) == set(client.get(f"{API}/rechnungen/{n['rechnungen'][0]['id']}").json())
    assert set(n) == {"projekt_id", "nummer", "kundenrechnungen", "ek_sichtbar", "aufteilung", "rechnungen"}
    assert set(n["aufteilung"][0]) == {"benutzer", "partner_firma", "anteil_pct", "zuordnung"}
    assert "7000" not in str(n)


@pytest.mark.anforderung("R-02")
def test_p10_r02_ohne_lesen_alle_nur_sichtbare_rechnungen(client, daten):
    fremd = firma_anlegen(client, "Nachkalk Fremd KG")
    als(client, "TID")
    _rechnung(client, "ausgang", fremd["id"], "F-1", 10)
    eigen = _rechnung(client, "ausgang", daten["kunde"], "E-1", 10, daten["projekt"]).json()
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert [x["id"] for x in client.get(f"{API}/rechnungen").json()["eintraege"]] == [eigen["id"]]
    pid_fremd = projekt_anlegen_api(client, "Nachkalk fremdes Projekt", kuerzel="TID", verantwortlich_kuerzel="TID")["id"]
    als(client, "TVK")
    assert client.get(f"{API}/projekte/{pid_fremd}/nachkalkulation").status_code == 404

"""Ausschreibungen mit Abgabefrist und Erinnerung [P-12] [R-01] [R-02].

Vertrag: API-VERTRAG.md „Block P, Scheibe B“; Worker-Job „fristen“ (docs/architektur.md §7).
"""

from datetime import date

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.worker.jobs import fristen_erinnern
from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen

pytestmark = pytest.mark.anforderung("P-12")

FRIST = "2027-01-20T12:00:00+01:00"


def _erinnerungen() -> list[dict]:
    with neue_sitzung() as s:
        return [
            dict(z._mapping)
            for z in s.execute(text("SELECT benutzer_id, bezug_tabelle, bezug_id, schluessel, titel FROM benachrichtigung WHERE art = 'ausschreibung_frist' ORDER BY id"))
        ]


def _anlegen(client, projekt_id, **weitere):
    daten = {"projekt_id": projekt_id, "bezeichnung": "LV Beleuchtung Halle 3", "abgabefrist": FRIST}
    daten.update(weitere)
    return client.post(f"{API}/ausschreibungen", json=daten)


def test_p12_anlegen_lesen_aendern_abgeben(client, testnutzer):
    f = firma_anlegen(client, "Ausschreibende Gemeinde")
    p = projekt_anlegen_api(client, "Ausschreibung Projekt")
    r = _anlegen(client, p["id"], ausschreibende_firma_id=f["id"])
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["erinnerung_tage_vorher"] == [7, 2] and a["status"] == "offen" and a["abgegeben_am"] is None
    assert a["projekt"]["id"] == p["id"] and a["ausschreibende_firma"]["name"] == "Ausschreibende Gemeinde"
    assert isinstance(a["tage_bis_frist"], int)
    r = client.patch(f"{API}/ausschreibungen/{a['id']}", json={"erinnerung_tage_vorher": [14, 3, 0], "notiz": "Bieterfragen bis 10.1."})
    assert r.status_code == 200 and r.json()["erinnerung_tage_vorher"] == [14, 3, 0]
    r = client.patch(f"{API}/ausschreibungen/{a['id']}", json={"abgegeben_am": "2027-01-19T10:00:00+01:00"})
    assert r.status_code == 200 and r.json()["status"] == "abgegeben"
    lst = client.get(f"{API}/ausschreibungen", params={"projekt_id": p["id"]}).json()
    assert lst["gesamt"] == 1
    assert client.get(f"{API}/ausschreibungen", params={"offen": True}).json()["gesamt"] == 0
    assert client.get(f"{API}/ausschreibungen/{a['id']}").json()["notiz"] == "Bieterfragen bis 10.1."


def test_p12_validierung(client, testnutzer):
    p = projekt_anlegen_api(client, "Ausschreibung Validierung")
    assert _anlegen(client, 999999).json()["code"] == "projekt_unbekannt"
    assert _anlegen(client, p["id"], ausschreibende_firma_id=999999).json()["code"] == "firma_unbekannt"
    assert _anlegen(client, p["id"], erinnerung_tage_vorher=[-1]).status_code == 422
    assert _anlegen(client, p["id"], erinnerung_tage_vorher=[3, 3]).json()["code"] == "validierung"
    assert _anlegen(client, p["id"], bezeichnung="").status_code == 422
    a = _anlegen(client, p["id"]).json()
    assert client.patch(f"{API}/ausschreibungen/{a['id']}", json={"projekt_id": p["id"]}).status_code == 422
    assert client.patch(f"{API}/ausschreibungen/{a['id']}", json={"abgabefrist": None}).json()["code"] == "validierung"


@pytest.mark.anforderung("R-01")
def test_p12_rechte_und_sichtbarkeit(client, testnutzer):
    p = projekt_anlegen_api(client, "Ausschreibung Rechte", kuerzel="TID", verantwortlich_kuerzel="TID")
    a = _anlegen(client, p["id"]).json()
    als(client, "TEA")  # externe Akquise ohne projekt.bearbeiten
    assert _anlegen(client, p["id"]).status_code == 403
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.get(f"{API}/ausschreibungen/{a['id']}").status_code == 404
    assert client.get(f"{API}/ausschreibungen").json()["gesamt"] == 0
    assert _anlegen(client, p["id"]).json()["code"] == "projekt_unbekannt"


def test_p12_erinnerung_je_vorlauf_idempotent_nicht_nach_abgabe(client, testnutzer):
    p = projekt_anlegen_api(client, "Ausschreibung Erinnerung")
    a = _anlegen(client, p["id"]).json()  # Frist 20.1.2027, Erinnerung 7 und 2 Tage vorher
    assert fristen_erinnern(date(2027, 1, 12)) == {"ausschreibungen": 0}  # 8 Tage vorher
    assert fristen_erinnern(date(2027, 1, 13)) == {"ausschreibungen": 1}  # 7 Tage vorher
    assert fristen_erinnern(date(2027, 1, 13)) == {"ausschreibungen": 0}  # zweimal -> keine Dublette
    fristen_erinnern(date(2027, 1, 15))  # 5 Tage: Stufe 7 schon erinnert
    assert len(_erinnerungen()) == 1
    fristen_erinnern(date(2027, 1, 18))  # 2 Tage vorher
    e = _erinnerungen()
    assert len(e) == 2 and {x["benutzer_id"] for x in e} == {benutzer_id("TVK")}
    assert e[0]["schluessel"] == f"ausschreibung:{a['id']}:2027-01-20:7:{benutzer_id('TVK')}"
    assert e[1]["schluessel"] == f"ausschreibung:{a['id']}:2027-01-20:2:{benutzer_id('TVK')}"
    assert all(x["bezug_tabelle"] == "ausschreibung" and x["bezug_id"] == a["id"] for x in e)
    fristen_erinnern(date(2027, 1, 21))  # nach der Frist keine weitere
    assert len(_erinnerungen()) == 2
    # verschobene Frist -> neue Erinnerung; nach Abgabe keine mehr
    als(client, "TVK")
    client.patch(f"{API}/ausschreibungen/{a['id']}", json={"abgabefrist": "2027-02-10T12:00:00+01:00"})
    fristen_erinnern(date(2027, 2, 3))
    assert len(_erinnerungen()) == 3
    client.patch(f"{API}/ausschreibungen/{a['id']}", json={"abgegeben_am": "2027-02-04T09:00:00+01:00"})
    fristen_erinnern(date(2027, 2, 8))
    assert len(_erinnerungen()) == 3


def test_p12_ausgefallener_lauf_nur_die_kleinste_stufe(client, testnutzer):
    p = projekt_anlegen_api(client, "Ausschreibung Nachholen")
    _anlegen(client, p["id"])
    fristen_erinnern(date(2027, 1, 19))  # 1 Tag vorher, Stufen 7 und 2 erreicht -> nur 2
    e = _erinnerungen()
    assert len(e) == 1 and ":2027-01-20:2:" in e[0]["schluessel"]

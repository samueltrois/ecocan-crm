"""Artikelstamm ohne Doppeleinträge [A-04] [A-06] [R-01] [R-02] [T-06] (Architektur 12.9).

Nur synthetische Testdaten.
"""

from decimal import Decimal

import pytest

from tests.hilfen import API, als, firma_anlegen, recht_entziehen
from tests.hilfen_angebote import gruppen_und_faktoren, sql

pytestmark = pytest.mark.anforderung("A-04")


def _neu(client, **daten):
    return client.post(f"{API}/artikel", json=daten)


def test_a04_nummer_ohne_gross_kleinschreibung_ist_derselbe_artikel(client, testnutzer):
    lieferant = firma_anlegen(client, "Licht Lieferant GmbH")
    gruppen_und_faktoren(client)
    als(client, "TVK")
    r = _neu(client, lieferant_firma_id=lieferant["id"], artikelnummer="  P6060-40 ", bezeichnung="LED-Panel 60x60",
             produktgruppe="leuchten", ek_listenpreis=84.5)
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["artikelnummer"] == "P6060-40" and a["lieferant"] == {"id": lieferant["id"], "name": "Licht Lieferant GmbH"}
    assert a["produktgruppe"]["code"] == "leuchten" and a["ek_listenpreis"] == 84.5 and a["einheit"] == "Stk"
    r = _neu(client, lieferant_firma_id=lieferant["id"], artikelnummer="p6060-40", bezeichnung="ganz anders")
    assert r.status_code == 409 and r.json()["code"] == "artikel_doppelt" and r.json()["details"]["artikel_id"] == a["id"]
    # gleiche Nummer ohne Lieferant bzw. bei anderem Lieferanten ist ein anderer Artikel
    assert _neu(client, artikelnummer="P6060-40", bezeichnung="x").status_code == 201
    assert _neu(client, artikelnummer="p6060-40", bezeichnung="y").json()["code"] == "artikel_doppelt"
    # leere Nummer wird null
    r = _neu(client, artikelnummer="   ", bezeichnung="Ohne Nummer")
    assert r.status_code == 201 and r.json()["artikelnummer"] is None


def test_a04_ohne_nummer_gleiche_bezeichnung_doppelt_aehnliche_nur_bestaetigt(client, testnutzer):
    lieferant = firma_anlegen(client, "Kabel Lieferant GmbH")
    als(client, "TVK")
    a = _neu(client, lieferant_firma_id=lieferant["id"], bezeichnung="Kabelkanal weiß 2 m").json()
    r = _neu(client, lieferant_firma_id=lieferant["id"], bezeichnung="  KABELKANAL WEISS 2 M".replace("SS", "ß").lower() + " ")
    assert r.status_code == 409 and r.json()["code"] == "artikel_doppelt" and r.json()["details"]["artikel_id"] == a["id"]
    r = _neu(client, lieferant_firma_id=lieferant["id"], bezeichnung="Kabelkanal weiß 3 m")
    assert r.status_code == 409 and r.json()["code"] == "aehnliche_artikel"
    assert r.json()["details"]["treffer"][0]["id"] == a["id"] and r.json()["details"]["treffer"][0]["aehnlichkeit"] >= 0.6
    r = _neu(client, lieferant_firma_id=lieferant["id"], bezeichnung="Kabelkanal weiß 3 m", aehnliche_bestaetigt=True)
    assert r.status_code == 201
    # anderer Lieferant: keine Kandidaten
    assert _neu(client, bezeichnung="Kabelkanal weiß 2 m").status_code == 201
    # die Datenbank sichert zusätzlich (Teilindex artikel_ohne_nummer_uk)
    with pytest.raises(Exception, match="artikel_ohne_nummer_uk"):
        sql("INSERT INTO artikel (lieferant_firma_id, bezeichnung) VALUES (:l, 'kabelkanal weiß 2 m ')", l=lieferant["id"])


@pytest.mark.anforderung("R-02")
def test_a04_r02_ek_listenpreis_nur_mit_ek_recht(client, testnutzer):
    als(client, "TVK")
    a = _neu(client, bezeichnung="Treiber 700 mA", ek_listenpreis=12.3456).json()
    recht_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    liste = client.get(f"{API}/artikel", params={"suche": "treiber"}).json()
    assert liste["gesamt"] == 1 and "ek_listenpreis" not in liste["eintraege"][0]
    r = _neu(client, bezeichnung="Treiber 350 mA", ek_listenpreis=5, aehnliche_bestaetigt=True)
    assert r.status_code == 403 and r.json()["code"] == "ek_recht_noetig"
    r = client.patch(f"{API}/artikel/{a['id']}", json={"ek_listenpreis": None})
    assert r.status_code == 403 and r.json()["code"] == "ek_recht_noetig"
    r = client.patch(f"{API}/artikel/{a['id']}", json={"hersteller": "Beispiel AG"})
    assert r.status_code == 200 and "ek_listenpreis" not in r.json() and r.json()["hersteller"] == "Beispiel AG"
    assert sql("SELECT ek_listenpreis FROM artikel WHERE id = :i", i=a["id"]) == Decimal("12.3456")   # unverändert


@pytest.mark.anforderung("R-02")
def test_a04_r02_artikel_nicht_sichtbarer_lieferanten_fehlen(client, testnutzer):
    lieferant = firma_anlegen(client, "Geheim Lieferant GmbH")
    als(client, "TID")
    a = _neu(client, lieferant_firma_id=lieferant["id"], artikelnummer="G-1", bezeichnung="Geheimleuchte").json()
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.get(f"{API}/artikel").json()["gesamt"] == 0
    assert client.patch(f"{API}/artikel/{a['id']}", json={"aktiv": False}).status_code == 404
    assert _neu(client, lieferant_firma_id=lieferant["id"], bezeichnung="x").status_code == 404


@pytest.mark.anforderung("R-01")
def test_a04_r01_nur_mit_angebot_bearbeiten(client, testnutzer):
    als(client, "TEA")
    assert client.get(f"{API}/artikel").status_code == 403
    assert _neu(client, bezeichnung="x").status_code == 403


def test_a04_patch_filter_und_dublette_beim_aendern(client, testnutzer):
    gruppen_und_faktoren(client)
    als(client, "TVK")
    a = _neu(client, artikelnummer="A-1", bezeichnung="Strahler", produktgruppe="leuchten").json()
    b = _neu(client, artikelnummer="B-1", bezeichnung="Sensor", produktgruppe="lichtsteuerung").json()
    r = client.patch(f"{API}/artikel/{b['id']}", json={"artikelnummer": "a-1"})
    assert r.status_code == 409 and r.json()["code"] == "artikel_doppelt" and r.json()["details"]["artikel_id"] == a["id"]
    r = client.patch(f"{API}/artikel/{b['id']}", json={"aktiv": False, "produktgruppe": "zubehoer"})
    assert r.status_code == 200 and r.json()["aktiv"] is False and r.json()["produktgruppe"]["code"] == "zubehoer"
    assert [x["id"] for x in client.get(f"{API}/artikel", params={"aktiv": True}).json()["eintraege"]] == [a["id"]]
    assert [x["id"] for x in client.get(f"{API}/artikel", params={"produktgruppe": "zubehoer"}).json()["eintraege"]] == [b["id"]]
    assert client.get(f"{API}/artikel", params={"suche": "a-1"}).json()["gesamt"] == 1
    r = client.patch(f"{API}/artikel/{a['id']}", json={"produktgruppe": "gibtsnicht"})
    assert r.status_code == 422 and r.json()["code"] == "produktgruppe_unbekannt"


@pytest.mark.anforderung("T-06")
def test_a04_t06_artikel_aenderung_im_protokoll(client, testnutzer):
    als(client, "TVK")
    a = _neu(client, bezeichnung="Protokollleuchte").json()
    client.patch(f"{API}/artikel/{a['id']}", json={"hersteller": "Neu AG"})
    assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'artikel' AND datensatz_id = :i AND kanal = 'web'",
               i=str(a["id"])) == 2

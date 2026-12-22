"""Beteiligte mit Rollen, Rechnungsempfänger, Projekte je Firma [P-01] [P-02] [P-04] [R-02]. Nur synthetische Daten."""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, firma_anlegen, projekt_anlegen_api, recht_entziehen


def beteiligte(client, projekt_id: int, liste: list[dict]):
    return client.put(f"{API}/projekte/{projekt_id}/beteiligte", json={"beteiligte": liste})


def person_bei(client, firma_id: int, nachname: str) -> int:
    r = client.post(f"{API}/personen", json={"vorname": "Test", "nachname": nachname, "beschaeftigung": {"firma_id": firma_id}})
    assert r.status_code == 201, r.text
    return r.json()["beschaeftigungen"][0]["id"]


@pytest.mark.anforderung("P-01")
@pytest.mark.anforderung("P-04")
def test_p01_p04_beteiligte_mit_rollen_und_rechnungsempfaenger(client, testnutzer):
    kunde = firma_anlegen(client, "Bauherr Test GmbH")
    planer = firma_anlegen(client, "Planbüro Test")
    elektro = firma_anlegen(client, "Elektro Test GmbH")
    p = projekt_anlegen_api(client, "Beteiligtenprojekt", vertriebsweg="elektriker")
    ap = person_bei(client, kunde["id"], "Bauleiter")
    r = beteiligte(
        client,
        p["id"],
        [
            {"firma_id": elektro["id"], "rolle": "elektriker", "ist_rechnungsempfaenger": True},
            {"firma_id": kunde["id"], "rolle": "auftraggeber", "ansprechpartner_id": ap, "notiz": " Hauptkunde "},
            {"firma_id": planer["id"], "rolle": "planer"},
            {"firma_id": planer["id"], "rolle": "architekt"},  # eine Firma, zwei Rollen
        ],
    )
    assert r.status_code == 200, r.text
    b = r.json()
    assert [(x["firma"]["name"], x["rolle"]["code"]) for x in b["beteiligte"]] == [
        ("Bauherr Test GmbH", "auftraggeber"),
        ("Planbüro Test", "architekt"),
        ("Planbüro Test", "planer"),
        ("Elektro Test GmbH", "elektriker"),
    ]
    assert b["beteiligte"][0]["ansprechpartner"]["id"] == ap and b["beteiligte"][0]["notiz"] == "Hauptkunde"
    assert b["rechnungsempfaenger"] == {"id": elektro["id"], "name": "Elektro Test GmbH"}
    assert b["vertriebsweg"]["code"] == "elektriker"
    # Rechnungsempfänger wechseln und Planer entfernen
    r = beteiligte(
        client,
        p["id"],
        [
            {"firma_id": elektro["id"], "rolle": "elektriker"},
            {"firma_id": kunde["id"], "rolle": "auftraggeber", "ist_rechnungsempfaenger": True},
        ],
    )
    assert r.status_code == 200, r.text
    assert r.json()["rechnungsempfaenger"]["id"] == kunde["id"] and len(r.json()["beteiligte"]) == 2
    assert beteiligte(client, p["id"], []).json()["beteiligte"] == []


@pytest.mark.anforderung("P-01")
@pytest.mark.anforderung("P-04")
def test_p01_p04_pruefungen(client, testnutzer):
    f = firma_anlegen(client, "Prüffirma GmbH")
    g = firma_anlegen(client, "Andere Prüffirma GmbH")
    p = projekt_anlegen_api(client, "Prüfprojekt")
    ap_g = person_bei(client, g["id"], "Fremd")
    faelle = [
        ([{"firma_id": f["id"], "rolle": "planer"}, {"firma_id": f["id"], "rolle": "planer"}], "beteiligung_doppelt"),
        (
            [{"firma_id": f["id"], "rolle": "planer", "ist_rechnungsempfaenger": True}, {"firma_id": g["id"], "rolle": "elektriker", "ist_rechnungsempfaenger": True}],
            "rechnungsempfaenger_mehrfach",
        ),
        ([{"firma_id": f["id"], "rolle": "planer", "ansprechpartner_id": ap_g}], "ansprechpartner_ungueltig"),
        ([{"firma_id": 999999, "rolle": "planer"}], "firma_unbekannt"),
        ([{"firma_id": f["id"], "rolle": "hausmeister"}], "auswahlwert_unbekannt"),
    ]
    for liste, code in faelle:
        r = beteiligte(client, p["id"], liste)
        assert r.status_code == 422 and r.json()["code"] == code, (code, r.text)
    assert client.get(f"{API}/projekte/{p['id']}").json()["beteiligte"] == []
    als(client, "TEA")
    assert beteiligte(client, p["id"], []).status_code == 403


@pytest.mark.anforderung("P-01")
def test_p01_rollenliste_erweiterbar(client, testnutzer):
    with neue_sitzung(kanal="job") as s:
        assert s.execute(text("SELECT erweiterbar FROM auswahlliste WHERE code = 'projektrolle'")).scalar_one() is True
        s.execute(text("INSERT INTO auswahlwert (liste, code, bezeichnung, sortierung) VALUES ('projektrolle', 'lichtplaner', 'Lichtplaner', 60)"))
        s.commit()
    f = firma_anlegen(client, "Lichtplanung Test KG")
    p = projekt_anlegen_api(client, "Erweitert")
    r = beteiligte(client, p["id"], [{"firma_id": f["id"], "rolle": "lichtplaner"}])
    assert r.status_code == 200 and r.json()["beteiligte"][0]["rolle"] == {"code": "lichtplaner", "bezeichnung": "Lichtplaner"}
    with neue_sitzung(kanal="job") as s:
        s.execute(text("DELETE FROM projekt_beteiligung"))
        s.execute(text("DELETE FROM auswahlwert WHERE liste = 'projektrolle' AND code = 'lichtplaner'"))
        s.commit()


@pytest.mark.anforderung("P-02")
def test_p02_projekte_einer_firma_mit_rolle(client, testnutzer):
    f = firma_anlegen(client, "Vielbeteiligt GmbH")
    a = projekt_anlegen_api(client, "Projekt Eins", firma_id=f["id"])
    b = projekt_anlegen_api(client, "Projekt Zwei")
    beteiligte(client, b["id"], [{"firma_id": f["id"], "rolle": "elektriker", "ist_rechnungsempfaenger": True}, {"firma_id": f["id"], "rolle": "planer"}])
    projekt_anlegen_api(client, "Ohne diese Firma")
    r = client.get(f"{API}/firmen/{f['id']}/projekte")
    assert r.status_code == 200, r.text
    assert [(x["projekt_id"], x["rolle"]["code"], x["ist_rechnungsempfaenger"]) for x in r.json()] == [
        (b["id"], "planer", False),
        (b["id"], "elektriker", True),
        (a["id"], "auftraggeber", False),
    ]
    assert r.json()[2]["nummer"] == a["nummer"] and r.json()[2]["phase"]["code"] == "anfrage"
    assert client.get(f"{API}/firmen/999999/projekte").status_code == 404


@pytest.mark.anforderung("R-02")
@pytest.mark.anforderung("P-02")
def test_r02_p02_projekte_der_firma_nur_wenn_firma_sichtbar(client, testnutzer):
    f = firma_anlegen(client, "Geheim GmbH")
    p = projekt_anlegen_api(client, "Geheimprojekt", kuerzel="TID", verantwortlich_kuerzel="TID", firma_id=f["id"])
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert client.get(f"{API}/firmen/{f['id']}/projekte").status_code == 404
    assert client.get(f"{API}/projekte/{p['id']}").status_code == 404

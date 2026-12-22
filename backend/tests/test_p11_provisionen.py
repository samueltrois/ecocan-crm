"""Provisionsaufteilung je Projekt [P-11] [R-01] [R-02]. Summe 100 % prüft die Datenbank beim COMMIT
(verzögerter Constraint-Trigger). Nur synthetische Daten.
"""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.seed_test import TESTNUTZER
from tests.hilfen import API, als, als_admin, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen


def provisionen(client, projekt_id: int, liste: list[dict]):
    return client.put(f"{API}/projekte/{projekt_id}/provisionen", json={"provisionen": liste})


def zweiter_verkaeufer(client, kuerzel: str = "TVZ") -> int:
    als_admin(client)
    r = client.post(
        f"{API}/benutzer",
        json={
            "kuerzel": kuerzel,
            "vorname": "Vera",
            "nachname": f"Zweit{kuerzel}",
            "email": f"{kuerzel.lower()}@ecocan.example",
            "rollenvorlage": "verkauf",
            "ist_verkaeufer": True,
            "passwort": "Test-Passwort-2026!",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.mark.anforderung("P-11")
def test_p11_verkaeufer_und_partner_summe_100(client, testnutzer):
    partner = firma_anlegen(client, "Partner Elektro GmbH")
    p = projekt_anlegen_api(client, "Provisionsprojekt")
    als(client, "TGF")
    r = provisionen(
        client,
        p["id"],
        [
            {"benutzer_id": benutzer_id("TVK"), "anteil_pct": 33.33},
            {"benutzer_id": benutzer_id("TEA"), "anteil_pct": 33.33},
            {"partner_firma_id": partner["id"], "anteil_pct": 33.34},
        ],
    )
    assert r.status_code == 200, r.text
    v = r.json()["provisionen"]
    assert [(x["benutzer"] and x["benutzer"]["kuerzel"], x["partner_firma"] and x["partner_firma"]["id"], x["anteil_pct"]) for x in v] == [
        ("TVK", None, 33.33),
        ("TEA", None, 33.33),
        (None, partner["id"], 33.34),
    ]
    # Anteile ändern (Zeilen bleiben), einen entfernen
    r = provisionen(client, p["id"], [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 60}, {"partner_firma_id": partner["id"], "anteil_pct": 40}])
    assert r.status_code == 200 and [x["anteil_pct"] for x in r.json()["provisionen"]] == [60.0, 40.0]
    # leere Liste erlaubt
    r = provisionen(client, p["id"], [])
    assert r.status_code == 200 and r.json()["provisionen"] == []


@pytest.mark.anforderung("P-11")
def test_p11_summe_99_ergibt_422_nicht_500_und_speichert_nichts(client, testnutzer):
    p = projekt_anlegen_api(client, "Summenprojekt")
    als(client, "TGF")
    assert provisionen(client, p["id"], [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 100}]).status_code == 200
    r = provisionen(client, p["id"], [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 59}, {"benutzer_id": benutzer_id("TEA"), "anteil_pct": 40}])
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "provision_summe_ungueltig" and r.json()["details"] == {"summe": 99.0}
    r = provisionen(client, p["id"], [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 100.5}])
    assert r.status_code == 422
    r = provisionen(client, p["id"], [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 70}, {"benutzer_id": benutzer_id("TEA"), "anteil_pct": 40}])
    assert r.status_code == 422 and r.json()["details"] == {"summe": 110.0}
    # nichts geändert
    v = client.get(f"{API}/projekte/{p['id']}").json()["provisionen"]
    assert [(x["benutzer"]["kuerzel"], x["anteil_pct"]) for x in v] == [("TVK", 100.0)]


@pytest.mark.anforderung("P-11")
def test_p11_eingaben_pruefen(client, testnutzer):
    f = firma_anlegen(client, "Partner Prüf GmbH")
    p = projekt_anlegen_api(client, "Prüfprojekt Provision")
    als(client, "TGF")
    tvk = benutzer_id("TVK")
    faelle = [
        ([{"benutzer_id": tvk, "partner_firma_id": f["id"], "anteil_pct": 100}], "validierung"),
        ([{"anteil_pct": 100}], "validierung"),
        ([{"benutzer_id": tvk, "anteil_pct": 0}], "validierung"),
        ([{"benutzer_id": tvk, "anteil_pct": 33.333}], "validierung"),
        ([{"benutzer_id": tvk, "anteil_pct": 50}, {"benutzer_id": tvk, "anteil_pct": 50}], "provision_doppelt"),
        ([{"benutzer_id": 999999, "anteil_pct": 100}], "benutzer_unbekannt"),
        ([{"partner_firma_id": 999999, "anteil_pct": 100}], "firma_unbekannt"),
    ]
    for liste, code in faelle:
        r = provisionen(client, p["id"], liste)
        assert r.status_code == 422 and r.json()["code"] == code, (code, r.text)


@pytest.mark.anforderung("P-11")
@pytest.mark.anforderung("R-01")
def test_p11_ohne_provision_bearbeiten_403(client, testnutzer):
    p = projekt_anlegen_api(client, "Rechteprojekt")
    for kuerzel in ("TVK", "TID", "TEA"):  # Startwert: nur GF hat provision.bearbeiten
        als(client, kuerzel)
        r = provisionen(client, p["id"], [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 100}])
        assert r.status_code == 403 and r.json()["details"] == {"recht": "provision.bearbeiten"}, kuerzel
    als(client, "TVK")
    assert "provision.bearbeiten" not in client.get(f"{API}/auth/ich").json()["rechte"]
    assert [k for k, *_ in TESTNUTZER] == ["TGF", "TVK", "TID", "TEA"]


@pytest.mark.anforderung("R-02")
@pytest.mark.anforderung("P-11")
def test_r02_p11_zweiter_verkaeufer_mit_provision_sieht_projekt(client, testnutzer):
    f = firma_anlegen(client, "Provisionskunde GmbH")
    p = projekt_anlegen_api(client, "Gemeinsames Projekt", firma_id=f["id"])
    zweiter_verkaeufer(client, "TVZ")
    dritter = zweiter_verkaeufer(client, "TVD")
    for k in ("TVZ", "TVD"):
        recht_entziehen(client, k, "firma.lesen_alle")
    als(client, "TVZ")
    assert client.get(f"{API}/projekte/{p['id']}").status_code == 404
    als(client, "TGF")
    r = provisionen(client, p["id"], [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 50}, {"benutzer_id": benutzer_id("TVZ"), "anteil_pct": 50}])
    assert r.status_code == 200, r.text
    als(client, "TVZ")
    assert client.get(f"{API}/projekte/{p['id']}").status_code == 200
    assert [e["id"] for e in client.get(f"{API}/projekte").json()["eintraege"]] == [p["id"]]
    assert client.get(f"{API}/firmen/{f['id']}").status_code == 200  # beteiligte Firma ebenfalls sichtbar (R-02)
    assert client.patch(f"{API}/projekte/{p['id']}", json={"wahrscheinlichkeit_pct": 60}).status_code == 200  # projekt.bearbeiten
    als(client, "TVD")  # ohne Provision, ohne lesen_alle
    assert client.get(f"{API}/projekte/{p['id']}").status_code == 404 and dritter
    # Provision entfernt -> nicht mehr sichtbar
    als(client, "TGF")
    assert provisionen(client, p["id"], [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 100}]).status_code == 200
    als(client, "TVZ")
    assert client.get(f"{API}/projekte/{p['id']}").status_code == 404


@pytest.mark.anforderung("P-11")
def test_p11_commit_fehler_des_summen_triggers_wird_422(client, testnutzer):
    """Der Summen-Trigger feuert erst beim COMMIT: direkt in der Datenbank scheitert 99 % beim commit()."""
    from sqlalchemy.exc import IntegrityError

    p = projekt_anlegen_api(client, "Triggerprojekt")
    with neue_sitzung(kanal="job") as s:
        s.execute(
            text("INSERT INTO projekt_provision (projekt_id, benutzer_id, anteil_pct) VALUES (:p, :b, 99)"),
            {"p": p["id"], "b": benutzer_id("TVK")},
        )
        s.flush()  # noch kein Fehler (DEFERRABLE INITIALLY DEFERRED)
        with pytest.raises(IntegrityError, match="Provisionsanteile"):
            s.commit()

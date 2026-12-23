"""Benachrichtigungen, deren Bezug die Person nicht (mehr) sehen darf, sind ausgeblendet (docs/architektur.md §14.13 E5)
[R-02] [K-04] [P-08] [P-12] [P-17] [P-18] [A-08] [K-20] [P-14]. Nur erfundene Testdaten.

Empfängerin: TVK (Verkauf). Danach wird ihr firma.lesen_alle entzogen; Firma „Fremd“ betreut sie nicht.
"""

import re

import pytest
from sqlalchemy import text

from app.config import BACKEND_DIR
from app.db import neue_sitzung
from app.routers.benachrichtigungen import BEZUG_TABELLEN
from tests.hilfen import API, als, als_admin, benutzer_id, firma_anlegen, projekt_mit_beteiligung, recht_entziehen
from tests.hilfen_angebote import angebot_anlegen
from tests.hilfen_bestellungen import bestellung_anlegen, lieferant_anlegen, lieferung_anlegen
from tests.hilfen_r import sql

pytestmark = pytest.mark.anforderung("R-02")


def test_r02_jede_geschriebene_bezug_tabelle_hat_eine_regel():
    """Alle bezug_tabelle-Werte, die der Code schreibt (Benachrichtigungen und Freigaben), stehen in BEZUG_TABELLEN.
    Ein neuer Wert ohne Regel wäre ausgeblendet (sicherer Weg), soll aber auffallen."""
    gefunden: set[str] = set()
    for datei in (BACKEND_DIR / "app").rglob("*.py"):
        inhalt = datei.read_text(encoding="utf-8")
        gefunden |= set(re.findall(r'bezug_tabelle\s*=\s*"([a-z_]+)"', inhalt))
        gefunden |= set(re.findall(r"'([a-z_]+)', :bezug_id", inhalt))
    assert {"projekt", "ausschreibung", "foerderung", "lieferung", "aufgabe", "angebot", "lead", "freigabe"} <= gefunden
    assert gefunden <= set(BEZUG_TABELLEN), gefunden - set(BEZUG_TABELLEN)


def _benachrichtigung(empfaenger: int, bezug_tabelle: str | None, bezug_id: int | None) -> int:
    return sql(
        "INSERT INTO benachrichtigung (benutzer_id, art, titel, text, bezug_tabelle, bezug_id, schluessel) "
        "VALUES (:b, 'test', :t, 'Hinweis zu Firma Fremd', :bt, :bi, :s) RETURNING id",
        b=empfaenger, t="Bezug " + str(bezug_tabelle), bt=bezug_tabelle, bi=bezug_id, s="test:" + str(bezug_tabelle) + ":" + str(bezug_id),
    )


def _daten(client) -> dict[str, int]:
    """Je bezug_tabelle ein Datensatz, den TVK ohne firma.lesen_alle nicht sieht, und zwei sichtbare Bezüge."""
    tvk, tid, tgf = benutzer_id("TVK"), benutzer_id("TID"), benutzer_id("TGF")
    eigen = firma_anlegen(client, "Eigene Glocke Test GmbH", betreuer_id=tvk)
    fremd = firma_anlegen(client, "Fremde Glocke Test AG")
    lieferant = lieferant_anlegen(client, "Glocke Lieferant Test AG")
    projekt = projekt_mit_beteiligung(fremd["id"], "TID", "951")
    angebot = angebot_anlegen(client, fremd["id"], kuerzel="TGF")
    bestellung = bestellung_anlegen(client, {"kunde": fremd, "lieferant": lieferant, "projekt": {"id": projekt}}, kuerzel="TGF")
    lieferung = lieferung_anlegen(client, bestellung["id"])
    ids = {
        "firma": fremd["id"], "projekt": projekt, "angebot": angebot["id"], "lieferung": lieferung["id"],
        "ausschreibung": sql("INSERT INTO ausschreibung (projekt_id, bezeichnung, abgabefrist) VALUES (:p, 'LV Halle', current_date + 9) "
                             "RETURNING id", p=projekt),
        "foerderung": sql("INSERT INTO foerderung (projekt_id, programm_id) VALUES (:p, (SELECT id FROM auswahlwert "
                          "WHERE liste = 'foerderprogramm' LIMIT 1)) RETURNING id", p=projekt),
        "reklamation": sql("INSERT INTO reklamation (art, firma_id, beschreibung, verantwortlich_id) VALUES ('reklamation', :f, "
                           "'Leuchte flackert', :b) RETURNING id", f=fremd["id"], b=tgf),
        "lead": sql("INSERT INTO lead (kanal, quelle_id, firma_id, erstellt_von) VALUES ('manuell', (SELECT id FROM auswahlwert "
                    "WHERE liste = 'lead_quelle' AND code = 'messe'), :f, :b) RETURNING id", f=fremd["id"], b=tid),
        "freigabe": sql("INSERT INTO freigabe (typ, erforderliches_recht, daten, beantragt_von) VALUES ('firma_anlage', "
                        "'benutzer.verwalten', '{\"name\": \"Neu\"}', :b) RETURNING id", b=tid),
        # eigene Aufgabe mit fremder Firma: Aufgabe sichtbar, Firma wäre null (E6) -> Benachrichtigung ausgeblendet
        "aufgabe": sql("INSERT INTO aufgabe (art, titel, verantwortlich_id, firma_id) VALUES ('aufgabe', 'Rückruf', :b, :f) RETURNING id",
                       b=tvk, f=fremd["id"]),
    }
    assert set(ids) == set(BEZUG_TABELLEN)
    ids["eigene_firma"] = eigen["id"]
    ids["eigene_aufgabe"] = sql("INSERT INTO aufgabe (art, titel, verantwortlich_id, firma_id) VALUES ('aufgabe', 'Besuch', :b, :f) "
                                "RETURNING id", b=tvk, f=eigen["id"])
    return ids


def test_r02_benachrichtigungen_nicht_sichtbarer_bezuege_ausgeblendet_und_zurueck(client, testnutzer):
    tvk = benutzer_id("TVK")
    d = _daten(client)
    verborgen = {t: _benachrichtigung(tvk, t, d[t]) for t in BEZUG_TABELLEN}
    sichtbar = {
        "ohne_bezug": _benachrichtigung(tvk, None, None),
        "eigene_firma": _benachrichtigung(tvk, "firma", d["eigene_firma"]),
        "eigene_aufgabe": _benachrichtigung(tvk, "aufgabe", d["eigene_aufgabe"]),
    }
    unbekannt = _benachrichtigung(tvk, "gibt_es_nicht", 1)
    geloescht = _benachrichtigung(tvk, "projekt", 999999)

    # mit firma.lesen_alle: alles außer der Freigabe (benutzer.verwalten fehlt), der unbekannten Tabelle
    als(client, "TVK")
    ids = {e["id"] for e in client.get(f"{API}/benachrichtigungen").json()["eintraege"]}
    erwartet = (set(verborgen.values()) - {verborgen["freigabe"]}) | set(sichtbar.values()) | {geloescht}
    assert ids == erwartet

    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    r = client.get(f"{API}/benachrichtigungen").json()
    assert {e["id"] for e in r["eintraege"]} == set(sichtbar.values()) and r["gesamt"] == 3
    assert "Fremde Glocke" not in str(r)
    assert client.get(f"{API}/benachrichtigungen", params={"filter": "ungelesen", "pro_seite": 1}).json()["gesamt"] == 3
    assert client.get(f"{API}/benachrichtigungen/anzahl").json() == {"ungelesen": 3}
    for bid in [*verborgen.values(), unbekannt, geloescht]:
        r = client.post(f"{API}/benachrichtigungen/{bid}/gelesen")
        assert r.status_code == 404 and r.json()["code"] == "nicht_gefunden", r.text
    assert client.post(f"{API}/benachrichtigungen/alle-gelesen").json() == {"markiert": 3}
    assert client.get(f"{API}/benachrichtigungen/anzahl").json() == {"ungelesen": 0}
    assert sql("SELECT count(*) FROM benachrichtigung WHERE benutzer_id = :b AND gelesen_am IS NULL", b=tvk) == len(verborgen) + 2

    # Recht zurück: wieder da und ungelesen
    als_admin(client)
    assert client.put(f"{API}/benutzer/{tvk}/rechte", json={"abweichungen": []}).status_code == 200
    als(client, "TVK")
    r = client.get(f"{API}/benachrichtigungen", params={"filter": "ungelesen"}).json()
    assert {e["id"] for e in r["eintraege"]} == (set(verborgen.values()) - {verborgen["freigabe"]}) | {geloescht}
    assert client.post(f"{API}/benachrichtigungen/{verborgen['projekt']}/gelesen").status_code == 200


def test_r02_benachrichtigung_freigabe_nach_regel_der_freigaben(client, testnutzer):
    """Freigabe: sichtbar, wer das Recht hat oder beantragt hat; mit Bezug angebot nur bei sichtbarer Angebotsfirma."""
    tvk, tid = benutzer_id("TVK"), benutzer_id("TID")
    fremd = firma_anlegen(client, "Freigabe Glocke Test AG")
    eigene = sql("INSERT INTO freigabe (typ, erforderliches_recht, daten, beantragt_von) VALUES ('firma_anlage', 'benutzer.verwalten', "
                 "'{\"name\": \"Neu\"}', :b) RETURNING id", b=tvk)
    angebot = angebot_anlegen(client, fremd["id"], kuerzel="TGF")
    zum_angebot = sql("INSERT INTO freigabe (typ, erforderliches_recht, daten, bezug_tabelle, bezug_id, beantragt_von) VALUES "
                      "('mindestmarge', 'angebot.marge_freigeben', '{\"stand\": \"x\"}', 'angebot', :a, :b) RETURNING id",
                      a=angebot["id"], b=tid)
    marge = {"recht_code": "angebot.marge_freigeben", "erlaubt": True}
    als_admin(client)
    assert client.put(f"{API}/benutzer/{tvk}/rechte", json={"abweichungen": [marge]}).status_code == 200
    n_eigen = _benachrichtigung(tvk, "freigabe", eigene)
    n_angebot = _benachrichtigung(tvk, "freigabe", zum_angebot)
    als(client, "TVK")
    assert {e["id"] for e in client.get(f"{API}/benachrichtigungen").json()["eintraege"]} == {n_eigen, n_angebot}
    als_admin(client)
    r = client.put(f"{API}/benutzer/{tvk}/rechte", json={"abweichungen": [marge, {"recht_code": "firma.lesen_alle", "erlaubt": False}]})
    assert r.status_code == 200, r.text
    als(client, "TVK")
    # Rückmeldung an die Antragstellerin bleibt (K-04), Freigabe zum nicht sichtbaren Angebot fehlt
    assert {e["id"] for e in client.get(f"{API}/benachrichtigungen").json()["eintraege"]} == {n_eigen}

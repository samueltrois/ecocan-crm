"""Reklamationen und Garantiefälle [P-18] (docs/architektur.md 11.5: teilweise bis Block B).

Garantieablauf je Lieferung: Lieferungen gibt es erst mit Block B; der Job-Teil wird hier mit Testdaten
direkt per SQL geprüft. Nur erfundene Testdaten."""

from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.config import einstellungen
from app.db import neue_sitzung
from app.worker.jobs import fristen_erinnern
from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen

pytestmark = pytest.mark.anforderung("P-18")


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    monkeypatch.setenv("DATEIEN_VERZEICHNIS", str(tmp_path))
    einstellungen.cache_clear()
    yield tmp_path
    einstellungen.cache_clear()


def _neu(client, **daten):
    return client.post(f"{API}/reklamationen", json=daten)


def test_p18_reklamation_und_garantiefall_anlegen_bearbeiten_abschliessen(client, testnutzer):
    kunde = firma_anlegen(client, "Reklamationskunde GmbH")
    lieferant = firma_anlegen(client, "Leuchtenlieferant AG")
    p = projekt_anlegen_api(client, "Reklamationsprojekt")
    als(client, "TVK")
    r = _neu(client, art="garantiefall", firma_id=kunde["id"], projekt_id=p["id"], lieferant_firma_id=lieferant["id"],
             beschreibung="  Zwei Leuchten flackern ")
    assert r.status_code == 201, r.text
    g = r.json()
    assert g["art"] == "garantiefall" and g["firma"]["name"] == "Reklamationskunde GmbH" and g["lieferant"]["id"] == lieferant["id"]
    assert g["projekt"]["id"] == p["id"] and g["status"] == "offen" and g["offen"] is True and g["erledigt_am"] is None
    assert g["verantwortlich"]["kuerzel"] == "TVK" and g["gemeldet_am"] == date.today().isoformat() and g["beschreibung"] == "Zwei Leuchten flackern"
    assert g["lieferung_id"] is None and g["dokumente"] == 0
    r = client.patch(f"{API}/reklamationen/{g['id']}", json={"status": "in_bearbeitung", "verantwortlich_id": benutzer_id("TID")})
    assert r.json()["status"] == "in_bearbeitung" and r.json()["verantwortlich"]["kuerzel"] == "TID"
    r = client.patch(f"{API}/reklamationen/{g['id']}", json={"status": "erledigt"})
    assert r.json()["erledigt_am"] == date.today().isoformat() and r.json()["offen"] is False
    r = client.patch(f"{API}/reklamationen/{g['id']}", json={"status": "offen"})
    assert r.json()["erledigt_am"] is None
    r = client.patch(f"{API}/reklamationen/{g['id']}", json={"status": "abgelehnt", "erledigt_am": "2026-12-01"})
    assert r.json()["erledigt_am"] == "2026-12-01"
    k = _neu(client, art="reklamation", firma_id=kunde["id"], beschreibung="Lieferung unvollständig", gemeldet_am="2026-12-10").json()
    assert k["projekt"] is None and k["gemeldet_am"] == "2026-12-10"
    # Liste und Filter: offene zuerst
    alle = client.get(f"{API}/reklamationen").json()
    assert [x["id"] for x in alle["eintraege"]] == [k["id"], g["id"]]
    assert client.get(f"{API}/reklamationen", params={"art": "garantiefall"}).json()["gesamt"] == 1
    assert client.get(f"{API}/reklamationen", params={"offen": True}).json()["gesamt"] == 1
    assert client.get(f"{API}/reklamationen", params={"projekt_id": p["id"]}).json()["gesamt"] == 1
    assert client.get(f"{API}/reklamationen", params={"firma_id": kunde["id"]}).json()["gesamt"] == 2
    assert client.get(f"{API}/reklamationen", params={"status": "abgelehnt"}).json()["gesamt"] == 1
    assert client.get(f"{API}/reklamationen", params={"verantwortlich_id": benutzer_id("TVK")}).json()["gesamt"] == 1


def test_p18_fehler_und_rechte(client, testnutzer):
    kunde = firma_anlegen(client, "Reklamation Fehler GmbH")
    als(client, "TVK")
    assert _neu(client, art="garantiefall", firma_id=999999, beschreibung="x").json()["code"] == "firma_unbekannt"
    assert _neu(client, art="garantiefall", firma_id=kunde["id"], projekt_id=999999, beschreibung="x").json()["code"] == "projekt_unbekannt"
    assert _neu(client, art="garantiefall", firma_id=kunde["id"], lieferung_id=999999, beschreibung="x").json()["code"] == "lieferung_unbekannt"
    assert _neu(client, art="garantiefall", firma_id=kunde["id"], verantwortlich_id=999999, beschreibung="x").json()["code"] == "benutzer_unbekannt"
    assert _neu(client, art="garantiefall", firma_id=kunde["id"], beschreibung="   ").json()["code"] == "validierung"
    assert _neu(client, art="defekt", firma_id=kunde["id"], beschreibung="x").status_code == 422
    rid = _neu(client, art="reklamation", firma_id=kunde["id"], beschreibung="x").json()["id"]
    assert client.patch(f"{API}/reklamationen/{rid}", json={"status": None}).json()["code"] == "validierung"
    als(client, "TEA")
    r = _neu(client, art="reklamation", firma_id=kunde["id"], beschreibung="x")
    assert r.status_code == 403 and r.json()["details"]["recht"] == "projekt.bearbeiten"
    # R-02: ohne firma.lesen_alle nur sichtbare (TID ist weder verantwortlich noch zuständig)
    recht_entziehen(client, "TID", "firma.lesen_alle")
    als(client, "TID")
    assert client.get(f"{API}/reklamationen/{rid}").status_code == 404
    assert client.get(f"{API}/reklamationen").json()["gesamt"] == 0
    # selbst verantwortlich -> sichtbar
    als(client, "TVK")
    client.patch(f"{API}/reklamationen/{rid}", json={"verantwortlich_id": benutzer_id("TID")})
    als(client, "TID")
    assert client.get(f"{API}/reklamationen/{rid}").status_code == 200


def test_p18_dokumente_ueber_reklamation_id(client, testnutzer, ablage):
    kunde = firma_anlegen(client, "Reklamation Dokument GmbH")
    als(client, "TVK")
    rid = _neu(client, art="garantiefall", firma_id=kunde["id"], beschreibung="Treiber defekt").json()["id"]
    r = client.post(f"{API}/dokumente", data={"reklamation_id": str(rid), "kategorie": "foto"}, files={"datei": ("defekt.jpg", b"\xff\xd8bild", "image/jpeg")})
    assert r.status_code == 201, r.text
    assert r.json()["reklamation_id"] == rid and r.json()["firma_id"] is None
    doppelt = client.post(f"{API}/dokumente", data={"reklamation_id": str(rid)}, files={"datei": ("nochmal.jpg", b"\xff\xd8bild", "image/jpeg")})
    assert doppelt.status_code == 409
    liste = client.get(f"{API}/dokumente", params={"reklamation_id": rid}).json()
    assert liste["gesamt"] == 1 and liste["eintraege"][0]["dateiname"] == "defekt.jpg"
    assert client.get(f"{API}/reklamationen/{rid}").json()["dokumente"] == 1
    assert client.get(f"{API}/dokumente/{r.json()['id']}/datei").content == b"\xff\xd8bild"
    assert client.post(f"{API}/dokumente", data={"reklamation_id": "999999"}, files={"datei": ("x.txt", b"x", "text/plain")}).status_code == 404
    als(client, "TEA")  # externe Akquise: kein projekt.bearbeiten
    assert client.post(f"{API}/dokumente", data={"reklamation_id": str(rid)}, files={"datei": ("y.txt", b"y", "text/plain")}).status_code == 403
    recht_entziehen(client, "TID", "firma.lesen_alle")
    als(client, "TID")
    assert client.get(f"{API}/dokumente", params={"reklamation_id": rid}).status_code == 404
    assert client.get(f"{API}/dokumente/{r.json()['id']}").status_code == 404


def _monate_zurueck(d: date, monate: int) -> date:
    """Lieferdatum so wählen, dass lieferdatum + monate ungefähr d ergibt (Monatsende: Tag auf 28 begrenzt)."""
    jahr, monat = divmod(d.year * 12 + d.month - 1 - monate, 12)
    return date(jahr, monat + 1, min(d.day, 28))


def _lieferung(kunde_id, lieferant_id, projekt_id, verkaeufer, lieferdatum, garantie_monate=24, nummer="B-2627-901"):
    """Bestellung (Kanal job mit Nummer) und Lieferung per SQL. Ab 0007 ist garantie_bis generiert (13.9):
    liefert (lieferung_id, garantie_bis aus der Datenbank)."""
    with neue_sitzung(kanal="job") as s:
        bid = s.execute(
            text(
                "INSERT INTO bestellung (nummer, kunde_firma_id, lieferant_firma_id, projekt_id, verkaeufer_id, bestelldatum) "
                "VALUES (:n, :k, :l, :p, :v, :d) RETURNING id"
            ),
            {"n": nummer, "k": kunde_id, "l": lieferant_id, "p": projekt_id, "v": verkaeufer, "d": lieferdatum},
        ).scalar_one()
        lid, ende = s.execute(
            text(
                "INSERT INTO lieferung (bestellung_id, projekt_id, lieferdatum, lieferschein_nr, garantie_monate) "
                "VALUES (:b, :p, :d, :ls, :gm) RETURNING id, garantie_bis"
            ),
            {"b": bid, "p": projekt_id, "d": lieferdatum, "ls": f"LS-{nummer}", "gm": garantie_monate},
        ).one()
        s.commit()
    return lid, ende


def test_p18_job_fristen_garantieablauf_je_lieferung(client, testnutzer):
    """Erinnerung 30 Tage vor Ende (garantie_bis = lieferdatum + garantie_monate, generiert), an den
    Projektverantwortlichen, sonst den Verkäufer der Bestellung."""
    kunde = firma_anlegen(client, "Garantiekunde GmbH")
    lieferant = firma_anlegen(client, "Garantielieferant AG")
    p = projekt_anlegen_api(client, "Garantieprojekt")
    heute = date.today()
    # Ende über garantie_monate: lieferdatum vor 24 Monaten -> Ende am 1. dieses Monats
    lieferdatum = date(heute.year - 2, heute.month, 1)
    l1, ende = _lieferung(kunde["id"], lieferant["id"], p["id"], benutzer_id("TID"), lieferdatum, garantie_monate=24, nummer="B-2627-901")
    assert ende == date(heute.year, heute.month, 1)
    # ohne Projekt -> an den Verkäufer der Bestellung; Ende in etwa 60 Tagen
    l2, ende2 = _lieferung(kunde["id"], lieferant["id"], None, benutzer_id("TID"), _monate_zurueck(heute + timedelta(days=60), 24),
                           garantie_monate=24, nummer="B-2627-902")
    stichtag = ende - timedelta(days=20)
    assert fristen_erinnern(stichtag)["garantie"] == 1
    assert fristen_erinnern(stichtag)["garantie"] == 0  # idempotent
    with neue_sitzung() as s:
        zeilen = s.execute(text("SELECT benutzer_id, bezug_id, schluessel, titel FROM benachrichtigung WHERE art = 'garantie_ablauf' ORDER BY id")).all()
    assert zeilen[0][0] == benutzer_id("TVK") and zeilen[0][1] == l1
    assert zeilen[0][2] == f"garantie:{l1}:{ende.isoformat()}:{benutzer_id('TVK')}" and "20 Tagen" in zeilen[0][3]
    assert fristen_erinnern(ende2 - timedelta(days=29))["garantie"] == 1  # l2: 29 Tage vor Ende
    with neue_sitzung() as s:
        letzte = s.execute(text("SELECT benutzer_id, bezug_id FROM benachrichtigung WHERE art = 'garantie_ablauf' ORDER BY id DESC LIMIT 1")).one()
    assert letzte == (benutzer_id("TID"), l2)
    assert fristen_erinnern(ende2 + timedelta(days=1))["garantie"] == 0  # nach Ablauf keine Erinnerung


def _inaktiv(*kuerzel):
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE benutzer SET aktiv = false WHERE kuerzel = ANY(:k)"), {"k": list(kuerzel)})
        s.commit()


def _garantie_hinweise() -> list[tuple]:
    with neue_sitzung() as s:
        return s.execute(text("SELECT benutzer_id, bezug_id FROM benachrichtigung WHERE art = 'garantie_ablauf' ORDER BY id")).all()


def test_p18_empfaengerkette_nur_aktive_und_vorlauf_aus_einstellung(client, testnutzer):
    """11.11, Punkte 4 und 6: Verantwortlicher -> Verkäufer der Bestellung -> alle mit bericht.empfangen."""
    kunde = firma_anlegen(client, "Kette Kunde GmbH")
    lieferant = firma_anlegen(client, "Kette Lieferant AG")
    p = projekt_anlegen_api(client, "Ketten-Projekt")
    heute = date.today()
    l1, ende = _lieferung(kunde["id"], lieferant["id"], p["id"], benutzer_id("TID"), _monate_zurueck(heute + timedelta(days=40), 24),
                          nummer="B-2627-911")
    heute = ende - timedelta(days=40)  # Stichtag: 40 Tage vor Ende
    assert fristen_erinnern(heute)["garantie"] == 0  # 40 > 30 (Startwert)
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE einstellung SET wert = '45'::jsonb WHERE schluessel = 'garantie_erinnerung_tage'"))
        s.commit()
    _inaktiv("TVK")  # Projektverantwortlicher inaktiv -> Verkäufer der Bestellung
    assert fristen_erinnern(heute)["garantie"] == 1
    assert _garantie_hinweise() == [(benutzer_id("TID"), l1)]
    _inaktiv("TID")  # beide inaktiv -> alle aktiven mit bericht.empfangen, je genau einmal
    with neue_sitzung() as s:
        bericht = set(s.execute(text("SELECT b.id FROM v_benutzer_recht r JOIN benutzer b ON b.id = r.benutzer_id "
                                     "WHERE r.recht_code = 'bericht.empfangen' AND b.aktiv")).scalars())
    assert bericht
    assert fristen_erinnern(heute)["garantie"] == len(bericht)
    assert fristen_erinnern(heute)["garantie"] == 0
    assert {x[0] for x in _garantie_hinweise()[1:]} == bericht

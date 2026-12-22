"""Förderungen je Projekt mit Fristen [P-17] (docs/architektur.md 11.3, §7). Nur erfundene Testdaten."""

from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.worker.jobs import fristen_erinnern
from tests.hilfen import API, als, benutzer_id, projekt_anlegen_api, recht_entziehen, tag

pytestmark = pytest.mark.anforderung("P-17")


def _erinnerungen(art="foerderung_frist") -> list[tuple]:
    with neue_sitzung() as s:
        return s.execute(
            text("SELECT benutzer_id, titel, bezug_id, schluessel FROM benachrichtigung WHERE art = :a ORDER BY id"), {"a": art}
        ).all()


def test_p17_foerderung_mit_sonstiges_anlegen_lesen_aendern(client, testnutzer):
    p = projekt_anlegen_api(client, "Förderprojekt")
    r = client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "frist_antrag": tag(10),
                                                  "betrag_beantragt": 12000.5, "notiz": " Programm Beispiel-Land "})
    assert r.status_code == 201, r.text
    f = r.json()
    assert f["programm"] == {"code": "sonstiges", "bezeichnung": "Sonstiges Förderprogramm (Name in der Notiz)"}
    assert f["status"] == "geplant" and f["notiz"] == "Programm Beispiel-Land" and f["betrag_beantragt"] == 12000.5
    assert f["naechste_frist"] == {"art": "antrag", "datum": tag(10), "tage": 10} and f["projekt"]["id"] == p["id"]
    r = client.patch(f"{API}/foerderungen/{f['id']}", json={"status": "bewilligt", "betrag_bewilligt": 9000, "frist_nachweis": tag(90)})
    assert r.status_code == 200, r.text
    assert r.json()["naechste_frist"] == {"art": "nachweis", "datum": tag(90), "tage": 90}
    r = client.patch(f"{API}/foerderungen/{f['id']}", json={"status": "ausbezahlt"})
    assert r.json()["naechste_frist"] is None
    assert client.get(f"{API}/foerderungen/{f['id']}").json()["status"] == "ausbezahlt"
    assert client.get(f"{API}/foerderungen", params={"projekt_id": p["id"]}).json()["gesamt"] == 1
    assert client.get(f"{API}/foerderungen", params={"status": "geplant"}).json()["gesamt"] == 0
    # Fehler
    assert client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "gibtsnicht"}).json()["code"] == "auswahlwert_unbekannt"
    assert client.post(f"{API}/foerderungen", json={"projekt_id": 999999, "programm": "sonstiges"}).json()["code"] == "projekt_unbekannt"
    assert client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "status": "x"}).status_code == 422
    assert client.patch(f"{API}/foerderungen/{f['id']}", json={"status": None}).json()["code"] == "validierung"
    assert client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "betrag_beantragt": -1}).status_code == 422


def test_p17_filter_frist_bis_und_sortierung(client, testnutzer):
    p = projekt_anlegen_api(client, "Förderfilter")
    for frist in (tag(30), tag(5), None):
        client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "frist_antrag": frist})
    alle = client.get(f"{API}/foerderungen").json()["eintraege"]
    assert [x["frist_antrag"] for x in alle] == [tag(5), tag(30), None]
    assert client.get(f"{API}/foerderungen", params={"frist_bis": tag(10)}).json()["gesamt"] == 1


def test_p17_rechte_und_sichtbarkeit(client, testnutzer):
    p = projekt_anlegen_api(client, "Förderrechte")
    fid = client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges"}).json()["id"]
    als(client, "TEA")  # externe Akquise: kein projekt.bearbeiten
    r = client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges"})
    assert r.status_code == 403 and r.json()["details"]["recht"] == "projekt.bearbeiten"
    recht_entziehen(client, "TID", "firma.lesen_alle")
    als(client, "TID")
    assert client.get(f"{API}/foerderungen/{fid}").status_code == 404
    assert client.get(f"{API}/foerderungen").json()["gesamt"] == 0
    assert client.patch(f"{API}/foerderungen/{fid}", json={"notiz": "x"}).status_code == 404


def test_p17_job_fristen_erinnert_verantwortlichen_idempotent(client, testnutzer):
    heute = date.today()
    p = projekt_anlegen_api(client, "Förderfristen")
    antrag = client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "frist_antrag": tag(7)}).json()
    nachweis = client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "status": "bewilligt",
                                                         "frist_antrag": tag(1), "frist_nachweis": tag(2)}).json()
    client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "status": "abgelehnt", "frist_antrag": tag(1)})
    client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "frist_antrag": tag(20)})  # noch nicht fällig
    client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "frist_antrag": tag(-1)})  # vorbei
    assert fristen_erinnern(heute)["foerderungen"] == 2
    assert fristen_erinnern(heute)["foerderungen"] == 0  # idempotent
    e = _erinnerungen()
    tvk = benutzer_id("TVK")
    assert {(x[0], x[2]) for x in e} == {(tvk, antrag["id"]), (tvk, nachweis["id"])}
    schluessel = {x[3] for x in e}
    assert f"foerderung:{antrag['id']}:antrag:{tag(7)}:7:{tvk}" in schluessel
    assert f"foerderung:{nachweis['id']}:nachweis:{tag(2)}:2:{tvk}" in schluessel
    assert any("Nachweisfrist in 2 Tagen" in x[1] for x in e)
    # nächste Stufe (2 Tage vorher) bringt eine neue Erinnerung, gleicher Tag nicht
    assert fristen_erinnern(heute + timedelta(days=5))["foerderungen"] == 1
    # nach Antrag (Status beantragt ohne Nachweisfrist) keine Antragserinnerung mehr
    client.patch(f"{API}/foerderungen/{antrag['id']}", json={"status": "beantragt"})
    assert fristen_erinnern(heute + timedelta(days=6))["foerderungen"] == 0


def _setze(schluessel, wert_json):
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE einstellung SET wert = CAST(:w AS jsonb) WHERE schluessel = :s"), {"w": wert_json, "s": schluessel})
        s.commit()


def _bericht_empfaenger() -> set[int]:
    with neue_sitzung() as s:
        return set(s.execute(text("SELECT b.id FROM v_benutzer_recht r JOIN benutzer b ON b.id = r.benutzer_id "
                                  "WHERE r.recht_code = 'bericht.empfangen' AND b.aktiv")).scalars())


def test_p17_vorlauf_aus_einstellung_und_ungueltig_ergibt_7_2(client, testnutzer):
    heute = date.today()
    p = projekt_anlegen_api(client, "Förder-Vorlauf")
    client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "frist_antrag": tag(10)})
    assert fristen_erinnern(heute)["foerderungen"] == 0  # Startwert [7, 2]
    als(client, "TGF")
    r = client.patch(f"{API}/einstellungen/foerderung_erinnerung_tage", json={"wert": [3, 14]})
    assert r.status_code == 200 and r.json()["wert"] == [14, 3] and r.json()["typ"] == "liste_ganzzahl"
    assert client.patch(f"{API}/einstellungen/foerderung_erinnerung_tage", json={"wert": [-1]}).status_code == 422
    assert client.patch(f"{API}/einstellungen/foerderung_erinnerung_tage", json={"wert": 7}).status_code == 422
    assert fristen_erinnern(heute)["foerderungen"] == 1  # 10 <= 14
    assert _erinnerungen()[0][3].endswith(f":14:{benutzer_id('TVK')}")
    _setze("foerderung_erinnerung_tage", '"kaputt"')  # ungültig -> [7, 2]
    assert fristen_erinnern(heute + timedelta(days=3))["foerderungen"] == 1  # 7 Tage vorher
    assert _erinnerungen()[-1][3].endswith(f":7:{benutzer_id('TVK')}")


def test_p17_ohne_aktiven_verantwortlichen_an_bericht_empfangen(client, testnutzer):
    p = projekt_anlegen_api(client, "Förderung abgeschlossen")
    client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "status": "bewilligt", "frist_nachweis": tag(2)})
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE benutzer SET aktiv = false WHERE kuerzel = 'TVK'"))
        s.commit()
    empfaenger = _bericht_empfaenger()
    assert empfaenger and benutzer_id("TVK") not in empfaenger
    assert fristen_erinnern(date.today())["foerderungen"] == len(empfaenger)
    assert {x[0] for x in _erinnerungen()} == empfaenger
    assert fristen_erinnern(date.today())["foerderungen"] == 0  # je Empfänger genau einmal

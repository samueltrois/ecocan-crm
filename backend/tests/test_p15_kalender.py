"""Abgleich der Aufgaben und Termine mit dem Outlook-Kalender [P-15] [T-06] (docs/architektur.md 11.7).

Nachweis nur im Testmodus (JSON-Kalender des Adapters `test`); Graph folgt in Phase 6. Nur erfundene Testdaten."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.config import einstellungen
from app.db import neue_sitzung
from app.integrationen.m365 import TestKalender
from app.worker.jobs import outlook_abgleichen
from tests.hilfen import API, als, benutzer_id, projekt_anlegen_api, tag

pytestmark = pytest.mark.anforderung("P-15")


@pytest.fixture
def kalender(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen(), "m365_test_kalender", str(tmp_path / "kalender.json"))
    TestKalender.NICHT_ERREICHBAR = False
    yield TestKalender()
    TestKalender.NICHT_ERREICHBAR = False


def verbinden(client, kuerzel="TVK") -> str:
    als(client, kuerzel)
    r = client.post(f"{API}/integrationen/outlook/verbinden")
    assert r.status_code == 201, r.text
    return r.json()["konto"]


def abgleich(client) -> dict:
    r = client.post(f"{API}/integrationen/outlook/kalender/abgleichen")
    assert r.status_code == 200, r.text
    return r.json()


def aufgabe(client, **daten) -> dict:
    r = client.post(f"{API}/aufgaben", json=daten)
    assert r.status_code == 201, r.text
    return r.json()


def protokoll(aufgabe_id) -> list[tuple]:
    with neue_sitzung() as s:
        return s.execute(
            text("SELECT aktion, alt, neu FROM aenderungsprotokoll WHERE tabelle = 'aufgabe' AND datensatz_id = :i ORDER BY id"), {"i": str(aufgabe_id)}
        ).all()


def hinweise(art) -> list[tuple]:
    with neue_sitzung() as s:
        return s.execute(text("SELECT benutzer_id, bezug_id, schluessel, text FROM benachrichtigung WHERE art = :a ORDER BY id"), {"a": art}).all()


def test_p15_crm_aufgaben_und_termine_kommen_in_den_kalender_ohne_protokoll_rauschen(client, testnutzer, kalender):
    p = projekt_anlegen_api(client, "Kalenderprojekt")
    konto = verbinden(client)
    termin = aufgabe(client, art="termin", titel="Begehung Halle", projekt_id=p["id"], ort="Graz",
                     beginn=f"{tag(3)}T09:00:00+01:00", ende=f"{tag(3)}T10:00:00+01:00")
    auf = aufgabe(client, titel="Lichtberechnung schicken", projekt_id=p["id"], faellig_am=tag(5))
    aufgabe(client, titel="Ohne Datum", projekt_id=p["id"])  # wird nicht abgeglichen
    erledigt = aufgabe(client, titel="Schon erledigt", projekt_id=p["id"], faellig_am=tag(1))
    client.post(f"{API}/aufgaben/{erledigt['id']}/erledigt")
    assert abgleich(client) == {"angelegt": 2, "aktualisiert": 0, "uebernommen": 0, "konflikte": 0, "in_outlook_geloescht": 0, "geloescht_nachgeholt": 0}
    t = client.get(f"{API}/aufgaben/{termin['id']}").json()
    a = client.get(f"{API}/aufgaben/{auf['id']}").json()
    assert t["outlook_event_id"] and t["outlook_sync_am"] and a["outlook_event_id"]
    ev = kalender.eintrag(konto, t["outlook_event_id"])
    assert ev.titel == "Begehung Halle" and ev.ort == "Graz" and ev.ganztaegig is False and ev.beginn == datetime.fromisoformat(f"{tag(3)}T09:00:00+01:00")
    ev = kalender.eintrag(konto, a["outlook_event_id"])
    assert ev.ganztaegig is True and ev.datum.isoformat() == tag(5)
    assert len(kalender.eintraege(konto)) == 2  # ohne Datum und erledigt: nicht eingetragen
    vorher = len(protokoll(termin["id"]))
    # erneuter Abgleich ohne Änderung: nichts zu tun, kein Protokolleintrag (T-06)
    assert abgleich(client) == {"angelegt": 0, "aktualisiert": 0, "uebernommen": 0, "konflikte": 0, "in_outlook_geloescht": 0, "geloescht_nachgeholt": 0}
    assert len(protokoll(termin["id"])) == vorher
    # Verknüpfung (outlook_event_id) einmal im Protokoll, outlook_sync_am/outlook_aenderung nie
    upd = [z for z in protokoll(termin["id"]) if z[0] == "UPDATE"]
    assert len(upd) == 1 and upd[0][2]["outlook_event_id"] == t["outlook_event_id"] and "outlook_sync_am" not in upd[0][2]
    # CRM-Änderung geht nach Outlook
    client.patch(f"{API}/aufgaben/{termin['id']}", json={"titel": "Begehung Halle 3"})
    assert abgleich(client)["aktualisiert"] == 1
    assert kalender.eintrag(konto, t["outlook_event_id"]).titel == "Begehung Halle 3"
    assert abgleich(client)["aktualisiert"] == 0


def test_p15_aenderung_in_outlook_wird_uebernommen_und_protokolliert(client, testnutzer, kalender):
    p = projekt_anlegen_api(client, "Outlook-Änderung")
    konto = verbinden(client)
    t = aufgabe(client, art="termin", titel="Abstimmung", projekt_id=p["id"], beginn=f"{tag(4)}T14:00:00+01:00")
    abgleich(client)
    eid = client.get(f"{API}/aufgaben/{t['id']}").json()["outlook_event_id"]
    kalender.outlook_aendern(konto, eid, beginn=f"{tag(4)}T16:00:00+01:00", ort="Online")
    assert abgleich(client)["uebernommen"] == 1
    neu = client.get(f"{API}/aufgaben/{t['id']}").json()
    assert datetime.fromisoformat(neu["beginn"]) == datetime.fromisoformat(f"{tag(4)}T16:00:00+01:00") and neu["ort"] == "Online"
    letzte = protokoll(t["id"])[-1]
    assert letzte[0] == "UPDATE" and letzte[1]["ort"] is None and letzte[2]["ort"] == "Online"  # alter Stand bleibt im Protokoll
    assert abgleich(client) == {"angelegt": 0, "aktualisiert": 0, "uebernommen": 0, "konflikte": 0, "in_outlook_geloescht": 0, "geloescht_nachgeholt": 0}


def test_p15_konflikt_juengere_aenderung_gewinnt_mit_hinweis(client, testnutzer, kalender):
    p = projekt_anlegen_api(client, "Konfliktprojekt")
    konto = verbinden(client)
    a1 = aufgabe(client, titel="Angebot nachfassen", projekt_id=p["id"], faellig_am=tag(2))
    a2 = aufgabe(client, titel="Muster schicken", projekt_id=p["id"], faellig_am=tag(2))
    abgleich(client)
    e1 = client.get(f"{API}/aufgaben/{a1['id']}").json()["outlook_event_id"]
    e2 = client.get(f"{API}/aufgaben/{a2['id']}").json()["outlook_event_id"]
    # a1: erst Outlook (älter), dann CRM (jünger) -> CRM gewinnt
    kalender.outlook_aendern(konto, e1, geaendert_am=datetime.now(UTC) - timedelta(hours=1), titel="Outlook-Titel alt")
    client.patch(f"{API}/aufgaben/{a1['id']}", json={"titel": "CRM-Titel neu"})
    # a2: erst CRM, dann Outlook (jünger) -> Outlook gewinnt
    client.patch(f"{API}/aufgaben/{a2['id']}", json={"titel": "CRM-Titel alt"})
    kalender.outlook_aendern(konto, e2, geaendert_am=datetime.now(UTC) + timedelta(minutes=5), titel="Outlook-Titel neu", datum=tag(6))
    e = abgleich(client)
    assert e["konflikte"] == 2
    assert client.get(f"{API}/aufgaben/{a1['id']}").json()["titel"] == "CRM-Titel neu"
    assert kalender.eintrag(konto, e1).titel == "CRM-Titel neu"
    a2neu = client.get(f"{API}/aufgaben/{a2['id']}").json()
    assert a2neu["titel"] == "Outlook-Titel neu" and a2neu["faellig_am"] == tag(6)
    assert protokoll(a2["id"])[-1][1]["titel"] == "CRM-Titel alt"  # überschriebener CRM-Stand im Protokoll
    h = hinweise("kalender_konflikt")
    assert {x[1] for x in h} == {a1["id"], a2["id"]} and all(x[0] == benutzer_id("TVK") for x in h)
    h1 = next(x for x in h if x[1] == a1["id"])
    assert "Outlook-Titel alt" in h1[3] and h1[2].startswith(f"kal_konflikt:{a1['id']}:")  # überschriebener Outlook-Stand im Hinweis
    assert abgleich(client)["konflikte"] == 0 and len(hinweise("kalender_konflikt")) == 2


def test_p15_in_outlook_geloescht_aufgabe_bleibt_mit_hinweis(client, testnutzer, kalender):
    p = projekt_anlegen_api(client, "Outlook-Löschung")
    konto = verbinden(client)
    a = aufgabe(client, titel="Rückruf", projekt_id=p["id"], faellig_am=tag(1))
    abgleich(client)
    eid = client.get(f"{API}/aufgaben/{a['id']}").json()["outlook_event_id"]
    kalender.outlook_loeschen(konto, eid)
    assert abgleich(client)["in_outlook_geloescht"] == 1
    neu = client.get(f"{API}/aufgaben/{a['id']}").json()
    assert neu["outlook_event_id"] is None and neu["titel"] == "Rückruf"
    assert hinweise("kalender_geloescht")[0][2] == f"kal_geloescht:{a['id']}:{eid}"
    with neue_sitzung() as s:  # kein Merker (11.11, Punkt 1): outlook_aenderung leer, Abgleichzeit = Änderungszeit
        z = s.execute(text("SELECT outlook_aenderung, outlook_sync_am = geaendert_am FROM aufgabe WHERE id = :i"), {"i": a["id"]}).one()
    assert z == (None, True)
    assert abgleich(client)["angelegt"] == 0  # nicht sofort wieder eingetragen
    client.patch(f"{API}/aufgaben/{a['id']}", json={"faellig_am": tag(3)})  # erst nach einer CRM-Änderung
    assert abgleich(client)["angelegt"] == 1


def test_p15_delete_aufgabe_loescht_in_outlook_und_job_holt_ausfall_nach(client, testnutzer, kalender):
    p = projekt_anlegen_api(client, "Löschprojekt")
    konto = verbinden(client)
    a = aufgabe(client, titel="Wird gelöscht", projekt_id=p["id"], faellig_am=tag(2))
    b = aufgabe(client, titel="Wird bei Ausfall gelöscht", projekt_id=p["id"], faellig_am=tag(2))
    abgleich(client)
    ea = client.get(f"{API}/aufgaben/{a['id']}").json()["outlook_event_id"]
    eb = client.get(f"{API}/aufgaben/{b['id']}").json()["outlook_event_id"]
    assert client.delete(f"{API}/aufgaben/{a['id']}").status_code == 204
    assert client.get(f"{API}/aufgaben/{a['id']}").status_code == 404
    assert kalender.eintrag(konto, ea) is None
    assert protokoll(a["id"])[-1][0] == "DELETE"
    # Outlook nicht erreichbar: API trotzdem 204, Eintrag bleibt vorerst
    TestKalender.NICHT_ERREICHBAR = True
    assert client.delete(f"{API}/aufgaben/{b['id']}").status_code == 204
    assert kalender.eintrag(konto, eb) is not None
    TestKalender.NICHT_ERREICHBAR = False
    e = outlook_abgleichen()["kalender"]
    assert e[0]["geloescht_nachgeholt"] == 1 and kalender.eintrag(konto, eb) is None
    assert outlook_abgleichen()["kalender"][0]["geloescht_nachgeholt"] == 0  # idempotent


def test_p15_wechsel_des_verantwortlichen_verschiebt_den_eintrag(client, testnutzer, kalender):
    p = projekt_anlegen_api(client, "Wechselprojekt")
    konto_tid = verbinden(client, "TID")
    konto_tvk = verbinden(client, "TVK")
    a = aufgabe(client, art="termin", titel="Übergabe", projekt_id=p["id"], beginn=f"{tag(2)}T08:00:00+01:00")
    abgleich(client)
    alt = client.get(f"{API}/aufgaben/{a['id']}").json()["outlook_event_id"]
    r = client.patch(f"{API}/aufgaben/{a['id']}", json={"verantwortlich_id": benutzer_id("TID")})
    assert r.status_code == 200 and r.json()["outlook_event_id"] is None
    assert kalender.eintrag(konto_tvk, alt) is None
    outlook_abgleichen()
    neu = client.get(f"{API}/aufgaben/{a['id']}").json()["outlook_event_id"]
    assert neu and neu != alt and kalender.eintrag(konto_tid, neu).titel == "Übergabe"
    assert kalender.eintraege(konto_tvk) == []


def test_p15_nur_crm_eintraege_und_ohne_verbindung_409_graph_503(client, testnutzer, kalender, monkeypatch):
    p = projekt_anlegen_api(client, "Nur CRM")
    als(client, "TVK")
    assert client.post(f"{API}/integrationen/outlook/kalender/abgleichen").json()["code"] == "nicht_verbunden"
    konto = verbinden(client)
    aufgabe(client, titel="CRM-Aufgabe", projekt_id=p["id"], faellig_am=tag(1))
    from app.integrationen.m365 import TerminDaten

    kalender.termin_schreiben(konto, None, TerminDaten(titel="Privater Termin", beschreibung=None, ort=None, ganztaegig=True, datum=datetime.now().date()))
    abgleich(client)
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM aufgabe")).scalar_one() == 1  # Outlook-Termin kommt nicht ins CRM
    # Löschen ohne Outlook-Konfiguration (graph): trotzdem 204
    a = client.get(f"{API}/aufgaben").json()["eintraege"][0]
    monkeypatch.setattr(einstellungen(), "m365_adapter", "graph")
    r = client.post(f"{API}/integrationen/outlook/kalender/abgleichen")
    assert r.status_code == 503 and r.json()["code"] == "m365_nicht_konfiguriert"
    assert client.delete(f"{API}/aufgaben/{a['id']}").status_code == 204


def test_p15_delete_rechte(client, testnutzer, kalender):
    p = projekt_anlegen_api(client, "Löschrechte")
    als(client, "TVK")
    a = aufgabe(client, titel="Fremd", projekt_id=p["id"])
    als(client, "TEA")
    assert client.delete(f"{API}/aufgaben/{a['id']}").status_code in (403, 404)
    als(client, "TVK")
    assert client.delete(f"{API}/aufgaben/999999").status_code == 404


def test_p15_teilausfall_beim_schreiben_erzeugt_keine_doppelten_eintraege(client, testnutzer, kalender, monkeypatch):
    """Schlägt das Schreiben mitten im Abgleich fehl, bleiben die schon geschriebenen Verknüpfungen erhalten."""
    p = projekt_anlegen_api(client, "Teilausfall")
    konto = verbinden(client)
    for i in range(3):
        aufgabe(client, titel=f"Aufgabe {i}", projekt_id=p["id"], faellig_am=tag(i + 1))
    original = TestKalender.termin_schreiben
    aufrufe = {"n": 0}

    def wackelig(self, *args, **kwargs):
        aufrufe["n"] += 1
        if aufrufe["n"] == 2:
            raise ConnectionError("Outlook weg (simuliert)")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(TestKalender, "termin_schreiben", wackelig)
    outlook_abgleichen()
    monkeypatch.setattr(TestKalender, "termin_schreiben", original)
    outlook_abgleichen()
    assert len(kalender.eintraege(konto)) == 3
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM aufgabe WHERE outlook_event_id IS NOT NULL")).scalar_one() == 3



def _verbindung(benutzer) -> tuple:
    with neue_sitzung() as s:
        return s.execute(
            text("SELECT kalender_nachgeholt_bis, verbunden_am FROM benutzer_verbindung WHERE benutzer_id = :b"), {"b": benutzer}
        ).one()


def test_p15_nachholen_nach_ausfall_ueber_zwei_tage_und_stand_nur_bei_erfolg(client, testnutzer, kalender, monkeypatch):
    """11.11, Punkt 2: Stand je Konto statt festem Fenster; bei Fehler bleibt er, nach Erfolg = Startzeit des Laufs."""
    p = projekt_anlegen_api(client, "Langer Ausfall")
    konto = verbinden(client)
    tvk = benutzer_id("TVK")
    a = aufgabe(client, titel="Bei Ausfall gelöscht", projekt_id=p["id"], faellig_am=tag(2))
    abgleich(client)
    stand_vorher = _verbindung(tvk)[0]
    assert stand_vorher is not None
    eid = client.get(f"{API}/aufgaben/{a['id']}").json()["outlook_event_id"]
    TestKalender.NICHT_ERREICHBAR = True
    assert client.delete(f"{API}/aufgaben/{a['id']}").status_code == 204
    outlook_abgleichen()  # Outlook weiter weg: Stand bleibt
    assert _verbindung(tvk)[0] == stand_vorher
    # Ausfall dauert 3 Tage: Protokoll und Stand zurückdatieren
    with neue_sitzung(kanal="job") as s:
        s.execute(text("SELECT set_config('app.dsgvo', 'schwaerzen', true)"))  # [T-06] Schutz ab 0009
        s.execute(text("UPDATE aenderungsprotokoll SET zeitpunkt = zeitpunkt - interval '3 days' WHERE tabelle = 'aufgabe'"))
        s.execute(text("UPDATE benutzer_verbindung SET kalender_nachgeholt_bis = kalender_nachgeholt_bis - interval '3 days', "
                       "verbunden_am = verbunden_am - interval '4 days' WHERE benutzer_id = :b"), {"b": tvk})
        s.commit()
    TestKalender.NICHT_ERREICHBAR = False
    with neue_sitzung() as s:
        vor_lauf = s.execute(text("SELECT clock_timestamp()")).scalar_one()
    e = outlook_abgleichen()["kalender"][0]
    assert e["geloescht_nachgeholt"] == 1 and kalender.eintrag(konto, eid) is None
    nach = _verbindung(tvk)[0]
    assert nach >= vor_lauf  # Startzeit des Laufs
    # zweiter Lauf: nichts mehr in der Überlappung -> termin_loeschen wird nicht aufgerufen
    aufrufe = []
    original = TestKalender.termin_loeschen
    monkeypatch.setattr(TestKalender, "termin_loeschen", lambda self, k, ev: aufrufe.append(ev) or original(self, k, ev))
    outlook_abgleichen()
    assert aufrufe == []


@pytest.mark.anforderung("T-06")
def test_p15_t06_nur_nachgeholt_bis_gesetzt_ergibt_keinen_protokolleintrag(client, testnutzer, kalender):
    verbinden(client)
    with neue_sitzung() as s:
        vorher = s.execute(text("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'benutzer_verbindung'")).scalar_one()
    abgleich(client)
    abgleich(client)
    with neue_sitzung() as s:
        nachher = s.execute(text("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'benutzer_verbindung'")).scalar_one()
    assert _verbindung(benutzer_id("TVK"))[0] is not None and nachher == vorher

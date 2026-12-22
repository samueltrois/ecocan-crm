"""Abnahme P-15 bis P-19 (Prio 2/3): Outlook-Kalender, Energie/CO₂ und Referenzliste, Förderungen, Reklamationen
und Garantie, KI-Abschlusschance. Fremdsysteme nur im Testmodus (Adapter `test`); je Dienst prüft ein Test, dass
die echte Anbindung konfigurierbar ist (503 bis Zugangsdaten vorliegen). Nur erfundene Testdaten [T-07].

Auslöser außerhalb der API: Worker-Jobs mit Stichtag (`app.worker.jobs`) und die Outlook-Simulation des
Test-Adapters (`TestKalender.outlook_aendern/outlook_loeschen`, eine „Änderung in Outlook“)."""

from datetime import date, timedelta

import pytest

from app.integrationen.m365 import TestKalender
from app.worker.jobs import fristen_erinnern, ki_abschlusschance_bewerten
from tests.abnahme._basis import (
    API,
    als,
    benachrichtigungen,
    fehlercode,
    neue_firma,
    projekt_neu,
    protokoll,
    rechte_setzen,
    tag,
)


@pytest.fixture
def kalender(umgebung, tmp_path):
    umgebung(M365_ADAPTER="test", M365_TEST_KALENDER=str(tmp_path / "kalender.json"))
    TestKalender.NICHT_ERREICHBAR = False
    yield TestKalender()
    TestKalender.NICHT_ERREICHBAR = False


# ---------------------------------------------------------------- P-15


def _verbinden(client, kuerzel="TVK") -> str:
    als(client, kuerzel)
    r = client.post(f"{API}/integrationen/outlook/verbinden")
    assert r.status_code == 201, r.text
    return r.json()["konto"]


def _abgleich(client) -> dict:
    r = client.post(f"{API}/integrationen/outlook/kalender/abgleichen")
    assert r.status_code == 200, r.text
    return r.json()


def test_abnahme_p15_kalenderabgleich_crm_nach_outlook(client, testnutzer, kalender):
    """Testmodus: Aufgaben und Termine des CRM erscheinen im Outlook-Kalender, Änderungen und Löschungen folgen."""
    p = projekt_neu(client, "Abnahme Kalenderprojekt")
    konto = _verbinden(client)
    t = client.post(f"{API}/aufgaben", json={"art": "termin", "titel": "Abnahme Baubesprechung", "beginn": f"{tag(3)}T09:00:00+01:00",
                                             "ende": f"{tag(3)}T10:30:00+01:00", "ort": "Halle 3", "projekt_id": p["id"]}).json()
    a = client.post(f"{API}/aufgaben", json={"art": "aufgabe", "titel": "Abnahme Angebot schicken", "faellig_am": tag(2), "projekt_id": p["id"]}).json()
    erg = _abgleich(client)
    assert erg["angelegt"] == 2
    t_evt = client.get(f"{API}/aufgaben/{t['id']}").json()["outlook_event_id"]
    a_evt = client.get(f"{API}/aufgaben/{a['id']}").json()["outlook_event_id"]
    assert t_evt and a_evt
    ev = kalender.eintrag(konto, t_evt)
    assert ev.titel == "Abnahme Baubesprechung" and ev.ort == "Halle 3" and ev.beginn.date().isoformat() == tag(3)
    assert kalender.eintrag(konto, a_evt).ganztaegig is True
    # zweiter Abgleich ohne Änderung: nichts Neues (keine Doppeleinträge)
    erg = _abgleich(client)
    assert erg["angelegt"] == 0 and len(kalender.eintraege(konto)) == 2
    # Änderung im CRM -> Outlook
    r = client.patch(f"{API}/aufgaben/{t['id']}", json={"titel": "Abnahme Baubesprechung verschoben", "beginn": f"{tag(4)}T09:00:00+01:00",
                                                        "ende": f"{tag(4)}T10:00:00+01:00"})
    assert r.status_code == 200, r.text
    assert _abgleich(client)["aktualisiert"] == 1
    ev = kalender.eintrag(konto, t_evt)
    assert ev.titel == "Abnahme Baubesprechung verschoben" and ev.beginn.date().isoformat() == tag(4)
    # Löschen im CRM -> auch in Outlook weg
    assert client.delete(f"{API}/aufgaben/{a['id']}").status_code == 204
    assert kalender.eintrag(konto, a_evt) is None


def test_abnahme_p15_kalenderabgleich_outlook_nach_crm(client, testnutzer, kalender):
    """Testmodus: Änderung in Outlook wird ins CRM übernommen (protokolliert), Löschung in Outlook löscht nicht im CRM."""
    p = projekt_neu(client, "Abnahme Kalender Rückweg")
    konto = _verbinden(client)
    t = client.post(f"{API}/aufgaben", json={"art": "termin", "titel": "Abnahme Begehung", "beginn": f"{tag(5)}T08:00:00+01:00",
                                             "ende": f"{tag(5)}T09:00:00+01:00", "projekt_id": p["id"]}).json()
    _abgleich(client)
    evt = client.get(f"{API}/aufgaben/{t['id']}").json()["outlook_event_id"]
    neu_beginn = date.today() + timedelta(days=6)
    kalender.outlook_aendern(konto, evt, titel="Abnahme Begehung (in Outlook verschoben)",
                             beginn=f"{neu_beginn.isoformat()}T13:00:00+01:00", ende=f"{neu_beginn.isoformat()}T14:00:00+01:00")
    erg = _abgleich(client)
    assert erg["uebernommen"] == 1
    a = client.get(f"{API}/aufgaben/{t['id']}").json()
    assert a["titel"] == "Abnahme Begehung (in Outlook verschoben)" and a["faellig"] == neu_beginn.isoformat()
    assert any(e["aktion"] == "UPDATE" and (e["neu"] or {}).get("titel", "").endswith("verschoben)") for e in protokoll("aufgabe", t["id"]))
    # in Outlook gelöscht -> Aufgabe bleibt im CRM, Hinweis an den Verantwortlichen
    kalender.outlook_loeschen(konto, evt)
    erg = _abgleich(client)
    assert erg["in_outlook_geloescht"] == 1
    a = client.get(f"{API}/aufgaben/{t['id']}")
    assert a.status_code == 200 and a.json()["outlook_event_id"] is None
    assert len(benachrichtigungen(client, "TVK", "kalender_geloescht")) == 1


def test_abnahme_p15_konflikt_juengere_aenderung_gewinnt(client, testnutzer, kalender):
    p = projekt_neu(client, "Abnahme Kalender Konflikt")
    konto = _verbinden(client)
    t = client.post(f"{API}/aufgaben", json={"art": "aufgabe", "titel": "Abnahme Konflikt", "faellig_am": tag(5), "projekt_id": p["id"]}).json()
    _abgleich(client)
    evt = client.get(f"{API}/aufgaben/{t['id']}").json()["outlook_event_id"]
    # CRM ändert zuerst, Outlook danach (jünger) -> Outlook gewinnt
    assert client.patch(f"{API}/aufgaben/{t['id']}", json={"titel": "Abnahme Konflikt CRM"}).status_code == 200
    from datetime import UTC, datetime

    kalender.outlook_aendern(konto, evt, geaendert_am=datetime.now(UTC) + timedelta(minutes=5), titel="Abnahme Konflikt Outlook")
    erg = _abgleich(client)
    assert erg["konflikte"] == 1
    assert client.get(f"{API}/aufgaben/{t['id']}").json()["titel"] == "Abnahme Konflikt Outlook"
    assert len(benachrichtigungen(client, "TVK", "kalender_konflikt")) == 1


def test_abnahme_p15_outlook_echt_nicht_konfiguriert(client, testnutzer, kalender, umgebung):
    _verbinden(client, "TID")  # im Testmodus verbunden, dann auf die echte Anbindung umgestellt
    umgebung(M365_ADAPTER="graph")
    als(client, "TVK")
    r = client.post(f"{API}/integrationen/outlook/verbinden")
    assert r.status_code == 503 and fehlercode(r) == "m365_nicht_konfiguriert"
    als(client, "TID")
    r = client.post(f"{API}/integrationen/outlook/kalender/abgleichen")
    assert r.status_code == 503 and fehlercode(r) == "m365_nicht_konfiguriert"
    s = {a["dienst"]: a for a in client.get(f"{API}/system/adapter").json()["adapter"]}
    assert s["m365"]["adapter"] == "graph" and s["m365"]["bereit"] is False and "P-15" in s["m365"]["kennungen"]


# ---------------------------------------------------------------- P-16


def test_abnahme_p16_energie_und_co2_einsparung_je_projekt(client, testnutzer):
    p = projekt_neu(client, "Abnahme Energie", verbrauch_alt_kwh_jahr=120000, verbrauch_neu_kwh_jahr=45000, co2_faktor_g_kwh=250)
    assert p["einsparung_kwh_jahr"] == 75000.0
    assert p["einsparung_co2_kg_jahr"] == 18750.0  # 75000 kWh × 250 g = 18750 kg
    r = client.patch(f"{API}/projekte/{p['id']}", json={"verbrauch_neu_kwh_jahr": 60000})
    assert r.json()["einsparung_kwh_jahr"] == 60000.0 and r.json()["einsparung_co2_kg_jahr"] == 15000.0
    # ohne Faktor keine erfundene CO2-Zahl
    q = projekt_neu(client, "Abnahme Energie ohne Faktor", verbrauch_alt_kwh_jahr=1000, verbrauch_neu_kwh_jahr=400)
    assert q["einsparung_kwh_jahr"] == 600.0 and q["einsparung_co2_kg_jahr"] is None
    r = client.patch(f"{API}/projekte/{q['id']}", json={"verbrauch_alt_kwh_jahr": -1})
    assert r.status_code == 422
    # Standardfaktor (nur wenn festgelegt) wird bei Neuanlage übernommen, spätere Änderung ändert nichts rückwirkend
    als(client, "TGF")
    assert client.patch(f"{API}/einstellungen/co2_faktor_g_kwh_standard", json={"wert": 200}).status_code == 200
    s = projekt_neu(client, "Abnahme Energie Standardfaktor", verbrauch_alt_kwh_jahr=1000, verbrauch_neu_kwh_jahr=500)
    assert s["co2_faktor_g_kwh"] == 200 and s["einsparung_co2_kg_jahr"] == 100.0
    als(client, "TGF")
    assert client.patch(f"{API}/einstellungen/co2_faktor_g_kwh_standard", json={"wert": 300}).status_code == 200
    assert client.get(f"{API}/projekte/{s['id']}").json()["einsparung_co2_kg_jahr"] == 100.0


def test_abnahme_p16_referenzliste_auf_knopfdruck(client, testnutzer):
    kunde = neue_firma(client, "Abnahme Referenzkunde GmbH", ort="Graz")
    ref1 = projekt_neu(client, "Abnahme Referenz Halle", firma_id=kunde["id"], verbrauch_alt_kwh_jahr=100000,
                       verbrauch_neu_kwh_jahr=40000, co2_faktor_g_kwh=250, als_referenz_freigegeben=True, umsetzung_von="2026-01-01",
                       umsetzung_bis="2026-10-31")
    ref2 = projekt_neu(client, "Abnahme Referenz ohne Faktor", verbrauch_alt_kwh_jahr=5000, verbrauch_neu_kwh_jahr=2000,
                       als_referenz_freigegeben=True)
    nicht_frei = projekt_neu(client, "Abnahme Ohne Zustimmung", verbrauch_alt_kwh_jahr=9, verbrauch_neu_kwh_jahr=1)
    offen = projekt_neu(client, "Abnahme Noch offen", als_referenz_freigegeben=True)
    for p in (ref1, ref2, nicht_frei):
        assert client.patch(f"{API}/projekte/{p['id']}", json={"phase": "abgeschlossen"}).status_code == 200
    r = client.get(f"{API}/referenzliste")
    assert r.status_code == 200, r.text
    rl = r.json()
    ids = [e["projekt_id"] for e in rl["eintraege"]]
    assert set(ids) == {ref1["id"], ref2["id"]} and offen["id"] not in ids
    e1 = next(e for e in rl["eintraege"] if e["projekt_id"] == ref1["id"])
    assert e1["auftraggeber"]["id"] == kunde["id"] and e1["ort"] == "Graz"
    assert (e1["einsparung_kwh_jahr"], e1["einsparung_co2_kg_jahr"], e1["co2_faktor_fehlt"]) == (60000.0, 15000.0, False)
    e2 = next(e for e in rl["eintraege"] if e["projekt_id"] == ref2["id"])
    assert e2["co2_faktor_fehlt"] is True and e2["einsparung_co2_kg_jahr"] is None
    assert rl["summe"]["einsparung_kwh_jahr"] == 63000.0 and rl["summe"]["projekte"] == 2 and rl["summe"]["projekte_mit_co2"] == 1
    # als Datei: Excel und PDF
    x = client.get(f"{API}/referenzliste", params={"format": "xlsx"})
    assert x.status_code == 200 and x.content[:2] == b"PK" and "attachment" in x.headers["content-disposition"]
    pdf = client.get(f"{API}/referenzliste", params={"format": "pdf"})
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and "attachment" in pdf.headers["content-disposition"]
    import io

    from openpyxl import load_workbook

    zellen = " ".join(str(c.value) for row in load_workbook(io.BytesIO(x.content)).active.iter_rows() for c in row if c.value is not None)
    assert "Abnahme Referenz Halle" in zellen and "Faktor fehlt" in zellen and "Abnahme Ohne Zustimmung" not in zellen
    # R-02: nur sichtbare Projekte
    rechte_setzen(client, "TEA", {"firma.lesen_alle": False})
    als(client, "TEA")
    assert client.get(f"{API}/referenzliste").json()["eintraege"] == []


# ---------------------------------------------------------------- P-17


def test_abnahme_p17_foerderungen_je_projekt_mit_fristen(client, testnutzer):
    p = projekt_neu(client, "Abnahme Förderprojekt")
    antrag = date.today() + timedelta(days=30)
    nachweis = date.today() + timedelta(days=200)
    r = client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "frist_antrag": antrag.isoformat(),
                                                 "frist_nachweis": nachweis.isoformat(), "betrag_beantragt": 12000, "notiz": "Programm Beispiel"})
    assert r.status_code == 201, r.text
    f = r.json()
    assert f["status"] == "geplant" and f["naechste_frist"] == {"art": "antrag", "datum": antrag.isoformat(), "tage": 30}
    assert [x["id"] for x in client.get(f"{API}/foerderungen", params={"projekt_id": p["id"]}).json()["eintraege"]] == [f["id"]]
    # Erinnerung an den Verantwortlichen vor der Frist, nicht doppelt
    fristen_erinnern(antrag - timedelta(days=8))
    assert benachrichtigungen(client, "TVK", "foerderung_frist") == []
    fristen_erinnern(antrag - timedelta(days=7))
    fristen_erinnern(antrag - timedelta(days=7))
    e = benachrichtigungen(client, "TVK", "foerderung_frist")
    assert len(e) == 1 and e[0]["bezug_id"] == f["id"] and e[0]["projekt_id"] == p["id"]
    # beantragt -> Nachweisfrist ist die nächste Frist
    als(client, "TVK")
    r = client.patch(f"{API}/foerderungen/{f['id']}", json={"status": "beantragt"})
    assert r.status_code == 200 and r.json()["naechste_frist"]["art"] == "nachweis"
    fristen_erinnern(nachweis - timedelta(days=2))
    assert len(benachrichtigungen(client, "TVK", "foerderung_frist")) == 2
    # abgelehnt -> keine Frist mehr
    als(client, "TVK")
    r = client.patch(f"{API}/foerderungen/{f['id']}", json={"status": "abgelehnt"})
    assert r.status_code == 200 and r.json()["naechste_frist"] is None
    r = client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "gibtsnicht"})
    assert r.status_code == 422


# ---------------------------------------------------------------- P-18


def test_abnahme_p18_reklamationen_und_garantiefaelle(client, testnutzer, umgebung, tmp_path):
    umgebung(DATEIEN_VERZEICHNIS=str(tmp_path))
    kunde = neue_firma(client, "Abnahme Reklamation Kunde GmbH")
    lief = neue_firma(client, "Abnahme Reklamation Lieferant AG")
    p = projekt_neu(client, "Abnahme Reklamationsprojekt")
    als(client, "TVK")
    r1 = client.post(f"{API}/reklamationen", json={"art": "reklamation", "firma_id": kunde["id"], "projekt_id": p["id"],
                                                   "beschreibung": "Zwei Leuchten flackern"})
    r2 = client.post(f"{API}/reklamationen", json={"art": "garantiefall", "firma_id": kunde["id"], "projekt_id": p["id"],
                                                   "lieferant_firma_id": lief["id"], "beschreibung": "Treiber defekt nach 14 Monaten"})
    assert r1.status_code == 201 and r2.status_code == 201, (r1.text, r2.text)
    g = r2.json()
    assert g["art"] == "garantiefall" and g["lieferant"]["id"] == lief["id"] and g["offen"] is True and g["gemeldet_am"] == tag(0)
    assert g["verantwortlich"]["kuerzel"] == "TVK"
    arten = {x["art"] for x in client.get(f"{API}/reklamationen", params={"projekt_id": p["id"]}).json()["eintraege"]}
    assert arten == {"reklamation", "garantiefall"}
    nur_g = client.get(f"{API}/reklamationen", params={"art": "garantiefall"}).json()["eintraege"]
    assert [x["id"] for x in nur_g] == [g["id"]]
    # Foto zur Reklamation
    d = client.post(f"{API}/dokumente", data={"reklamation_id": str(g["id"]), "projekt_id": str(p["id"]), "kategorie": "foto"},
                    files={"datei": ("defekt.jpg", b"synthetisches Foto", "image/jpeg")})
    assert d.status_code == 201, d.text
    assert client.get(f"{API}/reklamationen/{g['id']}").json()["dokumente"] == 1
    # erledigen
    r = client.patch(f"{API}/reklamationen/{g['id']}", json={"status": "erledigt"})
    assert r.status_code == 200 and r.json()["offen"] is False and r.json()["erledigt_am"] == tag(0)
    offen = [x["id"] for x in client.get(f"{API}/reklamationen", params={"offen": "true"}).json()["eintraege"]]
    assert offen == [r1.json()["id"]]


def test_abnahme_p18_garantieablauf_je_lieferung_teilweise(client, testnutzer):
    """'Garantieablauf je Lieferung' – Lieferungen kommen erst mit Block B. Über die API nur prüfbar, dass die
    Reklamation eine Lieferung referenzieren kann und unbekannte Lieferungen abgewiesen werden (teilweise)."""
    kunde = neue_firma(client, "Abnahme Garantie Kunde GmbH")
    als(client, "TVK")
    r = client.post(f"{API}/reklamationen", json={"art": "garantiefall", "firma_id": kunde["id"], "lieferung_id": 987654,
                                                  "beschreibung": "Garantiefall zu einer Lieferung"})
    assert r.status_code == 422 and fehlercode(r) == "lieferung_unbekannt"
    als(client, "TGF")
    e = client.get(f"{API}/einstellungen/garantie_monate_standard").json()
    assert e["wert"] == 24


# ---------------------------------------------------------------- P-19


def test_abnahme_p19_ki_bewertung_zusaetzlich_zur_schaetzung(client, testnutzer, umgebung):
    umgebung(KI_ADAPTER="test")
    p = projekt_neu(client, "Abnahme KI Chance", budgetpreis=80000, wahrscheinlichkeit_pct=40, phase="angebot")
    assert p["ki_wahrscheinlichkeit_pct"] is None
    r = client.post(f"{API}/projekte/{p['id']}/ki-bewertung")
    assert r.status_code == 200, r.text
    k = r.json()
    assert 0 <= k["ki_wahrscheinlichkeit_pct"] <= 100 and k["ki_begruendung"] and k["ki_bewertet_am"]
    assert k["wahrscheinlichkeit_pct"] == 40  # Schätzung des Verkäufers bleibt
    assert k["gewichteter_umsatz"] == 32000.0  # Forecast weiter aus der Schätzung des Verkäufers
    # Verkäufer ändert seine Schätzung, KI-Wert bleibt daneben stehen
    r = client.patch(f"{API}/projekte/{p['id']}", json={"wahrscheinlichkeit_pct": 70})
    assert r.json()["wahrscheinlichkeit_pct"] == 70 and r.json()["ki_wahrscheinlichkeit_pct"] == k["ki_wahrscheinlichkeit_pct"]
    # ohne Schreibrecht keine Bewertung
    als(client, "TEA")
    assert client.post(f"{API}/projekte/{p['id']}/ki-bewertung").status_code in (403, 404)


def test_abnahme_p19_naechtliche_bewertung_nur_bei_aenderung(client, testnutzer, umgebung):
    umgebung(KI_ADAPTER="test")
    a = projekt_neu(client, "Abnahme KI Nacht A", phase="verhandlung", budgetpreis=10000, wahrscheinlichkeit_pct=50)
    b = projekt_neu(client, "Abnahme KI Nacht B", phase="anfrage")
    auftrag = projekt_neu(client, "Abnahme KI Auftrag", phase="auftrag")
    ki_abschlusschance_bewerten()
    als(client, "TVK")
    det = {x: client.get(f"{API}/projekte/{x}").json() for x in (a["id"], b["id"], auftrag["id"])}
    assert det[a["id"]]["ki_bewertet_am"] and det[b["id"]]["ki_bewertet_am"]
    assert det[auftrag["id"]]["ki_bewertet_am"] is None  # nur Pipeline
    assert det[a["id"]]["wahrscheinlichkeit_pct"] == 50
    # unverändert -> keine neue Bewertung; geändert -> neu bewertet
    assert client.patch(f"{API}/projekte/{a['id']}", json={"budgetpreis": 20000}).status_code == 200
    ki_abschlusschance_bewerten()
    neu_a = client.get(f"{API}/projekte/{a['id']}").json()["ki_bewertet_am"]
    neu_b = client.get(f"{API}/projekte/{b['id']}").json()["ki_bewertet_am"]
    assert neu_a != det[a["id"]]["ki_bewertet_am"] and neu_b == det[b["id"]]["ki_bewertet_am"]
    # abschaltbar
    als(client, "TGF")
    assert client.patch(f"{API}/einstellungen/ki_bewertung_nachts", json={"wert": False}).status_code == 200
    c = projekt_neu(client, "Abnahme KI aus", phase="angebot")
    ki_abschlusschance_bewerten()
    assert client.get(f"{API}/projekte/{c['id']}").json()["ki_bewertet_am"] is None


def test_abnahme_p19_ki_dienst_nicht_konfiguriert(client, testnutzer, umgebung):
    umgebung(KI_ADAPTER="ollama", OLLAMA_URL="")
    p = projekt_neu(client, "Abnahme KI ohne Dienst", phase="angebot")
    r = client.post(f"{API}/projekte/{p['id']}/ki-bewertung")
    assert r.status_code == 503 and fehlercode(r) == "ki_nicht_konfiguriert"
    assert client.get(f"{API}/projekte/{p['id']}").json()["ki_wahrscheinlichkeit_pct"] is None

"""KI-Bewertung der Abschlusschance zusätzlich zur Schätzung des Verkäufers [P-19] (docs/architektur.md 11.8).

Nur Testadapter (regelbasiert, deterministisch), nur erfundene Testdaten."""

import pytest
from sqlalchemy import text

from app.config import einstellungen
from app.db import neue_sitzung
from app.integrationen.ki import ProjektKennzahlen
from app.integrationen.ki.test import abschlusschance_regeln
from app.worker.jobs import ki_abschlusschance_bewerten
from tests.hilfen import API, als, benutzer_id, projekt_anlegen_api, recht_entziehen

pytestmark = pytest.mark.anforderung("P-19")


def _ki(pid):
    with neue_sitzung() as s:
        return s.execute(
            text("SELECT wahrscheinlichkeit_pct, ki_wahrscheinlichkeit_pct, ki_begruendung, ki_bewertet_am FROM projekt WHERE id = :i"), {"i": pid}
        ).one()


def test_p19_testadapter_regeln_deterministisch():
    k = ProjektKennzahlen(phase="angebot", tage_in_phase=10, tage_seit_letztem_kontakt=3, kontakte_90_tage=4,
                          wiedervorlage_ueberfaellig_tage=0, budget_vorhanden=True, offene_ausschreibung=False)
    a = abschlusschance_regeln(k)
    assert a.pct == 60 and "Grundwert 45" in a.begruendung and a == abschlusschance_regeln(k)
    schlecht = ProjektKennzahlen(phase="anfrage", tage_in_phase=200, tage_seit_letztem_kontakt=None, kontakte_90_tage=0,
                                 wiedervorlage_ueberfaellig_tage=30, budget_vorhanden=False, offene_ausschreibung=True)
    assert abschlusschance_regeln(schlecht).pct == 1  # nie unter 1 % bei offenen Projekten


def test_p19_auf_knopfdruck_ueberschreibt_nie_die_schaetzung_des_verkaeufers(client, testnutzer):
    p = projekt_anlegen_api(client, "KI Projekt", phase="angebot", wahrscheinlichkeit_pct=80, budgetpreis=50000)
    client.post(f"{API}/verlauf", json={"projekt_id": p["id"], "text": "Gespräch zum Angebot"})
    r = client.post(f"{API}/projekte/{p['id']}/ki-bewertung")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["wahrscheinlichkeit_pct"] == 80  # Verkäufer
    assert d["ki_wahrscheinlichkeit_pct"] == 55 and "Grundwert 45" in d["ki_begruendung"] and d["ki_bewertet_am"]
    # Detail liefert beide Werte
    detail = client.get(f"{API}/projekte/{p['id']}").json()
    assert (detail["wahrscheinlichkeit_pct"], detail["ki_wahrscheinlichkeit_pct"]) == (80, 55)
    assert detail["gewichteter_umsatz"] == 40000.0  # Forecast weiter mit der Schätzung des Verkäufers (P-06)
    # Verkäufer ändert seine Schätzung -> KI-Wert bleibt, bis neu bewertet wird
    assert client.patch(f"{API}/projekte/{p['id']}", json={"wahrscheinlichkeit_pct": 30}).json()["ki_wahrscheinlichkeit_pct"] == 55
    assert _ki(p["id"])[0] == 30


def test_p19_rechte_sichtbarkeit_und_503(client, testnutzer, monkeypatch):
    p = projekt_anlegen_api(client, "KI Rechte")
    als(client, "TEA")
    assert client.post(f"{API}/projekte/{p['id']}/ki-bewertung").status_code == 403
    recht_entziehen(client, "TID", "firma.lesen_alle")
    als(client, "TID")
    assert client.post(f"{API}/projekte/{p['id']}/ki-bewertung").status_code == 404
    monkeypatch.setattr(einstellungen(), "ki_adapter", "ollama")
    als(client, "TVK")
    r = client.post(f"{API}/projekte/{p['id']}/ki-bewertung")
    assert r.status_code == 503 and r.json()["code"] == "ki_nicht_konfiguriert"
    assert _ki(p["id"])[1] is None


def test_p19_nachts_nur_geaenderte_pipeline_projekte_und_abschaltbar(client, testnutzer):
    a = projekt_anlegen_api(client, "Nacht Anfrage", wahrscheinlichkeit_pct=20)
    b = projekt_anlegen_api(client, "Nacht Verhandlung", phase="verhandlung")
    auftrag = projekt_anlegen_api(client, "Nacht Auftrag", phase="auftrag")  # keine Pipeline
    assert ki_abschlusschance_bewerten() == {"aktiv": True, "bewertet": 2, "fehler": 0}
    erst = _ki(a["id"])
    assert erst[0] == 20 and erst[1] is not None and _ki(b["id"])[1] is not None and _ki(auftrag["id"])[1] is None
    # unverändert -> nicht erneut bewertet
    assert ki_abschlusschance_bewerten()["bewertet"] == 0
    assert _ki(a["id"])[3] == erst[3]
    # Projektänderung bzw. neuer Verlaufseintrag -> erneut bewertet
    als(client, "TVK")
    client.patch(f"{API}/projekte/{a['id']}", json={"budgetpreis": 1000})
    client.post(f"{API}/verlauf", json={"projekt_id": b["id"], "text": "Neuer Kontakt"})
    assert ki_abschlusschance_bewerten()["bewertet"] == 2
    assert _ki(a["id"])[0] == 20  # Schätzung des Verkäufers bleibt
    # abschaltbar
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE einstellung SET wert = 'false'::jsonb WHERE schluessel = 'ki_bewertung_nachts'"))
        s.commit()
    client.patch(f"{API}/projekte/{a['id']}", json={"budgetpreis": 2000})
    assert ki_abschlusschance_bewerten() == {"aktiv": False, "bewertet": 0, "fehler": 0}
    assert benutzer_id("TVK")


def test_p19_nachts_ohne_konfigurierten_ki_dienst_kein_absturz(client, testnutzer, monkeypatch):
    projekt_anlegen_api(client, "Nacht ohne KI")
    monkeypatch.setattr(einstellungen(), "ki_adapter", "anthropic")
    e = ki_abschlusschance_bewerten()
    assert e["bewertet"] == 0 and e["hinweis"] == "ki_nicht_konfiguriert"


def test_p19_k14_nachfass_mail_quelle_system_ist_kein_kontakt(client, testnutzer):
    """(12.16) Eine automatische Nachfass-Mail (quelle system) ändert weder die Tage seit dem letzten Kontakt
    noch die Zahl der Kontakte in 90 Tagen."""
    from app.ki_bewertung import kennzahlen

    p = projekt_anlegen_api(client, "KI Nachfass", phase="angebot")
    with neue_sitzung(kanal="job") as s:
        for quelle, art, tage in (("manuell", "telefon", 20), ("system", "email", 0), ("system", "email", 3)):
            s.execute(text(
                "INSERT INTO verlaufseintrag (projekt_id, art_id, zeitpunkt, betreff, quelle, erfasst_von) VALUES "
                "(:p, (SELECT id FROM auswahlwert WHERE liste = 'verlaufsart' AND code = :art), now() - make_interval(days => :t), "
                "'Eintrag', :q, :b)"), {"p": p["id"], "art": art, "t": tage, "q": quelle, "b": benutzer_id("TVK")})
        s.commit()
        k = kennzahlen(s, p["id"])
    assert k.tage_seit_letztem_kontakt == 20 and k.kontakte_90_tage == 1
    # nur automatische Einträge: noch kein Kontakt
    q = projekt_anlegen_api(client, "KI nur Nachfass", phase="angebot")
    with neue_sitzung(kanal="job") as s:
        s.execute(text("INSERT INTO verlaufseintrag (projekt_id, art_id, zeitpunkt, betreff, quelle) VALUES "
                       "(:p, (SELECT id FROM auswahlwert WHERE liste = 'verlaufsart' AND code = 'email'), now(), 'Nachfass', 'system')"),
                  {"p": q["id"]})
        s.commit()
        k = kennzahlen(s, q["id"])
    assert k.tage_seit_letztem_kontakt is None and k.kontakte_90_tage == 0

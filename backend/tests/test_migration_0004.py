"""Migration 0004 (docs/architektur.md 11.11) [P-15] [P-17] [P-18] [T-06] [T-02].

upgrade -> downgrade -> upgrade auf einer Datenbank mit Merker-Aufgaben und Verbindungen. Nur synthetische Daten.
"""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.config import BACKEND_DIR
from app.db import neue_sitzung
from tests.hilfen import alembic_head

FAELLIG_0003 = (
    "SELECT count(*) FROM aufgabe WHERE outlook_event_id IS NULL AND erledigt_am IS NULL "
    "AND (faellig_am IS NOT NULL OR beginn IS NOT NULL) AND (outlook_aenderung IS NULL "
    "OR (outlook_aenderung = 'in_outlook_geloescht' AND geaendert_am > outlook_sync_am))"
)
FAELLIG_0004 = (
    "SELECT count(*) FROM aufgabe WHERE outlook_event_id IS NULL AND erledigt_am IS NULL "
    "AND (faellig_am IS NOT NULL OR beginn IS NOT NULL) AND (outlook_sync_am IS NULL OR geaendert_am > outlook_sync_am)"
)


def _cfg() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["logging"] = False
    return cfg


def _wert(sql: str):
    with neue_sitzung() as s:
        return s.execute(text(sql)).scalar()


@pytest.mark.anforderung("T-02")
def test_t02_kopf_ist_0004():
    assert alembic_head() == "0004"


@pytest.mark.anforderung("P-15")
def test_p15_migration_0004_hin_zurueck_hin_mit_merker_und_verbindungen():
    cfg = _cfg()
    command.downgrade(cfg, "0003")
    try:
        with neue_sitzung(kanal="job") as s:
            b = s.execute(text(
                "INSERT INTO benutzer (kuerzel, vorname, nachname, rollenvorlage_id, ist_verkaeufer) VALUES "
                "('MGK', 'Mig', 'Kalender', (SELECT id FROM rollenvorlage WHERE code = 'verkauf'), true) RETURNING id"
            )).scalar_one()
            s.execute(text("INSERT INTO benutzer_verbindung (benutzer_id, dienst, konto, delta_kalender) "
                           "VALUES (:b, 'microsoft365', 'mgk@beispiel.test', 'd-1')"), {"b": b})
            p = s.execute(text(
                "INSERT INTO projekt (name, phase_id) VALUES ('Migration 0004', "
                "(SELECT id FROM auswahlwert WHERE liste = 'projektphase' AND code = 'abgeschlossen')) RETURNING id"
            )).scalar_one()
            ids = {}
            for name in ("geloescht_unveraendert", "geloescht_geaendert", "neu"):
                ids[name] = s.execute(text(
                    "INSERT INTO aufgabe (art, titel, faellig_am, verantwortlich_id, projekt_id) "
                    "VALUES ('aufgabe', :t, current_date + 3, :b, :p) RETURNING id"), {"t": name, "b": b, "p": p}).scalar_one()
            s.commit()
        with neue_sitzung(kanal="job") as s:  # Stand wie im 0003-Code: Merker mit Abgleichzeit = Änderungszeit
            s.execute(text("UPDATE aufgabe SET outlook_aenderung = 'in_outlook_geloescht', outlook_sync_am = now() WHERE id = :i"),
                      {"i": ids["geloescht_unveraendert"]})
            s.execute(text("UPDATE aufgabe SET outlook_aenderung = 'in_outlook_geloescht', "
                           "outlook_sync_am = now() - interval '1 hour' WHERE id = :i"), {"i": ids["geloescht_geaendert"]})
            s.commit()
        vorher = _wert(FAELLIG_0003)
        assert vorher == 2  # geändert nach Löschung + neue Aufgabe

        with neue_sitzung(kanal="job") as s:  # unbestätigter Startwert aus 0003
            s.execute(text("UPDATE einstellung SET wert = '3'::jsonb WHERE schluessel = 'wiedervorlage_warnung_tage'"))
            s.commit()
        command.upgrade(cfg, "0004")
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'wiedervorlage_warnung_tage'") == "0"  # [P-08] B-1
        assert _wert("SELECT count(*) FROM aufgabe WHERE outlook_aenderung = 'in_outlook_geloescht'") == 0
        assert _wert(FAELLIG_0004) == vorher
        assert _wert("SELECT kalender_nachgeholt_bis IS NULL FROM benutzer_verbindung") is True
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'foerderung_erinnerung_tage'") == "[7, 2]"
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'garantie_erinnerung_tage'") == "30"
        assert _wert("SELECT count(*) FROM pg_indexes WHERE indexname = 'aenderungsprotokoll_aufgabe_outlook_idx'") == 1

        command.downgrade(cfg, "0003")
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'wiedervorlage_warnung_tage'") == "3"
        assert _wert(FAELLIG_0003) == vorher
        assert _wert("SELECT count(*) FROM aufgabe WHERE outlook_aenderung = 'in_outlook_geloescht'") == 1
        assert _wert("SELECT count(*) FROM einstellung WHERE schluessel IN ('foerderung_erinnerung_tage', 'garantie_erinnerung_tage')") == 0
        assert _wert("SELECT count(*) FROM information_schema.columns WHERE table_name = 'benutzer_verbindung' "
                     "AND column_name = 'kalender_nachgeholt_bis'") == 0
    finally:
        command.upgrade(cfg, "head")
    assert _wert(FAELLIG_0004) == 2
    assert _wert("SELECT count(*) FROM benutzer_verbindung") == 1


@pytest.mark.anforderung("P-08")
def test_p08_migration_0004_bestaetigter_warnwert_bleibt():
    """Ein bestätigter Wert (geaendert_von gesetzt) bleibt bei 0004 und beim Downgrade unverändert."""
    cfg = _cfg()
    command.downgrade(cfg, "0003")
    try:
        with neue_sitzung(kanal="job") as s:
            b = s.execute(text(
                "INSERT INTO benutzer (kuerzel, vorname, nachname, rollenvorlage_id) VALUES "
                "('MGW', 'Mig', 'Warn', (SELECT id FROM rollenvorlage WHERE code = 'verkauf')) RETURNING id"
            )).scalar_one()
            s.commit()
        with neue_sitzung(kanal="web", benutzer_id=b) as s:  # bestätigt: der Zeitstempel-Trigger setzt geaendert_von
            s.execute(text("UPDATE einstellung SET wert = '3'::jsonb WHERE schluessel = 'wiedervorlage_warnung_tage'"))
            s.commit()
        assert _wert("SELECT geaendert_von IS NOT NULL FROM einstellung WHERE schluessel = 'wiedervorlage_warnung_tage'") is True
        command.upgrade(cfg, "0004")
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'wiedervorlage_warnung_tage'") == "3"
    finally:
        command.upgrade(cfg, "head")

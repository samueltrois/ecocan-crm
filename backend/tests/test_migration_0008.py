"""Migration 0008 (docs/architektur.md 14.10) [R-01] [R-02] [R-03] [T-06] [T-02].

upgrade -> downgrade -> upgrade auf leerer Datenbank und mit Daten; Vorprüfungen des Upgrades. Nur synthetische Daten.
"""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.config import BACKEND_DIR
from app.db import neue_sitzung
from tests.hilfen import alembic_head

pytestmark = pytest.mark.anforderung("T-02")

TRIGGER = ("feld_definition_regeln_trg", "auswahlwert_regeln_trg", "benutzer_admin_schutz_trg", "benutzer_recht_admin_schutz_trg",
           "rollenvorlage_recht_admin_schutz_trg", "firma_zusatzfelder_trg", "person_zusatzfelder_trg", "beschaeftigung_zusatzfelder_trg",
           "projekt_zusatzfelder_trg", "angebot_zusatzfelder_trg", "bestellung_zusatzfelder_trg", "lead_zusatzfelder_trg")


def _cfg() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["logging"] = False
    return cfg


def _wert(sql: str, **p):
    with neue_sitzung() as s:
        return s.execute(text(sql), p).scalar()


def _sql(sql: str, **p):
    with neue_sitzung(kanal="job") as s:
        s.execute(text(sql), p)
        s.commit()


def _anzahl_trigger() -> int:
    return _wert("SELECT count(*) FROM pg_trigger WHERE tgname = ANY(:t) AND NOT tgisinternal", t=list(TRIGGER))


def test_t02_kopf_ist_0008():
    assert alembic_head() in ("0008", "0009", "0010")  # Kopf ab Block W: 0010 (test_migration_0010)


@pytest.mark.anforderung("T-06")
@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("R-01")
def test_t06_migration_0008_leer_hin_zurueck_hin():
    cfg = _cfg()
    assert _anzahl_trigger() == len(TRIGGER)
    command.downgrade(cfg, "0007")
    try:
        assert _anzahl_trigger() == 0
        assert _wert("SELECT count(*) FROM pg_proc WHERE proname IN ('admin_anzahl', 'admin_schutz_pruefen', 'zusatzfelder_pruefen', "
                     "'feld_definition_regeln', 'auswahlwert_regeln')") == 0
        assert _wert("SELECT count(*) FROM pg_constraint WHERE conname IN ('feld_definition_code_reserviert_ck', 'feld_definition_liste_ck')") == 0
        assert _wert("SELECT bezeichnung FROM recht WHERE code = 'felder.verwalten'") == "Neue Felder und Auswahlwerte anlegen"
        assert _wert("SELECT kennungen FROM recht WHERE code = 'benutzer.verwalten'") == "R-01"
        assert _wert("SELECT bezeichnung FROM recht WHERE code = 'dsgvo.ausfuehren'") == "Auskunft und Löschung je Person"
        assert "kunde = Kunde über Annahmeseite" in _wert(
            "SELECT col_description('aenderungsprotokoll'::regclass, (SELECT attnum FROM pg_attribute "
            "WHERE attrelid = 'aenderungsprotokoll'::regclass AND attname = 'kanal'))")
        command.upgrade(cfg, "0008")
        assert _anzahl_trigger() == len(TRIGGER)
        assert _wert("SELECT bezeichnung FROM recht WHERE code = 'felder.verwalten'") == "Eigene Felder und Auswahllisten anlegen und ändern"
        assert _wert("SELECT kennungen FROM recht WHERE code = 'benutzer.verwalten'") == "R-01, R-02, R-03"
        assert _wert("SELECT bezeichnung FROM recht WHERE code = 'dsgvo.ausfuehren'") == "Auskunft, Anonymisierung und Löschfristen"
        assert _wert("SELECT bezeichnung FROM recht WHERE code = 'protokoll.lesen'") == "Änderungsprotokoll lesen"
        assert "bestätigt in Block R" in _wert(
            "SELECT col_description('aenderungsprotokoll'::regclass, (SELECT attnum FROM pg_attribute "
            "WHERE attrelid = 'aenderungsprotokoll'::regclass AND attname = 'kanal'))")
        # [R-03] felder.verwalten bleibt in keiner Rollenvorlage
        assert _wert("SELECT count(*) FROM rollenvorlage_recht WHERE recht_code = 'felder.verwalten'") == 0
    finally:
        command.upgrade(cfg, "head")


@pytest.mark.anforderung("T-06")
@pytest.mark.anforderung("R-03")
def test_t06_migration_0008_mit_daten_und_vorpruefungen():
    cfg = _cfg()
    command.downgrade(cfg, "0007")
    try:
        _sql("INSERT INTO firma (name, status_id, naechster_kontakt, zusatzfelder) VALUES ('Migration Feld GmbH', "
             "(SELECT id FROM auswahlwert WHERE liste = 'kundenstatus' ORDER BY sortierung LIMIT 1), current_date, '{\"altfeld\": \"x\"}')")
        # Schlüssel ohne Definition -> Abbruch mit Meldung, nichts geändert
        with pytest.raises(Exception, match="Zusatzfelder ohne feld_definition: firma.altfeld"):
            command.upgrade(cfg, "0008")
        assert _wert("SELECT version_num FROM alembic_version") == "0007"
        # mit Definition geht es; Werte bleiben
        _sql("INSERT INTO feld_definition (objekt, code, bezeichnung, datentyp) VALUES ('firma', 'altfeld', 'Altfeld', 'text')")
        # reservierter Code -> Abbruch
        _sql("INSERT INTO feld_definition (objekt, code, bezeichnung, datentyp) VALUES ('angebot', 'ek_alt', 'EK alt', 'zahl')")
        with pytest.raises(Exception, match="reserviertem Code"):
            command.upgrade(cfg, "0008")
        _sql("DELETE FROM feld_definition WHERE code = 'ek_alt'")
        # Liste an einem Text-Feld -> Abbruch
        _sql("INSERT INTO feld_definition (objekt, code, bezeichnung, datentyp, auswahlliste) VALUES ('firma', 'kl', 'Kl', 'text', 'klassifizierung')")
        with pytest.raises(Exception, match="auswahlliste an einem Feld ohne Auswahl-Typ"):
            command.upgrade(cfg, "0008")
        _sql("DELETE FROM feld_definition WHERE code = 'kl'")
        command.upgrade(cfg, "0008")
        assert _wert("SELECT zusatzfelder ->> 'altfeld' FROM firma WHERE name = 'Migration Feld GmbH'") == "x"
        # zurück und wieder hoch mit Daten
        command.downgrade(cfg, "0007")
        assert _wert("SELECT zusatzfelder ->> 'altfeld' FROM firma WHERE name = 'Migration Feld GmbH'") == "x"
        command.upgrade(cfg, "0008")
    finally:
        _sql("TRUNCATE firma, feld_definition RESTART IDENTITY CASCADE")
        command.upgrade(cfg, "head")

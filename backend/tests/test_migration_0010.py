"""Migration 0010 Block W (docs/architektur.md 15.11) [W-01] [W-02] [W-05] [K-06] [T-06] [T-02].

upgrade -> downgrade -> upgrade leer und mit Daten; Prüfungen aus 0010 (GJ-CHECK, Teamname, Bericht-Monat). Nur synthetische Daten.
"""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.config import BACKEND_DIR
from app.db import neue_sitzung
from tests.hilfen import alembic_head

pytestmark = pytest.mark.anforderung("T-02")

SICHTEN = ("v_projekt_kunde", "v_rechnung_zuordnung")
INDIZES = ("team_name_lower_uk", "rechnung_art_datum_idx", "bestellung_datum_idx", "projekt_lead_quelle_idx", "lead_quelle_eingang_idx")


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


def _stand() -> dict:
    return {
        "sichten": _wert("SELECT count(*) FROM pg_views WHERE viewname = ANY(:v)", v=list(SICHTEN)),
        "indizes": _wert("SELECT count(*) FROM pg_indexes WHERE indexname = ANY(:i)", i=list(INDIZES)),
        "einstellung": _wert("SELECT count(*) FROM einstellung WHERE schluessel = 'auswertung_ist_basis'"),
        "ki_typ": _wert("SELECT data_type FROM information_schema.columns WHERE table_name = 'bericht' AND column_name = 'ki_hinweise'"),
        "spalten": _wert("SELECT count(*) FROM information_schema.columns WHERE table_name = 'bericht' AND column_name IN ('ki_status', 'erstellt_von')"),
        "checks": _wert("SELECT count(*) FROM pg_constraint WHERE conname IN ('soll_wert_gj_ck', 'bericht_monat_ck')"),
        "recht": _wert("SELECT bezeichnung FROM recht WHERE code = 'auswertung.alle'"),
        "oeffnung": _wert("SELECT wert FROM einstellung WHERE schluessel = 'angebot_oeffnung_verfolgen'"),
    }


HOCH = {"sichten": 2, "indizes": 5, "einstellung": 1, "ki_typ": "jsonb", "spalten": 2, "checks": 2,
        "recht": "Auswertungen aller Verkäufer und Teams", "oeffnung": False}
RUNTER = {"sichten": 0, "indizes": 0, "einstellung": 0, "ki_typ": "text", "spalten": 0, "checks": 0,
          "recht": "Auswertungen aller Verkäufer", "oeffnung": True}


def test_t02_kopf_ist_0010():
    assert alembic_head() == "0010"


@pytest.mark.anforderung("T-06")
@pytest.mark.anforderung("W-01")
@pytest.mark.anforderung("W-05")
def test_t06_migration_0010_leer_hin_zurueck_hin():
    cfg = _cfg()
    _sql("UPDATE einstellung SET wert = 'false' WHERE schluessel = 'angebot_oeffnung_verfolgen'")   # Startwert ab 0010
    assert _stand() == HOCH
    assert _wert("SELECT wert #>> '{}' FROM einstellung WHERE schluessel = 'auswertung_ist_basis'") == "auftragseingang"
    command.downgrade(cfg, "0009")
    try:
        assert _stand() == RUNTER
        assert _wert("SELECT kennungen FROM recht WHERE code = 'auswertung.alle'") == "W-01 bis W-04"
        assert _wert("SELECT bezeichnung FROM recht WHERE code = 'bericht.empfangen'") == "Monatsbericht und Überfälligkeitswarnungen empfangen"
        command.upgrade(cfg, "0010")
        assert _stand() == HOCH
    finally:
        command.upgrade(cfg, "head")


@pytest.mark.anforderung("T-06")
@pytest.mark.anforderung("W-05")
def test_t06_migration_0010_mit_bericht_und_abbruch_bei_mehreren_hinweisen():
    cfg = _cfg()
    try:
        _sql("INSERT INTO bericht (art, zeitraum_von, zeitraum_bis, inhalt, ki_hinweise) VALUES "
             "('monatsbericht', '2026-10-01', '2026-10-31', '{}', '[{\"text\": \"A\", \"ek\": false}, {\"text\": \"B\", \"ek\": true}]')")
        with pytest.raises(Exception, match="mehreren KI-Hinweisen"):
            command.downgrade(cfg, "0009")
        assert _wert("SELECT version_num FROM alembic_version") == "0010"
        _sql("UPDATE bericht SET ki_hinweise = '[{\"text\": \"Nur einer\", \"ek\": false}]'")
        command.downgrade(cfg, "0009")
        assert _wert("SELECT ki_hinweise FROM bericht") == "Nur einer"
        command.upgrade(cfg, "0010")
        assert _wert("SELECT ki_hinweise FROM bericht") == [{"text": "Nur einer", "ek": True}]
        assert _wert("SELECT ki_status FROM bericht") == "ok"
    finally:
        _sql("TRUNCATE bericht RESTART IDENTITY")
        command.upgrade(cfg, "head")


@pytest.mark.anforderung("W-05")
def test_w05_bericht_nur_ganzer_kalendermonat():
    with pytest.raises(Exception, match="bericht_monat_ck"):
        _sql("INSERT INTO bericht (art, zeitraum_von, zeitraum_bis, inhalt) VALUES ('monatsbericht', '2026-10-02', '2026-10-31', '{}')")
    with pytest.raises(Exception, match="bericht_monat_ck"):
        _sql("INSERT INTO bericht (art, zeitraum_von, zeitraum_bis, inhalt) VALUES ('monatsbericht', '2026-02-01', '2026-02-27', '{}')")
    _sql("INSERT INTO bericht (art, zeitraum_von, zeitraum_bis, inhalt) VALUES ('monatsbericht', '2028-02-01', '2028-02-29', '{}')")
    assert _wert("SELECT ki_hinweise FROM bericht") == []


@pytest.mark.anforderung("W-01")
def test_w01_soll_wert_geschaeftsjahr_2000_bis_2098():
    with pytest.raises(Exception, match="soll_wert_gj_ck"):
        _sql("INSERT INTO soll_wert (geschaeftsjahr, monat, betrag) VALUES (2099, 7, 1)")
    with pytest.raises(Exception, match="soll_wert_gj_ck"):
        _sql("INSERT INTO soll_wert (geschaeftsjahr, monat, betrag) VALUES (1999, 7, 1)")
    _sql("INSERT INTO soll_wert (geschaeftsjahr, monat, betrag) VALUES (2098, 7, 1)")


@pytest.mark.anforderung("W-03")
def test_w03_teamname_eindeutig_ohne_gross_klein_und_rand():
    _sql("INSERT INTO team (name) VALUES ('Team Süd')")
    with pytest.raises(Exception, match="team_name_lower_uk"):
        _sql("INSERT INTO team (name) VALUES (' team süd ')")

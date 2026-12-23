"""Migration 0009: Änderungsprotokoll nur zum Schwärzen änderbar (docs/architektur.md 14.11) [T-06] [T-02].

UPDATE/DELETE auf aenderungsprotokoll ohne Wartungsschalter scheitert; upgrade -> downgrade -> upgrade. Nur synthetische Daten.
"""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.config import BACKEND_DIR
from app.db import neue_sitzung
from tests.hilfen import alembic_head

pytestmark = pytest.mark.anforderung("T-06")

UPDATE = "UPDATE aenderungsprotokoll SET neu = CAST(:neu AS jsonb) WHERE id = :i"
DELETE = "DELETE FROM aenderungsprotokoll WHERE id = :i"


def _cfg() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["logging"] = False
    return cfg


def _wert(sql: str, **p):
    with neue_sitzung() as s:
        return s.execute(text(sql), p).scalar()


def _eintrag_anlegen() -> int:
    """Protokolleintrag über eine echte Änderung erzeugen (Trigger an loeschregel)."""
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE loeschregel SET bezugsdatum = bezugsdatum || ' ' WHERE objekt = 'anruf'"))
        s.execute(text("UPDATE loeschregel SET bezugsdatum = rtrim(bezugsdatum) WHERE objekt = 'anruf'"))
        s.commit()
    return _wert("SELECT max(id) FROM aenderungsprotokoll WHERE tabelle = 'loeschregel'")


def _aendern(befehl: str, kanal: str | None, dsgvo: str | None, **p) -> None:
    with neue_sitzung(kanal=kanal or "") as s:
        if dsgvo is not None:
            s.execute(text("SELECT set_config('app.dsgvo', :d, true)"), {"d": dsgvo})
        s.execute(text(befehl), p)
        s.commit()


def _anzahl_trigger() -> int:
    return _wert("SELECT count(*) FROM pg_trigger WHERE tgname = 'aenderungsprotokoll_schutz_trg' AND NOT tgisinternal")


def test_t02_kopf_ist_0009():
    assert alembic_head() in ("0009", "0010")  # Kopf ab Block W: 0010 (test_migration_0010)


@pytest.mark.parametrize(
    ("kanal", "dsgvo"),
    [(None, None), ("web", None), ("job", None), ("web", "loeschfrist"), ("api", "loeschfrist"), ("job", "anderes"), ("web", "")],
)
def test_t06_update_aenderungsprotokoll_ohne_kontext_scheitert(kanal, dsgvo):
    eid = _eintrag_anlegen()
    with pytest.raises(Exception, match="protokoll_unveraenderlich"):
        _aendern(UPDATE, kanal, dsgvo, neu="{}", i=eid)
    with pytest.raises(Exception, match="protokoll_unveraenderlich"):
        _aendern(DELETE, kanal, dsgvo, i=eid)
    assert _wert("SELECT count(*) FROM aenderungsprotokoll WHERE id = :i AND neu <> '{}'::jsonb", i=eid) == 1


def test_t06_update_aenderungsprotokoll_mit_wartungsschalter_geht():
    eid = _eintrag_anlegen()
    _aendern(UPDATE, "web", "schwaerzen", neu='{"x": "[geschwärzt]"}', i=eid)
    assert _wert("SELECT neu ->> 'x' FROM aenderungsprotokoll WHERE id = :i", i=eid) == "[geschwärzt]"
    _aendern(DELETE, "job", "loeschfrist", i=eid)
    assert _wert("SELECT count(*) FROM aenderungsprotokoll WHERE id = :i", i=eid) == 0


def test_t06_schalter_gilt_nur_in_der_transaktion():
    """SET LOCAL: Nach dem COMMIT ist der Schalter weg, die nächste Transaktion derselben Sitzung scheitert wieder."""
    eid = _eintrag_anlegen()
    with neue_sitzung(kanal="job") as s:
        s.execute(text("SELECT set_config('app.dsgvo', 'loeschfrist', true)"))
        s.execute(text("UPDATE aenderungsprotokoll SET neu = neu WHERE id = :i"), {"i": eid})
        s.commit()
        with pytest.raises(Exception, match="protokoll_unveraenderlich"):
            s.execute(text("UPDATE aenderungsprotokoll SET neu = neu WHERE id = :i"), {"i": eid})
        s.rollback()


def test_t06_truncate_bleibt_moeglich():
    _eintrag_anlegen()
    with neue_sitzung(kanal="job") as s:
        s.execute(text("TRUNCATE aenderungsprotokoll"))
        s.commit()
    assert _wert("SELECT count(*) FROM aenderungsprotokoll") == 0


def test_t06_schutztrigger_zaehlt_nicht_als_protokoll_trigger():
    assert _wert("SELECT count(*) FROM pg_trigger WHERE tgname LIKE '%\\_protokoll\\_trg' "
                 "AND tgrelid = 'aenderungsprotokoll'::regclass") == 0


def test_t06_migration_0009_hin_zurueck_hin():
    cfg = _cfg()
    eid = _eintrag_anlegen()
    assert _anzahl_trigger() == 1
    command.downgrade(cfg, "0008")
    try:
        assert _anzahl_trigger() == 0
        assert _wert("SELECT count(*) FROM pg_proc WHERE proname = 'aenderungsprotokoll_schutz'") == 0
        # ohne 0009 ist das Protokoll wie vorher änderbar, Daten bleiben
        _aendern("UPDATE aenderungsprotokoll SET neu = neu WHERE id = :i", "web", None, i=eid)
        command.upgrade(cfg, "0009")
        assert _anzahl_trigger() == 1
        assert _wert("SELECT count(*) FROM aenderungsprotokoll WHERE id = :i", i=eid) == 1
        with pytest.raises(Exception, match="protokoll_unveraenderlich"):
            _aendern(DELETE, "web", None, i=eid)
    finally:
        command.upgrade(cfg, "head")

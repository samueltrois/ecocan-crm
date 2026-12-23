"""Migration 0007 (docs/architektur.md 13.14) [B-01] [B-02] [B-03] [P-18] [T-06] [T-02].

upgrade -> downgrade -> upgrade auf leerer Datenbank und mit Daten aus dem Stand 0006 (ohne Storno); Abbruch des
Downgrades bei stornierten Bestellungen und Reklamationen mit Lieferung; Vorprüfungen des Upgrades. Nur synthetische Daten.
"""

from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.config import BACKEND_DIR
from app.db import neue_sitzung
from tests.hilfen import alembic_head

pytestmark = pytest.mark.anforderung("T-02")


def _cfg() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["logging"] = False
    return cfg


def _wert(sql: str, **p):
    with neue_sitzung() as s:
        return s.execute(text(sql), p).scalar()


def _sql(sql: str, **p):
    with neue_sitzung(kanal="job") as s:
        ergebnis = s.execute(text(sql), p)
        try:
            wert = ergebnis.scalar()
        except Exception:  # noqa: BLE001 – Anweisung ohne Ergebnis
            wert = None
        s.commit()
        return wert


def _firma(name: str) -> int:
    return _sql(
        "INSERT INTO firma (name, status_id, naechster_kontakt) VALUES (:n, "
        "(SELECT id FROM auswahlwert WHERE liste = 'kundenstatus' ORDER BY sortierung LIMIT 1), current_date) RETURNING id", n=name)


def _grunddaten_0006() -> dict:
    """Stand 0006: Bestellung teilgeliefert mit zwei Lieferungen (garantie_bis passend bzw. leer), Reklamation ohne Lieferung."""
    k, l = _firma("Migration Kunde GmbH"), _firma("Migration Lieferant AG")
    b = _sql("INSERT INTO bestellung (nummer, kunde_firma_id, lieferant_firma_id, bestelldatum, vk_netto, ek_netto, status) "
             "VALUES ('B-2627-007', :k, :l, '2026-08-03', 1000, 700, 'teilgeliefert') RETURNING id", k=k, l=l)
    l1 = _sql("INSERT INTO lieferung (bestellung_id, lieferdatum, garantie_monate, garantie_bis, vk_netto) "
              "VALUES (:b, '2027-01-31', 1, '2027-02-28', 400) RETURNING id", b=b)
    l2 = _sql("INSERT INTO lieferung (bestellung_id, lieferdatum, garantie_monate, lieferschein_nr) "
              "VALUES (:b, '2027-02-10', 24, 'LS-1') RETURNING id", b=b)
    r = _sql("INSERT INTO reklamation (art, firma_id, beschreibung) VALUES ('reklamation', :k, 'kaputt') RETURNING id", k=k)
    return {"kunde": k, "lieferant": l, "bestellung": b, "l1": l1, "l2": l2, "reklamation": r}


def _aufraeumen():
    _sql("TRUNCATE reklamation, lieferung, bestellung, firma, nummernkreis RESTART IDENTITY CASCADE")


def test_t02_kopf_ab_0007():
    assert alembic_head() in ("0007", "0008", "0009", "0010")  # Kopf ab Block W: 0010 (test_migration_0010)


@pytest.mark.anforderung("T-06")
def test_t06_migration_0007_leer_hin_zurueck_hin():
    cfg = _cfg()
    command.downgrade(cfg, "0006")
    try:
        assert _wert("SELECT count(*) FROM pg_views WHERE viewname IN ('v_bestellung_kennzahlen', 'v_bestellung_projekt')") == 0
        assert _wert("SELECT attgenerated FROM pg_attribute WHERE attrelid = 'lieferung'::regclass AND attname = 'garantie_bis'") == ""
        assert _wert("SELECT confdeltype FROM pg_constraint WHERE conname = 'lieferung_bestellung_id_fkey'") == "c"
        assert _wert("SELECT bezeichnung FROM recht WHERE code = 'bestellung.bearbeiten'") == "Bestellungen bearbeiten"
        command.upgrade(cfg, "0007")
        assert _wert("SELECT count(*) FROM pg_views WHERE viewname IN ('v_bestellung_kennzahlen', 'v_bestellung_projekt')") == 2
        assert _wert("SELECT attgenerated FROM pg_attribute WHERE attrelid = 'lieferung'::regclass AND attname = 'garantie_bis'") == "s"
        assert _wert("SELECT confdeltype FROM pg_constraint WHERE conname = 'lieferung_bestellung_id_fkey'") == "r"
        assert _wert("SELECT kennungen FROM recht WHERE code = 'bestellung.bearbeiten'") == "B-01, B-02, B-03, P-18"
        assert "teilgeliefert" not in _wert("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'bestellung_status_check'")
    finally:
        command.upgrade(cfg, "head")


@pytest.mark.anforderung("B-01")
@pytest.mark.anforderung("B-02")
@pytest.mark.anforderung("P-18")
@pytest.mark.anforderung("T-06")
def test_b01_b02_p18_t06_migration_0007_mit_daten_hin_zurueck_hin():
    cfg = _cfg()
    command.downgrade(cfg, "0006")
    try:
        d = _grunddaten_0006()
        command.upgrade(cfg, "0007")
        # [B-02] teilgeliefert wird abgeleitet: gespeichert offen, Sicht zeigt teilgeliefert
        assert _wert("SELECT status FROM bestellung WHERE id = :b", b=d["bestellung"]) == "offen"
        assert _wert("SELECT lieferstatus FROM v_bestellung_kennzahlen WHERE bestellung_id = :b", b=d["bestellung"]) == "teilgeliefert"
        # [P-18] garantie_bis generiert, auch für die Zeile ohne Angabe; Monatsende 31.1. + 1 = 28.2.
        assert _wert("SELECT garantie_bis FROM lieferung WHERE id = :l", l=d["l1"]) == date(2027, 2, 28)
        assert _wert("SELECT garantie_bis FROM lieferung WHERE id = :l", l=d["l2"]) == date(2029, 2, 10)
        # [T-06] Kommentare und Recht
        assert "teilgeliefert wird abgeleitet" in _wert("SELECT col_description('bestellung'::regclass, "
                                                        "(SELECT attnum FROM pg_attribute WHERE attrelid = 'bestellung'::regclass AND attname = 'status'))")
        # Downgrade bricht bei stornierter Bestellung ab (Grund ginge verloren)
        b2 = _sql("INSERT INTO bestellung (kunde_firma_id, lieferant_firma_id, bestelldatum, vk_netto) VALUES (:k, :l, '2026-09-01', 5) RETURNING id",
                  k=d["kunde"], l=d["lieferant"])
        _sql("UPDATE bestellung SET status = 'storniert', storno_grund = 'Fehleingabe' WHERE id = :b", b=b2)
        with pytest.raises(Exception, match="Downgrade 0007: stornierte"):
            command.downgrade(cfg, "0006")
        assert _wert("SELECT version_num FROM alembic_version") == "0007"
        # ... und bei einer Reklamation mit Lieferung (Projekt/Lieferant nur geerbt)
        _sql("DELETE FROM bestellung WHERE id = :b", b=b2)
        _sql("UPDATE reklamation SET lieferung_id = :l WHERE id = :r", l=d["l2"], r=d["reklamation"])
        with pytest.raises(Exception, match="Downgrade 0007: Reklamationen mit Lieferung"):
            command.downgrade(cfg, "0006")
        _sql("UPDATE reklamation SET lieferung_id = NULL WHERE id = :r", r=d["reklamation"])
        # jetzt geht es: garantie_bis wieder normale Spalte mit dem bisher generierten Wert, Cascade wie 0001
        command.downgrade(cfg, "0006")
        assert _wert("SELECT garantie_bis FROM lieferung WHERE id = :l", l=d["l2"]) == date(2029, 2, 10)
        assert _wert("SELECT attgenerated FROM pg_attribute WHERE attrelid = 'lieferung'::regclass AND attname = 'garantie_bis'") == ""
        assert _wert("SELECT count(*) FROM pg_attribute WHERE attrelid = 'bestellung'::regclass AND attname = 'storno_grund' AND NOT attisdropped") == 0
        assert _wert("SELECT is_nullable FROM information_schema.columns WHERE table_name = 'lieferung' AND column_name = 'garantie_monate'") == "YES"
        # Nummer ist vor 0007 wieder änderbar (Trigger nur INSERT)
        _sql("UPDATE bestellung SET nummer = 'B-2627-008' WHERE id = :b", b=d["bestellung"])
        _sql("UPDATE bestellung SET nummer = 'B-2627-007' WHERE id = :b", b=d["bestellung"])
        # erneut hoch
        command.upgrade(cfg, "0007")
        assert _wert("SELECT count(*) FROM lieferung") == 2
        assert _wert("SELECT garantie_bis FROM lieferung WHERE id = :l", l=d["l1"]) == date(2027, 2, 28)
    finally:
        _aufraeumen()
        command.upgrade(cfg, "head")


@pytest.mark.anforderung("T-06")
def test_t06_migration_0007_vorpruefungen_brechen_ab():
    cfg = _cfg()
    command.downgrade(cfg, "0006")
    try:
        d = _grunddaten_0006()
        # garantie_bis weicht von lieferdatum + garantie_monate ab
        _sql("UPDATE lieferung SET garantie_bis = '2030-01-01' WHERE id = :l", l=d["l1"])
        with pytest.raises(Exception, match="garantie_bis weicht"):
            command.upgrade(cfg, "0007")
        assert _wert("SELECT version_num FROM alembic_version") == "0006"
        _sql("UPDATE lieferung SET garantie_bis = NULL WHERE id = :l", l=d["l1"])
        # Lieferung ohne garantie_monate
        _sql("UPDATE lieferung SET garantie_monate = NULL WHERE id = :l", l=d["l2"])
        with pytest.raises(Exception, match="ohne garantie_monate"):
            command.upgrade(cfg, "0007")
        _sql("UPDATE lieferung SET garantie_monate = 24 WHERE id = :l", l=d["l2"])
        # stornierte Bestellung ohne Grund
        _sql("UPDATE bestellung SET status = 'storniert' WHERE id = :b", b=d["bestellung"])
        with pytest.raises(Exception, match="stornierte Bestellungen ohne Grund"):
            command.upgrade(cfg, "0007")
        _sql("UPDATE bestellung SET status = 'offen' WHERE id = :b", b=d["bestellung"])
        # Anteile über dem Bestellwert
        _sql("UPDATE lieferung SET vk_netto = 700 WHERE id = :l", l=d["l2"])
        with pytest.raises(Exception, match="Anteile der Lieferungen"):
            command.upgrade(cfg, "0007")
        _sql("UPDATE lieferung SET vk_netto = NULL WHERE id = :l", l=d["l2"])
        # doppelte Lieferscheinnummer je Bestellung
        _sql("UPDATE lieferung SET lieferschein_nr = 'LS-1' WHERE id = :l", l=d["l1"])
        with pytest.raises(Exception, match="doppelte Lieferscheinnummern"):
            command.upgrade(cfg, "0007")
        _sql("UPDATE lieferung SET lieferschein_nr = NULL WHERE id = :l", l=d["l1"])
        command.upgrade(cfg, "0007")
        assert _wert("SELECT version_num FROM alembic_version") == "0007"
    finally:
        _aufraeumen()
        command.upgrade(cfg, "head")

"""Migration 0005 (docs/architektur.md 12.14) [A-01] [A-02] [A-03] [A-04] [A-07] [A-08] [T-06] [T-02].

upgrade -> downgrade -> upgrade auf einer Datenbank mit Angeboten, Positionen und Artikeln. Nur synthetische Daten.
"""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.config import BACKEND_DIR
from app.db import neue_sitzung
from tests.hilfen import alembic_head


def _cfg() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["logging"] = False
    return cfg


def _wert(sql: str, **p):
    with neue_sitzung() as s:
        return s.execute(text(sql), p).scalar()


def _grunddaten_0004(s) -> dict:
    """Firma, Benutzer, Angebot mit Nicht-CRM-Nummer und Positionen im Stand 0004."""
    b = s.execute(text(
        "INSERT INTO benutzer (kuerzel, vorname, nachname, rollenvorlage_id) VALUES "
        "('MGA', 'Mig', 'Angebot', (SELECT id FROM rollenvorlage WHERE code = 'verkauf')) RETURNING id")).scalar_one()
    f = s.execute(text(
        "INSERT INTO firma (name, status_id, naechster_kontakt) VALUES ('Migration Angebot GmbH', "
        "(SELECT id FROM auswahlwert WHERE liste = 'kundenstatus' ORDER BY sortierung LIMIT 1), current_date) RETURNING id")).scalar_one()
    vw = s.execute(text("SELECT id FROM auswahlwert WHERE liste = 'vertriebsweg' AND code = 'direkt'")).scalar_one()
    a = s.execute(text(
        "INSERT INTO angebot (nummer, firma_id, vertriebsweg_id, ersteller_id, datum) "
        "VALUES ('ALT-1', :f, :v, :b, '2026-12-01') RETURNING id"), {"f": f, "v": vw, "b": b}).scalar_one()
    s.execute(text(
        "INSERT INTO angebot_position (angebot_id, pos_nr, text, menge, ek_einzel, faktor, vk_einzel) VALUES "
        "(:a, 1, 'Panel mit Faktor', 2, 84.5, 1.45, 122.53), (:a, 2, 'Montage', 1, NULL, NULL, 300)"), {"a": a})
    s.execute(text(
        "INSERT INTO artikel (lieferant_firma_id, artikelnummer, bezeichnung) VALUES (:f, 'P-1', 'Panel'), (NULL, NULL, 'Freier Artikel')"),
        {"f": f})
    return {"benutzer": b, "firma": f, "angebot": a, "vertriebsweg": vw}


@pytest.mark.anforderung("T-02")
def test_t02_kopf_ist_0005():
    assert alembic_head() == "0005"


@pytest.mark.anforderung("T-06")
def test_t06_a03_migration_0005_hin_zurueck_hin():
    cfg = _cfg()
    command.downgrade(cfg, "0004")
    try:
        with neue_sitzung(kanal="job") as s:
            d = _grunddaten_0004(s)
            s.execute(text("UPDATE einstellung SET wert = '5'::jsonb WHERE schluessel = 'nachfass_tage'"))
            s.execute(text("UPDATE einstellung SET wert = NULL WHERE schluessel = 'mindestmarge_pct'"))
            s.commit()
        command.upgrade(cfg, "0005")
        # [A-02] Faktor vorhandener Positionen gilt als manuell (Herkunft unbekannt)
        assert _wert("SELECT faktor_quelle FROM angebot_position WHERE pos_nr = 1") == "manuell"
        assert _wert("SELECT faktor_quelle FROM angebot_position WHERE pos_nr = 2") is None
        # [A-03] Sicht und Funktionen
        assert _wert("SELECT gruende::text FROM v_angebot_kalkulation WHERE angebot_id = :a", a=d["angebot"]) == "{ek_fehlt}"
        assert _wert("SELECT angebot_marge_ok(:a)", a=d["angebot"]) is False
        assert len(_wert("SELECT angebot_pruefsumme(:a)", a=d["angebot"])) == 64
        # [A-03] [A-08] Einstellungen
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'mindestmarge_pct'") == "20"
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'nachfass_tage'") == "[5]"
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'angebot_gueltig_tage'") == "30"
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'angebot_oeffnung_verfolgen'") == "true"
        assert _wert("SELECT geaendert_von IS NULL FROM einstellung WHERE schluessel = 'mindestmarge_pct'") is True
        # [A-07] Recht und Startvorlagen, [A-01] Beispielprofil
        assert _wert("SELECT count(*) FROM recht WHERE code = 'textvorlagen.verwalten'") == 1
        assert _wert("SELECT count(*) FROM rollenvorlage_recht WHERE recht_code = 'textvorlagen.verwalten'") == _wert(
            "SELECT count(*) FROM rollenvorlage_recht WHERE recht_code = 'mailing.versenden'")
        assert _wert("SELECT count(*) FROM textvorlage WHERE ist_standard") == 2
        assert _wert("SELECT count(*) FROM lexware_exportprofil WHERE ist_standard") == 1
        # [A-04] Artikel-Teilindizes statt UNIQUE
        assert _wert("SELECT count(*) FROM pg_constraint WHERE conname = 'artikel_lieferant_firma_id_artikelnummer_key'") == 0
        assert _wert("SELECT count(*) FROM pg_indexes WHERE indexname IN ('artikel_nummer_uk', 'artikel_nummer_ohne_lieferant_uk', "
                     "'artikel_ohne_nummer_uk')") == 3

        command.downgrade(cfg, "0004")
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'nachfass_tage'") == "5"
        assert _wert("SELECT wert IS NULL FROM einstellung WHERE schluessel = 'mindestmarge_pct'") is True
        assert _wert("SELECT count(*) FROM einstellung WHERE schluessel IN ('angebot_gueltig_tage', 'angebot_oeffnung_verfolgen')") == 0
        assert _wert("SELECT count(*) FROM recht WHERE code = 'textvorlagen.verwalten'") == 0
        assert _wert("SELECT count(*) FROM textvorlage") == 0
        assert _wert("SELECT count(*) FROM lexware_exportprofil") == 0
        assert _wert("SELECT count(*) FROM pg_constraint WHERE conname = 'artikel_lieferant_firma_id_artikelnummer_key'") == 1
        assert _wert("SELECT count(*) FROM pg_proc WHERE proname IN ('angebot_regeln', 'angebot_position_regeln', "
                     "'angebot_freigabe_aufheben', 'angebot_marge_ok', 'angebot_pruefsumme', 'angebotsnummer_vergeben')") == 0
        assert _wert("SELECT count(*) FROM information_schema.columns WHERE (table_name, column_name) IN "
                     "(('angebot', 'annahme_bemerkung'), ('angebot_position', 'faktor_quelle'), ('textvorlage', 'ist_standard'))") == 0
        assert _wert("SELECT count(*) FROM angebot_position") == 2
    finally:
        command.upgrade(cfg, "head")
    assert _wert("SELECT faktor_quelle FROM angebot_position WHERE pos_nr = 1") == "manuell"


@pytest.mark.anforderung("A-03")
def test_a03_migration_0005_bestaetigte_mindestmarge_bleibt():
    """Ein bestätigter Wert (geaendert_von gesetzt) bleibt beim Upgrade und beim Downgrade."""
    cfg = _cfg()
    command.downgrade(cfg, "0004")
    try:
        with neue_sitzung(kanal="job") as s:
            b = s.execute(text("INSERT INTO benutzer (kuerzel, vorname, nachname, rollenvorlage_id) VALUES "
                               "('MGM', 'Mig', 'Marge', (SELECT id FROM rollenvorlage WHERE code = 'verkauf')) RETURNING id")).scalar_one()
            s.commit()
        with neue_sitzung(kanal="web", benutzer_id=b) as s:
            s.execute(text("UPDATE einstellung SET wert = '15'::jsonb WHERE schluessel = 'mindestmarge_pct'"))
            s.commit()
        command.upgrade(cfg, "0005")
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'mindestmarge_pct'") == "15"
        command.downgrade(cfg, "0004")
        assert _wert("SELECT wert::text FROM einstellung WHERE schluessel = 'mindestmarge_pct'") == "15"
    finally:
        command.upgrade(cfg, "head")


@pytest.mark.anforderung("A-01")
@pytest.mark.parametrize("fall", ["a_nummer", "faktor_falsch", "artikel_doppelt"])
def test_a01_migration_0005_vorpruefung_bricht_ab(fall):
    """Vorprüfungen: keine stille Änderung, sondern Abbruch mit Meldung (12.14, Punkt 0)."""
    cfg = _cfg()
    command.downgrade(cfg, "0004")
    try:
        with neue_sitzung(kanal="job") as s:
            d = _grunddaten_0004(s)
            if fall == "a_nummer":
                s.execute(text("UPDATE angebot SET nummer = 'A-2627-001' WHERE id = :a"), {"a": d["angebot"]})
            elif fall == "faktor_falsch":
                s.execute(text("UPDATE angebot_position SET vk_einzel = 122.52 WHERE pos_nr = 1"))
            else:
                s.execute(text("INSERT INTO artikel (lieferant_firma_id, artikelnummer, bezeichnung) VALUES (:f, 'p-1', 'Panel klein')"),
                          {"f": d["firma"]})
            s.commit()
        with pytest.raises(Exception, match="Migration 0005"):
            command.upgrade(cfg, "0005")
        with neue_sitzung(kanal="job") as s:  # Ursache beseitigen, damit head wieder erreichbar ist
            s.execute(text("TRUNCATE angebot, artikel RESTART IDENTITY CASCADE"))
            s.commit()
    finally:
        command.upgrade(cfg, "head")
    assert alembic_head() == "0005"

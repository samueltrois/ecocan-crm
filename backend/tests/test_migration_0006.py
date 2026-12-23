"""Migration 0006 (docs/architektur.md 12.16, Befund B-A2) [K-14] [A-08] [T-06] [T-02].

upgrade -> downgrade -> upgrade mit schon versendeten Nachfass-Mails ohne Verlaufseintrag. Nur synthetische Daten.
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


def _grunddaten_0005(s) -> dict:
    """Angebot mit Erstversand-Mail (mit Eintrag), Nachfass-Mail Stufe 1 ohne Eintrag, Stufe 2 mit Eintrag."""
    b = s.execute(text(
        "INSERT INTO benutzer (kuerzel, vorname, nachname, rollenvorlage_id) VALUES "
        "('MGN', 'Mig', 'Nachfass', (SELECT id FROM rollenvorlage WHERE code = 'verkauf')) RETURNING id")).scalar_one()
    f = s.execute(text(
        "INSERT INTO firma (name, status_id, naechster_kontakt) VALUES ('Migration Nachfass GmbH', "
        "(SELECT id FROM auswahlwert WHERE liste = 'kundenstatus' ORDER BY sortierung LIMIT 1), current_date) RETURNING id")).scalar_one()
    vw = s.execute(text("SELECT id FROM auswahlwert WHERE liste = 'vertriebsweg' AND code = 'direkt'")).scalar_one()
    a = s.execute(text(
        "INSERT INTO angebot (firma_id, vertriebsweg_id, ersteller_id, datum) VALUES (:f, :v, :b, '2026-12-01') RETURNING id"),
        {"f": f, "v": vw, "b": b}).scalar_one()
    art = s.execute(text("SELECT id FROM auswahlwert WHERE liste = 'verlaufsart' AND code = 'email'")).scalar_one()
    mails = {}
    for name, mid, betreff in (("erst", f"<angebot-{a}-x@ecocan.example>", "Ihr Angebot"),
                               ("stufe1", f"<angebot-{a}-nachfass-1@ecocan.example>", "Erinnerung an Ihr Angebot"),
                               ("stufe2", f"<angebot-{a}-nachfass-2@ecocan.example>", "Zweite Erinnerung")):
        mails[name] = s.execute(text(
            "INSERT INTO email_nachricht (internet_message_id, richtung, herkunft, absender, empfaenger, betreff, gesendet_am, angebot_id) "
            "VALUES (:m, 'ausgehend', 'crm', 'crm@ecocan.example', '[\"kunde@beispiel.test\"]', :t, "
            "timestamptz '2026-12-10 09:00+01', :a) RETURNING id"), {"m": mid, "t": betreff, "a": a}).scalar_one()
    for name in ("erst", "stufe2"):
        s.execute(text(
            "INSERT INTO verlaufseintrag (firma_id, art_id, zeitpunkt, betreff, quelle, email_nachricht_id, erfasst_von) "
            "VALUES (:f, :art, now(), 'schon da', 'manuell', :m, :b)"), {"f": f, "art": art, "m": mails[name], "b": b})
    nummer = s.execute(text("SELECT nummer FROM angebot WHERE id = :a"), {"a": a}).scalar_one()
    return {"benutzer": b, "firma": f, "angebot": a, "nummer": nummer, "mails": mails}


@pytest.mark.anforderung("T-02")
def test_t02_0006_ist_in_der_kette():
    assert alembic_head() in ("0006", "0007", "0008", "0009")  # Kopf ab Block R, Teil 3: 0009 (test_migration_0009)


@pytest.mark.anforderung("K-14")
def test_k14_a08_t06_migration_0006_nachtrag_hin_zurueck_hin():
    cfg = _cfg()
    command.downgrade(cfg, "0005")
    try:
        with neue_sitzung(kanal="job") as s:
            d = _grunddaten_0005(s)
            s.commit()
        # vor 0006 gibt es die Quelle system nicht
        with neue_sitzung(kanal="job") as s, pytest.raises(Exception, match="verlaufseintrag_quelle_check"):
            s.execute(text("INSERT INTO verlaufseintrag (firma_id, art_id, zeitpunkt, betreff, quelle) VALUES "
                           "(:f, (SELECT id FROM auswahlwert WHERE liste = 'verlaufsart' AND code = 'notiz'), now(), 'x', 'system')"),
                      {"f": d["firma"]})
        command.upgrade(cfg, "0006")
        # [K-14] [A-08] genau ein Nachtrag: Stufe 1 (Stufe 2 und Erstversand hatten schon einen Eintrag)
        assert _wert("SELECT count(*) FROM verlaufseintrag WHERE quelle = 'system'") == 1
        z = _wert(
            "SELECT row_to_json(v) FROM (SELECT v.firma_id, v.projekt_id, v.person_id, w.code AS art, v.betreff, v.email_nachricht_id, "
            "v.erfasst_von, v.zeitpunkt = m.gesendet_am AS zeit_ok FROM verlaufseintrag v JOIN auswahlwert w ON w.id = v.art_id "
            "JOIN email_nachricht m ON m.id = v.email_nachricht_id WHERE v.quelle = 'system') v")
        assert z == {"firma_id": d["firma"], "projekt_id": None, "person_id": None, "art": "email",
                     "betreff": f"Angebot {d['nummer']} Nachfass (Stufe 1): Erinnerung an Ihr Angebot",
                     "email_nachricht_id": d["mails"]["stufe1"], "erfasst_von": d["benutzer"], "zeit_ok": True}
        assert _wert("SELECT count(*) FROM verlaufseintrag WHERE email_nachricht_id = :m", m=d["mails"]["stufe2"]) == 1
        # [T-06] im Änderungsprotokoll mit Kanal job
        assert _wert("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'verlaufseintrag' AND aktion = 'INSERT' "
                     "AND kanal = 'job' AND (neu ->> 'quelle') = 'system'") == 1
        # Kommentar der Spalte nennt die Quellen
        assert "system = Worker-Job" in _wert("SELECT col_description('verlaufseintrag'::regclass, "
                                               "(SELECT attnum FROM pg_attribute WHERE attrelid = 'verlaufseintrag'::regclass "
                                               "AND attname = 'quelle'))")
        # der Nachtrag ist wiederholbar: ein zweiter Lauf legt nichts an
        with neue_sitzung(kanal="job") as s:   # roher Cursor wie in der Migration (format('%s') ohne Parameter)
            with s.connection().connection.driver_connection.cursor() as cur:
                cur.execute(_nachtrag_sql())
            s.commit()
        assert _wert("SELECT count(*) FROM verlaufseintrag WHERE quelle = 'system'") == 1

        # Downgrade bricht ab, solange es Einträge mit quelle system gibt (kein stiller Verlust)
        with pytest.raises(Exception, match="Downgrade 0006"):
            command.downgrade(cfg, "0005")
        assert _wert("SELECT version_num FROM alembic_version") == "0006"
        assert _wert("SELECT count(*) FROM verlaufseintrag WHERE quelle = 'system'") == 1
        with neue_sitzung(kanal="job") as s:   # von Hand klären: Eintrag entfernen
            s.execute(text("DELETE FROM verlaufseintrag WHERE quelle = 'system'"))
            s.commit()
        command.downgrade(cfg, "0005")
        assert _wert("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'verlaufseintrag_quelle_check'").count(
            "system") == 0
        assert _wert("SELECT col_description('verlaufseintrag'::regclass, (SELECT attnum FROM pg_attribute "
                     "WHERE attrelid = 'verlaufseintrag'::regclass AND attname = 'quelle'))") is None
        assert _wert("SELECT count(*) FROM email_nachricht") == 3
        # erneut hoch: der Nachtrag greift wieder
        command.upgrade(cfg, "0006")
        assert _wert("SELECT count(*) FROM verlaufseintrag WHERE quelle = 'system'") == 1
    finally:
        with neue_sitzung(kanal="job") as s:
            s.execute(text("TRUNCATE verlaufseintrag, email_nachricht, angebot RESTART IDENTITY CASCADE"))
            s.commit()
        command.upgrade(cfg, "head")
    assert _wert("SELECT version_num FROM alembic_version") == alembic_head()


@pytest.mark.anforderung("T-06")
def test_t06_migration_0006_hin_zurueck_hin_leer():
    cfg = _cfg()
    command.downgrade(cfg, "0005")
    try:
        command.upgrade(cfg, "0006")
        assert "'system'" in _wert("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'verlaufseintrag_quelle_check'")
        command.downgrade(cfg, "0005")
        command.upgrade(cfg, "0006")
    finally:
        command.upgrade(cfg, "head")


def _nachtrag_sql() -> str:
    """Den Nachtrag aus der Migration lesen (Dateiname beginnt mit einer Ziffer, daher über importlib.util)."""
    import importlib.util

    pfad = BACKEND_DIR / "alembic" / "versions" / "0006_abnahme_block_a.py"
    spec = importlib.util.spec_from_file_location("migration_0006", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul.NACHTRAG

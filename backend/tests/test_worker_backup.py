"""Worker und Backup/Wiederherstellung [T-06] [T-02]."""

import os
import shutil
import subprocess
import uuid

import pytest
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import create_engine, text

from app.config import PROJEKT_DIR, einstellungen
from app.db import neue_sitzung
from app.worker.jobs import JOBS, backup_ausfuehren, jobs_registrieren
from tests.conftest import TEST_DB
from tests.hilfen import alembic_head

pytestmark = pytest.mark.anforderung("T-06")

ERWARTETE_JOBS = {
    "backup", "wiedervorlagen", "fristen", "outlook_abgleich", "nachfass", "mailing_versand",
    "ki_abschlusschance", "monatsbericht", "loeschfristen_entwuerfe", "geocoding",
}


def test_T06_worker_registriert_alle_jobs_aus_architektur():
    planer = BackgroundScheduler(timezone="Europe/Vienna")
    jobs_registrieren(planer)
    assert {j.id for j in planer.get_jobs()} == ERWARTETE_JOBS
    backup = next(j for j in JOBS if j.id == "backup")
    assert backup.platzhalter is False and backup.parameter == {"hour": 2, "minute": 0}
    # umgesetzte Jobs (Prio 2: K-14, K-18, K-19) haben keine Platzhalter-Markierung, alle anderen schon
    umgesetzt = {"backup", "mailing_versand", "outlook_abgleich", "geocoding", "wiedervorlagen", "fristen", "ki_abschlusschance", "nachfass",
                 "loeschfristen_entwuerfe", "monatsbericht"}  # W-05 ab Block W; P-08, P-12, P-19 ab Block P, A-08 ab Block A, T-06 ab Block R Teil 3
    # fristen: Ausschreibungen (P-12) und Förderungen (P-17) umgesetzt, Garantie (P-18) vorbereitet und bis Block B offen
    fristen = next(j for j in JOBS if j.id == "fristen")
    assert "P-17" in fristen.beschreibung and "P-18" in fristen.beschreibung and "offen bis Block B" in fristen.beschreibung
    for j in JOBS:
        assert j.kennungen
        if j.id in umgesetzt:
            assert "TODO" not in (j.funktion.__doc__ or "")
        else:
            assert j.platzhalter and "TODO" in (j.funktion.__doc__ or "")


@pytest.mark.skipif(shutil.which("pg_dump") is None or shutil.which("pg_restore") is None, reason="pg_dump fehlt")
@pytest.mark.anforderung("T-02")
def test_T06_T02_backup_und_wiederherstellung_in_leere_datenbank(client, tmp_path, monkeypatch):
    # Backup über den Worker-Job
    monkeypatch.setattr(einstellungen(), "backup_verzeichnis", str(tmp_path))
    backup_ausfuehren()
    dumps = list(tmp_path.glob("ecocan_db_*.dump"))
    assert len(dumps) == 1

    # leere Datenbank anlegen und wiederherstellen
    ziel = f"ecocan_restore_{uuid.uuid4().hex[:8]}"
    basis = create_engine(TEST_DB.rsplit("/", 1)[0] + "/postgres", isolation_level="AUTOCOMMIT")
    with basis.connect() as v:
        v.execute(text(f'CREATE DATABASE "{ziel}"'))
    ziel_url = TEST_DB.rsplit("/", 1)[0] + "/" + ziel
    try:
        umgebung = dict(os.environ, DATABASE_URL=ziel_url)
        r = subprocess.run(
            ["bash", str(PROJEKT_DIR / "scripts" / "restore.sh"), str(dumps[0])],
            env=umgebung, capture_output=True, text=True,
        )
        assert r.returncode == 0, r.stderr
        eng = create_engine(ziel_url)
        with eng.connect() as v:
            assert v.execute(text("SELECT count(*) FROM recht")).scalar() == 23  # ab 0003: rechnung.bearbeiten, provision.bearbeiten; ab 0005: textvorlagen.verwalten [A-07]
            assert v.execute(text("SELECT kuerzel FROM benutzer")).scalars().all() == ["ADM"]
            assert v.execute(text("SELECT version_num FROM alembic_version")).scalar() == alembic_head()  # [T-02] aktuelle Revision (ab 0002)
        eng.dispose()
    finally:
        with basis.connect() as v:
            v.execute(text(f'DROP DATABASE IF EXISTS "{ziel}" WITH (FORCE)'))
        basis.dispose()


def test_T06_backup_loescht_nichts_ohne_aufbewahrungsfrist(client, tmp_path, monkeypatch):
    alt = tmp_path / "ecocan_db_20000101_000000.dump"
    alt.write_bytes(b"x")
    os.utime(alt, (0, 0))
    monkeypatch.setattr(einstellungen(), "backup_verzeichnis", str(tmp_path))
    ergebnis = backup_ausfuehren()
    assert alt.exists()
    assert "keine alten Backups gelöscht" in ergebnis.stdout


def test_T06_backup_raeumt_nach_aufbewahrungsfrist_auf(client, tmp_path, monkeypatch):
    alt = tmp_path / "ecocan_db_20000101_000000.dump"
    alt.write_bytes(b"x")
    os.utime(alt, (0, 0))
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE einstellung SET wert = '30'::jsonb WHERE schluessel = 'backup_aufbewahrung_tage'"))
        s.commit()
    try:
        monkeypatch.setattr(einstellungen(), "backup_verzeichnis", str(tmp_path))
        backup_ausfuehren()
        assert not alt.exists()
        assert len(list(tmp_path.glob("ecocan_db_*.dump"))) == 1
    finally:
        with neue_sitzung(kanal="job") as s:
            s.execute(text("UPDATE einstellung SET wert = NULL WHERE schluessel = 'backup_aufbewahrung_tage'"))
            s.commit()

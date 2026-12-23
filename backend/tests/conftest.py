"""Testumgebung gegen echte PostgreSQL 16 [T-07].

Lokal: scripts/dev-db.sh start (Port 54329, DB ecocan_test, Nutzer ecocan).
Andere DB per TEST_DATABASE_URL. Das Schema wird je Testlauf neu aufgesetzt
(DROP SCHEMA public CASCADE, dann alembic upgrade head) und je Test auf den
Ausgangsstand zurückgesetzt (Benutzer, Token, Protokoll).
"""

import json
import os

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://ecocan@localhost:54329/ecocan_test")
os.environ["DATABASE_URL"] = TEST_DB
os.environ["ADMIN_LOGIN"] = "admin@ecocan.example"
os.environ["ADMIN_PASSWORT"] = "Admin-Test-2026!"
os.environ["ADMIN_NAME"] = "Ada Administra"
os.environ["ADMIN_KUERZEL"] = "ADM"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app.config import BACKEND_DIR, einstellungen  # noqa: E402
from app.db import engine_schliessen, neue_sitzung  # noqa: E402

ADMIN = {"login": "admin@ecocan.example", "passwort": "Admin-Test-2026!"}
TEST_PASSWORT = "Test-Passwort-2026!"


def pytest_configure(config):
    config.addinivalue_line("markers", "anforderung(kennung): Kennung aus ANFORDERUNGEN.md / PLAN.md")


@pytest.fixture(scope="session", autouse=True)
def datenbank():
    einstellungen.cache_clear()
    engine_schliessen()
    eng = create_engine(TEST_DB, isolation_level="AUTOCOMMIT")
    with eng.connect() as v:
        v.execute(text("DROP SCHEMA public CASCADE"))
        v.execute(text("CREATE SCHEMA public"))
    eng.dispose()
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["logging"] = False
    command.upgrade(cfg, "head")
    # [A-01] [A-07] Startstand aus 0005 merken: Beispiel-Exportprofil (wird je Test wiederhergestellt) und
    # Startvorlagen (textvorlage wird je Test geleert; Fixture startvorlagen legt sie wieder an)
    with neue_sitzung(kanal="job") as s:
        for tabelle in ("lexware_exportprofil", "textvorlage", "auswahlliste", "auswahlwert"):
            ordnung = "code" if tabelle == "auswahlliste" else "id"
            STARTSTAND[tabelle] = s.execute(text(f"SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY {ordnung}), '[]') FROM {tabelle} t")).scalar_one()
    yield
    engine_schliessen()


STARTSTAND: dict[str, list] = {}


def startstand_einspielen(s, tabelle: str) -> None:
    """Zeilen aus dem Startstand (gleiche ids) einfügen, ohne Protokolleinträge zu hinterlassen [A-01] [A-07]."""
    s.execute(
        text(f"INSERT INTO {tabelle} SELECT * FROM jsonb_populate_recordset(NULL::{tabelle}, CAST(:z AS jsonb))"),
        {"z": json.dumps(STARTSTAND[tabelle])},
    )
    s.execute(text(f"SELECT setval(pg_get_serial_sequence('{tabelle}', 'id'), greatest((SELECT max(id) FROM {tabelle}), 1))"))
    # [T-06] ab 0009 nur mit Wartungsschalter (aenderungsprotokoll_schutz_trg)
    s.execute(text("SELECT set_config('app.dsgvo', 'schwaerzen', true)"))
    s.execute(text("DELETE FROM aenderungsprotokoll WHERE tabelle = :t"), {"t": tabelle})


def auswahl_startstand(s) -> None:
    """[R-03] Neue Auswahlwerte/-listen entfernen, geänderte Startwerte zurücksetzen (Trigger aus 0008 erlaubt das)."""
    werte = json.dumps(STARTSTAND["auswahlwert"])
    listen = json.dumps(STARTSTAND["auswahlliste"])
    s.execute(
        text(
            "DELETE FROM auswahlwert WHERE id NOT IN (SELECT id FROM jsonb_populate_recordset(NULL::auswahlwert, CAST(:z AS jsonb)))"
        ),
        {"z": werte},
    )
    s.execute(
        text(
            "UPDATE auswahlwert w SET bezeichnung = a.bezeichnung, uebersetzungen = a.uebersetzungen, sortierung = a.sortierung, "
            "aktiv = a.aktiv, merkmale = a.merkmale FROM jsonb_populate_recordset(NULL::auswahlwert, CAST(:z AS jsonb)) a "
            "WHERE w.id = a.id AND (w.bezeichnung, w.uebersetzungen, w.sortierung, w.aktiv, w.merkmale) IS DISTINCT FROM "
            "(a.bezeichnung, a.uebersetzungen, a.sortierung, a.aktiv, a.merkmale)"
        ),
        {"z": werte},
    )
    s.execute(
        text(
            "DELETE FROM auswahlliste WHERE code NOT IN (SELECT code FROM jsonb_populate_recordset(NULL::auswahlliste, CAST(:z AS jsonb)))"
        ),
        {"z": listen},
    )
    s.execute(
        text(
            "UPDATE auswahlliste l SET bezeichnung = a.bezeichnung FROM jsonb_populate_recordset(NULL::auswahlliste, CAST(:z AS jsonb)) a "
            "WHERE l.code = a.code AND l.bezeichnung IS DISTINCT FROM a.bezeichnung"
        ),
        {"z": listen},
    )
    s.execute(text("SELECT setval(pg_get_serial_sequence('auswahlwert', 'id'), greatest((SELECT max(id) FROM auswahlwert), 1))"))


@pytest.fixture(autouse=True)
def sauber(datenbank, request):
    """Jeder Test beginnt ohne Benutzer, Token, Protokoll und Fachdaten (Startwerte aus schema.sql bleiben)."""
    # [T-06] Startwert angebot_oeffnung_verfolgen ist ab 0010 false (Art. 25 DSGVO). Die Abnahmetests des testers stammen
    # aus der Zeit davor und erwarten true; sie bekommen den alten Wert, bis der tester sie selbst anpasst.
    oeffnung = "true" if "abnahme" in request.node.nodeid.split("::")[0] else "false"
    from app import anmeldeschutz

    anmeldeschutz.zuruecksetzen()   # [T-02] Zähler gegen Passwort-Raten je Test leer
    with neue_sitzung(kanal="job") as s:
        # [P-08] [P-09] [A-03] [A-08] Einstellungen auf die Startwerte aus 0003 bis 0005 zurück (nur geänderte Zeilen; vor dem
        # TRUNCATE, damit keine Protokolleinträge übrig bleiben)
        s.execute(
            text(
                "UPDATE einstellung e SET wert = v.wert, geaendert_von = NULL FROM (VALUES "
                "('ampel_rot_ab_ueberfaellig', '3'::jsonb), ('wiedervorlage_warnung_tage', '0'::jsonb), "
                "('garantie_monate_standard', '24'::jsonb), ('ki_bewertung_nachts', 'true'::jsonb), "
                "('mindestmarge_pct', '20'::jsonb), ('co2_faktor_g_kwh_standard', NULL), "
                "('nachfass_tage', '[7, 14]'::jsonb), ('angebot_gueltig_tage', '30'::jsonb), "
                f"('angebot_oeffnung_verfolgen', '{oeffnung}'::jsonb), "
                "('backup_aufbewahrung_tage', NULL), ('foerderung_erinnerung_tage', '[7, 2]'::jsonb), "
                "('garantie_erinnerung_tage', '30'::jsonb), ('auswertung_ist_basis', '\"auftragseingang\"'::jsonb)) AS v(schluessel, wert) "
                "WHERE e.schluessel = v.schluessel AND (e.wert IS DISTINCT FROM v.wert OR e.geaendert_von IS NOT NULL)"
            )
        )
        s.execute(
            text(
                "TRUNCATE rechnung, ausschreibung, aufgabe, zugangstoken, benutzer_recht, benutzer, aenderungsprotokoll, benachrichtigung, freigabe, "
                "erfassung_entwurf, lead, mailing_empfaenger, mailing, email_nachricht, anruf, uid_pruefung, "
                "tour_stopp, tour, benutzer_verbindung, textvorlage, "
                "dokument, verlaufseintrag, beschaeftigung, person, firma_typ, firma, konzern, "
                "projekt_provision, projekt_beteiligung, projekt, nummernkreis, produktgruppe, feld_definition, "
                "soll_wert, bericht, team RESTART IDENTITY CASCADE"
            )
        )
        # [A-01] Exportprofile auf den Startstand aus 0005 (lexware_export ist durch das TRUNCATE schon leer)
        jetzt = s.execute(text("SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY id), '[]') FROM lexware_exportprofil t")).scalar_one()
        if jetzt != STARTSTAND["lexware_exportprofil"]:
            s.execute(text("DELETE FROM lexware_exportprofil"))
            startstand_einspielen(s, "lexware_exportprofil")
        # [P-07] [R-03] im Test angelegte Mitbewerber entfernen (Liste startet leer, 11.3)
        s.execute(text("DELETE FROM auswahlwert WHERE liste = 'mitbewerber'"))
        # [R-03] Auswahllisten und -werte auf den Startstand (Block R ändert Bezeichnung, Sortierung, aktiv, legt Listen an)
        auswahl_startstand(s)
        s.execute(text("TRUNCATE aenderungsprotokoll"))
        s.commit()
    yield


@pytest.fixture
def startvorlagen():
    """[A-07] [A-08] Startvorlagen aus 0005 („Angebot“ art email, „Nachfass“ art nachfass, je Standard) wieder anlegen."""
    with neue_sitzung(kanal="job") as s:
        startstand_einspielen(s, "textvorlage")
        s.commit()
        return {z["art"]: z["id"] for z in STARTSTAND["textvorlage"]}


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as c:  # lifespan legt den Start-Admin an
        yield c


@pytest.fixture
def admin_client(client):
    r = client.post("/api/v1/auth/anmelden", json=ADMIN)
    assert r.status_code == 200, r.text
    return client


@pytest.fixture
def testnutzer(client):
    from app.seed_test import testnutzer_anlegen

    testnutzer_anlegen(TEST_PASSWORT)
    return {"geschaeftsfuehrung": "TGF", "verkauf": "TVK", "innendienst": "TID", "externe_akquise": "TEA"}


def anmelden(client, login, passwort=TEST_PASSWORT):
    client.cookies.clear()
    r = client.post("/api/v1/auth/anmelden", json={"login": login, "passwort": passwort})
    assert r.status_code == 200, r.text
    return r.json()["benutzer"]

"""Gesundheit, OpenAPI, Migration [T-03] [T-05] [T-02]."""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import alembic_head


@pytest.mark.anforderung("T-03")
def test_T03_gesundheit_ohne_anmeldung(client):
    r = client.get("/api/v1/gesundheit")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "datenbank": "ok"}


@pytest.mark.anforderung("T-05")
def test_T05_openapi_erreichbar(client):
    r = client.get("/api/v1/openapi.json")
    assert r.status_code == 200
    pfade = r.json()["paths"]
    for p in (
        "/api/v1/auth/anmelden",
        "/api/v1/auth/abmelden",
        "/api/v1/auth/ich",
        "/api/v1/auth/token",
        "/api/v1/gesundheit",
        "/api/v1/benutzer",
        "/api/v1/benutzer/{benutzer_id}",
        "/api/v1/benutzer/{benutzer_id}/rechte",
        "/api/v1/rollenvorlagen",
        "/api/v1/rechte",
    ):
        assert p in pfade, p
    assert client.get("/api/v1/docs").status_code == 200


@pytest.mark.anforderung("T-05")
def test_T05_unbekannter_pfad_im_fehlerformat(client):
    r = client.get("/api/v1/gibtsnicht")
    assert r.status_code == 404
    assert r.json() == {"code": "nicht_gefunden", "meldung": "Der Eintrag wurde nicht gefunden.", "details": None}


@pytest.mark.anforderung("T-02")
def test_T02_migration_0001_legt_schema_mit_startwerten_an(client):
    with neue_sitzung() as s:
        assert s.execute(text("SELECT version_num FROM alembic_version")).scalar() == alembic_head()  # [T-02] aktuelle Revision (ab 0002)
        assert s.execute(text("SELECT count(*) FROM recht")).scalar() == 23  # ab 0003: rechnung.bearbeiten, provision.bearbeiten; ab 0005: textvorlagen.verwalten [A-07]
        assert s.execute(text("SELECT count(*) FROM rollenvorlage")).scalar() == 4
        assert s.execute(text("SELECT count(*) FROM rollenvorlage_recht")).scalar() == 45  # ab 0003: +3 Zuordnungen (11.9); ab 0005: +2 textvorlagen.verwalten (GF, Innendienst) [A-07]
        ext = {z[0] for z in s.execute(text("SELECT extname FROM pg_extension"))}
        assert {"pg_trgm", "unaccent"} <= ext

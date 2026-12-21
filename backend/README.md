# EcoCan CRM – Backend

FastAPI (Python 3.12), SQLAlchemy 2 mit psycopg 3, Alembic, Pydantic v2, Argon2, APScheduler.
Bauvorgaben: `docs/architektur.md`. Quelle der Wahrheit: `ANFORDERUNGEN.md`.

| Teil | Ort | Start |
|---|---|---|
| REST-API `/api/v1` [T-05] | `app/` | `uvicorn app.main:app` |
| Worker (Backup u. a.) [T-06] | `app/worker/` | `python -m app.worker` |
| MCP-Server (Gerüst) [T-08] | `mcp_server/` | `python -m mcp_server` |
| Datenbankschema | `schema.sql` = Alembic-Revision `0001` | `alembic upgrade head` |
| Tests [T-07] | `tests/` | `pytest` |

OpenAPI: `/api/v1/openapi.json`, interaktive Doku: `/api/v1/docs`. Den aktuellen Vertrag für das
Frontend beschreibt `API-VERTRAG.md`.

## Lokal ohne Docker

Voraussetzungen: `uv`, PostgreSQL 16 über Homebrew (`/opt/homebrew/opt/postgresql@16`).

```bash
# 1. Datenbank starten (Port 54329, Datenbanken ecocan und ecocan_test, Nutzer ecocan ohne Passwort)
scripts/dev-db.sh start

# 2. Abhängigkeiten in backend/.venv
cd backend
uv sync

# 3. Umgebung (Werte nur für die lokale Entwicklung)
export DATABASE_URL=postgresql+psycopg://ecocan@localhost:54329/ecocan
export ADMIN_LOGIN=admin@ecocan.example ADMIN_PASSWORT='bitte-aendern-admin' ADMIN_NAME='Ada Administra' ADMIN_KUERZEL=ADM

# 4. Schema einspielen und API starten
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000
#    -> http://localhost:8000/api/v1/docs

# optional: fiktive Testnutzer je Rollenvorlage (TGF, TVK, TID, TEA)
TEST_PASSWORT='Test-Passwort-2026!' .venv/bin/python -m app.seed_test

# optional: Worker und MCP-Server
.venv/bin/python -m app.worker
API_BASIS_URL=http://localhost:8000/api/v1 .venv/bin/python -m mcp_server   # :8001, /gesundheit, /mcp
```

Beim ersten Start legt die API den Start-Admin aus `ADMIN_*` an, falls es noch keinen Benutzer gibt
(Rolle Geschäftsführung). Anmelden mit E-Mail oder Kürzel.

## Tests

```bash
scripts/dev-db.sh start
cd backend && .venv/bin/pytest            # alle Tests
.venv/bin/pytest -m anforderung -q        # nur Tests mit Kennung
```

Die Tests laufen gegen die echte PostgreSQL 16 in `ecocan_test` (änderbar mit `TEST_DATABASE_URL`).
Je Testlauf wird das Schema gelöscht (`DROP SCHEMA public CASCADE`) und per Alembic neu aufgebaut.
Jeder Test trägt `@pytest.mark.anforderung("…")` und die Kennung im Namen (z. B. `test_R01_…`).

## Mit Docker

```bash
cp .env.example .env      # im Projektwurzelordner; Passwörter ändern
docker compose up --build
```

Dienste: `db` (postgres:16, Volume `pgdata`), `api` (führt `alembic upgrade head` aus, dann uvicorn
:8000), `worker`, `mcp` (:8001), `web` (Caddy aus `frontend/`, http://localhost:8080, leitet `/api`
an `api:8000` weiter). Dokumente und Backups liegen im Volume `dateien` (`/daten` im Container).

Ein Image für api, worker und mcp (`backend/Dockerfile`, Build-Kontext = Projektwurzel; erlaubte
Dateien regelt `backend/Dockerfile.dockerignore`, `daten/` gelangt nie ins Image).

Testnutzer im Container: `docker compose exec api python -m app.seed_test`.

## Backup und Wiederherstellung [T-06] [T-02]

- `scripts/backup.sh`: `pg_dump -Fc` plus Archiv von `/daten` (ohne den Backup-Ordner). Der Worker
  ruft es täglich um 02:00 auf. Alte Backups werden nur gelöscht, wenn
  `einstellung.backup_aufbewahrung_tage` gesetzt ist.
- `scripts/restore.sh <dump> [dateien.tar.gz]`: stellt in die Datenbank aus `DATABASE_URL` wieder her.
- Manuell im Container: `docker compose exec worker /app/scripts/backup.sh`.

## Änderungsprotokoll [T-06]

Der Trigger `protokoll_schreiben()` schreibt jede Änderung in `aenderungsprotokoll`. Die API setzt
je Transaktion `app.benutzer_id` und `app.kanal` (`set_config(..., true)` = `SET LOCAL`), siehe
`app/db.py`. Kanäle: `web` (Cookie), `api` (API-Token), `mcp` (MCP-Token), `job` (Worker,
Start-Admin, Migration), `import`.

## Schema und Migrationen

`schema.sql` ist der freigegebene Ausgangsstand und mit Revision `0001` eingefroren. Änderungen am
Datenmodell nur nach Rückfrage beim architekt, dann als neue Alembic-Migration
(`alembic revision -m "…"`), nicht in `schema.sql`.

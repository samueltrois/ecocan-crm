# EcoCan CRM – ein Image für api, worker und mcp [T-02] [T-03]
# Build-Kontext ist der Projektwurzelordner (wegen scripts/backup.sh):
#   docker build -f backend/Dockerfile .
# Was in den Kontext darf, regelt backend/Dockerfile.dockerignore (nur backend/ und scripts/,
# niemals daten/ oder ergebnis_*.jsonl).
FROM python:3.12-slim-bookworm

# PostgreSQL-16-Client (pg_dump/pg_restore für Backup [T-06]); Debian liefert nur Version 15,
# die einen 16er-Server nicht sichern kann. Daher aus dem offiziellen PGDG-Repository.
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates curl tzdata; \
    install -d /usr/share/postgresql-common/pgdg; \
    curl -fsSL -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc https://www.postgresql.org/media/keys/ACCC4CF8.asc; \
    . /etc/os-release; \
    echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" > /etc/apt/sources.list.d/pgdg.list; \
    apt-get update; \
    apt-get install -y --no-install-recommends postgresql-client-16; \
    rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    BACKUP_SKRIPT=/app/scripts/backup.sh \
    BACKUP_VERZEICHNIS=/daten/backups \
    DATEIEN_VERZEICHNIS=/daten

WORKDIR /app/backend

# Abhängigkeiten zuerst (Cache), exakt nach uv.lock
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/ ./
COPY scripts/backup.sh scripts/restore.sh /app/scripts/
RUN chmod +x /app/backend/start-api.sh /app/scripts/*.sh \
    && useradd --create-home --uid 1000 ecocan \
    && mkdir -p /daten/backups /daten/dokumente \
    && chown -R ecocan:ecocan /daten

USER ecocan
VOLUME ["/daten"]
EXPOSE 8000 8001

# Standard: API (Migrationen, dann uvicorn). worker/mcp setzen in docker-compose.yml ein eigenes command.
CMD ["/app/backend/start-api.sh"]

# EcoCan CRM – kostenlose Vorführ-Installation bei Render: Oberfläche (Caddy) und API in EINEM Dienst [T-02] [T-03]
# Build-Kontext ist die Projektwurzel. Was hinein darf, regelt Dockerfile.dockerignore (nie daten/ oder ergebnis_*.jsonl).
# Für den Echtbetrieb gilt weiter docker-compose.yml mit getrennten Diensten.

# Stufe 1: Oberfläche bauen
FROM node:24-alpine AS oberflaeche
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# [Z-03] Handbuch für die Hilfe-Seite (frontend/handbuch-plugin.ts liest ../docs/handbuch.md)
COPY docs/handbuch.md /docs/handbuch.md
RUN npm run build

# Stufe 2: Caddy-Programm
FROM caddy:2-alpine AS caddy

# Stufe 3: API (wie backend/Dockerfile, ohne Backup-Werkzeuge) plus Caddy
FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
COPY --from=caddy /usr/bin/caddy /usr/local/bin/caddy

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    DATEIEN_VERZEICHNIS=/daten \
    XDG_CONFIG_HOME=/tmp/caddy \
    XDG_DATA_HOME=/tmp/caddy \
    API_UPSTREAM=localhost:8000

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
COPY frontend/Caddyfile /etc/caddy/Caddyfile
COPY --from=oberflaeche /app/dist /srv
COPY deploy/render/start.sh /app/start.sh
RUN chmod +x /app/start.sh /app/backend/start-api.sh \
    && useradd --create-home --uid 1000 ecocan \
    && mkdir -p /daten/dokumente \
    && chown -R ecocan:ecocan /daten

USER ecocan
CMD ["/app/start.sh"]

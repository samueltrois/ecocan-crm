#!/bin/sh
# Start der kostenlosen Vorführ-Installation bei Render [T-03]:
# Caddy lauscht auf dem Port von Render ($PORT, Standard 10000) und leitet /api an die API auf localhost:8000.
set -e
AUSSEN_PORT="${PORT:-10000}"
# Adresse für Links (z. B. Angebotsannahme): Render nennt sie in RENDER_EXTERNAL_URL
export OEFFENTLICHE_URL="${OEFFENTLICHE_URL:-${RENDER_EXTERNAL_URL:-http://localhost:$AUSSEN_PORT}}"
PORT="$AUSSEN_PORT" caddy start --config /etc/caddy/Caddyfile --adapter caddyfile
# API als Hauptprozess: Migrationen, Vorführdaten (DEMO_DATEN=1), dann uvicorn
PORT=8000 exec /app/backend/start-api.sh

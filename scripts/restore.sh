#!/bin/bash
# Wiederherstellung EcoCan CRM aus einem Backup [T-06] [T-02]
#
# Aufruf: scripts/restore.sh <ecocan_db_....dump> [ecocan_dateien_....tar.gz]
#   Ziel-Datenbank: DATABASE_URL (sollte leer sein; vorhandene Objekte werden ersetzt)
#   Dateien:        werden nach DATEIEN_VERZEICHNIS entpackt (falls Archiv angegeben)
#
# Umzug auf einen neuen Server (T-02): Projektordner + .env kopieren, `docker compose up -d db`,
# dann im api-Container dieses Skript mit dem letzten Backup aufrufen, danach `docker compose up -d`.
set -euo pipefail

DUMP="${1:?Pfad zur .dump-Datei fehlt}"
ARCHIV="${2:-}"
: "${DATABASE_URL:?DATABASE_URL fehlt}"
PG_URL="${DATABASE_URL/postgresql+psycopg:/postgresql:}"

[ -f "$DUMP" ] || { echo "Datei nicht gefunden: $DUMP" >&2; exit 1; }

pg_restore --clean --if-exists --no-owner --exit-on-error --dbname="$PG_URL" "$DUMP"
echo "Datenbank wiederhergestellt aus $DUMP"

if [ -n "$ARCHIV" ]; then
  : "${DATEIEN_VERZEICHNIS:?DATEIEN_VERZEICHNIS fehlt}"
  [ -f "$ARCHIV" ] || { echo "Datei nicht gefunden: $ARCHIV" >&2; exit 1; }
  mkdir -p "$DATEIEN_VERZEICHNIS"
  tar -xzf "$ARCHIV" -C "$DATEIEN_VERZEICHNIS"
  echo "Dateien wiederhergestellt nach $DATEIEN_VERZEICHNIS"
fi

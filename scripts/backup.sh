#!/bin/bash
# Tägliches Backup EcoCan CRM [T-06] [T-02]
#   1. Datenbank: pg_dump -Fc  -> $BACKUP_VERZEICHNIS/ecocan_db_<zeit>.dump
#   2. Dateien:   tar.gz von $DATEIEN_VERZEICHNIS (ohne den Backup-Ordner selbst)
#                 -> $BACKUP_VERZEICHNIS/ecocan_dateien_<zeit>.tar.gz
#   3. Aufräumen: Backups älter als BACKUP_AUFBEWAHRUNG_TAGE löschen.
#      Ist der Wert leer (einstellung.backup_aufbewahrung_tage = NULL), wird nichts gelöscht.
#
# Umgebung:
#   DATABASE_URL            postgresql[+psycopg]://nutzer:passwort@host:port/db (Pflicht)
#   BACKUP_VERZEICHNIS      Zielordner (Standard: ./backups)
#   DATEIEN_VERZEICHNIS     Dokumente-Ordner (optional; fehlt er, nur DB-Backup)
#   BACKUP_AUFBEWAHRUNG_TAGE  ganze Zahl > 0 oder leer
#
# Aufruf: scripts/backup.sh   (der Worker ruft es täglich um 02:00 auf)
set -euo pipefail

: "${DATABASE_URL:?DATABASE_URL fehlt}"
PG_URL="${DATABASE_URL/postgresql+psycopg:/postgresql:}"
BACKUP_VERZEICHNIS="${BACKUP_VERZEICHNIS:-$(cd "$(dirname "$0")/.." && pwd)/backups}"
DATEIEN_VERZEICHNIS="${DATEIEN_VERZEICHNIS:-}"
AUFBEWAHRUNG="${BACKUP_AUFBEWAHRUNG_TAGE:-}"
ZEIT="$(date +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_VERZEICHNIS"
umask 077

DUMP="$BACKUP_VERZEICHNIS/ecocan_db_${ZEIT}.dump"
pg_dump --format=custom --no-owner --file="$DUMP.tmp" "$PG_URL"
mv "$DUMP.tmp" "$DUMP"
echo "Datenbank-Backup: $DUMP"

if [ -n "$DATEIEN_VERZEICHNIS" ] && [ -d "$DATEIEN_VERZEICHNIS" ]; then
  ARCHIV="$BACKUP_VERZEICHNIS/ecocan_dateien_${ZEIT}.tar.gz"
  # Backup-Ordner nicht mitsichern, falls er im Dateien-Volume liegt
  REL_BACKUP="$(python3 -c 'import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))' "$BACKUP_VERZEICHNIS" "$DATEIEN_VERZEICHNIS" 2>/dev/null || echo "")"
  AUSSCHLUSS=()
  case "$REL_BACKUP" in ""|.|..|../*) ;; *) AUSSCHLUSS=(--exclude="./${REL_BACKUP}") ;; esac
  tar -czf "$ARCHIV.tmp" -C "$DATEIEN_VERZEICHNIS" ${AUSSCHLUSS[@]+"${AUSSCHLUSS[@]}"} .
  mv "$ARCHIV.tmp" "$ARCHIV"
  echo "Dateien-Backup: $ARCHIV"
fi

if [ -n "$AUFBEWAHRUNG" ]; then
  if ! [[ "$AUFBEWAHRUNG" =~ ^[1-9][0-9]*$ ]]; then
    echo "BACKUP_AUFBEWAHRUNG_TAGE ungültig: $AUFBEWAHRUNG" >&2
    exit 2
  fi
  find "$BACKUP_VERZEICHNIS" -maxdepth 1 -type f \( -name 'ecocan_db_*.dump' -o -name 'ecocan_dateien_*.tar.gz' \) \
    -mtime "+$AUFBEWAHRUNG" -print -delete
else
  echo "Aufbewahrung nicht festgelegt: keine alten Backups gelöscht."
fi

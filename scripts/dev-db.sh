#!/bin/bash
# Lokale Entwicklungs-Datenbank ohne Docker (nur Entwicklung/Tests).
# Nutzung: scripts/dev-db.sh start|stop|status|reset
set -euo pipefail
PGBIN=${PGBIN:-/opt/homebrew/opt/postgresql@16/bin}
DIR="$(cd "$(dirname "$0")/.." && pwd)/.devdb"
PORT=${DEV_DB_PORT:-54329}
export LC_ALL=en_US.UTF-8
case "${1:-start}" in
  start)
    [ -d "$DIR/data" ] || "$PGBIN/initdb" -D "$DIR/data" -U ecocan --auth=trust -E UTF8 >/dev/null
    # Nach einem Neustart des Mac können alte Sperrdateien auf einen fremden Prozess zeigen: nur dann beiseitelegen
    for sperre in "$DIR/data/postmaster.pid" "$DIR/.s.PGSQL.$PORT.lock"; do
      if [ -f "$sperre" ] && ! ps -p "$(head -1 "$sperre")" -o command= 2>/dev/null | grep -q postgres; then
        mv "$sperre" "$DIR/$(basename "$sperre" | sed 's/^\.//').alt"
      fi
    done
    # pg_isready statt "pg_ctl status": nach einem Neustart des Mac kann die alte postmaster.pid auf einen fremden Prozess zeigen
    "$PGBIN/pg_isready" -q -h localhost -p "$PORT" || \
      "$PGBIN/pg_ctl" -D "$DIR/data" -o "-p $PORT -k $DIR -c listen_addresses=localhost" -l "$DIR/log" -w start >/dev/null
    for db in ecocan ecocan_test; do "$PGBIN/psql" -h localhost -p $PORT -U ecocan -d postgres -tAc "select 1 from pg_database where datname='$db'" | grep -q 1 || "$PGBIN/createdb" -h localhost -p $PORT -U ecocan $db; done
    echo "postgresql://ecocan@localhost:$PORT/ecocan" ;;
  stop) "$PGBIN/pg_ctl" -D "$DIR/data" -w stop ;;
  status) "$PGBIN/pg_ctl" -D "$DIR/data" status ;;
  reset) "$0" stop || true; rm -rf "$DIR"; "$0" start ;;
esac

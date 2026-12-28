#!/bin/sh
# Start der API im Container [T-03]: erst Migrationen, dann uvicorn auf :8000 (oder $PORT, z. B. bei Render).
set -e
cd /app/backend

# Hosting-Dienste (Render) liefern postgresql://…; SQLAlchemy braucht den Treiber psycopg (Version 3).
case "$DATABASE_URL" in
  postgresql://*) DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgresql://}" ;;
  postgres://*)   DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgres://}" ;;
esac
export DATABASE_URL

alembic upgrade head

# Nur für eine Vorführ-Installation: erfundene Testnutzer und Beispieldaten (beide Skripte sind wiederholbar).
# Braucht TEST_PASSWORT. Im Echtbetrieb DEMO_DATEN nicht setzen.
if [ "${DEMO_DATEN:-0}" = "1" ]; then
  python -m app.seed_test
  python -m app.seed_demo
  python -m app.demo_auffrischen
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'

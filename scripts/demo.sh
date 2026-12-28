#!/bin/zsh
# EcoCan CRM – Vorführung starten (lokal auf dem Mac, ohne Docker).
# Setzt die Vorführ-Datenbank `ecocan_demo` jedes Mal frisch auf, spielt erfundene Beispieldaten ein
# und startet API (Port 8000) und Oberfläche (Port 5173). Beenden mit Ctrl+C.
# Echte Daten aus daten/ werden NICHT verwendet.
# Mit `demo.sh netz` ist die Vorführung auch von anderen Laptops im selben WLAN erreichbar.
set -e
ROOT=${0:A:h:h}
PG=/opt/homebrew/opt/postgresql@16/bin
V=$ROOT/backend/.venv/bin

"$ROOT/scripts/dev-db.sh" >/dev/null 2>&1 || true
$PG/dropdb -h localhost -p 54329 -U ecocan --if-exists ecocan_demo
$PG/createdb -h localhost -p 54329 -U ecocan ecocan_demo

export DATABASE_URL=postgresql+psycopg://ecocan@localhost:54329/ecocan_demo
export SITZUNG_COOKIE_SECURE=false
export DATEIEN_VERZEICHNIS=${TMPDIR:-/tmp}/ecocan-demo-dateien
ADRESSE=localhost; VITE_HOST=()
if [[ "$1" == "netz" ]]; then
  ADRESSE=$(ipconfig getifaddr en0 || ipconfig getifaddr en1)
  VITE_HOST=(--host 0.0.0.0)
fi
export OEFFENTLICHE_URL=http://$ADRESSE:5173
export TEST_PASSWORT=$(grep "^TEST_PASSWORT=" "$ROOT/.env.example" | cut -d= -f2-)
mkdir -p "$DATEIEN_VERZEICHNIS"

cd "$ROOT/backend"
$V/alembic upgrade head >/dev/null
$V/python -m app.seed_test >/dev/null
$V/python -m app.seed_demo
DEMO_DATEN=1 $V/python -m app.demo_auffrischen

$V/uvicorn app.main:app --port 8000 &
API_PID=$!
trap "kill $API_PID 2>/dev/null" EXIT
cd "$ROOT/frontend"
echo ""
echo "Vorführung läuft: http://$ADRESSE:5173  (Anmeldung siehe DEMO.md)"
npx vite --port 5173 --strictPort $VITE_HOST

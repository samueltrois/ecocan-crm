#!/bin/sh
# Start der API im Container [T-03]: erst Migrationen, dann uvicorn auf :8000.
set -e
cd /app/backend
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'

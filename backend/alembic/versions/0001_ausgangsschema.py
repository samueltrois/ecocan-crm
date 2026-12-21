"""Ausgangsschema aus backend/schema.sql (Phase 2, freigegeben am 21.12.2026) [T-02] [T-05] [T-06].

backend/schema.sql ist mit dieser Revision eingefroren. Jede spätere Änderung am
Datenmodell kommt als neue Migration (nach Rückfrage beim architekt), nicht in schema.sql.

Die Datei enthält selbst BEGIN; und COMMIT;. Beide werden beim Laden entfernt, damit
das COMMIT nicht die Alembic-Transaktion beendet, bevor alembic_version geschrieben ist.
Ausgeführt wird über den rohen psycopg-Cursor ohne Parameter, damit weder SQLAlchemy
(":name") noch psycopg ("%") Platzhalter im SQL interpretieren.

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""

import re
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA_DATEI = Path(__file__).resolve().parents[2] / "schema.sql"


def schema_sql() -> str:
    sql = SCHEMA_DATEI.read_text(encoding="utf-8")
    sql, n_begin = re.subn(r"^BEGIN;\s*$", "", sql, count=1, flags=re.MULTILINE)
    sql, n_commit = re.subn(r"^COMMIT;\s*$", "", sql, count=1, flags=re.MULTILINE)
    if n_begin != 1 or n_commit != 1:
        raise RuntimeError("schema.sql: erwartet genau ein BEGIN; und ein COMMIT; auf eigener Zeile")
    return sql


def upgrade() -> None:
    roh = op.get_bind().connection.driver_connection
    with roh.cursor() as cur:
        cur.execute(schema_sql())


def downgrade() -> None:
    raise NotImplementedError("Das Ausgangsschema wird nicht zurückgebaut. Für Tests: DROP SCHEMA public CASCADE.")

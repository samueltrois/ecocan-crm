"""Teil 3 von Block R: Änderungsprotokoll nur zum Schwärzen änderbar (docs/architektur.md 14.11) [T-06].

Trigger aenderungsprotokoll_schutz_trg (BEFORE UPDATE OR DELETE ON aenderungsprotokoll) lehnt jede Änderung ab, außer
mit dem Wartungsschalter
* app.dsgvo = 'schwaerzen' (nur POST /personen/{id}/anonymisieren setzt das per SET LOCAL) oder
* app.dsgvo = 'loeschfrist' zusammen mit app.kanal = 'job' (Worker, Löschfristen).

Der Trigger heißt nicht *_protokoll_trg; der Abdeckungstest (10.1) bleibt unberührt. TRUNCATE löst keine Zeilen-Trigger
aus und bleibt möglich (Test-Teardown).

Downgrade: Trigger und Funktion löschen, keine Daten gehen verloren.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-23
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

KONTEXT = "SELECT set_config('app.kanal', 'job', true), set_config('app.benutzer_id', '', true);\n"

UPGRADE = r"""
-- 0009_t06_dsgvo  [T-06]
CREATE FUNCTION aenderungsprotokoll_schutz() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF current_setting('app.dsgvo', true) = 'schwaerzen'
     OR (current_setting('app.dsgvo', true) = 'loeschfrist' AND current_setting('app.kanal', true) = 'job') THEN
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
  END IF;
  RAISE EXCEPTION 'protokoll_unveraenderlich: das Änderungsprotokoll wird nur beim Schwärzen nach DSGVO geändert [T-06]'
    USING ERRCODE = 'check_violation';
END $$;
CREATE TRIGGER aenderungsprotokoll_schutz_trg BEFORE UPDATE OR DELETE ON aenderungsprotokoll
  FOR EACH ROW EXECUTE FUNCTION aenderungsprotokoll_schutz();
COMMENT ON FUNCTION aenderungsprotokoll_schutz() IS
  'Änderungsprotokoll nur mit app.dsgvo = schwaerzen (Anonymisieren) oder loeschfrist + Kanal job änderbar [T-06]';
"""

DOWNGRADE = r"""
DROP TRIGGER aenderungsprotokoll_schutz_trg ON aenderungsprotokoll;
DROP FUNCTION aenderungsprotokoll_schutz();
"""


def _ausfuehren(sql: str) -> None:
    roh = op.get_bind().connection.driver_connection
    with roh.cursor() as cur:
        cur.execute(sql)


def upgrade() -> None:
    _ausfuehren(KONTEXT + UPGRADE)


def downgrade() -> None:
    _ausfuehren(KONTEXT + DOWNGRADE)

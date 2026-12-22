"""Nachträge aus der Abnahme Block A, Befund B-A2 (docs/architektur.md 12.16) [K-14] [A-08] [T-06].

1. Neue Quelle "system" in verlaufseintrag.quelle (Einträge aus Worker-Jobs, z. B. Nachfass-Mail).
2. Einmaliger, wiederholbarer Nachtrag: schon versendete Nachfass-Mails ohne Verlaufseintrag bekommen einen
   Eintrag an Firma und Projekt des Angebots (Person NULL, es wird nicht geraten).

Downgrade: Abbruch mit Meldung, solange Verlaufseinträge mit quelle = system existieren (keine stille Löschung).

Alles in einer Transaktion, Kontext app.kanal = 'job', ohne app.benutzer_id. Ausgeführt über den rohen
psycopg-Cursor ohne Parameter (wie 0001–0005).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

KONTEXT = "SELECT set_config('app.kanal', 'job', true), set_config('app.benutzer_id', '', true);\n"

# [K-14] [A-08] idempotent: nur Nachfass-Mails ohne Verlaufseintrag (auch von der Migration wiederholbar nutzbar)
NACHTRAG = r"""
INSERT INTO verlaufseintrag (firma_id, projekt_id, person_id, art_id, zeitpunkt, betreff, quelle,
                             email_nachricht_id, erfasst_von)
SELECT a.firma_id, a.projekt_id, NULL,
       (SELECT id FROM auswahlwert WHERE liste = 'verlaufsart' AND code = 'email'),
       m.gesendet_am,
       format('Angebot %s Nachfass (Stufe %s): %s', a.nummer,
              substring(m.internet_message_id FROM '^<angebot-[0-9]+-nachfass-([0-9]+)@'), coalesce(m.betreff, '')),
       'system', m.id, a.ersteller_id
FROM email_nachricht m
JOIN angebot a ON a.id = m.angebot_id
WHERE m.richtung = 'ausgehend'
  AND m.internet_message_id ~ '^<angebot-[0-9]+-nachfass-[0-9]+@'
  AND NOT EXISTS (SELECT 1 FROM verlaufseintrag v WHERE v.email_nachricht_id = m.id);
"""

UPGRADE = r"""
-- 0006_abnahme_block_a  [K-14] [A-08] [T-06]  (12.16)

-- 1. Quelle "system" für Einträge aus Worker-Jobs
ALTER TABLE verlaufseintrag DROP CONSTRAINT verlaufseintrag_quelle_check;
ALTER TABLE verlaufseintrag ADD CONSTRAINT verlaufseintrag_quelle_check CHECK (quelle IN (
  'manuell', 'import', 'outlook', 'telefonanlage', 'website', 'sprachnotiz', 'mcp', 'kunde', 'system'));
COMMENT ON COLUMN verlaufseintrag.quelle IS
  'manuell = Mensch in der Oberfläche/API, mcp = MCP, import = Excel-Import, outlook = Mailabgleich, telefonanlage, website, sprachnotiz, kunde = Kunde über Annahmeseite, system = Worker-Job (z. B. Nachfass-Mail). [K-10] [K-14] [A-08]';

-- 2. Nachtrag: vorhandene Nachfass-Mails der Firma zuordnen (idempotent)
""" + NACHTRAG

DOWNGRADE = r"""
-- 0006_abnahme_block_a rückwärts (12.16) [T-06]

-- Abbruch statt Datenverlust
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM verlaufseintrag WHERE quelle = 'system') THEN
    RAISE EXCEPTION 'Downgrade 0006: Verlaufseinträge mit quelle = system vorhanden; bitte von Hand klären.';
  END IF;
END $$;

ALTER TABLE verlaufseintrag DROP CONSTRAINT verlaufseintrag_quelle_check;
ALTER TABLE verlaufseintrag ADD CONSTRAINT verlaufseintrag_quelle_check CHECK (quelle IN (
  'manuell', 'import', 'outlook', 'telefonanlage', 'website', 'sprachnotiz', 'mcp', 'kunde'));
COMMENT ON COLUMN verlaufseintrag.quelle IS NULL;
"""


def _ausfuehren(sql: str) -> None:
    roh = op.get_bind().connection.driver_connection
    with roh.cursor() as cur:
        cur.execute(sql)


def upgrade() -> None:
    _ausfuehren(KONTEXT + UPGRADE)


def downgrade() -> None:
    _ausfuehren(KONTEXT + DOWNGRADE)

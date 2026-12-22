"""Nachträge Block P, Scheibe C nach docs/architektur.md 11.11 [P-15] [P-17] [P-18] [T-06].

1. Merker 'in_outlook_geloescht' in aufgabe.outlook_aenderung auflösen (Punkt 1) [P-15]
2. benutzer_verbindung.kalender_nachgeholt_bis: Stand des Nachholens von Löschungen je Konto (Punkt 2) [P-15]
3. benutzer_verbindung_protokoll_trg blendet die neue Spalte aus (Punkt 2) [T-06]
4. Teilindex auf aenderungsprotokoll für das Nachholen [P-15]
5. Einstellungen foerderung_erinnerung_tage [7, 2] und garantie_erinnerung_tage 30 (Punkt 4) [P-17] [P-18]
6. Startwert wiedervorlage_warnung_tage 3 -> 0, nur wenn unbestätigt (11.2, Befund B-1 Abnahme Block P) [P-08]

Alles in einer Transaktion, Kontext app.kanal = 'job', ohne app.benutzer_id (Startwerte gelten als
„noch nicht bestätigt“, 11.2). Ausgeführt über den rohen psycopg-Cursor ohne Parameter (wie 0001–0003).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

KONTEXT = "SELECT set_config('app.kanal', 'job', true), set_config('app.benutzer_id', '', true);\n"

UPGRADE = r"""
-- 1. Merker in outlook_aenderung auflösen [P-15] (11.11, Punkt 1)
--    outlook_sync_am = now() in DERSELBEN Anweisung: geaendert_am (Trigger) = outlook_sync_am
UPDATE aufgabe SET outlook_aenderung = NULL, outlook_sync_am = now()
 WHERE outlook_aenderung = 'in_outlook_geloescht' AND outlook_event_id IS NULL
   AND outlook_sync_am IS NOT NULL AND geaendert_am <= outlook_sync_am;
UPDATE aufgabe SET outlook_aenderung = NULL
 WHERE outlook_aenderung = 'in_outlook_geloescht';
COMMENT ON COLUMN aufgabe.outlook_aenderung IS
  'changeKey/ETag des verknüpften Outlook-Eintrags, sonst NULL. Keine Merker. [P-15]';

-- 2. Stand des Nachholens je Konto [P-15] (11.11, Punkt 2)
ALTER TABLE benutzer_verbindung ADD COLUMN kalender_nachgeholt_bis timestamptz;
COMMENT ON COLUMN benutzer_verbindung.kalender_nachgeholt_bis IS
  'Löschungen in Outlook (Aufgabe gelöscht / Verantwortlicher gewechselt) sind bis hier nachgeholt; NULL = ab verbunden_am. [P-15]';

-- 3. Protokoll ohne Rauschen für benutzer_verbindung [T-06]
DROP TRIGGER benutzer_verbindung_protokoll_trg ON benutzer_verbindung;
CREATE TRIGGER benutzer_verbindung_protokoll_trg AFTER INSERT OR UPDATE OR DELETE ON benutzer_verbindung
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben('token_verschluesselt', 'delta_mail', 'delta_kalender', 'kalender_nachgeholt_bis');

-- 4. Teilindex für das Nachholen [P-15]
CREATE INDEX aenderungsprotokoll_aufgabe_outlook_idx ON aenderungsprotokoll (zeitpunkt)
  WHERE tabelle = 'aufgabe' AND (alt ->> 'outlook_event_id') IS NOT NULL;

-- 5. Vorlauf der Erinnerungen als Einstellung [P-17] [P-18] (11.11, Punkt 4)
INSERT INTO einstellung (schluessel, wert, beschreibung, kennungen) VALUES
  ('foerderung_erinnerung_tage', '[7, 2]', 'Erinnerung an Förderfristen so viele Tage vorher (Liste)', 'P-17'),
  ('garantie_erinnerung_tage',   '30',     'Erinnerung vor Ablauf der Garantie einer Lieferung so viele Tage vorher', 'P-18')
ON CONFLICT (schluessel) DO NOTHING;

-- 6. Warnung an die Geschäftsführung ab dem 1. überfälligen Tag [P-08] (11.2, Befund B-1 Abnahme Block P);
--    nur der unbestätigte Startwert aus 0003 wird geändert
UPDATE einstellung SET wert = '0'
 WHERE schluessel = 'wiedervorlage_warnung_tage' AND wert = '3'::jsonb AND geaendert_von IS NULL;
"""

DOWNGRADE = r"""
-- 6. Startwert wiedervorlage_warnung_tage zurück auf 3, nur wenn unbestätigt
UPDATE einstellung SET wert = '3'
 WHERE schluessel = 'wiedervorlage_warnung_tage' AND wert = '0'::jsonb AND geaendert_von IS NULL;

-- 5. Einstellungen (der Code-Stand von 0003 liest sie nicht)
DELETE FROM einstellung WHERE schluessel IN ('foerderung_erinnerung_tage', 'garantie_erinnerung_tage');

-- 4. Teilindex
DROP INDEX aenderungsprotokoll_aufgabe_outlook_idx;

-- 3. Trigger wie 0002, danach die Spalte löschen (2.)
DROP TRIGGER benutzer_verbindung_protokoll_trg ON benutzer_verbindung;
CREATE TRIGGER benutzer_verbindung_protokoll_trg AFTER INSERT OR UPDATE OR DELETE ON benutzer_verbindung
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben('token_verschluesselt', 'delta_mail', 'delta_kalender');
ALTER TABLE benutzer_verbindung DROP COLUMN kalender_nachgeholt_bis;

-- 1. Merker für den Code-Stand von 0003 wiederherstellen
UPDATE aufgabe SET outlook_aenderung = 'in_outlook_geloescht', outlook_sync_am = now()
 WHERE outlook_event_id IS NULL AND outlook_sync_am IS NOT NULL AND geaendert_am <= outlook_sync_am;
COMMENT ON COLUMN aufgabe.outlook_aenderung IS NULL;
"""


def _ausfuehren(sql: str) -> None:
    roh = op.get_bind().connection.driver_connection
    with roh.cursor() as cur:
        cur.execute(sql)


def upgrade() -> None:
    _ausfuehren(KONTEXT + UPGRADE)


def downgrade() -> None:
    _ausfuehren(KONTEXT + DOWNGRADE)

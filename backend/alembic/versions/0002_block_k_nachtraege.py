"""Nachträge Block K nach docs/architektur.md 10.8 [T-06] [K-17] [K-20].

1. protokoll_schreiben() blendet je Trigger zusätzliche Spalten aus (TG_ARGV) [T-06]
2. Protokoll-Trigger an email_nachricht, anruf, mailing_empfaenger, uid_pruefung, tour,
   tour_stopp, benutzer_verbindung; benachrichtigung bewusst ohne (10.1) [T-06]
3. CHECK aenderungsprotokoll_kanal_ck + Spaltenkommentar (10.2) [T-06]
4. lead.extern_ref + UNIQUE (kanal, extern_ref) für idempotente Website-Anfragen (10.4) [K-20]
5. anruf.herkunft (ereignis/waehlen/testanruf) NOT NULL mit Backfill (10.5) [K-17]

Bewusst NICHT enthalten (hängen an den Fragen 15/16 an Samuel, siehe STATUS.md):
lead.kanal 'telefon', lead.anruf_id, Auswahlwert lead_quelle.telefon.

Ausgeführt wird über den rohen psycopg-Cursor ohne Parameter (wie 0001), damit weder
SQLAlchemy (":name") noch psycopg ("%") Platzhalter im SQL interpretieren.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-22
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

KANAELE_SQL = "'web', 'api', 'mcp', 'job', 'import', 'integration', 'abmeldung'"  # = app/protokoll.py KANAELE

# Tabelle -> ausgeblendete Spalten (docs/architektur.md 10.1) [T-06]
NEUE_PROTOKOLL_TRIGGER: dict[str, tuple[str, ...]] = {
    "anruf": (),
    "mailing_empfaenger": (),
    "tour_stopp": (),
    "email_nachricht": ("inhalt_text", "oeffnungen", "erste_oeffnung_am"),
    "uid_pruefung": ("antwort",),
    "tour": ("route",),
    "benutzer_verbindung": ("token_verschluesselt", "delta_mail", "delta_kalender"),
}

UPGRADE_PROTOKOLL = """
CREATE OR REPLACE FUNCTION protokoll_schreiben() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_alt  jsonb;
  v_neu  jsonb;
  v_ohne text[] := ARRAY['passwort_hash', 'token_hash'];   -- Geheimnisse nie ins Protokoll
BEGIN
  IF TG_NARGS > 0 THEN
    v_ohne := v_ohne || TG_ARGV;                            -- nur mit Argumenten, sonst wie 0001
  END IF;
  IF TG_OP IN ('UPDATE', 'DELETE') THEN v_alt := to_jsonb(OLD) - v_ohne; END IF;
  IF TG_OP IN ('INSERT', 'UPDATE') THEN v_neu := to_jsonb(NEW) - v_ohne; END IF;
  IF TG_OP = 'UPDATE' AND v_alt = v_neu THEN
    RETURN NULL;                                            -- auch: nur ausgeblendete Spalten geändert
  END IF;
  INSERT INTO aenderungsprotokoll (benutzer_id, kanal, tabelle, datensatz_id, aktion, alt, neu)
  VALUES (nullif(current_setting('app.benutzer_id', true), '')::bigint,
          nullif(current_setting('app.kanal', true), ''),
          TG_TABLE_NAME,
          coalesce(v_neu ->> 'id', v_alt ->> 'id'),
          TG_OP, v_alt, v_neu);
  RETURN NULL;
END $$;
"""

# Funktionsrumpf genau wie in schema.sql / Revision 0001
DOWNGRADE_PROTOKOLL = """
CREATE OR REPLACE FUNCTION protokoll_schreiben() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_alt jsonb;
  v_neu jsonb;
BEGIN
  -- Geheimnisse nie ins Protokoll (passwort_hash, token_hash)
  IF TG_OP IN ('UPDATE', 'DELETE') THEN v_alt := to_jsonb(OLD) - 'passwort_hash' - 'token_hash'; END IF;
  IF TG_OP IN ('INSERT', 'UPDATE') THEN v_neu := to_jsonb(NEW) - 'passwort_hash' - 'token_hash'; END IF;
  IF TG_OP = 'UPDATE' AND v_alt = v_neu THEN
    RETURN NULL;
  END IF;
  INSERT INTO aenderungsprotokoll (benutzer_id, kanal, tabelle, datensatz_id, aktion, alt, neu)
  VALUES (nullif(current_setting('app.benutzer_id', true), '')::bigint,
          nullif(current_setting('app.kanal', true), ''),
          TG_TABLE_NAME,
          coalesce(v_neu ->> 'id', v_alt ->> 'id'),
          TG_OP, v_alt, v_neu);
  RETURN NULL;
END $$;
"""


def _trigger_sql() -> str:
    teile = []
    for tabelle, ohne in NEUE_PROTOKOLL_TRIGGER.items():
        argumente = ", ".join(f"'{s}'" for s in ohne)
        teile.append(
            f"CREATE TRIGGER {tabelle}_protokoll_trg AFTER INSERT OR UPDATE OR DELETE ON {tabelle}\n"
            f"  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben({argumente});"
        )
    return "\n".join(teile) + "\n-- benachrichtigung bewusst ohne Trigger (10.1)\n"


KANAL_SQL = f"""
DO $$
DECLARE v_falsch text;
BEGIN
  SELECT string_agg(DISTINCT kanal, ', ') INTO v_falsch FROM aenderungsprotokoll
   WHERE kanal IS NOT NULL
     AND kanal NOT IN ({KANAELE_SQL});
  IF v_falsch IS NOT NULL THEN
    RAISE EXCEPTION 'Migration 0002: unbekannte Werte in aenderungsprotokoll.kanal: %', v_falsch;
  END IF;
END $$;
ALTER TABLE aenderungsprotokoll ADD CONSTRAINT aenderungsprotokoll_kanal_ck
  CHECK (kanal IS NULL OR kanal IN ({KANAELE_SQL}));
COMMENT ON COLUMN aenderungsprotokoll.kanal IS
  'web = Oberfläche, api = REST mit Token, mcp = MCP-Server, job = Worker/Migration, import = Excel-Import, integration = Telefonanlage/Website ohne Login, abmeldung = Person über Abmelde-Link; NULL = ohne Kontext. [T-06]';
"""

EXTERN_REF_SQL = """
ALTER TABLE lead ADD COLUMN extern_ref text;
UPDATE lead l
   SET extern_ref = coalesce(
         (SELECT 'id:' || btrim(e.value #>> '{}')
            FROM jsonb_each(l.rohdaten) e
           WHERE lower(e.key) IN ('anfrage_id', 'id', 'submission_id')
             AND jsonb_typeof(e.value) IN ('string', 'number')
             AND btrim(e.value #>> '{}') <> ''
           ORDER BY array_position(ARRAY['anfrage_id', 'id', 'submission_id'], lower(e.key))
           LIMIT 1),
         'sha256:' || encode(sha256(convert_to(l.rohdaten::text, 'UTF8')), 'hex'))
 WHERE l.kanal = 'website' AND l.rohdaten IS NOT NULL AND jsonb_typeof(l.rohdaten) = 'object';
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM lead WHERE extern_ref IS NOT NULL
             GROUP BY kanal, extern_ref HAVING count(*) > 1) THEN
    RAISE EXCEPTION 'Migration 0002: doppelte Website-Leads mit gleicher Anfrage gefunden. '
                    'Bitte die jüngeren Leads verwerfen oder extern_ref von Hand klären; es wird nichts automatisch zusammengelegt (Z-02).';
  END IF;
END $$;
ALTER TABLE lead ADD CONSTRAINT lead_extern_ref_uk UNIQUE (kanal, extern_ref);
COMMENT ON COLUMN lead.extern_ref IS
  'Eindeutige Referenz der Quelle je Kanal: id:<Anfrage-ID> oder sha256:<Hash von rohdaten::jsonb::text, in PostgreSQL berechnet>. [K-20]';
"""

HERKUNFT_SQL = """
ALTER TABLE anruf ADD COLUMN herkunft text;
UPDATE anruf SET herkunft = CASE
    WHEN richtung = 'eingehend' AND anlage_ref LIKE 'test-%'                       THEN 'testanruf'
    WHEN richtung = 'ausgehend' AND (anlage_ref IS NULL OR anlage_ref LIKE 'test-%') THEN 'waehlen'
    ELSE 'ereignis' END;                       -- Backfill betrifft nur Test- und Beispieldaten
ALTER TABLE anruf ALTER COLUMN herkunft SET NOT NULL;
ALTER TABLE anruf ADD CONSTRAINT anruf_herkunft_ck CHECK (herkunft IN ('ereignis', 'waehlen', 'testanruf'));
COMMENT ON COLUMN anruf.herkunft IS
  'Entstehung: ereignis = Meldung der Telefonanlage, waehlen = Klick zum Wählen im CRM, testanruf = simuliert im Testmodus. [K-17]';
"""


def _ausfuehren(sql: str) -> None:
    roh = op.get_bind().connection.driver_connection
    with roh.cursor() as cur:
        cur.execute(sql)


def upgrade() -> None:
    _ausfuehren(UPGRADE_PROTOKOLL)  # 1. [T-06]
    _ausfuehren(_trigger_sql())  # 2. [T-06]
    _ausfuehren(KANAL_SQL)  # 3. [T-06]
    _ausfuehren(EXTERN_REF_SQL)  # 4. [K-20]
    _ausfuehren(HERKUNFT_SQL)  # 5. [K-17]


def downgrade() -> None:
    # 5. [K-17]
    _ausfuehren(
        "ALTER TABLE anruf DROP CONSTRAINT anruf_herkunft_ck;\n"
        "ALTER TABLE anruf DROP COLUMN herkunft;\n"
    )
    # 4. [K-20]
    _ausfuehren(
        "ALTER TABLE lead DROP CONSTRAINT lead_extern_ref_uk;\n"
        "ALTER TABLE lead DROP COLUMN extern_ref;\n"
    )
    # 3. [T-06]  (0001 hat keinen Spaltenkommentar)
    _ausfuehren(
        "ALTER TABLE aenderungsprotokoll DROP CONSTRAINT aenderungsprotokoll_kanal_ck;\n"
        "COMMENT ON COLUMN aenderungsprotokoll.kanal IS NULL;\n"
    )
    # 2. [T-06]
    _ausfuehren("".join(f"DROP TRIGGER {t}_protokoll_trg ON {t};\n" for t in NEUE_PROTOKOLL_TRIGGER))
    # 1. [T-06] Funktionsrumpf aus 0001
    _ausfuehren(DOWNGRADE_PROTOKOLL)

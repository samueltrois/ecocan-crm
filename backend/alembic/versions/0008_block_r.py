"""Block R: eigene Felder, Auswahlwerte, Schutz des letzten Admins, Recht-Bezeichnungen (docs/architektur.md 14.10)
[R-01] [R-02] [R-03] [T-06].

0.  Vorprüfungen (Abbruch mit Meldung statt stiller Änderung): zusatzfelder überall Objekt, jeder Schlüssel mit
    feld_definition, keine reservierten Codes, auswahlliste nur bei Auswahl-Typen
1.  feld_definition: reservierte Codes (ek_, marge, materialmarge, faktor) per CHECK, Liste genau bei Auswahl-Typen,
    objekt/code/datentyp/auswahlliste unveränderlich, Löschen nur ohne Werte (Trigger feld_definition_regeln)
2.  zusatzfelder_pruefen(<objekt>) an firma, person, beschaeftigung, projekt, angebot, bestellung, lead
3.  auswahlwert: code und liste unveränderlich, Systemwerte bleiben aktiv
4.  Verzögerter Constraint-Trigger gegen das Entfernen des letzten Admins (mit Advisory-Lock, Wartungsschalter
    app.admin_schutz = 'aus')
5.  Bezeichnungen der Rechte, Kommentar zu aenderungsprotokoll.kanal

Downgrade: vollständig umkehrbar, keine Daten gehen verloren.

Constraint-Namen geprüft in pg_constraint: der CHECK aus 0001 an feld_definition heißt feld_definition_check und bleibt.
Alles in einer Transaktion, Kontext app.kanal = 'job', ohne app.benutzer_id (wie 0001–0007).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-23
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

KONTEXT = "SELECT set_config('app.kanal', 'job', true), set_config('app.benutzer_id', '', true);\n"

OBJEKTE = ("firma", "person", "beschaeftigung", "projekt", "angebot", "bestellung", "lead")

UPGRADE = r"""
-- 0008_block_r  [R-01] [R-02] [R-03] [T-06]

-- 0. Vorprüfungen
DO $$
DECLARE
  v text;
BEGIN
  IF EXISTS (SELECT 1 FROM (
       SELECT zusatzfelder z FROM firma UNION ALL SELECT zusatzfelder FROM person
       UNION ALL SELECT zusatzfelder FROM beschaeftigung UNION ALL SELECT zusatzfelder FROM projekt
       UNION ALL SELECT zusatzfelder FROM angebot UNION ALL SELECT zusatzfelder FROM bestellung
       UNION ALL SELECT zusatzfelder FROM lead) t WHERE t.z IS NULL OR jsonb_typeof(t.z) <> 'object') THEN
    RAISE EXCEPTION 'Migration 0008: zusatzfelder ist nicht überall ein JSON-Objekt; bitte von Hand klären.';
  END IF;
  SELECT string_agg(DISTINCT t.objekt || '.' || k, ', ') INTO v
  FROM (SELECT 'firma' objekt, zusatzfelder z FROM firma UNION ALL SELECT 'person', zusatzfelder FROM person
        UNION ALL SELECT 'beschaeftigung', zusatzfelder FROM beschaeftigung UNION ALL SELECT 'projekt', zusatzfelder FROM projekt
        UNION ALL SELECT 'angebot', zusatzfelder FROM angebot UNION ALL SELECT 'bestellung', zusatzfelder FROM bestellung
        UNION ALL SELECT 'lead', zusatzfelder FROM lead) t
  CROSS JOIN LATERAL jsonb_object_keys(t.z) k
  WHERE NOT EXISTS (SELECT 1 FROM feld_definition d WHERE d.objekt = t.objekt AND d.code = k);
  IF v IS NOT NULL THEN
    RAISE EXCEPTION 'Migration 0008: Zusatzfelder ohne feld_definition: % – Feld anlegen oder Werte von Hand entfernen (R-03).', v;
  END IF;
  IF EXISTS (SELECT 1 FROM feld_definition WHERE code ~ '^(ek_|marge|materialmarge|faktor)') THEN
    RAISE EXCEPTION 'Migration 0008: Felddefinition mit reserviertem Code (EK/Marge/Faktor, R-02); bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM feld_definition
             WHERE (datentyp IN ('auswahl', 'mehrfachauswahl')) <> (auswahlliste IS NOT NULL)) THEN
    RAISE EXCEPTION 'Migration 0008: auswahlliste an einem Feld ohne Auswahl-Typ; bitte von Hand klären.';
  END IF;
END $$;

-- 1. Felddefinitionen [R-03] [R-02] (14.3)
ALTER TABLE feld_definition ADD CONSTRAINT feld_definition_code_reserviert_ck
  CHECK (code !~ '^(ek_|marge|materialmarge|faktor)');
ALTER TABLE feld_definition ADD CONSTRAINT feld_definition_liste_ck
  CHECK ((datentyp IN ('auswahl', 'mehrfachauswahl')) = (auswahlliste IS NOT NULL));

CREATE FUNCTION feld_definition_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_benutzt boolean;
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF NEW.objekt IS DISTINCT FROM OLD.objekt OR NEW.code IS DISTINCT FROM OLD.code
       OR NEW.datentyp IS DISTINCT FROM OLD.datentyp OR NEW.auswahlliste IS DISTINCT FROM OLD.auswahlliste THEN
      RAISE EXCEPTION 'feld_unveraenderlich: objekt, code, datentyp und auswahlliste bleiben nach der Anlage gleich [R-03]'
        USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;
  EXECUTE format('SELECT EXISTS (SELECT 1 FROM %I WHERE zusatzfelder ? %L)', OLD.objekt, OLD.code) INTO v_benutzt;
  IF v_benutzt THEN
    RAISE EXCEPTION 'feld_in_verwendung: Feld % hat Werte; bitte deaktivieren [R-03]', OLD.code USING ERRCODE = 'check_violation';
  END IF;
  RETURN OLD;
END $$;
CREATE TRIGGER feld_definition_regeln_trg BEFORE UPDATE OR DELETE ON feld_definition
  FOR EACH ROW EXECUTE FUNCTION feld_definition_regeln();

-- 2. Zusatzfelder nur mit Definition [R-03] (14.3); TG_ARGV[0] = objekt
CREATE FUNCTION zusatzfelder_pruefen() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  k       text;
  v       jsonb;
  d       feld_definition%ROWTYPE;
  ok      boolean;
  geaendert boolean;
BEGIN
  IF NEW.zusatzfelder IS NULL OR jsonb_typeof(NEW.zusatzfelder) <> 'object' THEN
    RAISE EXCEPTION 'zusatzfeld_typ: zusatzfelder muss ein Objekt sein [R-03]' USING ERRCODE = 'check_violation';
  END IF;
  FOR k, v IN SELECT * FROM jsonb_each(NEW.zusatzfelder) LOOP
    SELECT * INTO d FROM feld_definition WHERE objekt = TG_ARGV[0] AND code = k;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'zusatzfeld_unbekannt: % [R-03]', k USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'INSERT' THEN
      geaendert := true;
    ELSE
      geaendert := (OLD.zusatzfelder -> k) IS DISTINCT FROM v;
    END IF;
    IF NOT d.aktiv AND geaendert THEN
      RAISE EXCEPTION 'zusatzfeld_inaktiv: % [R-03]', k USING ERRCODE = 'check_violation';
    END IF;
    ok := CASE d.datentyp
            WHEN 'text'            THEN jsonb_typeof(v) = 'string'
            WHEN 'zahl'            THEN jsonb_typeof(v) = 'number'
            WHEN 'ja_nein'         THEN jsonb_typeof(v) = 'boolean'
            WHEN 'datum'           THEN jsonb_typeof(v) = 'string' AND (v #>> '{}') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            WHEN 'auswahl'         THEN jsonb_typeof(v) = 'string'
            WHEN 'mehrfachauswahl' THEN jsonb_typeof(v) = 'array' AND jsonb_array_length(v) > 0
            ELSE false
          END;
    IF NOT ok THEN
      RAISE EXCEPTION 'zusatzfeld_typ: % erwartet % [R-03]', k, d.datentyp USING ERRCODE = 'check_violation';
    END IF;
  END LOOP;
  RETURN NEW;
END $$;
""" + "".join(
    f"CREATE TRIGGER {t}_zusatzfelder_trg BEFORE INSERT OR UPDATE OF zusatzfelder ON {t}\n"
    f"  FOR EACH ROW EXECUTE FUNCTION zusatzfelder_pruefen('{t}');\n"
    for t in OBJEKTE
) + r"""
-- 3. Auswahlwerte: Code und Liste fest, Systemwerte bleiben aktiv [R-03] (14.4)
CREATE FUNCTION auswahlwert_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.code IS DISTINCT FROM OLD.code OR NEW.liste IS DISTINCT FROM OLD.liste THEN
    RAISE EXCEPTION 'auswahlwert_unveraenderlich: code und liste bleiben gleich [R-03]' USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.system AND NOT NEW.aktiv THEN
    RAISE EXCEPTION 'systemwert_gesperrt: Systemwert % kann nicht deaktiviert werden [R-03]', OLD.code USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER auswahlwert_regeln_trg BEFORE UPDATE ON auswahlwert
  FOR EACH ROW EXECUTE FUNCTION auswahlwert_regeln();

-- 4. Schutz des letzten Admins [R-01] (14.2)
CREATE FUNCTION admin_anzahl() RETURNS integer
LANGUAGE sql STABLE AS $$
  SELECT count(*)::int FROM benutzer b
  WHERE b.aktiv AND b.passwort_hash IS NOT NULL
    AND EXISTS (SELECT 1 FROM v_benutzer_recht v WHERE v.benutzer_id = b.id AND v.recht_code = 'benutzer.verwalten')
$$;

CREATE FUNCTION admin_schutz_pruefen() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_betroffen boolean := false;
BEGIN
  IF current_setting('app.admin_schutz', true) = 'aus' THEN
    RETURN NULL;
  END IF;
  IF TG_TABLE_NAME = 'benutzer' THEN
    -- alte Zeile war Admin (Vorlage oder Zusatz, kein Entzug), bewertet mit dem Rechte-Stand zum Prüfzeitpunkt
    v_betroffen := OLD.aktiv AND OLD.passwort_hash IS NOT NULL AND (
         (EXISTS (SELECT 1 FROM rollenvorlage_recht WHERE rollenvorlage_id = OLD.rollenvorlage_id AND recht_code = 'benutzer.verwalten')
          AND NOT EXISTS (SELECT 1 FROM benutzer_recht WHERE benutzer_id = OLD.id AND recht_code = 'benutzer.verwalten' AND NOT erlaubt))
      OR EXISTS (SELECT 1 FROM benutzer_recht WHERE benutzer_id = OLD.id AND recht_code = 'benutzer.verwalten' AND erlaubt));
  ELSIF TG_TABLE_NAME = 'benutzer_recht' THEN
    IF TG_OP = 'DELETE' THEN
      v_betroffen := OLD.recht_code = 'benutzer.verwalten' AND OLD.erlaubt;
    ELSIF TG_OP = 'INSERT' THEN
      v_betroffen := NEW.recht_code = 'benutzer.verwalten' AND NOT NEW.erlaubt;
    ELSE
      v_betroffen := (NEW.recht_code = 'benutzer.verwalten' AND NOT NEW.erlaubt)
                  OR (OLD.recht_code = 'benutzer.verwalten' AND OLD.erlaubt);
    END IF;
  ELSE  -- rollenvorlage_recht
    v_betroffen := OLD.recht_code = 'benutzer.verwalten';
  END IF;
  IF NOT coalesce(v_betroffen, false) THEN
    RETURN NULL;
  END IF;
  PERFORM pg_advisory_xact_lock(hashtext('ecocan:letzter_admin'));   -- gegen den Wettlauf (14.2)
  IF admin_anzahl() = 0 THEN
    RAISE EXCEPTION 'letzter_admin: Mindestens eine aktive Person mit Login muss Benutzer und Rechte verwalten können [R-01]'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER benutzer_admin_schutz_trg AFTER UPDATE OF aktiv, passwort_hash, rollenvorlage_id OR DELETE ON benutzer
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION admin_schutz_pruefen();
CREATE CONSTRAINT TRIGGER benutzer_recht_admin_schutz_trg AFTER INSERT OR UPDATE OR DELETE ON benutzer_recht
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION admin_schutz_pruefen();
CREATE CONSTRAINT TRIGGER rollenvorlage_recht_admin_schutz_trg AFTER UPDATE OR DELETE ON rollenvorlage_recht
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION admin_schutz_pruefen();

-- 5. Recht-Bezeichnungen [R-01] [R-03] [T-06] (14.9)
UPDATE recht SET bezeichnung = 'Eigene Felder und Auswahllisten anlegen und ändern', kennungen = 'R-03' WHERE code = 'felder.verwalten';
UPDATE recht SET bezeichnung = 'Benutzer, Rollenvorlagen und Rechte je Person verwalten', kennungen = 'R-01, R-02, R-03' WHERE code = 'benutzer.verwalten';
UPDATE recht SET bezeichnung = 'Änderungsprotokoll lesen', kennungen = 'T-06' WHERE code = 'protokoll.lesen';
UPDATE recht SET bezeichnung = 'Auskunft, Anonymisierung und Löschfristen', kennungen = 'T-06' WHERE code = 'dsgvo.ausfuehren';

COMMENT ON COLUMN aenderungsprotokoll.kanal IS
  'web = Oberfläche, api = REST mit persönlichem Token (bestätigt in Block R), mcp = MCP-Server, job = Worker/Migration, import = Excel-Import, integration = Telefonanlage/Website ohne Login, abmeldung = Person über Abmelde-Link, kunde = Annahmeseite; NULL = ohne Kontext. [T-06]';
"""

DOWNGRADE = r"""
-- 5. Bezeichnungen und Kommentar wie 0001 bzw. 0005
UPDATE recht SET bezeichnung = 'Neue Felder und Auswahlwerte anlegen', kennungen = 'R-03' WHERE code = 'felder.verwalten';
UPDATE recht SET bezeichnung = 'Benutzer und Rechte verwalten', kennungen = 'R-01' WHERE code = 'benutzer.verwalten';
UPDATE recht SET bezeichnung = 'Änderungsprotokoll lesen', kennungen = 'T-06' WHERE code = 'protokoll.lesen';
UPDATE recht SET bezeichnung = 'Auskunft und Löschung je Person', kennungen = 'T-06' WHERE code = 'dsgvo.ausfuehren';
COMMENT ON COLUMN aenderungsprotokoll.kanal IS
  'web = Oberfläche, api = REST mit Token, mcp = MCP-Server, job = Worker/Migration, import = Excel-Import, integration = Telefonanlage/Website ohne Login, abmeldung = Person über Abmelde-Link, kunde = Kunde über Annahmeseite/Öffnungspixel; NULL = ohne Kontext. [T-06]';

-- 4.
DROP TRIGGER rollenvorlage_recht_admin_schutz_trg ON rollenvorlage_recht;
DROP TRIGGER benutzer_recht_admin_schutz_trg ON benutzer_recht;
DROP TRIGGER benutzer_admin_schutz_trg ON benutzer;
DROP FUNCTION admin_schutz_pruefen();
DROP FUNCTION admin_anzahl();

-- 3.
DROP TRIGGER auswahlwert_regeln_trg ON auswahlwert;
DROP FUNCTION auswahlwert_regeln();

-- 2.
""" + "".join(f"DROP TRIGGER {t}_zusatzfelder_trg ON {t};\n" for t in OBJEKTE) + r"""
DROP FUNCTION zusatzfelder_pruefen();

-- 1.
DROP TRIGGER feld_definition_regeln_trg ON feld_definition;
DROP FUNCTION feld_definition_regeln();
ALTER TABLE feld_definition DROP CONSTRAINT feld_definition_liste_ck;
ALTER TABLE feld_definition DROP CONSTRAINT feld_definition_code_reserviert_ck;
"""


def _ausfuehren(sql: str) -> None:
    roh = op.get_bind().connection.driver_connection
    with roh.cursor() as cur:
        cur.execute(sql)


def upgrade() -> None:
    _ausfuehren(KONTEXT + UPGRADE)


def downgrade() -> None:
    _ausfuehren(KONTEXT + DOWNGRADE)

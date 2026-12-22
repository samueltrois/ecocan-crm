"""Block B: Bestellungen, Lieferungen, Vorjahresvergleich, Garantie je Lieferung (docs/architektur.md 13.14)
[B-01] [B-02] [B-03] [P-18] [R-02] [T-06] [Z-01].

0.  Vorprüfungen (Abbruch mit Meldung statt stiller Änderung)
1.  Status ohne "teilgeliefert" (abgeleitet), Storno mit Grund, Kunde <> Lieferant
2.  Bestellnummer unveränderlich; mitgegebene Nummer nur Import/Job und mit Zählererhöhung
3.  Trigger bestellung_regeln (Übergänge, Sperre nach Storno, Firmen fest nach Lieferung, Geschäftsjahr fest)
4.  lieferung.bestellung_id ON DELETE RESTRICT, Index, Lieferschein eindeutig je Bestellung
5.  garantie_bis generiert (lieferdatum + garantie_monate), garantie_monate NOT NULL
6.  Trigger lieferung_regeln (Erben des Projekts, keine Lieferung zu stornierter Bestellung, letzte Lieferung)
7.  Verzögerter Constraint-Trigger: Summe der Anteile <= Bestellwert
8.  Reklamation erbt Projekt und Lieferant von der Lieferung (CHECK)
9.  Sichten v_bestellung_kennzahlen und v_bestellung_projekt
10. Bezeichnung des Rechts bestellung.bearbeiten

Downgrade: Abbruch, solange stornierte Bestellungen oder Reklamationen mit Lieferung existieren (keine stille
Löschung), sonst vollständig zurück auf den Stand 0006.

Constraint-Namen geprüft in pg_constraint: bestellung_status_check, lieferung_bestellung_id_fkey.
Alles in einer Transaktion, Kontext app.kanal = 'job', ohne app.benutzer_id. Ausgeführt über den rohen
psycopg-Cursor ohne Parameter (wie 0001–0006).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

KONTEXT = "SELECT set_config('app.kanal', 'job', true), set_config('app.benutzer_id', '', true);\n"

UPGRADE = r"""
-- 0007_block_b  [B-01] [B-02] [B-03] [P-18] [R-02] [T-06] [Z-01]

-- 0. Vorprüfungen (Abbruch mit Meldung statt stiller Änderung)
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM lieferung WHERE garantie_monate IS NULL) THEN
    RAISE EXCEPTION 'Migration 0007: Lieferungen ohne garantie_monate vorhanden; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM lieferung WHERE garantie_bis IS NOT NULL
             AND garantie_bis <> (lieferdatum + make_interval(months => garantie_monate::int))::date) THEN
    RAISE EXCEPTION 'Migration 0007: garantie_bis weicht von lieferdatum + garantie_monate ab; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM bestellung WHERE status = 'storniert') THEN
    RAISE EXCEPTION 'Migration 0007: stornierte Bestellungen ohne Grund vorhanden; bitte Grund nachtragen.';
  END IF;
  IF EXISTS (SELECT 1 FROM reklamation WHERE lieferung_id IS NOT NULL
             AND (projekt_id IS NOT NULL OR lieferant_firma_id IS NOT NULL)) THEN
    RAISE EXCEPTION 'Migration 0007: Reklamationen mit Lieferung und eigenem Projekt/Lieferant; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM lieferung l JOIN bestellung b ON b.id = l.bestellung_id
             GROUP BY b.id, b.ek_netto, b.vk_netto
             HAVING sum(l.ek_netto) > coalesce(b.ek_netto, -1) OR sum(l.vk_netto) > coalesce(b.vk_netto, -1)) THEN
    RAISE EXCEPTION 'Migration 0007: Anteile der Lieferungen über dem Bestellwert; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM bestellung WHERE kunde_firma_id = lieferant_firma_id) THEN
    RAISE EXCEPTION 'Migration 0007: Bestellungen mit Kunde = Lieferant vorhanden; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM lieferung WHERE lieferschein_nr IS NOT NULL
             GROUP BY bestellung_id, lieferschein_nr HAVING count(*) > 1) THEN
    RAISE EXCEPTION 'Migration 0007: doppelte Lieferscheinnummern je Bestellung; bitte zuerst zusammenführen (keine automatische Zusammenlegung).';
  END IF;
END $$;

-- 1. Status ohne "teilgeliefert", Storno mit Grund [B-01] (13.3, 13.4)
UPDATE bestellung SET status = 'offen' WHERE status = 'teilgeliefert';
ALTER TABLE bestellung DROP CONSTRAINT bestellung_status_check;
ALTER TABLE bestellung ADD CONSTRAINT bestellung_status_check CHECK (status IN ('offen', 'geliefert', 'storniert'));
ALTER TABLE bestellung ADD COLUMN storno_grund text;
COMMENT ON COLUMN bestellung.storno_grund IS 'Pflicht bei status = storniert (Stornieren statt Löschen). [B-01] [T-06]';
ALTER TABLE bestellung ADD CONSTRAINT bestellung_storno_ck
  CHECK ((status = 'storniert') = (storno_grund IS NOT NULL AND btrim(storno_grund) <> ''));
ALTER TABLE bestellung ADD CONSTRAINT bestellung_firmen_ck CHECK (kunde_firma_id <> lieferant_firma_id);
COMMENT ON COLUMN bestellung.status IS
  'offen | geliefert (vollständig, von Hand) | storniert (nur ohne Lieferungen, mit storno_grund). teilgeliefert wird abgeleitet (v_bestellung_kennzahlen.lieferstatus). [B-01] [B-02]';

-- 2. Nummer unveränderlich, mitgegebene Nummer nur Import/Job und mit Zählererhöhung [B-01] [Z-01] (13.5)
CREATE OR REPLACE FUNCTION bestellnummer_vergeben() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_gj    smallint;
  v_kanal text := current_setting('app.kanal', true);
  v_teile text[];
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF NEW.nummer IS DISTINCT FROM OLD.nummer THEN
      RAISE EXCEPTION 'Die Bestellnummer % ist unveränderlich [B-01]', OLD.nummer USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;
  IF NEW.nummer IS NULL THEN
    v_gj := geschaeftsjahr(NEW.bestelldatum);
    NEW.nummer := 'B-' || geschaeftsjahr_kurz(v_gj) || '-'
                  || lpad(naechste_nummer('bestellung', v_gj)::text, 3, '0');
  ELSIF v_kanal IS DISTINCT FROM 'import' AND v_kanal IS DISTINCT FROM 'job' THEN
    RAISE EXCEPTION 'Bestellnummern vergibt das System; mitgegeben nur beim Import [B-01] [Z-01]' USING ERRCODE = 'check_violation';
  ELSE
    v_teile := regexp_match(NEW.nummer, '^B-([0-9]{2})([0-9]{2})-([0-9]{3,})$');
    IF v_teile IS NOT NULL THEN
      v_gj := (2000 + v_teile[1]::int)::smallint;
      INSERT INTO nummernkreis (kreis, geschaeftsjahr, letzte_nummer)
      VALUES ('bestellung', v_gj, v_teile[3]::int)
      ON CONFLICT (kreis, geschaeftsjahr)
      DO UPDATE SET letzte_nummer = GREATEST(nummernkreis.letzte_nummer, EXCLUDED.letzte_nummer);
    END IF;
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER bestellung_nummer_trg ON bestellung;
CREATE TRIGGER bestellung_nummer_trg BEFORE INSERT OR UPDATE OF nummer ON bestellung
  FOR EACH ROW EXECUTE FUNCTION bestellnummer_vergeben();

-- 3. Regeln der Bestellung [B-01] [B-02] [B-03] (13.3, 13.5, 13.6)
CREATE FUNCTION bestellung_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_hat_lieferung boolean;
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'offen' AND current_setting('app.kanal', true) IS DISTINCT FROM 'import' THEN
      RAISE EXCEPTION 'Neue Bestellungen beginnen mit Status offen [B-01]' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;
  v_hat_lieferung := EXISTS (SELECT 1 FROM lieferung WHERE bestellung_id = NEW.id);
  -- geschaeftsjahr ausnehmen: generierte Spalten sind in NEW eines BEFORE-Triggers noch nicht berechnet
  IF OLD.status = 'storniert' AND (to_jsonb(NEW) - 'notiz' - 'zusatzfelder' - 'geaendert_am' - 'geaendert_von' - 'geschaeftsjahr')
                              IS DISTINCT FROM (to_jsonb(OLD) - 'notiz' - 'zusatzfelder' - 'geaendert_am' - 'geaendert_von' - 'geschaeftsjahr') THEN
    RAISE EXCEPTION 'bestellung_storniert: Bestellung % ist storniert [B-01]', OLD.nummer USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF NEW.status = 'storniert' AND v_hat_lieferung THEN
      RAISE EXCEPTION 'bestellung_hat_lieferungen: Stornieren nur ohne Lieferungen [B-01]' USING ERRCODE = 'check_violation';
    ELSIF NEW.status = 'geliefert' AND NOT v_hat_lieferung THEN
      RAISE EXCEPTION 'keine_lieferung: geliefert verlangt mindestens eine Lieferung [B-02]' USING ERRCODE = 'check_violation';
    ELSIF OLD.status = 'geliefert' AND NEW.status = 'storniert' THEN
      RAISE EXCEPTION 'status_wechsel_unzulaessig [B-01]' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  IF v_hat_lieferung AND (NEW.kunde_firma_id <> OLD.kunde_firma_id OR NEW.lieferant_firma_id <> OLD.lieferant_firma_id) THEN
    RAISE EXCEPTION 'bestellung_hat_lieferungen: Kunde und Lieferant sind nach der ersten Lieferung fest [B-02] [P-18]' USING ERRCODE = 'check_violation';
  END IF;
  IF geschaeftsjahr(NEW.bestelldatum) <> geschaeftsjahr(OLD.bestelldatum) THEN
    RAISE EXCEPTION 'geschaeftsjahr_wechsel: Bestelldatum nur innerhalb des Geschäftsjahres änderbar [B-03]' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER bestellung_regeln_trg BEFORE INSERT OR UPDATE ON bestellung
  FOR EACH ROW EXECUTE FUNCTION bestellung_regeln();

-- 4. Lieferung: kein Cascade, Index, Lieferschein eindeutig je Bestellung [B-02] [T-06] (13.4, 13.8)
ALTER TABLE lieferung DROP CONSTRAINT lieferung_bestellung_id_fkey;
ALTER TABLE lieferung ADD CONSTRAINT lieferung_bestellung_id_fkey
  FOREIGN KEY (bestellung_id) REFERENCES bestellung(id) ON DELETE RESTRICT;
CREATE INDEX lieferung_bestellung_idx ON lieferung (bestellung_id);
CREATE UNIQUE INDEX lieferung_lieferschein_uk ON lieferung (bestellung_id, lieferschein_nr) WHERE lieferschein_nr IS NOT NULL;

-- 5. Garantieende generiert [P-18] (13.9, Vormerkung 11.5)
DROP INDEX lieferung_garantie_idx;
ALTER TABLE lieferung DROP COLUMN garantie_bis;
ALTER TABLE lieferung ALTER COLUMN garantie_monate SET NOT NULL;
ALTER TABLE lieferung ADD COLUMN garantie_bis date
  GENERATED ALWAYS AS ((lieferdatum + make_interval(months => garantie_monate::int))::date) STORED;
CREATE INDEX lieferung_garantie_idx ON lieferung (garantie_bis);
COMMENT ON COLUMN lieferung.garantie_bis IS 'Garantieende = lieferdatum + garantie_monate (generiert, Startwert Frage 35: ab Lieferdatum). [P-18]';
COMMENT ON COLUMN lieferung.projekt_id IS 'NULL = Projekt der Bestellung; gesetzt nur bei abweichender Zuordnung (Teillieferung). [B-02]';
COMMENT ON COLUMN lieferung.ek_netto IS 'Anteil am EK der Bestellung (optional); Summe <= bestellung.ek_netto. [B-02] [R-02]';
COMMENT ON COLUMN lieferung.vk_netto IS 'Anteil am VK der Bestellung (optional); Summe <= bestellung.vk_netto. [B-02]';

-- 6. Regeln der Lieferung [B-02] (13.3)
CREATE FUNCTION lieferung_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_status  text;
  v_projekt bigint;
BEGIN
  IF TG_OP IN ('INSERT', 'UPDATE') THEN
    SELECT status, projekt_id INTO v_status, v_projekt FROM bestellung WHERE id = NEW.bestellung_id;
    IF NEW.projekt_id IS NOT NULL AND NEW.projekt_id = v_projekt THEN
      NEW.projekt_id := NULL;   -- Erben (13.1): gleiches Projekt wie die Bestellung wird nicht gespeichert
    END IF;
    IF v_status = 'storniert' THEN
      RAISE EXCEPTION 'bestellung_storniert: keine Lieferung zu einer stornierten Bestellung [B-01]' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.bestellung_id <> OLD.bestellung_id THEN
      RAISE EXCEPTION 'Eine Lieferung wechselt die Bestellung nicht [B-02]' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;
  -- DELETE: letzte Lieferung einer gelieferten Bestellung
  IF EXISTS (SELECT 1 FROM bestellung b WHERE b.id = OLD.bestellung_id AND b.status = 'geliefert')
     AND NOT EXISTS (SELECT 1 FROM lieferung WHERE bestellung_id = OLD.bestellung_id AND id <> OLD.id) THEN
    RAISE EXCEPTION 'bestellung_geliefert: letzte Lieferung einer gelieferten Bestellung [B-02]' USING ERRCODE = 'check_violation';
  END IF;
  RETURN OLD;
END $$;
CREATE TRIGGER lieferung_regeln_trg BEFORE INSERT OR UPDATE OR DELETE ON lieferung
  FOR EACH ROW EXECUTE FUNCTION lieferung_regeln();

-- 7. Anteile <= Bestellwert, am Ende der Transaktion [B-02] (13.2)
CREATE FUNCTION lieferung_anteil_pruefen() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_id bigint;
BEGIN
  -- getrennte Zuweisung: ein CASE mit NEW.id und NEW.bestellung_id würde je nach Tabelle am fehlenden Feld scheitern
  IF TG_TABLE_NAME = 'bestellung' THEN
    v_id := NEW.id;
  ELSE
    v_id := NEW.bestellung_id;
  END IF;
  IF EXISTS (SELECT 1 FROM bestellung b
             WHERE b.id = v_id
               AND ((SELECT sum(ek_netto) FROM lieferung WHERE bestellung_id = b.id) > coalesce(b.ek_netto, -1)
                 OR (SELECT sum(vk_netto) FROM lieferung WHERE bestellung_id = b.id) > coalesce(b.vk_netto, -1))) THEN
    RAISE EXCEPTION 'anteil_zu_hoch: Summe der Anteile über dem Bestellwert (Bestellung %) [B-02]', v_id USING ERRCODE = 'check_violation';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER lieferung_anteil_trg AFTER INSERT OR UPDATE OF ek_netto, vk_netto, bestellung_id ON lieferung
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION lieferung_anteil_pruefen();
CREATE CONSTRAINT TRIGGER bestellung_anteil_trg AFTER UPDATE OF ek_netto, vk_netto ON bestellung
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION lieferung_anteil_pruefen();
-- sum(NULL-Anteile) ist NULL -> Vergleich NULL -> keine Verletzung; Anteil ohne Bestellwert: sum > -1 -> Verletzung (gewollt).

-- 8. Reklamation erbt Projekt und Lieferant von der Lieferung [P-18] (13.9)
ALTER TABLE reklamation ADD CONSTRAINT reklamation_lieferung_ck
  CHECK (lieferung_id IS NULL OR (projekt_id IS NULL AND lieferant_firma_id IS NULL));
CREATE INDEX reklamation_lieferung_idx ON reklamation (lieferung_id);

-- 9. Sichten [B-01] [B-02] [B-03] (13.2, 13.3, 13.7)
CREATE VIEW v_bestellung_kennzahlen AS
SELECT b.id AS bestellung_id, b.nummer, b.geschaeftsjahr, b.bestelldatum, b.kunde_firma_id, b.lieferant_firma_id,
       b.projekt_id, b.verkaeufer_id, b.angebot_id, b.status, b.vk_netto, b.ek_netto,
       CASE WHEN b.ek_netto IS NOT NULL AND b.vk_netto IS NOT NULL THEN b.vk_netto - b.ek_netto END AS marge_eur,
       CASE WHEN b.ek_netto IS NOT NULL AND b.vk_netto > 0
            THEN round((b.vk_netto - b.ek_netto) / b.vk_netto * 100, 2) END AS marge_pct,
       count(l.id) AS anzahl_lieferungen,
       max(l.lieferdatum) AS letzte_lieferung,
       CASE WHEN b.status IN ('storniert', 'geliefert') THEN b.status
            WHEN count(l.id) > 0 THEN 'teilgeliefert' ELSE 'offen' END AS lieferstatus,
       coalesce(sum(l.vk_netto), 0) AS vk_aufgeteilt,
       coalesce(sum(l.ek_netto), 0) AS ek_aufgeteilt
FROM bestellung b
LEFT JOIN lieferung l ON l.bestellung_id = b.id
GROUP BY b.id;
COMMENT ON VIEW v_bestellung_kennzahlen IS
  'Je Bestellung: Marge, Lieferstatus (teilgeliefert abgeleitet), aufgeteilte Anteile. Grundlage für Liste und Vorjahresvergleich. [B-01] [B-02] [B-03]';

CREATE VIEW v_bestellung_projekt AS
SELECT l.bestellung_id, coalesce(l.projekt_id, b.projekt_id) AS projekt_id,
       sum(l.vk_netto) AS vk_netto, sum(l.ek_netto) AS ek_netto, 'anteil'::text AS herkunft
FROM lieferung l JOIN bestellung b ON b.id = l.bestellung_id
WHERE b.status <> 'storniert' AND (l.vk_netto IS NOT NULL OR l.ek_netto IS NOT NULL)
GROUP BY l.bestellung_id, coalesce(l.projekt_id, b.projekt_id)
UNION ALL
SELECT b.id, b.projekt_id,
       b.vk_netto - coalesce((SELECT sum(vk_netto) FROM lieferung WHERE bestellung_id = b.id), 0),
       b.ek_netto - coalesce((SELECT sum(ek_netto) FROM lieferung WHERE bestellung_id = b.id), 0),
       'rest'::text
FROM bestellung b
WHERE b.status <> 'storniert';
COMMENT ON VIEW v_bestellung_projekt IS
  'Bestellwert je Projekt: Anteile beim wirksamen Projekt der Lieferung, Rest beim Projekt der Bestellung (NULL = ohne Projekt). [B-02]';

-- 10. Recht beschreiben [R-01] (13.10)
UPDATE recht SET bezeichnung = 'Bestellungen und Lieferungen bearbeiten', kennungen = 'B-01, B-02, B-03, P-18'
 WHERE code = 'bestellung.bearbeiten';
"""

DOWNGRADE = r"""
-- 0007_block_b rückwärts (13.14) [T-06]

-- Abbruch statt Datenverlust
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM bestellung WHERE status = 'storniert') THEN
    RAISE EXCEPTION 'Downgrade 0007: stornierte Bestellungen vorhanden (der Storno-Grund ginge verloren); bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM reklamation WHERE lieferung_id IS NOT NULL) THEN
    RAISE EXCEPTION 'Downgrade 0007: Reklamationen mit Lieferung vorhanden (Projekt und Lieferant sind nur geerbt); bitte von Hand klären.';
  END IF;
END $$;

-- 10. Recht
UPDATE recht SET bezeichnung = 'Bestellungen bearbeiten', kennungen = 'B-01, B-02' WHERE code = 'bestellung.bearbeiten';

-- 9. Sichten
DROP VIEW v_bestellung_projekt;
DROP VIEW v_bestellung_kennzahlen;

-- 8. Reklamation
DROP INDEX reklamation_lieferung_idx;
ALTER TABLE reklamation DROP CONSTRAINT reklamation_lieferung_ck;

-- 7. Anteile
DROP TRIGGER bestellung_anteil_trg ON bestellung;
DROP TRIGGER lieferung_anteil_trg ON lieferung;
DROP FUNCTION lieferung_anteil_pruefen();

-- 6. Regeln der Lieferung
DROP TRIGGER lieferung_regeln_trg ON lieferung;
DROP FUNCTION lieferung_regeln();

-- 3. Regeln der Bestellung
DROP TRIGGER bestellung_regeln_trg ON bestellung;
DROP FUNCTION bestellung_regeln();

-- 5. garantie_bis wieder als normale Spalte (gefüllt mit dem bisher generierten Wert)
DROP INDEX lieferung_garantie_idx;
ALTER TABLE lieferung DROP COLUMN garantie_bis;
ALTER TABLE lieferung ADD COLUMN garantie_bis date;
UPDATE lieferung SET garantie_bis = (lieferdatum + make_interval(months => garantie_monate::int))::date;
CREATE INDEX lieferung_garantie_idx ON lieferung (garantie_bis);
ALTER TABLE lieferung ALTER COLUMN garantie_monate DROP NOT NULL;
COMMENT ON COLUMN lieferung.projekt_id IS NULL;
COMMENT ON COLUMN lieferung.ek_netto IS NULL;
COMMENT ON COLUMN lieferung.vk_netto IS NULL;

-- 4. Lieferung: Index, Lieferschein, Cascade wie in 0001
DROP INDEX lieferung_lieferschein_uk;
DROP INDEX lieferung_bestellung_idx;
ALTER TABLE lieferung DROP CONSTRAINT lieferung_bestellung_id_fkey;
ALTER TABLE lieferung ADD CONSTRAINT lieferung_bestellung_id_fkey
  FOREIGN KEY (bestellung_id) REFERENCES bestellung(id) ON DELETE CASCADE;

-- 2. Nummer wie in 0001
DROP TRIGGER bestellung_nummer_trg ON bestellung;
CREATE OR REPLACE FUNCTION bestellnummer_vergeben() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_gj smallint;
BEGIN
  IF NEW.nummer IS NULL THEN
    v_gj := geschaeftsjahr(NEW.bestelldatum);
    NEW.nummer := 'B-' || geschaeftsjahr_kurz(v_gj) || '-'
                  || lpad(naechste_nummer('bestellung', v_gj)::text, 3, '0');
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER bestellung_nummer_trg BEFORE INSERT ON bestellung
  FOR EACH ROW EXECUTE FUNCTION bestellnummer_vergeben();

-- 1. Status und Storno wie in 0001
ALTER TABLE bestellung DROP CONSTRAINT bestellung_firmen_ck;
ALTER TABLE bestellung DROP CONSTRAINT bestellung_storno_ck;
ALTER TABLE bestellung DROP COLUMN storno_grund;
ALTER TABLE bestellung DROP CONSTRAINT bestellung_status_check;
ALTER TABLE bestellung ADD CONSTRAINT bestellung_status_check
  CHECK (status IN ('offen', 'teilgeliefert', 'geliefert', 'storniert'));
COMMENT ON COLUMN bestellung.status IS NULL;
"""


def _ausfuehren(sql: str) -> None:
    roh = op.get_bind().connection.driver_connection
    with roh.cursor() as cur:
        cur.execute(sql)


def upgrade() -> None:
    _ausfuehren(KONTEXT + UPGRADE)


def downgrade() -> None:
    _ausfuehren(KONTEXT + DOWNGRADE)

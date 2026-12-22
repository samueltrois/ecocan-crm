"""Nachträge Block P nach docs/architektur.md 11.10 [Z-01] [P-06] [P-07] [P-08] [P-09] [P-10] [P-11] [P-15] [P-16] [P-17] [P-18] [P-19] [R-03] [T-06].

1. Projektnummer P-JJJJ-NNN je Geschäftsjahr per Trigger, Format dem System vorbehalten (11.1) [Z-01]
2. Startwerte der Einstellungen, nur wo noch NULL (11.2) [P-08] [P-09] [P-18] [P-19]
3. Auswahlwerte Verlustgrund und foerderprogramm.sonstiges (11.3) [P-07] [P-17] [W-04]
4. freigabe.typ um auswahlwert_anlage erweitert (11.3) [R-03] [P-07]
5. v_pipeline_ampel mit anzahl_pipeline und volumen_pipeline_gewichtet (11.4) [P-09] [W-03]
6. v_nachkalkulation_verkaeufer mit Rückfall auf den Verantwortlichen (11.6) [P-10] [P-11] [W-02]
7. aufgabe_protokoll_trg ohne Abgleich-Rauschen (11.7) [T-06] [P-15]
8. Rechte rechnung.bearbeiten und provision.bearbeiten mit Rollenzuordnung (11.9) [R-01]

Alles in einer Transaktion, Kontext app.kanal = 'job', ohne app.benutzer_id (wichtig für 11.2:
einstellung.geaendert_von bleibt leer = „Startwert, noch nicht bestätigt“).
Ausgeführt über den rohen psycopg-Cursor ohne Parameter (wie 0001/0002).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

KONTEXT = "SELECT set_config('app.kanal', 'job', true), set_config('app.benutzer_id', '', true);\n"

UPGRADE = r"""
-- 1. Projektnummer P-JJJJ-NNN [Z-01] (11.1)
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM projekt WHERE nummer ~ '^P-[0-9]{4}-[0-9]{3,}$') THEN
    RAISE EXCEPTION 'Migration 0003: Projekte mit Nummer im reservierten Format P-JJJJ-NNN vorhanden; bitte von Hand klären.';
  END IF;
END $$;

CREATE FUNCTION projektnummer_vergeben() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_gj smallint;
BEGIN
  IF TG_OP = 'INSERT' AND NEW.nummer IS NULL THEN
    v_gj := geschaeftsjahr(current_date);
    NEW.nummer := 'P-' || geschaeftsjahr_kurz(v_gj) || '-'
                  || lpad(naechste_nummer('projekt', v_gj)::text, 3, '0');
  ELSIF NEW.nummer ~ '^P-[0-9]{4}-[0-9]{3,}$'
        AND (TG_OP = 'INSERT' OR NEW.nummer IS DISTINCT FROM OLD.nummer) THEN
    RAISE EXCEPTION 'Projektnummer % hat das Format der CRM-Nummern; diese vergibt nur das System [Z-01]', NEW.nummer
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER projekt_nummer_trg BEFORE INSERT OR UPDATE OF nummer ON projekt
  FOR EACH ROW EXECUTE FUNCTION projektnummer_vergeben();
COMMENT ON COLUMN projekt.nummer IS
  'Projektnummer: importiert unverändert (Liste 1: 3-stellig, PN…), neu per Trigger P-JJJJ-NNN je Geschäftsjahr (Format dem System vorbehalten). [Z-01]';

-- 2. Startwerte Einstellungen [P-08] [P-09] [P-18] [P-19] (11.2); co2_faktor_g_kwh_standard bleibt NULL
UPDATE einstellung SET wert = '3'  WHERE schluessel = 'ampel_rot_ab_ueberfaellig'  AND wert IS NULL;
UPDATE einstellung SET wert = '3'  WHERE schluessel = 'wiedervorlage_warnung_tage' AND wert IS NULL;
UPDATE einstellung SET wert = '24' WHERE schluessel = 'garantie_monate_standard'   AND wert IS NULL;
INSERT INTO einstellung (schluessel, wert, beschreibung, kennungen)
VALUES ('ki_bewertung_nachts', 'true', 'Nächtliche KI-Bewertung der Abschlusschance offener Pipeline-Projekte', 'P-19')
ON CONFLICT (schluessel) DO NOTHING;

-- 3. Auswahlwerte [P-07] [W-04] [P-17] (11.3)
INSERT INTO auswahlwert (liste, code, bezeichnung, sortierung, system, merkmale) VALUES
  ('verlustgrund', 'preis',                 'Preis zu hoch',                 10, false, '{}'),
  ('verlustgrund', 'technik',               'Technik/Produkt passt nicht',   20, false, '{}'),
  ('verlustgrund', 'termin',                'Liefer- oder Umsetzungstermin', 30, false, '{}'),
  ('verlustgrund', 'kein_bedarf',           'Projekt gestoppt / kein Bedarf', 40, false, '{}'),
  ('verlustgrund', 'beziehung_mitbewerber', 'Beziehung zum Mitbewerber',     50, false, '{}'),
  ('verlustgrund', 'sonstiges',             'Sonstiges',                     90, false, '{}'),
  ('foerderprogramm', 'sonstiges', 'Sonstiges Förderprogramm (Name in der Notiz)', 90, false, '{}')
ON CONFLICT (liste, code) DO NOTHING;

-- 4. Freigabe-Typ für vorgeschlagene Auswahlwerte [R-03] [P-07] (11.3); Name geprüft in pg_constraint
ALTER TABLE freigabe DROP CONSTRAINT freigabe_typ_check;
ALTER TABLE freigabe ADD CONSTRAINT freigabe_typ_check CHECK (typ IN (
  'firma_anlage', 'person_anlage', 'person_aenderung', 'mindestmarge', 'ki_angebot', 'auswahlwert_anlage'));

-- 5. Pipeline-Ampel: Pipeline-Werte ohne Auftrag/Lieferung [P-09] [W-03] (11.4)
DROP VIEW v_pipeline_ampel;
CREATE VIEW v_pipeline_ampel AS
SELECT u.id AS benutzer_id, u.kuerzel,
       count(f.projekt_id)                                                AS anzahl_offen,
       coalesce(sum(f.budgetpreis), 0)                                    AS volumen,
       coalesce(sum(f.gewichteter_umsatz), 0)                             AS volumen_gewichtet,
       coalesce(sum(f.budgetpreis) FILTER (WHERE f.ist_pipeline), 0)      AS volumen_pipeline,
       count(*) FILTER (WHERE w.ueberfaellig)                             AS anzahl_ueberfaellig,
       (count(*) FILTER (WHERE w.ueberfaellig)
          >= (SELECT (e.wert #>> '{}')::integer FROM einstellung e WHERE e.schluessel = 'ampel_rot_ab_ueberfaellig')) AS rot,
       count(f.projekt_id) FILTER (WHERE f.ist_pipeline)                  AS anzahl_pipeline,
       coalesce(sum(f.gewichteter_umsatz) FILTER (WHERE f.ist_pipeline), 0) AS volumen_pipeline_gewichtet
FROM benutzer u
LEFT JOIN v_projekt_forecast f ON f.verantwortlich_id = u.id AND f.ist_offen
LEFT JOIN v_wiedervorlage w    ON w.projekt_id = f.projekt_id
WHERE u.ist_verkaeufer
GROUP BY u.id, u.kuerzel;
COMMENT ON VIEW v_pipeline_ampel IS
  'Pipeline-Ampel je Verkäufer; *_pipeline ohne Auftrag/Lieferung (Startwert Frage 13); rot zählt alle offenen. [P-09] [W-03]';

-- 6. Nachkalkulation je Verkäufer mit Rückfall auf den Verantwortlichen [P-10] [P-11] [W-02] (11.6)
DROP VIEW v_nachkalkulation_verkaeufer;
CREATE VIEW v_nachkalkulation_verkaeufer AS
SELECT n.projekt_id, n.nummer, pv.benutzer_id, pv.partner_firma_id, pv.anteil_pct,
       round(n.materialmarge * pv.anteil_pct / 100, 2) AS materialmarge_anteil,
       'provision'::text AS zuordnung
FROM v_nachkalkulation n
JOIN projekt_provision pv ON pv.projekt_id = n.projekt_id
UNION ALL
SELECT n.projekt_id, n.nummer, p.verantwortlich_id, NULL::bigint, 100::numeric(5,2),
       n.materialmarge, 'verantwortlich'::text
FROM v_nachkalkulation n
JOIN projekt p ON p.id = n.projekt_id
WHERE p.verantwortlich_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM projekt_provision pv WHERE pv.projekt_id = n.projekt_id);
COMMENT ON VIEW v_nachkalkulation_verkaeufer IS
  'Materialmarge je Verkäufer/Partner nach Provisionsaufteilung; ohne Provisionszeilen 100 % an den Verantwortlichen. [P-10] [P-11] [W-02]';

-- 7. Protokoll der Aufgaben ohne Abgleich-Rauschen [T-06] [P-15] (11.7)
DROP TRIGGER aufgabe_protokoll_trg ON aufgabe;
CREATE TRIGGER aufgabe_protokoll_trg AFTER INSERT OR UPDATE OR DELETE ON aufgabe
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben('outlook_sync_am', 'outlook_aenderung', 'geaendert_am', 'geaendert_von');

-- 8. Rechte [R-01] [P-10] [P-11] (11.9)
INSERT INTO recht (code, bezeichnung, kennungen) VALUES
  ('rechnung.bearbeiten',  'Kunden- und Lieferantenrechnungen erfassen und ändern (Lieferantenrechnungen zusätzlich nur mit preise.ek_sehen)', 'P-10, W-01, W-02'),
  ('provision.bearbeiten', 'Provisionsaufteilung je Projekt festlegen', 'P-11, W-02');
INSERT INTO rollenvorlage_recht (rollenvorlage_id, recht_code)
SELECT v.id, z.recht
FROM rollenvorlage v
JOIN (VALUES ('geschaeftsfuehrung', 'rechnung.bearbeiten'),
             ('geschaeftsfuehrung', 'provision.bearbeiten'),
             ('innendienst',        'rechnung.bearbeiten')) AS z(vorlage, recht) ON z.vorlage = v.code
ON CONFLICT DO NOTHING;
"""

# Umkehrung in umgekehrter Reihenfolge; Sichten und Trigger genau wie in schema.sql (0001)
DOWNGRADE = r"""
-- 8. Rechte
DELETE FROM benutzer_recht      WHERE recht_code IN ('rechnung.bearbeiten', 'provision.bearbeiten');
DELETE FROM rollenvorlage_recht WHERE recht_code IN ('rechnung.bearbeiten', 'provision.bearbeiten');
DELETE FROM recht               WHERE code       IN ('rechnung.bearbeiten', 'provision.bearbeiten');

-- 7. Protokoll-Trigger der Aufgaben wie 0001 (ohne Argumente)
DROP TRIGGER aufgabe_protokoll_trg ON aufgabe;
CREATE TRIGGER aufgabe_protokoll_trg AFTER INSERT OR UPDATE OR DELETE ON aufgabe
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben();

-- 6. v_nachkalkulation_verkaeufer wie 0001
DROP VIEW v_nachkalkulation_verkaeufer;
CREATE VIEW v_nachkalkulation_verkaeufer AS
SELECT n.projekt_id, n.nummer, pv.benutzer_id, pv.partner_firma_id, pv.anteil_pct,
       round(n.materialmarge * pv.anteil_pct / 100, 2) AS materialmarge_anteil
FROM v_nachkalkulation n
JOIN projekt_provision pv ON pv.projekt_id = n.projekt_id;
COMMENT ON VIEW v_nachkalkulation_verkaeufer IS 'Materialmarge je Verkäufer/Partner nach Provisionsaufteilung. [P-10] [P-11] [W-02]';

-- 5. v_pipeline_ampel wie 0001
DROP VIEW v_pipeline_ampel;
CREATE VIEW v_pipeline_ampel AS
SELECT u.id AS benutzer_id, u.kuerzel,
       count(f.projekt_id)                                   AS anzahl_offen,
       coalesce(sum(f.budgetpreis), 0)                       AS volumen,
       coalesce(sum(f.gewichteter_umsatz), 0)                AS volumen_gewichtet,
       coalesce(sum(f.budgetpreis) FILTER (WHERE f.ist_pipeline), 0) AS volumen_pipeline,
       count(*) FILTER (WHERE w.ueberfaellig)                AS anzahl_ueberfaellig,
       -- NULL, solange die Grenze in einstellung nicht festgelegt ist
       (count(*) FILTER (WHERE w.ueberfaellig)
          >= (SELECT (e.wert #>> '{}')::integer FROM einstellung e WHERE e.schluessel = 'ampel_rot_ab_ueberfaellig')) AS rot
FROM benutzer u
LEFT JOIN v_projekt_forecast f ON f.verantwortlich_id = u.id AND f.ist_offen
LEFT JOIN v_wiedervorlage w    ON w.projekt_id = f.projekt_id
WHERE u.ist_verkaeufer
GROUP BY u.id, u.kuerzel;
COMMENT ON VIEW v_pipeline_ampel IS 'Pipeline-Ampel je Verkäufer, Grenze in einstellung ampel_rot_ab_ueberfaellig. [P-09] [W-03]';

-- 4. freigabe.typ wie 0001
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM freigabe WHERE typ = 'auswahlwert_anlage') THEN
    RAISE EXCEPTION 'Downgrade 0003: Freigaben vom Typ auswahlwert_anlage vorhanden; bitte zuerst von Hand klären.';
  END IF;
END $$;
ALTER TABLE freigabe DROP CONSTRAINT freigabe_typ_check;
ALTER TABLE freigabe ADD CONSTRAINT freigabe_typ_check CHECK (typ IN (
  'firma_anlage', 'person_anlage', 'person_aenderung', 'mindestmarge', 'ki_angebot'));

-- 3. Auswahlwerte, nur wenn unbenutzt
DO $$
DECLARE
  v_ids bigint[];
BEGIN
  SELECT array_agg(id) INTO v_ids FROM auswahlwert
   WHERE (liste = 'verlustgrund' AND code IN ('preis', 'technik', 'termin', 'kein_bedarf', 'beziehung_mitbewerber', 'sonstiges'))
      OR (liste = 'foerderprogramm' AND code = 'sonstiges');
  IF EXISTS (SELECT 1 FROM projekt WHERE verlustgrund_id = ANY (v_ids))
     OR EXISTS (SELECT 1 FROM foerderung WHERE programm_id = ANY (v_ids)) THEN
    RAISE EXCEPTION 'Downgrade 0003: Verlustgründe bzw. Förderprogramm „sonstiges“ werden verwendet; bitte zuerst von Hand klären.';
  END IF;
  DELETE FROM auswahlwert WHERE id = ANY (v_ids);
END $$;

-- 2. Einstellungen: nur unbestätigte Startwerte zurücksetzen
DELETE FROM einstellung WHERE schluessel = 'ki_bewertung_nachts';
UPDATE einstellung SET wert = NULL
 WHERE schluessel IN ('ampel_rot_ab_ueberfaellig', 'wiedervorlage_warnung_tage', 'garantie_monate_standard')
   AND geaendert_von IS NULL;

-- 1. Projektnummer: vergebene P-Nummern bleiben als Text gültig
DROP TRIGGER projekt_nummer_trg ON projekt;
DROP FUNCTION projektnummer_vergeben();
COMMENT ON COLUMN projekt.nummer IS NULL;
"""


def _ausfuehren(sql: str) -> None:
    roh = op.get_bind().connection.driver_connection
    with roh.cursor() as cur:
        cur.execute(sql)


def upgrade() -> None:
    _ausfuehren(KONTEXT + UPGRADE)


def downgrade() -> None:
    _ausfuehren(KONTEXT + DOWNGRADE)

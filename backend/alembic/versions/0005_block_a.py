"""Nachträge Block A nach docs/architektur.md 12.14 [A-01] [A-02] [A-03] [A-04] [A-05] [A-06] [A-07] [A-08] [R-02] [T-06].

0. Vorprüfungen (Abbruch mit Meldung statt stiller Änderung)
1. Angebotsnummer A-JJJJ-NNN je Geschäftsjahr aus datum per Trigger, unveränderlich (12.2) [A-01] [A-05]
2. Neue Spalten angebot.annahme_bemerkung, angebot_position.faktor_quelle, textvorlage.ist_standard [A-02] [A-07] [A-08]
3. CHECKs an Angebot und Position (Faktor, Gültigkeit, Versand, Annahme, Nachfass) (12.3, 12.6)
4. angebot_pruefsumme(), Sicht v_angebot_kalkulation, angebot_marge_ok() (12.4, 12.5) [A-03]
5./6./7. Freigabe aufheben, Sperren und Statusübergänge per Trigger (12.5, 12.6) [A-01] [A-03] [A-08]
8. Artikel ohne Doppeleinträge: CHECK und drei eindeutige Teilindizes statt UNIQUE (12.9) [A-04] [A-06]
9. Freigaben je Angebot: CHECKs und Teilindizes (12.5, 12.8) [A-03] [A-06]
10. Kanal und Quelle "kunde" [T-06] [A-08]
11. Einstellungen mindestmarge_pct 20, nachfass_tage [7, 14], angebot_gueltig_tage 30, angebot_oeffnung_verfolgen true
12. Recht textvorlagen.verwalten für alle mit mailing.versenden [A-07] [R-01]
13.–16. Dokumentkategorie angebot_pdf, Beispiel-Exportprofil, Startvorlagen, Indizes [A-01] [A-07] [A-08]

Alles in einer Transaktion, Kontext app.kanal = 'job', ohne app.benutzer_id (Startwerte gelten als
„noch nicht bestätigt“, 11.2). Ausgeführt über den rohen psycopg-Cursor ohne Parameter (wie 0001–0004).
Constraint-Namen vorher in pg_constraint geprüft: verlaufseintrag_quelle_check,
artikel_lieferant_firma_id_artikelnummer_key.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

KONTEXT = "SELECT set_config('app.kanal', 'job', true), set_config('app.benutzer_id', '', true);\n"

UPGRADE = r"""
-- 0005_block_a  [A-01] [A-02] [A-03] [A-04] [A-05] [A-06] [A-07] [A-08] [R-02] [T-06]

-- 0. Vorprüfungen (Abbruch mit Meldung statt stiller Änderung)
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM angebot WHERE nummer ~ '^A-[0-9]{4}-[0-9]{3,}$') THEN
    RAISE EXCEPTION 'Migration 0005: Angebote mit Nummer im reservierten Format A-JJJJ-NNN vorhanden; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM artikel WHERE artikelnummer IS NOT NULL AND artikelnummer <> btrim(artikelnummer)) THEN
    RAISE EXCEPTION 'Migration 0005: Artikelnummern mit Leerzeichen am Rand; bitte bereinigen.';
  END IF;
  IF EXISTS (SELECT 1 FROM artikel WHERE artikelnummer IS NOT NULL
             GROUP BY lieferant_firma_id, upper(artikelnummer) HAVING count(*) > 1)
     OR EXISTS (SELECT 1 FROM artikel WHERE artikelnummer IS NULL
             GROUP BY coalesce(lieferant_firma_id, 0), lower(btrim(bezeichnung)) HAVING count(*) > 1) THEN
    RAISE EXCEPTION 'Migration 0005: doppelte Artikel vorhanden; bitte zuerst zusammenführen (keine automatische Zusammenlegung).';
  END IF;
  IF EXISTS (SELECT 1 FROM angebot WHERE status IN ('versendet', 'angenommen', 'abgelehnt')
             AND (annahme_token IS NULL OR gueltig_bis IS NULL))
     OR EXISTS (SELECT 1 FROM angebot WHERE (status = 'angenommen') <> (angenommen_am IS NOT NULL))
     OR EXISTS (SELECT 1 FROM angebot WHERE (angenommen_am IS NULL) <> (angenommen_name IS NULL))
     OR EXISTS (SELECT 1 FROM angebot WHERE gueltig_bis < datum)
     OR EXISTS (SELECT 1 FROM angebot WHERE naechstes_nachfassen_am IS NOT NULL AND status <> 'versendet') THEN
    RAISE EXCEPTION 'Migration 0005: Angebote verletzen die neuen Statusregeln; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM angebot_position
             WHERE faktor IS NOT NULL AND (ek_einzel IS NULL OR vk_einzel <> round(ek_einzel * faktor, 2))) THEN
    RAISE EXCEPTION 'Migration 0005: Positionen mit Faktor, deren VK nicht EK × Faktor ist (oder ohne EK); bitte von Hand klären, keine stille Neuberechnung.';
  END IF;
END $$;

-- 1. Angebotsnummer A-JJJJ-NNN [A-01] [A-05] (12.2)
CREATE FUNCTION angebotsnummer_vergeben() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_gj smallint;
BEGIN
  IF TG_OP = 'INSERT' AND NEW.nummer IS NULL THEN
    v_gj := geschaeftsjahr(coalesce(NEW.datum, current_date));
    NEW.nummer := 'A-' || geschaeftsjahr_kurz(v_gj) || '-'
                  || lpad(naechste_nummer('angebot', v_gj)::text, 3, '0');
  ELSIF TG_OP = 'INSERT' AND NEW.nummer ~ '^A-[0-9]{4}-[0-9]{3,}$' THEN
    RAISE EXCEPTION 'Angebotsnummer % hat das Format der CRM-Nummern; diese vergibt nur das System [A-01]', NEW.nummer
      USING ERRCODE = 'check_violation';
  ELSIF TG_OP = 'UPDATE' AND NEW.nummer IS DISTINCT FROM OLD.nummer THEN
    RAISE EXCEPTION 'Die Angebotsnummer % ist unveränderlich [A-01]', OLD.nummer
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER angebot_nummer_trg BEFORE INSERT OR UPDATE OF nummer ON angebot
  FOR EACH ROW EXECUTE FUNCTION angebotsnummer_vergeben();
COMMENT ON COLUMN angebot.nummer IS
  'CRM-Angebotsnummer A-JJJJ-NNN je Geschäftsjahr aus datum (Trigger, unveränderlich); Lexware-Nummer getrennt in lexware_nummer. [A-01]';

-- 2. Neue Spalten [A-02] [A-07] [A-08]
ALTER TABLE angebot ADD COLUMN annahme_bemerkung text;
COMMENT ON COLUMN angebot.annahme_bemerkung IS 'Bemerkung des Kunden bei der digitalen Annahme. [A-08]';
ALTER TABLE angebot_position ADD COLUMN faktor_quelle text
  CHECK (faktor_quelle IN ('standard', 'projekt', 'manuell'));
COMMENT ON COLUMN angebot_position.faktor_quelle IS
  'Herkunft des Faktors: standard (aufschlagsfaktor), projekt (projekt_faktor), manuell; NULL = VK direkt. [A-02]';
UPDATE angebot_position SET faktor_quelle = 'manuell' WHERE faktor IS NOT NULL;   -- Herkunft unbekannt -> manuell (bleibt bei faktoren-anwenden)
ALTER TABLE textvorlage ADD COLUMN ist_standard boolean NOT NULL DEFAULT false;
CREATE UNIQUE INDEX textvorlage_standard_uk ON textvorlage (art, sprache) WHERE ist_standard;

-- 3. CHECKs Angebot und Position [A-02] [A-03] [A-08] (12.3, 12.6)
ALTER TABLE angebot_position ADD CONSTRAINT angebot_position_faktor_ck CHECK (
  (faktor IS NULL) = (faktor_quelle IS NULL)
  AND (faktor IS NULL OR (ek_einzel IS NOT NULL AND vk_einzel = round(ek_einzel * faktor, 2))));
ALTER TABLE angebot ADD CONSTRAINT angebot_gueltig_ck CHECK (gueltig_bis IS NULL OR gueltig_bis >= datum);
ALTER TABLE angebot ADD CONSTRAINT angebot_versand_ck CHECK (
  status NOT IN ('versendet', 'angenommen', 'abgelehnt') OR (annahme_token IS NOT NULL AND gueltig_bis IS NOT NULL));
ALTER TABLE angebot ADD CONSTRAINT angebot_annahme_ck CHECK (
  (status = 'angenommen') = (angenommen_am IS NOT NULL)
  AND (angenommen_am IS NULL) = (angenommen_name IS NULL));
ALTER TABLE angebot ADD CONSTRAINT angebot_nachfass_ck CHECK (
  nachfass_stufe >= 0 AND (naechstes_nachfassen_am IS NULL OR status = 'versendet'));

-- 4. Stand, Kalkulation, Marge-Prüfung (eine Umsetzung für API, Export, Worker, MCP) [A-03] (12.4, 12.5)
CREATE FUNCTION angebot_pruefsumme(p_angebot_id bigint) RETURNS text
LANGUAGE sql STABLE AS $$
  SELECT encode(sha256(convert_to(
           format('%L|%L#', a.firma_id, a.vertriebsweg_id)
           || coalesce((SELECT string_agg(format('%L|%L|%L|%L|%L|%L|%L|%L|%L|%L|%L',
                                  p.pos_nr, p.artikel_id, p.produktgruppe_id, p.text, p.menge, p.einheit,
                                  p.ek_einzel, p.faktor, p.vk_einzel, p.rabatt_pct, p.ist_optional),
                                  E'\n' ORDER BY p.pos_nr)
                        FROM angebot_position p WHERE p.angebot_id = a.id), ''),
         'UTF8')), 'hex')
  FROM angebot a WHERE a.id = p_angebot_id
$$;

CREATE VIEW v_angebot_kalkulation AS
WITH m AS (
  SELECT CASE WHEN jsonb_typeof(e.wert) = 'number' AND (e.wert #>> '{}')::numeric BETWEEN 0 AND 100
              THEN (e.wert #>> '{}')::numeric END AS pct
  FROM einstellung e WHERE e.schluessel = 'mindestmarge_pct'
), k AS (
  SELECT a.id AS angebot_id,
         coalesce(sum(p.vk_gesamt) FILTER (WHERE NOT p.ist_optional), 0) AS vk_netto,
         coalesce(sum(p.ek_gesamt) FILTER (WHERE NOT p.ist_optional), 0) AS ek_netto,
         count(p.id) FILTER (WHERE NOT p.ist_optional)                    AS anzahl_pflicht,
         count(p.id) FILTER (WHERE p.ek_einzel IS NULL)                    AS anzahl_ohne_ek,
         coalesce(sum(p.vk_gesamt) FILTER (WHERE p.ist_optional), 0)     AS vk_optional,
         min(CASE WHEN p.vk_gesamt > 0 THEN (p.vk_gesamt - p.ek_gesamt) / p.vk_gesamt * 100
                  WHEN p.ek_gesamt > 0 THEN -100 END) FILTER (WHERE p.ist_optional) AS min_marge_pct_optional
  FROM angebot a
  LEFT JOIN angebot_position p ON p.angebot_id = a.id
  GROUP BY a.id
)
SELECT k.*, k.vk_netto - k.ek_netto AS marge_eur,
       CASE WHEN k.vk_netto > 0 THEN round((k.vk_netto - k.ek_netto) / k.vk_netto * 100, 2) END AS marge_pct,
       (SELECT pct FROM m) AS mindestmarge_pct,
       array_remove(ARRAY[
         CASE WHEN (SELECT pct FROM m) IS NULL THEN 'mindestmarge_fehlt' END,
         CASE WHEN k.anzahl_ohne_ek > 0 THEN 'ek_fehlt' END,
         CASE WHEN k.anzahl_pflicht = 0 OR k.vk_netto <= 0 THEN 'keine_positionen' END,
         CASE WHEN k.vk_netto > 0 AND (k.vk_netto - k.ek_netto) / k.vk_netto * 100 < (SELECT pct FROM m) THEN 'marge_zu_niedrig' END,
         CASE WHEN k.min_marge_pct_optional < (SELECT pct FROM m) THEN 'option_unter_mindestmarge' END
       ], NULL) AS gruende
FROM k;
-- unter_mindestmarge = cardinality(gruende) > 0 (in der API bzw. in angebot_marge_ok)
COMMENT ON VIEW v_angebot_kalkulation IS
  'Marge des Pflichtteils, optionale Positionen einzeln, Gründe für Freigabepflicht; fail closed ohne mindestmarge_pct oder EK. [A-03]';

CREATE FUNCTION angebot_marge_ok(p_angebot_id bigint) RETURNS boolean
LANGUAGE sql STABLE AS $$
  SELECT cardinality(k.gruende) = 0
      OR EXISTS (SELECT 1 FROM freigabe f
                 WHERE f.typ = 'mindestmarge' AND f.status = 'freigegeben'
                   AND f.bezug_tabelle = 'angebot' AND f.bezug_id = p_angebot_id
                   AND f.daten ->> 'stand' = angebot_pruefsumme(p_angebot_id))
  FROM v_angebot_kalkulation k WHERE k.angebot_id = p_angebot_id
$$;

-- 5. Freigabe aufheben bei Änderung (nur offene zurückziehen, entschiedene bleiben als Nachweis) [A-03] (12.5)
CREATE FUNCTION angebot_freigabe_aufheben(p_angebot_id bigint) RETURNS void
LANGUAGE sql AS $$
  UPDATE freigabe SET status = 'zurueckgezogen',
         kommentar = concat_ws(' – ', kommentar, 'Angebot nach Antrag geändert')
   WHERE typ = 'mindestmarge' AND status = 'offen' AND bezug_tabelle = 'angebot' AND bezug_id = p_angebot_id;
  UPDATE angebot SET status = 'entwurf'
   WHERE id = p_angebot_id AND status IN ('freigabe_noetig', 'freigegeben');
$$;

-- 6. Positionen: Sperre + Rücksetzen [A-01] [A-03] (12.6)
CREATE FUNCTION angebot_position_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_id bigint := CASE WHEN TG_OP = 'DELETE' THEN OLD.angebot_id ELSE NEW.angebot_id END;
  v_status text; v_export timestamptz;
BEGIN
  IF TG_WHEN = 'BEFORE' THEN
    SELECT status, exportiert_am INTO v_status, v_export FROM angebot WHERE id = v_id;
    IF FOUND AND (v_status NOT IN ('entwurf', 'freigabe_noetig', 'freigegeben') OR v_export IS NOT NULL)
       AND NOT (TG_OP = 'INSERT' AND coalesce(current_setting('app.kanal', true), '') = 'import') THEN   -- 12.15
      RAISE EXCEPTION 'Positionen des Angebots % sind gesperrt (Status %, exportiert %) [A-01] [A-03]', v_id, v_status, v_export
        USING ERRCODE = 'check_violation';
    END IF;   -- NOT FOUND = Kaskade beim Löschen des Angebots
    IF TG_OP = 'UPDATE' AND NEW.angebot_id <> OLD.angebot_id THEN
      RAISE EXCEPTION 'Positionen wechseln nicht das Angebot' USING ERRCODE = 'check_violation';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
  END IF;
  PERFORM angebot_freigabe_aufheben(v_id);
  RETURN NULL;
END $$;
CREATE TRIGGER angebot_position_regeln_trg BEFORE INSERT OR UPDATE OR DELETE ON angebot_position
  FOR EACH ROW EXECUTE FUNCTION angebot_position_regeln();
CREATE TRIGGER angebot_position_stand_trg AFTER INSERT OR UPDATE OR DELETE ON angebot_position
  FOR EACH ROW EXECUTE FUNCTION angebot_position_regeln();

-- 7. Angebot: Statusübergänge, Sperren, Marge bei Versand/Export, Annahme, Nachfass [A-01] [A-03] [A-08] (12.6)
CREATE FUNCTION angebot_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_heute date := (now() AT TIME ZONE 'Europe/Vienna')::date;
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.status <> 'entwurf' OR OLD.exportiert_am IS NOT NULL THEN
      RAISE EXCEPTION 'Angebot % kann nicht gelöscht werden, nur storniert [A-01]', OLD.nummer USING ERRCODE = 'check_violation';
    END IF;
    RETURN OLD;
  END IF;
  IF TG_OP = 'INSERT' THEN
    IF coalesce(current_setting('app.kanal', true), '') = 'import' THEN
      -- Historische Angebote aus Lexware (Phase 5, 12.15): kein CRM-Workflow, keine Margenprüfung
      IF NEW.status IN ('freigabe_noetig', 'freigegeben') THEN
        RAISE EXCEPTION 'Import: Status % ist für historische Angebote nicht erlaubt [Z-01]', NEW.status USING ERRCODE = 'check_violation';
      END IF;
      NEW.naechstes_nachfassen_am := NULL;
    ELSIF NEW.status <> 'entwurf' OR NEW.exportiert_am IS NOT NULL OR NEW.angenommen_am IS NOT NULL
          OR NEW.annahme_token IS NOT NULL OR NEW.naechstes_nachfassen_am IS NOT NULL OR NEW.nachfass_stufe <> 0 THEN
      RAISE EXCEPTION 'Neue Angebote beginnen als leerer Entwurf [A-03] [A-08]' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;
  IF NEW.status <> OLD.status
     AND (NEW.firma_id <> OLD.firma_id OR NEW.vertriebsweg_id <> OLD.vertriebsweg_id) THEN
    RAISE EXCEPTION 'Status und Firma/Vertriebsweg nicht in derselben Änderung [A-03]' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status <> OLD.status AND NOT (OLD.status, NEW.status) IN (
       ('entwurf', 'freigabe_noetig'), ('entwurf', 'versendet'), ('entwurf', 'storniert'),
       ('freigabe_noetig', 'entwurf'), ('freigabe_noetig', 'freigegeben'), ('freigabe_noetig', 'storniert'),
       ('freigegeben', 'entwurf'), ('freigegeben', 'versendet'), ('freigegeben', 'storniert'),
       ('versendet', 'angenommen'), ('versendet', 'abgelehnt'), ('versendet', 'storniert')) THEN
    RAISE EXCEPTION 'Statuswechsel % -> % ist nicht erlaubt [A-03] [A-08]', OLD.status, NEW.status USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.exportiert_am IS NOT NULL AND NEW.exportiert_am IS DISTINCT FROM OLD.exportiert_am THEN
    RAISE EXCEPTION 'exportiert_am wird nicht zurückgesetzt [A-01]' USING ERRCODE = 'check_violation';
  END IF;
  IF (OLD.status IN ('versendet', 'angenommen', 'abgelehnt', 'storniert') OR OLD.exportiert_am IS NOT NULL)
     AND (NEW.firma_id <> OLD.firma_id OR NEW.vertriebsweg_id <> OLD.vertriebsweg_id) THEN
    RAISE EXCEPTION 'Firma und Vertriebsweg sind nach Versand/Export gesperrt [A-01]' USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.status IN ('versendet', 'angenommen', 'abgelehnt', 'storniert')
     AND (NEW.einleitung IS DISTINCT FROM OLD.einleitung OR NEW.schlusstext IS DISTINCT FROM OLD.schlusstext) THEN
    RAISE EXCEPTION 'Texte sind nach dem Versand gesperrt [A-07]' USING ERRCODE = 'check_violation';
  END IF;
  IF (NEW.status = 'versendet' AND OLD.status <> 'versendet')
     OR (NEW.exportiert_am IS NOT NULL AND OLD.exportiert_am IS NULL) THEN
    IF NOT angebot_marge_ok(NEW.id) THEN
      RAISE EXCEPTION 'Angebot % liegt unter der Mindestmarge und hat keine gültige Freigabe [A-03]', NEW.nummer
        USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  IF NEW.status = 'angenommen' AND OLD.status <> 'angenommen' AND NEW.gueltig_bis < v_heute THEN
    RAISE EXCEPTION 'Angebot % ist seit % nicht mehr gültig [A-08]', NEW.nummer, NEW.gueltig_bis USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status <> 'versendet' THEN
    NEW.naechstes_nachfassen_am := NULL;     -- Nachfass stoppt [A-08]
  END IF;
  IF OLD.status IN ('freigabe_noetig', 'freigegeben') AND NEW.status = OLD.status
     AND (NEW.firma_id <> OLD.firma_id OR NEW.vertriebsweg_id <> OLD.vertriebsweg_id) THEN
    NEW.status := 'entwurf';
    UPDATE freigabe SET status = 'zurueckgezogen', kommentar = concat_ws(' – ', kommentar, 'Angebot nach Antrag geändert')
     WHERE typ = 'mindestmarge' AND status = 'offen' AND bezug_tabelle = 'angebot' AND bezug_id = NEW.id;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER angebot_regeln_trg BEFORE INSERT OR UPDATE OR DELETE ON angebot
  FOR EACH ROW EXECUTE FUNCTION angebot_regeln();
-- Hinweis: angebot_marge_ok liest im BEFORE-Trigger den gespeicherten Kopf (firma_id/vertriebsweg_id alt).
-- Deshalb verbietet der Trigger, Status und Firma/Vertriebsweg in derselben Änderung zu wechseln.
-- Das Setzen von exportiert_am zusammen mit Firma/Vertriebsweg verhindert die Sperre "nach Export".
-- Reihenfolge der BEFORE-Trigger (alphabetisch): angebot_auswahl_trg, angebot_nummer_trg, angebot_regeln_trg, angebot_zeitstempel_trg.

-- 8. Artikel ohne Doppeleinträge [A-04] [A-06] (12.9)
ALTER TABLE artikel DROP CONSTRAINT artikel_lieferant_firma_id_artikelnummer_key;   -- Name vorher prüfen
ALTER TABLE artikel ADD CONSTRAINT artikel_nummer_ck
  CHECK (artikelnummer IS NULL OR (artikelnummer = btrim(artikelnummer) AND artikelnummer <> ''));
CREATE UNIQUE INDEX artikel_nummer_uk ON artikel (lieferant_firma_id, upper(artikelnummer))
  WHERE lieferant_firma_id IS NOT NULL AND artikelnummer IS NOT NULL;
CREATE UNIQUE INDEX artikel_nummer_ohne_lieferant_uk ON artikel (upper(artikelnummer))
  WHERE lieferant_firma_id IS NULL AND artikelnummer IS NOT NULL;
CREATE UNIQUE INDEX artikel_ohne_nummer_uk ON artikel (coalesce(lieferant_firma_id, 0), lower(btrim(bezeichnung)))
  WHERE artikelnummer IS NULL;

-- 9. Freigaben je Angebot [A-03] [A-06] (12.5, 12.8)
ALTER TABLE freigabe ADD CONSTRAINT freigabe_angebot_ck CHECK (
  typ NOT IN ('mindestmarge', 'ki_angebot') OR (bezug_tabelle = 'angebot' AND bezug_id IS NOT NULL));
ALTER TABLE freigabe ADD CONSTRAINT freigabe_stand_ck CHECK (typ <> 'mindestmarge' OR daten ? 'stand');
CREATE UNIQUE INDEX freigabe_mindestmarge_offen_uk ON freigabe (bezug_id)
  WHERE typ = 'mindestmarge' AND status = 'offen';
CREATE UNIQUE INDEX freigabe_ki_angebot_offen_uk ON freigabe ((daten ->> 'dokument_id'))
  WHERE typ = 'ki_angebot' AND status = 'offen';
CREATE INDEX freigabe_bezug_idx ON freigabe (bezug_tabelle, bezug_id);

-- 10. Kanal und Quelle "kunde" (öffentliche Annahme, Öffnungspixel) [T-06] [A-08] (10.2, 12.12)
ALTER TABLE aenderungsprotokoll DROP CONSTRAINT aenderungsprotokoll_kanal_ck;
ALTER TABLE aenderungsprotokoll ADD CONSTRAINT aenderungsprotokoll_kanal_ck CHECK (kanal IS NULL OR kanal IN (
  'web', 'api', 'mcp', 'job', 'import', 'integration', 'abmeldung', 'kunde'));
COMMENT ON COLUMN aenderungsprotokoll.kanal IS
  'web = Oberfläche, api = REST mit Token, mcp = MCP-Server, job = Worker/Migration, import = Excel-Import, integration = Telefonanlage/Website ohne Login, abmeldung = Person über Abmelde-Link, kunde = Kunde über Annahmeseite/Öffnungspixel; NULL = ohne Kontext. [T-06]';
ALTER TABLE verlaufseintrag DROP CONSTRAINT verlaufseintrag_quelle_check;            -- Name vorher prüfen
ALTER TABLE verlaufseintrag ADD CONSTRAINT verlaufseintrag_quelle_check CHECK (quelle IN (
  'manuell', 'import', 'outlook', 'telefonanlage', 'website', 'sprachnotiz', 'mcp', 'kunde'));

-- 11. Einstellungen [A-03] [A-08] (12.4, 12.6, 12.12) – nur, wo noch kein Wert steht
UPDATE einstellung SET wert = '20' WHERE schluessel = 'mindestmarge_pct' AND wert IS NULL;
UPDATE einstellung SET wert = jsonb_build_array(wert)
 WHERE schluessel = 'nachfass_tage' AND jsonb_typeof(wert) = 'number';
UPDATE einstellung SET wert = '[7, 14]' WHERE schluessel = 'nachfass_tage' AND wert IS NULL;
UPDATE einstellung SET beschreibung = 'Nachfass-Mails so viele Tage nach dem Versand (Liste = Stufen)'
 WHERE schluessel = 'nachfass_tage';
INSERT INTO einstellung (schluessel, wert, beschreibung, kennungen) VALUES
  ('angebot_gueltig_tage',       '30',   'Gültigkeit neuer Angebote in Tagen ab Angebotsdatum', 'A-08'),
  ('angebot_oeffnung_verfolgen', 'true', 'Öffnung von Angebots- und Nachfass-Mails per Pixel verfolgen (nur Zeitpunkt und Zähler)', 'A-08')
ON CONFLICT (schluessel) DO NOTHING;

-- 12. Recht textvorlagen.verwalten [A-07] [R-01] (12.1) – niemand verliert ein Recht
INSERT INTO recht (code, bezeichnung, kennungen) VALUES
  ('textvorlagen.verwalten', 'E-Mail-Vorlagen, Nachfass-Vorlagen und Textbausteine anlegen und ändern', 'A-07, A-08, K-19');
INSERT INTO rollenvorlage_recht (rollenvorlage_id, recht_code)
SELECT rollenvorlage_id, 'textvorlagen.verwalten' FROM rollenvorlage_recht WHERE recht_code = 'mailing.versenden'
ON CONFLICT DO NOTHING;
INSERT INTO benutzer_recht (benutzer_id, recht_code, erlaubt)
SELECT benutzer_id, 'textvorlagen.verwalten', erlaubt FROM benutzer_recht WHERE recht_code = 'mailing.versenden'
ON CONFLICT DO NOTHING;   -- auch Entzüge (erlaubt = false) werden übertragen

-- 13. Dokumentkategorie für das Lexware-PDF [A-08] (12.12)
INSERT INTO auswahlwert (liste, code, bezeichnung, sortierung, system, merkmale) VALUES
  ('dokumentkategorie', 'angebot_pdf', 'Angebot (PDF aus Lexware)', 55, true, '{}')
ON CONFLICT (liste, code) DO NOTHING;

-- 14. Beispiel-Exportprofil [A-01] (12.11)
INSERT INTO lexware_exportprofil (name, format, trennzeichen, dezimaltrenner, zeichensatz, kopfzeile, spalten, ist_standard)
SELECT 'Lexware Standard (Annahme)', 'csv', ';', ',', 'windows-1252', true, '[
  {"ueberschrift": "Pos",               "quelle": "position.pos_nr"},
  {"ueberschrift": "Artikelnummer",     "quelle": "artikel.artikelnummer"},
  {"ueberschrift": "Bezeichnung",       "quelle": "position.text"},
  {"ueberschrift": "Menge",             "quelle": "position.menge",      "format": "zahl:3"},
  {"ueberschrift": "Einheit",           "quelle": "position.einheit"},
  {"ueberschrift": "Einzelpreis netto", "quelle": "position.vk_einzel",   "format": "zahl:2"},
  {"ueberschrift": "Rabatt %",          "quelle": "position.rabatt_pct",  "format": "zahl:2"},
  {"ueberschrift": "Gesamtpreis netto", "quelle": "position.vk_gesamt",   "format": "zahl:2"},
  {"ueberschrift": "Optional",          "quelle": "position.ist_optional", "format": "ja_nein"}]'::jsonb,
  NOT EXISTS (SELECT 1 FROM lexware_exportprofil WHERE ist_standard)
ON CONFLICT (name) DO NOTHING;

-- 15. Startvorlagen [A-07] [A-08] (12.12) – Standard nur, wenn es noch keinen gibt
INSERT INTO textvorlage (art, name, betreff, inhalt, sprache, aktiv, ist_standard)
SELECT 'email', 'Angebot', 'Ihr Angebot {{angebot.nummer}}',
       E'{{briefanrede}},\n\nvielen Dank für Ihre Anfrage. Ihr Angebot {{angebot.nummer}} finden Sie hier:\n{{angebot.annahme_link}}\n\nDas Angebot ist gültig bis {{angebot.gueltig_bis}}. Dort können Sie es auch direkt annehmen.\n\nMit freundlichen Grüßen\n{{verkaeufer.name}}',
       'de', true, NOT EXISTS (SELECT 1 FROM textvorlage WHERE art = 'email' AND sprache = 'de' AND ist_standard)
ON CONFLICT (art, name, sprache) DO NOTHING;
INSERT INTO textvorlage (art, name, betreff, inhalt, sprache, aktiv, ist_standard)
SELECT 'nachfass', 'Nachfass', 'Ihr Angebot {{angebot.nummer}}',
       E'{{briefanrede}},\n\nwir möchten nachfragen, ob Sie Fragen zu unserem Angebot {{angebot.nummer}} haben. Sie können es bis {{angebot.gueltig_bis}} hier annehmen:\n{{angebot.annahme_link}}\n\nMit freundlichen Grüßen\n{{verkaeufer.name}}',
       'de', true, NOT EXISTS (SELECT 1 FROM textvorlage WHERE art = 'nachfass' AND sprache = 'de' AND ist_standard)
ON CONFLICT (art, name, sprache) DO NOTHING;

-- 16. Indizes für Nachfass, Mails und Dokumente je Angebot [A-08]
CREATE INDEX angebot_nachfass_idx ON angebot (naechstes_nachfassen_am) WHERE status = 'versendet';
CREATE INDEX email_angebot_idx ON email_nachricht (angebot_id) WHERE angebot_id IS NOT NULL;
CREATE INDEX dokument_angebot_idx ON dokument (angebot_id) WHERE angebot_id IS NOT NULL;
"""

DOWNGRADE = r"""
-- 0005_block_a rückwärts (docs/architektur.md 12.14, Downgrade) [T-06]

-- Abbruch statt Datenverlust
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM aenderungsprotokoll WHERE kanal = 'kunde') THEN
    RAISE EXCEPTION 'Downgrade 0005: Protokolleinträge mit kanal = kunde vorhanden; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM verlaufseintrag WHERE quelle = 'kunde') THEN
    RAISE EXCEPTION 'Downgrade 0005: Verlaufseinträge mit quelle = kunde vorhanden; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM dokument d JOIN auswahlwert w ON w.id = d.kategorie_id
             WHERE w.liste = 'dokumentkategorie' AND w.code = 'angebot_pdf') THEN
    RAISE EXCEPTION 'Downgrade 0005: Dokumentkategorie angebot_pdf wird benutzt; bitte von Hand klären.';
  END IF;
END $$;

-- 16. Indizes
DROP INDEX dokument_angebot_idx;
DROP INDEX email_angebot_idx;
DROP INDEX angebot_nachfass_idx;

-- 15. Startvorlagen, nur unbenutzt und unverändert
DELETE FROM textvorlage t
 WHERE ((t.art = 'email' AND t.name = 'Angebot') OR (t.art = 'nachfass' AND t.name = 'Nachfass'))
   AND t.sprache = 'de' AND t.geaendert_von IS NULL
   AND NOT EXISTS (SELECT 1 FROM email_nachricht e WHERE e.textvorlage_id = t.id)
   AND NOT EXISTS (SELECT 1 FROM mailing m WHERE m.textvorlage_id = t.id);

-- 14. Beispiel-Exportprofil, nur unbenutzt und unverändert
DELETE FROM lexware_exportprofil p
 WHERE p.name = 'Lexware Standard (Annahme)' AND p.geaendert_von IS NULL
   AND NOT EXISTS (SELECT 1 FROM lexware_export x WHERE x.profil_id = p.id);

-- 13. Dokumentkategorie (unbenutzt, oben geprüft)
DELETE FROM auswahlwert WHERE liste = 'dokumentkategorie' AND code = 'angebot_pdf';

-- 12. Recht textvorlagen.verwalten
DELETE FROM benutzer_recht WHERE recht_code = 'textvorlagen.verwalten';
DELETE FROM rollenvorlage_recht WHERE recht_code = 'textvorlagen.verwalten';
DELETE FROM recht WHERE code = 'textvorlagen.verwalten';

-- 11. Einstellungen (Code-Stand 0004: nachfass_tage ist eine Zahl)
DELETE FROM einstellung WHERE schluessel IN ('angebot_gueltig_tage', 'angebot_oeffnung_verfolgen');
UPDATE einstellung SET wert = wert -> 0
 WHERE schluessel = 'nachfass_tage' AND jsonb_typeof(wert) = 'array';
UPDATE einstellung SET beschreibung = 'Tage nach Versand bis zur automatischen Nachfass-Mail'
 WHERE schluessel = 'nachfass_tage';
UPDATE einstellung SET wert = NULL WHERE schluessel = 'mindestmarge_pct' AND geaendert_von IS NULL;

-- 10. Kanal- und Quellen-CHECK wie 0002 bzw. 0001
ALTER TABLE verlaufseintrag DROP CONSTRAINT verlaufseintrag_quelle_check;
ALTER TABLE verlaufseintrag ADD CONSTRAINT verlaufseintrag_quelle_check CHECK (quelle IN (
  'manuell', 'import', 'outlook', 'telefonanlage', 'website', 'sprachnotiz', 'mcp'));
ALTER TABLE aenderungsprotokoll DROP CONSTRAINT aenderungsprotokoll_kanal_ck;
ALTER TABLE aenderungsprotokoll ADD CONSTRAINT aenderungsprotokoll_kanal_ck CHECK (kanal IS NULL OR kanal IN (
  'web', 'api', 'mcp', 'job', 'import', 'integration', 'abmeldung'));
COMMENT ON COLUMN aenderungsprotokoll.kanal IS
  'web = Oberfläche, api = REST mit Token, mcp = MCP-Server, job = Worker/Migration, import = Excel-Import, integration = Telefonanlage/Website ohne Login, abmeldung = Person über Abmelde-Link; NULL = ohne Kontext. [T-06]';

-- 9. Freigaben
DROP INDEX freigabe_bezug_idx;
DROP INDEX freigabe_ki_angebot_offen_uk;
DROP INDEX freigabe_mindestmarge_offen_uk;
ALTER TABLE freigabe DROP CONSTRAINT freigabe_stand_ck;
ALTER TABLE freigabe DROP CONSTRAINT freigabe_angebot_ck;

-- 8. Artikel: alte UNIQUE-Bedingung unter ihrem alten Namen
DROP INDEX artikel_ohne_nummer_uk;
DROP INDEX artikel_nummer_ohne_lieferant_uk;
DROP INDEX artikel_nummer_uk;
ALTER TABLE artikel DROP CONSTRAINT artikel_nummer_ck;
ALTER TABLE artikel ADD CONSTRAINT artikel_lieferant_firma_id_artikelnummer_key UNIQUE (lieferant_firma_id, artikelnummer);

-- 7./6./5./4./1. Trigger, Funktionen, Sicht
DROP TRIGGER angebot_regeln_trg ON angebot;
DROP TRIGGER angebot_position_regeln_trg ON angebot_position;
DROP TRIGGER angebot_position_stand_trg ON angebot_position;
DROP TRIGGER angebot_nummer_trg ON angebot;
DROP FUNCTION angebot_regeln();
DROP FUNCTION angebot_position_regeln();
DROP FUNCTION angebot_freigabe_aufheben(bigint);
DROP FUNCTION angebot_marge_ok(bigint);
DROP VIEW v_angebot_kalkulation;
DROP FUNCTION angebot_pruefsumme(bigint);
DROP FUNCTION angebotsnummer_vergeben();
COMMENT ON COLUMN angebot.nummer IS NULL;

-- 3. CHECKs
ALTER TABLE angebot DROP CONSTRAINT angebot_nachfass_ck;
ALTER TABLE angebot DROP CONSTRAINT angebot_annahme_ck;
ALTER TABLE angebot DROP CONSTRAINT angebot_versand_ck;
ALTER TABLE angebot DROP CONSTRAINT angebot_gueltig_ck;
ALTER TABLE angebot_position DROP CONSTRAINT angebot_position_faktor_ck;

-- 2. Spalten (vergebene A-…-Nummern bleiben als Text gültig)
DROP INDEX textvorlage_standard_uk;
ALTER TABLE textvorlage DROP COLUMN ist_standard;
ALTER TABLE angebot_position DROP COLUMN faktor_quelle;
ALTER TABLE angebot DROP COLUMN annahme_bemerkung;
"""


def _ausfuehren(sql: str) -> None:
    roh = op.get_bind().connection.driver_connection
    with roh.cursor() as cur:
        cur.execute(sql)


def upgrade() -> None:
    _ausfuehren(KONTEXT + UPGRADE)


def downgrade() -> None:
    _ausfuehren(KONTEXT + DOWNGRADE)

"""Block W: Auswertungen, Soll, Teams, Monatsbericht (docs/architektur.md 15.11)
[W-01] [W-02] [W-03] [W-04] [W-05] [K-06] [R-02] [T-06].

1.  Einstellung auswertung_ist_basis (Startwert "auftragseingang", Frage 4, 15.1)
2.  soll_wert: CHECK Geschäftsjahr 2000–2098, Kommentar zum Kalendermonat (15.4)
3.  team: Name eindeutig ohne Groß/Klein und Leerzeichen am Rand (15.9)
4.  bericht: ki_hinweise als jsonb-Liste [{text, ek}], ki_status, erstellt_von, CHECK ganzer Kalendermonat (15.8)
5.  Sicht v_projekt_kunde (Rechnungsempfänger, sonst erster Auftraggeber, 15.3)
6.  Sicht v_rechnung_zuordnung (je Rechnung eine Zeile je Anteil, ungerundet, 15.3)
7.  Indizes für Zeitraum-Abfragen
8.  Bezeichnungen der Rechte auswertung.alle, auswertung.eigene, bericht.empfangen (keine neuen Rechte)
9.  Datenschutz durch Voreinstellung (Art. 25 DSGVO): Startwert angebot_oeffnung_verfolgen = false, nur wenn der Wert
    noch dem alten, unbestätigten Startwert true aus 0005 entspricht (geaendert_von leer) [A-08] [T-06]

Keine neue Tabelle. bericht bleibt ohne Protokoll-Trigger (10.1), soll_wert und team haben ihn seit 0001.
Downgrade: vollständig umkehrbar; Abbruch, wenn ein Bericht mehr als einen KI-Hinweis hat (sonst ginge etwas verloren).
Alles in einer Transaktion, Kontext app.kanal = 'job', ohne app.benutzer_id (wie 0001–0009).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

KONTEXT = "SELECT set_config('app.kanal', 'job', true), set_config('app.benutzer_id', '', true);\n"

UPGRADE = r"""
-- 0010_block_w  [W-01] [W-02] [W-03] [W-04] [W-05] [K-06] [R-02]

-- 1. Ist-Basis (Frage 4, 15.1)
INSERT INTO einstellung (schluessel, wert, beschreibung, kennungen) VALUES
  ('auswertung_ist_basis', '"auftragseingang"',
   'Welche Größe als Ist gegen das Soll läuft und in Umsatz/Marge vorne steht: auftragseingang (Bestellungen) oder rechnung (Ausgangsrechnungen). Beide werden immer berechnet.',
   'W-01, W-02, W-05')
ON CONFLICT (schluessel) DO NOTHING;

-- 2. Soll-Werte (15.4)
ALTER TABLE soll_wert ADD CONSTRAINT soll_wert_gj_ck CHECK (geschaeftsjahr BETWEEN 2000 AND 2098);
COMMENT ON COLUMN soll_wert.monat IS 'Kalendermonat; GJ 2026 + Monat 1 = Januar 2027. Jahres-Soll = Summe, nicht gespeichert. [W-01]';

-- 3. Teams (15.9)
CREATE UNIQUE INDEX team_name_lower_uk ON team (lower(btrim(name)));

-- 4. Bericht (15.8); Tabelle bisher leer
ALTER TABLE bericht
  ALTER COLUMN ki_hinweise TYPE jsonb USING CASE WHEN ki_hinweise IS NULL THEN '[]'::jsonb
       ELSE jsonb_build_array(jsonb_build_object('text', ki_hinweise, 'ek', true)) END,
  ALTER COLUMN ki_hinweise SET DEFAULT '[]',
  ALTER COLUMN ki_hinweise SET NOT NULL,
  ADD COLUMN ki_status text NOT NULL DEFAULT 'ok' CHECK (ki_status IN ('ok', 'fehler', 'aus')),
  ADD COLUMN erstellt_von bigint REFERENCES benutzer(id),
  ADD CONSTRAINT bericht_monat_ck CHECK (
    extract(day FROM zeitraum_von) = 1
    AND zeitraum_bis = (zeitraum_von + interval '1 month' - interval '1 day')::date);
COMMENT ON COLUMN bericht.ki_hinweise IS 'Liste [{text, ek}]; ek = nur für Leser mit preise.ek_sehen. [W-05] [R-02]';
COMMENT ON COLUMN bericht.empfaenger IS 'Liste [{benutzer_id, status: versendet|fehler|ausgelassen, grund, zeitpunkt}]. [W-05]';

-- 5. Kunde eines Projekts (15.3): Rechnungsempfänger (P-04), sonst erster Auftraggeber
CREATE VIEW v_projekt_kunde AS
SELECT DISTINCT ON (b.projekt_id) b.projekt_id, b.firma_id AS kunde_firma_id
FROM projekt_beteiligung b
JOIN auswahlwert r ON r.id = b.rolle_id
WHERE b.ist_rechnungsempfaenger OR r.code = 'auftraggeber'
ORDER BY b.projekt_id, b.ist_rechnungsempfaenger DESC, b.id;
COMMENT ON VIEW v_projekt_kunde IS 'Kunde eines Projekts für Auswertungen: Rechnungsempfänger, sonst erster Auftraggeber. [W-02] [P-04]';

-- 6. Rechnung -> Kunde, Lieferant, Verkäufer-Anteile (15.3); Anteile ungerundet
CREATE VIEW v_rechnung_zuordnung AS
WITH r AS (
  SELECT r.id AS rechnung_id, r.art, r.firma_id, r.projekt_id, r.bestellung_id, r.rechnungsdatum, r.geschaeftsjahr, r.betrag_netto,
         CASE WHEN r.art = 'ausgang' THEN r.firma_id ELSE coalesce(bs.kunde_firma_id, pk.kunde_firma_id) END AS kunde_firma_id,
         CASE WHEN r.art = 'eingang' THEN r.firma_id ELSE bs.lieferant_firma_id END AS lieferant_firma_id,
         bs.verkaeufer_id AS bestell_verkaeufer_id
  FROM rechnung r
  LEFT JOIN bestellung bs ON bs.id = r.bestellung_id
  LEFT JOIN v_projekt_kunde pk ON pk.projekt_id = r.projekt_id
), p AS (
  SELECT r.*, pr.verantwortlich_id,
         EXISTS (SELECT 1 FROM projekt_provision pv WHERE pv.projekt_id = r.projekt_id) AS hat_provision
  FROM r LEFT JOIN projekt pr ON pr.id = r.projekt_id
)
SELECT p.rechnung_id, p.art, p.firma_id, p.projekt_id, p.bestellung_id, p.rechnungsdatum, p.geschaeftsjahr, p.betrag_netto, p.kunde_firma_id,
       p.lieferant_firma_id, pv.benutzer_id, pv.partner_firma_id, pv.anteil_pct, p.betrag_netto * pv.anteil_pct / 100 AS betrag_anteil, 'provision'::text AS zuordnung
FROM p JOIN projekt_provision pv ON pv.projekt_id = p.projekt_id
UNION ALL
SELECT rechnung_id, art, firma_id, projekt_id, bestellung_id, rechnungsdatum, geschaeftsjahr, betrag_netto, kunde_firma_id, lieferant_firma_id,
       verantwortlich_id, NULL::bigint, 100::numeric(5,2), betrag_netto, 'verantwortlich'
FROM p WHERE projekt_id IS NOT NULL AND NOT hat_provision AND verantwortlich_id IS NOT NULL
UNION ALL
SELECT rechnung_id, art, firma_id, projekt_id, bestellung_id, rechnungsdatum, geschaeftsjahr, betrag_netto, kunde_firma_id, lieferant_firma_id,
       bestell_verkaeufer_id, NULL::bigint, 100::numeric(5,2), betrag_netto, 'bestellung'
FROM p WHERE projekt_id IS NULL AND bestell_verkaeufer_id IS NOT NULL
UNION ALL
SELECT rechnung_id, art, firma_id, projekt_id, bestellung_id, rechnungsdatum, geschaeftsjahr, betrag_netto, kunde_firma_id, lieferant_firma_id,
       NULL::bigint, NULL::bigint, 100::numeric(5,2), betrag_netto, 'keine'
FROM p WHERE (projekt_id IS NULL AND bestell_verkaeufer_id IS NULL)
          OR (projekt_id IS NOT NULL AND NOT hat_provision AND verantwortlich_id IS NULL);
COMMENT ON VIEW v_rechnung_zuordnung IS
  'Je Rechnung eine Zeile je Anteil: Provision (P-11) -> Verantwortlicher -> Verkäufer der Bestellung -> keine; Kunde und Lieferant abgeleitet. Summe betrag_anteil = betrag_netto. [W-01] [W-02] [P-10]';

-- 7. Indizes für Zeitraum-Abfragen
CREATE INDEX IF NOT EXISTS rechnung_art_datum_idx ON rechnung (art, rechnungsdatum);
CREATE INDEX IF NOT EXISTS bestellung_datum_idx   ON bestellung (bestelldatum);
CREATE INDEX IF NOT EXISTS projekt_lead_quelle_idx ON projekt (lead_quelle_id);
CREATE INDEX IF NOT EXISTS lead_quelle_eingang_idx ON lead (quelle_id, eingang_am);

-- 8. Rechte-Bezeichnungen (keine neuen Rechte)
UPDATE recht SET bezeichnung = 'Auswertungen aller Verkäufer und Teams', kennungen = 'W-01 bis W-05, K-06, P-09' WHERE code = 'auswertung.alle';
UPDATE recht SET bezeichnung = 'Eigene Auswertungen (eigene Bestellungen, eigene Rechnungsanteile, eigene Projekte)', kennungen = 'W-01 bis W-03, P-09' WHERE code = 'auswertung.eigene';
UPDATE recht SET bezeichnung = 'Monatsbericht empfangen (mit allen Kunden lesen und Auswertungen aller) und Überfälligkeitswarnungen', kennungen = 'W-05, P-08' WHERE code = 'bericht.empfangen';

-- 9. Datenschutz durch Voreinstellung (Art. 25 DSGVO): Öffnungsverfolgung per Pixel standardmäßig aus [A-08]
UPDATE einstellung SET wert = 'false' WHERE schluessel = 'angebot_oeffnung_verfolgen' AND wert = 'true'::jsonb AND geaendert_von IS NULL;
"""

DOWNGRADE = r"""
-- 0010_block_w rückwärts [T-06]
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM bericht WHERE jsonb_array_length(ki_hinweise) > 1) THEN
    RAISE EXCEPTION 'Downgrade 0010: Berichte mit mehreren KI-Hinweisen vorhanden (die Liste ginge verloren); bitte von Hand klären.';
  END IF;
END $$;

-- 9. Startwert der Öffnungsverfolgung wie 0005
UPDATE einstellung SET wert = 'true' WHERE schluessel = 'angebot_oeffnung_verfolgen' AND wert = 'false'::jsonb AND geaendert_von IS NULL;

-- 8. Rechte-Bezeichnungen wie 0001
UPDATE recht SET bezeichnung = 'Auswertungen aller Verkäufer', kennungen = 'W-01 bis W-04' WHERE code = 'auswertung.alle';
UPDATE recht SET bezeichnung = 'Eigene Auswertungen', kennungen = 'W-01 bis W-03' WHERE code = 'auswertung.eigene';
UPDATE recht SET bezeichnung = 'Monatsbericht und Überfälligkeitswarnungen empfangen', kennungen = 'W-05, P-08' WHERE code = 'bericht.empfangen';

-- 7. Indizes
DROP INDEX IF EXISTS lead_quelle_eingang_idx;
DROP INDEX IF EXISTS projekt_lead_quelle_idx;
DROP INDEX IF EXISTS bestellung_datum_idx;
DROP INDEX IF EXISTS rechnung_art_datum_idx;

-- 6./5. Sichten
DROP VIEW v_rechnung_zuordnung;
DROP VIEW v_projekt_kunde;

-- 4. Bericht wie 0001
ALTER TABLE bericht
  DROP CONSTRAINT bericht_monat_ck,
  DROP COLUMN erstellt_von,
  DROP COLUMN ki_status,
  ALTER COLUMN ki_hinweise DROP NOT NULL,
  ALTER COLUMN ki_hinweise DROP DEFAULT;
ALTER TABLE bericht ALTER COLUMN ki_hinweise TYPE text USING
  CASE WHEN jsonb_array_length(ki_hinweise) = 0 THEN NULL ELSE ki_hinweise -> 0 ->> 'text' END;
COMMENT ON COLUMN bericht.ki_hinweise IS NULL;
COMMENT ON COLUMN bericht.empfaenger IS NULL;

-- 3. Teams
DROP INDEX team_name_lower_uk;

-- 2. Soll-Werte
ALTER TABLE soll_wert DROP CONSTRAINT soll_wert_gj_ck;
COMMENT ON COLUMN soll_wert.monat IS NULL;

-- 1. Einstellung
DELETE FROM einstellung WHERE schluessel = 'auswertung_ist_basis';
"""


def _ausfuehren(sql: str) -> None:
    roh = op.get_bind().connection.driver_connection
    with roh.cursor() as cur:
        cur.execute(sql)


def upgrade() -> None:
    _ausfuehren(KONTEXT + UPGRADE)


def downgrade() -> None:
    _ausfuehren(KONTEXT + DOWNGRADE)

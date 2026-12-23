// Datentypen nach backend/API-VERTRAG.md, Abschnitt „# Block A“ (Scheibe A: Angebote, Faktoren, Mindestmarge,
// ähnliche Positionen, Duplizieren). [A-01] [A-02] [A-03] [A-04] [A-05] [R-02]
// [R-02] Felder, die die API ohne preise.ek_sehen ENTFERNT, sind hier optional (`?:`): Sie fehlen dann ganz.
import type { BenutzerKurz, Wert } from './typen';

export type AngebotStatus = 'entwurf' | 'freigabe_noetig' | 'freigegeben' | 'versendet' | 'angenommen' | 'abgelehnt' | 'storniert';

export const ANGEBOT_STATUS: readonly AngebotStatus[] = [
  'entwurf',
  'freigabe_noetig',
  'freigegeben',
  'versendet',
  'angenommen',
  'abgelehnt',
  'storniert',
];

export type FaktorQuelle = 'standard' | 'projekt' | 'manuell';

export interface Produktgruppe {
  id: number;
  code: string;
  name: string;
  aktiv: boolean;
}

export interface AngebotPosition {
  id: number;
  pos_nr: number;
  artikel: { id: number; artikelnummer: string | null; hersteller: string | null; bezeichnung: string } | null;
  produktgruppe: { code: string; name: string } | null;
  text: string;
  menge: number;
  einheit: string;
  vk_einzel: number;
  rabatt_pct: number;
  vk_gesamt: number;
  ist_optional: boolean;
  // nur mit preise.ek_sehen
  ek_einzel?: number | null;
  ek_gesamt?: number | null;
  faktor?: number | null;
  faktor_quelle?: FaktorQuelle | null;
  marge_pct?: number | null;
}

export type MargenGrund = 'mindestmarge_fehlt' | 'ek_fehlt' | 'keine_positionen' | 'marge_zu_niedrig' | 'option_unter_mindestmarge';

export interface Kalkulation {
  vk_netto: number;
  vk_optional: number;
  anzahl_pflicht: number;
  /** [R-02] E2: fehlt ohne preise.ek_sehen */
  anzahl_ohne_ek?: number;
  // nur mit preise.ek_sehen
  ek_netto?: number | null;
  marge_eur?: number | null;
  marge_pct?: number | null;
  min_marge_pct_optional?: number | null;
  mindestmarge_pct?: number | null;
  unter_mindestmarge?: boolean;
  gruende?: string[];
}

export interface AngebotFreigabe {
  id: number;
  status: 'offen' | 'freigegeben' | 'abgelehnt' | 'zurueckgezogen';
  /** Vertragslücke: liefert das Backend, der Vertrag (Angebot.freigabe) nennt es nicht – daher optional. */
  beantragt_von?: BenutzerKurz | null;
  beantragt_am?: string | null;
  entschieden_von: BenutzerKurz | null;
  entschieden_am: string | null;
  kommentar: string | null;
  gilt_fuer_aktuellen_stand: boolean;
}

export interface Angebot {
  id: number;
  /** [B-01] Bestellungen zum Angebot (Block B, §13.11) */
  bestellungen?: { id: number; nummer: string; lieferant: { id: number; name: string }; lieferstatus: 'offen' | 'teilgeliefert' | 'geliefert' | 'storniert' }[];
  nummer: string;
  lexware_nummer: string | null;
  version: number;
  firma: { id: number; name: string };
  ansprechpartner: { id: number; person_id: number; name: string; email: string | null } | null;
  projekt: { id: number; nummer: string; name: string } | null;
  vorlage_angebot: { id: number; nummer: string } | null;
  vertriebsweg: Wert;
  datum: string;
  gueltig_bis: string | null;
  status: AngebotStatus;
  abgelaufen: boolean;
  einleitung: string | null;
  schlusstext: string | null;
  ersteller: BenutzerKurz;
  exportiert_am: string | null;
  versendet_am: string | null;
  bearbeitbar: boolean;
  nachfass?: AngebotNachfass;
  /** [A-08] Digitale Annahme: Link erst nach dem ersten Versand; `bemerkung` = angebot.annahme_bemerkung */
  annahme?: AngebotAnnahme;
  /** [A-08] Öffnungen über alle Mails des Angebots („geöffnet (ungefähr)“) */
  oeffnung?: { erste_oeffnung_am: string | null; oeffnungen: number };
  positionen: AngebotPosition[];
  kalkulation: Kalkulation;
  freigabe: AngebotFreigabe | null;
  zusatzfelder?: Record<string, unknown>;
  /** [R-03] Werte deaktivierter Felder (nur lesend) */
  zusatzfelder_inaktiv?: Record<string, unknown>;
  /** [R-03] aktive Pflichtfelder ohne Wert */
  zusatzfelder_fehlend?: string[];
  /** [A-07] [A-08] Mails zum Angebot (Angebotshistorie), älteste zuerst, je Mail mit Öffnungen. */
  mails?: AngebotMail[];
  erstellt_am: string;
  geaendert_am: string;
  /** nur in der Antwort von POST /angebote/{id}/faktoren-anwenden */
  geaendert?: number[];
}

export interface AngebotMail {
  id: number;
  betreff: string | null;
  gesendet_am: string;
  empfaenger: string[];
  /** [A-08] Öffnungspixel (nur Zeitpunkt und Zähler, keine IP) */
  erste_oeffnung_am?: string | null;
  oeffnungen?: number;
}

/** [A-08] Warum kein weiterer Nachfass kommt (Vertrag, Klärung 1); null = geplant oder noch nicht versendet. */
export type NachfassGestopptGrund = 'angenommen' | 'abgelehnt' | 'storniert' | 'alle_stufen' | 'abgelaufen' | 'von_hand' | 'keine_email';

/** [A-08] Nachfass-Plan: `naechstes_am` null = kein weiterer Nachfass geplant. */
export interface AngebotNachfass {
  stufe: number;
  naechstes_am: string | null;
  stufen_gesamt: number;
  gestoppt_grund?: NachfassGestopptGrund | null;
}

export interface AngebotAnnahme {
  link: string | null;
  angenommen_am: string | null;
  angenommen_name: string | null;
  bemerkung: string | null;
}

// [A-08] Öffentliche Annahmeseite (GET/POST /annahme/{token}, ohne Login). NIE EK, Faktor, Marge, Artikel-Ids.
export type AnnahmeStatus = 'offen' | 'angenommen' | 'abgelaufen' | 'nicht_mehr_gueltig';

export interface AnnahmePosition {
  pos_nr: number;
  text: string;
  menge: number;
  einheit: string;
  vk_einzel: number;
  rabatt_pct: number;
  vk_gesamt: number;
  ist_optional: boolean;
}

export interface AnnahmeSeite {
  firma: { name: string };
  angebot: { nummer: string; lexware_nummer: string | null; datum: string; gueltig_bis: string | null };
  einleitung: string | null;
  schlusstext: string | null;
  positionen: AnnahmePosition[];
  summe_netto: number;
  hinweis_preise: string | null;
  kontakt: { name: string; email: string | null } | null;
  status: AnnahmeStatus;
  angenommen_am: string | null;
  angenommen_name: string | null;
}

export interface AnnahmeEingabe {
  name: string;
  bestaetigt: true;
  bemerkung: string | null;
}

// [A-06] KI aus Lieferanten-PDF: freigabe.daten (Typ ki_angebot). EK/Faktor fehlen ohne preise.ek_sehen.
export type KiArtikelAktion = 'verknuepfen' | 'neu' | 'keiner';

export interface KiPosition {
  zeile: number;
  text_original: string;
  text: string;
  artikelnummer: string | null;
  hersteller: string | null;
  menge: number;
  einheit: string;
  ek_einzel?: number | null;
  /** Code der Produktgruppe */
  produktgruppe: string | null;
  /** [A-06] §12.16: `artikel` (aus dem gefundenen Artikel), `vorschlag` (KI-Adapter), `null` (keine Gruppe); fehlt bei älteren Freigaben */
  produktgruppe_quelle?: 'artikel' | 'vorschlag' | null;
  faktor?: number | null;
  faktor_quelle?: FaktorQuelle | null;
  vk_einzel: number | null;
  artikel_id: number | null;
  artikel_kandidaten: { id: number; artikelnummer: string | null; bezeichnung: string; aehnlichkeit: number }[];
  artikel_aktion: KiArtikelAktion;
  hinweise: string[];
}

/**
 * Korrigierte Zeile im Entscheiden-Body: wie oben, zusätzlich weglassen und artikel_preis_aktualisieren.
 * [A-06] §12.16: `produktgruppe` nur senden, wenn die Person sie geändert hat (auch `null`). Eine gesendete Gruppe hat
 * Vorrang vor der Gruppe des verknüpften Artikels und vor dem Vorschlag.
 */
export type KiPositionEingabe = Omit<KiPosition, 'produktgruppe'> & {
  produktgruppe?: string | null;
  weglassen: boolean;
  artikel_preis_aktualisieren: boolean;
};

export interface KiDaten {
  dokument_id: number;
  adapter: string;
  /** `name` = Name der zugeordneten Firma, `zuordnung` wie sie gefunden wurde (Vertrag Block A, Scheibe C) */
  lieferant: {
    firma_id: number | null;
    name?: string | null;
    zuordnung?: 'eingabe' | 'uid' | 'name' | null;
    name_erkannt: string | null;
    uid_erkannt: string | null;
  } | null;
  hinweise: string[];
  positionen: KiPosition[];
}

export interface AngebotKurz {
  id: number;
  nummer: string;
  lexware_nummer: string | null;
  firma: { id: number; name: string };
  projekt: { id: number; nummer: string; name: string } | null;
  datum: string;
  gueltig_bis: string | null;
  status: AngebotStatus;
  abgelaufen: boolean;
  summe_netto: number;
  ersteller: BenutzerKurz;
  versendet_am: string | null;
  nachfass?: { naechstes_am: string | null } | null;
}

export interface AngebotNeu {
  firma_id: number;
  ansprechpartner_id: number | null;
  projekt_id: number | null;
  vertriebsweg: string | null;
  datum: string | null;
  gueltig_bis: string | null;
  einleitung: string | null;
  schlusstext: string | null;
  /** [R-03] eigene Felder */
  zusatzfelder?: Record<string, unknown>;
}

export interface AngebotAenderung {
  /** [R-03] je Schlüssel zusammenführen, null entfernt */
  zusatzfelder?: Record<string, unknown>;
  ansprechpartner_id?: number | null;
  projekt_id?: number | null;
  vertriebsweg?: string;
  gueltig_bis?: string | null;
  einleitung?: string | null;
  schlusstext?: string | null;
  lexware_nummer?: string | null;
}

/** [A-02] [R-02] ek_einzel und faktor dürfen ohne preise.ek_sehen nicht im Body stehen (403 ek_recht_noetig). */
export interface PositionEingabe {
  id: number | null;
  artikel_id: number | null;
  produktgruppe: string | null;
  text: string;
  menge: number;
  einheit: string;
  ek_einzel?: number | null;
  faktor?: number | null;
  vk_einzel: number | null;
  rabatt_pct: number;
  ist_optional: boolean;
}

export interface AehnlichePosition {
  angebot: { id: number; nummer: string; datum: string; status: AngebotStatus };
  firma: { id: number; name: string };
  gleicher_artikel: boolean;
  aehnlichkeit: number;
  /** [A-04] zum Verknüpfen beim „Übernehmen“ (Vertrag ergänzt Scheibe A) */
  artikel_id: number | null;
  produktgruppe: { code: string; name: string } | null;
  text: string;
  menge: number;
  einheit: string;
  vk_einzel: number;
  rabatt_pct: number;
  vk_einzel_netto: number;
  // nur mit preise.ek_sehen
  ek_einzel?: number | null;
  faktor?: number | null;
  marge_pct?: number | null;
}

export interface DuplizierenEingabe {
  firma_id: number | null;
  /**
   * [A-05] Vertrag „Fehlend oder null“: Bei gleicher Firma heißt ein FEHLENDER Schlüssel „wie die Vorlage“,
   * ein ausdrückliches null leert das Feld. Bei anderer Firma leert der Server beides, sofern nicht mitgegeben.
   */
  ansprechpartner_id?: number | null;
  projekt_id?: number | null;
  vertriebsweg: string | null;
  mengenfaktor: number;
  /** position_id -> Menge; 0 = weglassen; gewinnt gegen mengenfaktor */
  mengen: Record<string, number>;
  preise: 'uebernehmen' | 'neu_berechnen';
}

/**
 * GET /produktgruppen/faktoren. Vertragslücke: Ob `produktgruppe`/`vertriebsweg` Code oder {code, …} sind,
 * nennt der Vertrag nicht; beides wird gelesen (`codeVon`).
 */
export interface FaktorEintrag {
  produktgruppe: string | { code: string; name?: string; id?: number };
  vertriebsweg: string | { code: string; bezeichnung?: string };
  faktor: number;
}

/** GET /projekte/{id}/faktoren: `faktor` nur mit preise.ek_sehen. */
export interface ProjektFaktor {
  produktgruppe: string | { code: string; name?: string; id?: number };
  faktor?: number | null;
}

export function codeVon(wert: string | { code: string } | null | undefined): string {
  if (!wert) return '';
  return typeof wert === 'string' ? wert : wert.code;
}

// [A-01] Lexware-Export (Vertrag Block A, „Lexware-Export“, §12.11)
export type ExportFormat = 'csv' | 'xlsx';

export interface ExportSpalte {
  ueberschrift: string;
  quelle: string;
  /** text (Standard) | zahl:N (N = 0..4) | datum | ja_nein */
  format?: string | null;
}

export interface Exportprofil {
  id: number;
  name: string;
  format: ExportFormat;
  trennzeichen: string;
  dezimaltrenner: string;
  zeichensatz: string;
  kopfzeile: boolean;
  ist_standard: boolean;
  spalten: ExportSpalte[];
  /** abgeleitet: eine Spalte mit EK-Quelle (Export dann nur mit preise.ek_sehen) */
  enthaelt_ek: boolean;
}

export type ExportprofilEingabe = Omit<Exportprofil, 'id' | 'enthaelt_ek'>;

export interface ExportQuelle {
  quelle: string;
  bezeichnung: string;
  ek: boolean;
}

// [A-07] Versand (Vertrag Block A, „Versand, Vorlagen, Nachfass“, §12.12)
export interface VersandVorschau {
  an: string;
  betreff: string;
  text: string;
  /** wird in der Oberfläche nicht gerendert (nur Text-Vorschau) */
  html?: string | null;
}

export interface VersandEingabe {
  /** null = Standardvorlage art=email */
  textvorlage_id: number | null;
  betreff: string | null;
  inhalt: string | null;
  /** null = ansprechpartner_id des Angebots */
  an_beschaeftigung_id: number | null;
  /** dokument_ids dieses Angebots (z. B. Kategorie angebot_pdf) */
  anhaenge: number[];
  /** aus versendet nur mit true (sonst 409 bereits_versendet) */
  erneut: boolean;
}

// [A-04] [A-06] Artikelstamm (§12.9). Nur Auswahl in der Position, keine eigene Verwaltung (§12.1 nennt keine).
export interface Artikel {
  id: number;
  lieferant: { id: number; name: string } | null;
  artikelnummer: string | null;
  hersteller: string | null;
  bezeichnung: string;
  produktgruppe: { code: string; name: string } | null;
  einheit: string;
  aktiv: boolean;
  /** [R-02] nur mit preise.ek_sehen (fehlt sonst ganz) */
  ek_listenpreis?: number | null;
}

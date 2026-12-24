// [T-06] [R-02] Änderungsprotokoll verständlich darstellen (architektur.md §14.6): je Eintrag nur die geänderten Felder
// als „alt → neu“, Feldnamen aus der Sprachdatei (protokoll.spalten), Auswahlwerte und Personen mit Namen statt Id.
// Felder, die die API ausblendet (EK ohne preise.ek_sehen, R-02), fehlen in alt und neu: Sie werden still übergangen.
import type { TFunction } from 'i18next';
import i18next from 'i18next';
import type { Protokolleintrag } from '../api/protokoll';
import type { Auswahlliste, BenutzerAuswahl } from '../api/typen';
import type { FeldDefinition } from '../api/verwaltung';
import { datumAnzeigen, zeitpunktAnzeigen } from './datum';

/** Spalten mit Bezug auf auswahlwert(id) laut schema.sql. */
export const AUSWAHL_SPALTEN: ReadonlySet<string> = new Set([
  'status_id',
  'klassifizierung_id',
  'lead_quelle_id',
  'typ_id',
  'vertriebsweg_id',
  'art_id',
  'phase_id',
  'verlustgrund_id',
  'mitbewerber_id',
  'rolle_id',
  'programm_id',
  'kategorie_id',
  'quelle_id',
]);

/** Spalten mit Bezug auf benutzer(id). */
export const BENUTZER_SPALTEN: ReadonlySet<string> = new Set([
  'betreuer_id',
  'verantwortlich_id',
  'ersteller_id',
  'verkaeufer_id',
  'zugewiesen_an',
  'benutzer_id',
  'erstellt_von',
  'geaendert_von',
  'aehnliche_bestaetigt_von',
]);

/** Tabellen, deren `zusatzfelder` eigene Felder dieses Objekts sind (R-03). */
const ZUSATZ_OBJEKT: Record<string, string> = {
  firma: 'firma',
  person: 'person',
  beschaeftigung: 'beschaeftigung',
  projekt: 'projekt',
  angebot: 'angebot',
  bestellung: 'bestellung',
  lead: 'lead',
};

/** Nachschlagen von Ids und eigenen Feldern; leer ist erlaubt (dann erscheint die Id). */
export interface Nachschlagen {
  listen: readonly Auswahlliste[];
  benutzer: readonly BenutzerAuswahl[];
  felder: readonly FeldDefinition[];
  /** Felddefinitionen noch unterwegs: Ladezustand statt Feldcode */
  felderLaden?: boolean;
  /** Auswahllisten noch unterwegs: Ladezustand statt Id oder Code */
  listenLaden?: boolean;
  /** Personen noch unterwegs: Ladezustand statt Id */
  benutzerLaden?: boolean;
}

export interface FeldAenderung {
  /** eindeutig je Eintrag, z. B. `status_id` oder `zusatzfelder.messe_kontakt` */
  schluessel: string;
  spalte: string;
  /** Code des eigenen Felds bei `zusatzfelder` */
  zusatz?: string;
  alt: unknown;
  neu: unknown;
}

function istObjekt(w: unknown): w is Record<string, unknown> {
  return w !== null && typeof w === 'object' && !Array.isArray(w);
}

function hat(stand: Record<string, unknown> | null, spalte: string): boolean {
  return stand !== null && Object.prototype.hasOwnProperty.call(stand, spalte);
}

function gleich(a: unknown, b: unknown): boolean {
  return JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
}

/**
 * Geänderte Felder eines UPDATE (laut `geaenderte_felder`, sonst aus alt/neu ermittelt). Ein Feld, das weder in `alt`
 * noch in `neu` steht, ist für diese Person ausgeblendet (R-02) und erscheint nicht. `zusatzfelder` wird je Feld
 * aufgeteilt. INSERT und DELETE haben keine Einzeländerungen (ganzer Stand aufklappbar).
 */
export function sichtbareAenderungen(e: Protokolleintrag): FeldAenderung[] {
  if (e.aktion !== 'UPDATE') return [];
  const alt = e.alt;
  const neu = e.neu;
  const felder =
    e.geaenderte_felder ??
    [...new Set([...Object.keys(alt ?? {}), ...Object.keys(neu ?? {})])].filter(
      (s) => s !== 'geaendert_am' && s !== 'geaendert_von' && !gleich(alt?.[s], neu?.[s]),
    );
  const ergebnis: FeldAenderung[] = [];
  for (const spalte of felder) {
    if (!hat(alt, spalte) && !hat(neu, spalte)) continue;
    const a = alt?.[spalte];
    const n = neu?.[spalte];
    if (spalte === 'zusatzfelder' && (istObjekt(a) || istObjekt(n))) {
      const za = istObjekt(a) ? a : {};
      const zn = istObjekt(n) ? n : {};
      for (const code of [...new Set([...Object.keys(za), ...Object.keys(zn)])].sort()) {
        if (!gleich(za[code], zn[code])) {
          ergebnis.push({ schluessel: 'zusatzfelder.' + code, spalte, zusatz: code, alt: za[code] ?? null, neu: zn[code] ?? null });
        }
      }
      continue;
    }
    ergebnis.push({ schluessel: spalte, spalte, alt: a ?? null, neu: n ?? null });
  }
  return ergebnis;
}

/** Bezeichnung einer Tabelle (protokoll.tabellen), sonst der Name der Tabelle. */
export function tabelleText(t: TFunction, tabelle: string): string {
  const schluessel = 'protokoll.tabellen.' + tabelle;
  return i18next.exists(schluessel) ? t(schluessel) : tabelle;
}

/** Bezeichnung eines Kanals (protokoll.kanaele); `null` = ohne Angabe. */
export function kanalText(t: TFunction, kanal: string | null): string {
  const schluessel = 'protokoll.kanaele.' + (kanal ?? 'ohne');
  return i18next.exists(schluessel) ? t(schluessel) : (kanal ?? '');
}

function eigenesFeld(tabelle: string, code: string, n: Nachschlagen): FeldDefinition | undefined {
  const objekt = ZUSATZ_OBJEKT[tabelle];
  return objekt ? n.felder.find((d) => d.objekt === objekt && d.code === code) : undefined;
}

/**
 * Feldname: zuerst protokoll.spalten.<tabelle>.<spalte>, dann protokoll.spalten.allgemein.<spalte>, sonst der
 * Spaltenname. Eigene Felder mit ihrer Bezeichnung aus der Felddefinition.
 */
export function feldText(t: TFunction, sprache: string, tabelle: string, spalte: string, n: Nachschlagen, zusatz?: string): string {
  if (zusatz !== undefined) {
    const d = eigenesFeld(tabelle, zusatz, n);
    const name = d ? (d.uebersetzungen?.[sprache] ?? d.bezeichnung) : n.felderLaden ? t('allgemein.laden') : zusatz;
    return t('protokoll.eigenesFeld', { name });
  }
  for (const schluessel of ['protokoll.spalten.' + tabelle + '.' + spalte, 'protokoll.spalten.allgemein.' + spalte]) {
    if (i18next.exists(schluessel)) return t(schluessel);
  }
  return spalte;
}

function auswahlNachId(id: number, n: Nachschlagen, sprache: string): string | null {
  for (const liste of n.listen) {
    const w = liste.werte.find((x) => x.id === id);
    if (w) return w.uebersetzungen?.[sprache] ?? w.bezeichnung;
  }
  return null;
}

const DATUM = /^\d{4}-\d{2}-\d{2}$/;
const ZEITPUNKT = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/;

/** Wert verständlich: leer „–“, Ja/Nein, Datum, Auswahlwert und Person mit Namen, Listen mit Komma. */
export function wertText(
  t: TFunction,
  sprache: string,
  tabelle: string,
  spalte: string,
  wert: unknown,
  n: Nachschlagen,
  zusatz?: string,
): string {
  if (wert === null || wert === undefined || wert === '') return t('protokoll.leer');
  if (typeof wert === 'boolean') return wert ? t('allgemein.ja') : t('allgemein.nein');
  if (zusatz !== undefined) {
    const d = eigenesFeld(tabelle, zusatz, n);
    if (!d && n.felderLaden) return t('allgemein.laden');
    if (d?.auswahlliste) {
      if (n.listenLaden) return t('allgemein.laden');
      const liste = n.listen.find((l) => l.code === d.auswahlliste);
      const name = (code: unknown) => {
        const w = liste?.werte.find((x) => x.code === code);
        return w ? (w.uebersetzungen?.[sprache] ?? w.bezeichnung) : String(code);
      };
      return Array.isArray(wert) ? wert.map(name).join(', ') : name(wert);
    }
  }
  if (typeof wert === 'number') {
    if (zusatz === undefined && AUSWAHL_SPALTEN.has(spalte)) {
      return auswahlNachId(wert, n, sprache) ?? (n.listenLaden ? t('allgemein.laden') : String(wert));
    }
    if (zusatz === undefined && BENUTZER_SPALTEN.has(spalte)) {
      const b = n.benutzer.find((x) => x.id === wert);
      return b ? b.name + ' (' + b.kuerzel + ')' : n.benutzerLaden ? t('allgemein.laden') : String(wert);
    }
    if (spalte === 'id' || spalte.endsWith('_id')) return String(wert);
    return new Intl.NumberFormat(sprache, { maximumFractionDigits: 4, useGrouping: 'min2' }).format(wert);
  }
  if (typeof wert === 'string') {
    if (DATUM.test(wert)) return datumAnzeigen(wert, sprache);
    if (ZEITPUNKT.test(wert)) return zeitpunktAnzeigen(wert, sprache);
    return wert;
  }
  if (Array.isArray(wert)) {
    return wert.map((w) => (istObjekt(w) || Array.isArray(w) ? JSON.stringify(w) : wertText(t, sprache, tabelle, '', w, n))).join(', ');
  }
  return JSON.stringify(wert);
}

/** Alle Felder eines Stands für „ganzer Stand“; von der API ausgeblendete fehlen schon. */
export function standFelder(e: Protokolleintrag): string[] {
  return [...new Set([...Object.keys(e.alt ?? {}), ...Object.keys(e.neu ?? {})])];
}

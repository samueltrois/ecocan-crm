// Hilfen für die Projektansichten [P-03] [P-05] [P-06] [P-11].
import type { Auswahlliste } from '../../api/typen';
import { datumSprache } from '../../werkzeuge/datum';

/** Fallback, falls `merkmale` fehlt: offene Phasen laut Vertrag (Anfrage bis Lieferung). */
const OFFENE_PHASEN = ['anfrage', 'lichtplanung', 'angebot', 'verhandlung', 'auftrag', 'lieferung'];

/** [P-03] [P-08] Ist die Phase offen? Aus `projektphase.merkmale.offen` (GET /auswahllisten). */
export function phaseIstOffen(listen: readonly Auswahlliste[], code: string): boolean {
  const wert = listen.find((l) => l.code === 'projektphase')?.werte.find((w) => w.code === code);
  const merkmale = wert?.merkmale;
  if (merkmale && typeof merkmale === 'object' && 'offen' in merkmale) {
    return Boolean((merkmale as { offen: unknown }).offen);
  }
  return OFFENE_PHASEN.includes(code);
}

export const PHASE_VERLOREN = 'verloren';
/** [A-08] Ziel der Aktion „Projekt auf Auftrag setzen“ aus der Benachrichtigung angebot_angenommen (§12.12) */
export const PHASE_AUFTRAG = 'auftrag';

/** Betrag in Euro in der Schreibweise der Sprache. */
export function betragAnzeigen(wert: number | null | undefined, sprache: string): string {
  if (wert === null || wert === undefined) {
    return '';
  }
  const formatierer = new Intl.NumberFormat(sprache, { style: 'currency', currency: 'EUR', maximumFractionDigits: 2 });
  return formatierer.format(wert);
}

/** Zahl in der Schreibweise der Sprache (z. B. Prozent ohne Zeichen). */
export function zahlAnzeigen(wert: number | null | undefined, sprache: string, stellen = 2): string {
  if (wert === null || wert === undefined) {
    return '';
  }
  const formatierer = new Intl.NumberFormat(sprache, { maximumFractionDigits: stellen });
  return formatierer.format(wert);
}

/**
 * Liest eine Zahl aus einem Eingabefeld: „98000“, „98.000“, „98 000,50“, „22,5“.
 * Leer -> null; ungültig oder mehr als `stellen` Nachkommastellen (Standard 2) -> undefined.
 * [A-02] EK/VK 4, Faktor und Menge 3 Stellen (Vertrag Block A).
 * `punktIstKomma`: nur für Faktoren (Werte über 1000 sind dort unsinnig) gilt ein Punkt immer als Dezimalzeichen
 * („1.455“ = Faktor 1,455). Bei Mengen bleibt „1.500“ = 1500 Stück.
 */
export function zahlLesen(text: string, stellen = 2, punktIstKomma = false): number | null | undefined {
  let s = text.replace(/[\s\u00a0€%]/g, '');
  if (!s) {
    return null;
  }
  if (s.includes(',')) {
    s = s.replace(/\./g, '').replace(',', '.');
  } else if (!punktIstKomma && /^-?\d{1,3}(\.\d{3})+$/.test(s)) {
    s = s.replace(/\./g, '');
  }
  if (!new RegExp(`^-?\\d+(\\.\\d{1,${stellen}})?$`).test(s)) {
    return undefined;
  }
  return Number(s);
}

/** Zahl für ein Eingabefeld (Komma als Dezimalzeichen). */
export function zahlFuerEingabe(wert: number | null | undefined): string {
  return wert === null || wert === undefined ? '' : String(wert).replace('.', ',');
}

/** [P-05] „2027-03-01“ -> „2027-03“ (für <input type="month">). */
export function monatAusDatum(wert: string | null | undefined): string {
  return wert ? wert.slice(0, 7) : '';
}

/** [P-05] „2027-03“ -> „2027-03-01“ (der Server setzt ohnehin auf den 1. des Monats). */
export function datumAusMonat(wert: string): string | null {
  return /^\d{4}-\d{2}$/.test(wert) ? `${wert}-01` : null;
}

/** Monat (JJJJ-MM-TT) als „März 2027“. */
export function monatAnzeigen(wert: string | null | undefined, sprache: string): string {
  if (!wert) {
    return '';
  }
  const [j, m] = wert.split('-').map(Number);
  if (!j || !m) {
    return wert;
  }
  const formatierer = new Intl.DateTimeFormat(datumSprache(sprache), { month: 'long', year: 'numeric' });
  return formatierer.format(new Date(j, m - 1, 1));
}

/** [P-11] Summe der Anteile in Hundertstelprozent (ganzzahlig, ohne Rundungsfehler). */
export function summeHundertstel(anteile: readonly number[]): number {
  return anteile.reduce((s, a) => s + Math.round(a * 100), 0);
}

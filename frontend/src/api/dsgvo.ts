// Block R, Teil 3 (backend/API-VERTRAG.md „# Block R“, R6; architektur.md §14.11) [T-06]:
// Auskunft, Anonymisieren mit Vorschau, Löschfristen und DSGVO-Vorgänge. Alles nur mit dsgvo.ausfuehren.
import { apiAnfrage, mitParametern } from './client';
import type { Protokolleintrag } from './protokoll';
import type { Seite } from './typen';

/** Auskunft zur Person (R6). Die Bereiche sind Listen von Datensätzen; ihr Aufbau ist im Vertrag offen gelassen. */
export interface Auskunft {
  erstellt_am: string;
  person: Record<string, unknown>;
  beschaeftigungen?: Record<string, unknown>[];
  verlauf?: Record<string, unknown>[];
  aufgaben?: Record<string, unknown>[];
  projekte_als_ansprechpartner?: Record<string, unknown>[];
  angebote_als_ansprechpartner?: Record<string, unknown>[];
  emails?: Record<string, unknown>[];
  anrufe?: Record<string, unknown>[];
  mailings?: Record<string, unknown>[];
  freigaben?: Record<string, unknown>[];
  leads_als_tippgeber?: Record<string, unknown>[];
  veranstaltungen?: Record<string, unknown>[];
  dsgvo_vorgaenge?: DsgvoVorgang[];
  protokoll?: Protokolleintrag[];
  hinweis_backups?: string;
  [bereich: string]: unknown;
}

/** Bereiche der Auskunft in der Reihenfolge des Vertrags (Bezeichnungen in dsgvo.auskunft.bereiche). */
export const AUSKUNFT_BEREICHE = [
  'beschaeftigungen',
  'verlauf',
  'aufgaben',
  'projekte_als_ansprechpartner',
  'angebote_als_ansprechpartner',
  'emails',
  'anrufe',
  'mailings',
  'freigaben',
  'leads_als_tippgeber',
  'veranstaltungen',
  'dsgvo_vorgaenge',
] as const;

export interface FreitextTreffer {
  tabelle: string;
  id: number;
  feld: string;
  ausschnitt: string;
  treffer: string;
}

export interface AnonymisierungVorschau {
  aenderungen: Record<string, number>;
  freitext_treffer: FreitextTreffer[];
  bleibt_unveraendert: string[];
}

export interface FreitextAuswahl {
  tabelle: string;
  id: number;
  feld: string;
}

export interface Anonymisierung {
  /** bisheriger Nachname der Person (gegen Fehlklicks), sonst 422 bestaetigung_falsch */
  bestaetigung: string;
  freitext_schwaerzen: FreitextAuswahl[];
  notiz: string | null;
}

export const DSGVO_ARTEN = ['auskunft', 'loeschung', 'berichtigung', 'widerspruch'] as const;

export interface DsgvoVorgang {
  id: number;
  person_id: number | null;
  art: string;
  angefordert_am: string | null;
  erledigt_am: string | null;
  erledigt_von: { id: number; kuerzel: string; name: string } | null;
  ergebnis: string | null;
  notiz: string | null;
}

export interface Loeschregel {
  objekt: string;
  /** null = noch nicht festgelegt (Frage 7) */
  frist_monate: number | null;
  bezugsdatum: string | null;
  aktion: string | null;
  aktiv: boolean;
}

export interface LoeschregelAenderung {
  frist_monate: number | null;
  aktiv: boolean;
}

/** Legt bei jedem Aufruf einen DSGVO-Vorgang „Auskunft“ an. Deshalb nur auf ausdrücklichen Klick und nur einmal. */
export function auskunftLaden(personId: number | string, signal?: AbortSignal): Promise<Auskunft> {
  return apiAnfrage(`/personen/${personId}/auskunft`, { signal });
}

export function anonymisierungVorschau(personId: number | string, signal?: AbortSignal): Promise<AnonymisierungVorschau> {
  return apiAnfrage(`/personen/${personId}/anonymisieren/vorschau`, { signal });
}

export function anonymisieren(personId: number | string, daten: Anonymisierung): Promise<DsgvoVorgang> {
  return apiAnfrage(`/personen/${personId}/anonymisieren`, { methode: 'POST', body: daten });
}

export function dsgvoVorgaengeLaden(
  filter: { person_id?: number; art?: string; seite?: number; pro_seite?: number },
  signal?: AbortSignal,
): Promise<Seite<DsgvoVorgang>> {
  return apiAnfrage(mitParametern('/dsgvo-vorgaenge', { ...filter }), { signal });
}

export function loeschregelnLaden(signal?: AbortSignal): Promise<Loeschregel[]> {
  return apiAnfrage('/loeschregeln', { signal });
}

export function loeschregelAendern(objekt: string, daten: LoeschregelAenderung): Promise<Loeschregel> {
  return apiAnfrage(`/loeschregeln/${encodeURIComponent(objekt)}`, { methode: 'PATCH', body: daten });
}

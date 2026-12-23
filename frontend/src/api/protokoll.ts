// Block R, Teil 2 (backend/API-VERTRAG.md „# Block R“, R5; architektur.md §14.6) [T-06] [R-01] [R-02]:
// Änderungsprotokoll lesen. Gesamtliste (protokoll.lesen und firma.lesen_alle) oder Einträge eines Datensatzes samt
// Unterdaten (objekt + objekt_id, protokoll.lesen, Datensatz sichtbar). Ohne preise.ek_sehen fehlen EK-Felder.
import { apiAnfrage, mitParametern } from './client';
import type { Seite } from './typen';

export const PROTOKOLL_OBJEKTE = ['firma', 'person', 'projekt', 'angebot', 'bestellung', 'lead'] as const;
export type ProtokollObjekt = (typeof PROTOKOLL_OBJEKTE)[number];

export const PROTOKOLL_KANAELE = ['web', 'api', 'mcp', 'job', 'import', 'integration', 'abmeldung', 'kunde', 'ohne'] as const;
export type ProtokollKanal = (typeof PROTOKOLL_KANAELE)[number];

export const PROTOKOLL_AKTIONEN = ['INSERT', 'UPDATE', 'DELETE'] as const;
export type ProtokollAktion = (typeof PROTOKOLL_AKTIONEN)[number];

/** Höchstwert laut Vertrag (R5). */
export const PROTOKOLL_MAX_PRO_SEITE = 200;

export interface Protokolleintrag {
  id: number;
  zeitpunkt: string;
  benutzer: { id: number; kuerzel: string; name: string } | null;
  kanal: string | null;
  tabelle: string;
  datensatz_id: string | null;
  aktion: ProtokollAktion;
  /** nur bei UPDATE; ohne geaendert_am, geaendert_von */
  geaenderte_felder: string[] | null;
  alt: Record<string, unknown> | null;
  neu: Record<string, unknown> | null;
}

export interface ProtokollFilter {
  tabelle?: string;
  datensatz_id?: string;
  benutzer_id?: number | null;
  kanal?: readonly string[];
  aktion?: string;
  von?: string;
  bis?: string;
  seite?: number;
  pro_seite?: number;
}

/** Gesamtliste (`/verwaltung/protokoll`): protokoll.lesen und firma.lesen_alle, sonst 403. */
export function protokollLaden(filter: ProtokollFilter, signal?: AbortSignal): Promise<Seite<Protokolleintrag>> {
  return apiAnfrage(mitParametern('/protokoll', { ...filter }), { signal });
}

/** Reiter „Änderungen“: Einträge eines Datensatzes und seiner Unterdaten (403 ohne Recht, 404 nicht sichtbar). */
export function objektProtokollLaden(
  objekt: ProtokollObjekt,
  objektId: number | string,
  seite: number,
  proSeite: number,
  signal?: AbortSignal,
): Promise<Seite<Protokolleintrag>> {
  return apiAnfrage(mitParametern('/protokoll', { objekt, objekt_id: objektId, seite, pro_seite: proSeite }), { signal });
}

/**
 * Tabellen für den Filter der Gesamtliste (Vertrag R5, Ergänzung Teil 2): aus den Protokoll-Triggern ermittelt und
 * schon nach Rechten gefiltert (ohne benutzer.verwalten keine Benutzer-/Rechte-Tabellen, ohne preise.ek_sehen keine
 * Faktor-Tabellen). Rechte wie die Gesamtliste (protokoll.lesen und firma.lesen_alle), alphabetisch nach Code.
 */
export function protokollTabellenLaden(signal?: AbortSignal): Promise<string[]> {
  return apiAnfrage('/protokoll/tabellen', { signal });
}

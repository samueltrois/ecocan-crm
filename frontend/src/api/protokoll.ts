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

/** Tabellen für den Filter der Gesamtliste (protokollierte Tabellen aus schema.sql; Bezeichnungen in protokoll.tabellen). */
export const PROTOKOLL_TABELLEN = [
  'firma', 'firma_typ', 'konzern', 'person', 'beschaeftigung', 'projekt', 'projekt_beteiligung', 'projekt_provision',
  'projekt_faktor', 'ausschreibung', 'foerderung', 'angebot', 'angebot_position', 'bestellung', 'lieferung', 'rechnung',
  'reklamation', 'lead', 'verlaufseintrag', 'aufgabe', 'dokument', 'veranstaltung', 'veranstaltung_teilnehmer', 'artikel',
  'produktgruppe', 'aufschlagsfaktor', 'auswahlliste', 'auswahlwert', 'feld_definition', 'einstellung', 'textvorlage',
  'lexware_exportprofil', 'lexware_export', 'mailing', 'mailing_empfaenger', 'email_nachricht', 'anruf', 'freigabe', 'tour',
  'tour_stopp', 'soll_wert', 'bericht', 'benutzer', 'benutzer_recht', 'rollenvorlage', 'rollenvorlage_recht', 'team',
] as const;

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

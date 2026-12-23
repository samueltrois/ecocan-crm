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

/**
 * Tabellen mit Protokoll-Trigger (schema.sql: Schleife über protokoll_schreiben(), dazu Migration 0002
 * NEUE_PROTOKOLL_TRIGGER) für den Filter der Gesamtliste; Bezeichnungen in protokoll.tabellen.
 */
export const PROTOKOLL_TABELLEN = [
  'auswahlliste', 'auswahlwert', 'recht', 'rollenvorlage', 'rollenvorlage_recht', 'team', 'benutzer', 'benutzer_recht',
  'einstellung', 'feld_definition', 'konzern', 'firma', 'firma_typ', 'person', 'beschaeftigung', 'produktgruppe',
  'aufschlagsfaktor', 'artikel', 'veranstaltung', 'veranstaltung_teilnehmer', 'projekt', 'projekt_beteiligung',
  'projekt_provision', 'projekt_faktor', 'ausschreibung', 'foerderung', 'angebot', 'angebot_position',
  'lexware_exportprofil', 'bestellung', 'lieferung', 'rechnung', 'reklamation', 'dokument', 'textvorlage', 'mailing',
  'verlaufseintrag', 'aufgabe', 'lead', 'freigabe', 'soll_wert', 'pruefliste_eintrag', 'loeschregel', 'dsgvo_vorgang',
  'anruf', 'mailing_empfaenger', 'tour_stopp', 'email_nachricht', 'uid_pruefung', 'tour', 'benutzer_verbindung',
] as const;

/**
 * Tabellen, deren Einträge die API ohne ein Recht immer ausblendet (R5): ohne benutzer.verwalten die Benutzer- und
 * Rechte-Tabellen, ohne preise.ek_sehen die Faktor-Tabellen. Der Filter bietet sie dann nicht an.
 */
export const PROTOKOLL_TABELLEN_RECHT: Readonly<Record<string, string>> = {
  benutzer: 'benutzer.verwalten',
  benutzer_recht: 'benutzer.verwalten',
  rollenvorlage_recht: 'benutzer.verwalten',
  aufschlagsfaktor: 'preise.ek_sehen',
  projekt_faktor: 'preise.ek_sehen',
};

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

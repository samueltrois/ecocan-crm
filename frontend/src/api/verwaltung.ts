// Block R, Teil 1 (backend/API-VERTRAG.md „# Block R“, R1–R4) [R-01] [R-02] [R-03] [T-04]:
// Benutzer und Rechte, eigenes Passwort, eigene Felder (Felddefinitionen), Auswahllisten verwalten.
import { apiAnfrage, mitParametern } from './client';
import type { Auswahlliste, Auswahlwert } from './typen';

export interface RechtDetail {
  code: string;
  bezeichnung: string;
  kennungen: string;
  /** steht in der Rollenvorlage */
  vorlage: boolean;
  /** true = zusätzlich, false = entzogen, null = keine Abweichung */
  abweichung: boolean | null;
  /** wirksam laut v_benutzer_recht */
  wirksam: boolean;
}

export interface Abweichung {
  recht_code: string;
  erlaubt: boolean;
}

export interface BenutzerAusgabe {
  id: number;
  kuerzel: string;
  vorname: string;
  nachname: string;
  name: string;
  email: string | null;
  rollenvorlage: { code: string; bezeichnung: string };
  team_id: number | null;
  ist_verkaeufer: boolean;
  nebenstelle: string | null;
  sprache: string;
  aktiv: boolean;
  hat_login: boolean;
  abweichungen: Abweichung[];
  rechte: string[];
  ist_letzter_admin?: boolean;
  rechte_detail?: RechtDetail[];
  hinweise?: string[];
}

export interface BenutzerNeu {
  kuerzel: string;
  vorname: string;
  nachname: string;
  email: string | null;
  passwort: string | null;
  rollenvorlage: string;
  ist_verkaeufer: boolean;
  nebenstelle: string | null;
  sprache: string;
  aktiv: boolean;
  /** [W-03] Block W: Team (GET /teams) */
  team_id?: number | null;
}

/** Alle Felder optional; `passwort: null` entfernt den Login. */
export type BenutzerAenderung = Partial<BenutzerNeu>;

export interface RollenvorlageAusgabe {
  id: number;
  code: string;
  bezeichnung: string;
  rechte: string[];
}

export interface RechtAusgabe {
  code: string;
  bezeichnung: string;
  kennungen: string;
}

export interface PersonKurz {
  id: number;
  kuerzel: string;
  name: string;
}

export function benutzerListeLaden(filter: { aktiv?: boolean; hat_login?: boolean }, signal?: AbortSignal): Promise<BenutzerAusgabe[]> {
  return apiAnfrage(mitParametern('/benutzer', filter), { signal });
}

export function benutzerLaden(id: number | string, signal?: AbortSignal): Promise<BenutzerAusgabe> {
  return apiAnfrage(`/benutzer/${id}`, { signal });
}

export function benutzerAnlegen(daten: BenutzerNeu): Promise<BenutzerAusgabe> {
  return apiAnfrage('/benutzer', { methode: 'POST', body: daten });
}

export function benutzerAendern(id: number, daten: BenutzerAenderung): Promise<BenutzerAusgabe> {
  return apiAnfrage(`/benutzer/${id}`, { methode: 'PATCH', body: daten });
}

/** Ersetzt alle Abweichungen der Person (R1); muss daher immer die vollständige Liste enthalten. */
export function benutzerRechteSetzen(id: number, abweichungen: Abweichung[]): Promise<BenutzerAusgabe> {
  return apiAnfrage(`/benutzer/${id}/rechte`, { methode: 'PUT', body: { abweichungen } });
}

export function rollenvorlagenLaden(signal?: AbortSignal): Promise<RollenvorlageAusgabe[]> {
  return apiAnfrage('/rollenvorlagen', { signal });
}

export function rechteLaden(signal?: AbortSignal): Promise<RechtAusgabe[]> {
  return apiAnfrage('/rechte', { signal });
}

/** R4: aktive Personen mit dem wirksamen Recht (nur mit benutzer.verwalten). */
export function rechtInhaberLaden(recht: string, signal?: AbortSignal): Promise<PersonKurz[]> {
  return apiAnfrage(mitParametern('/rechte/inhaber', { recht }), { signal });
}

/** Eigenes Passwort ändern (jede angemeldete Person). */
export function eigenesPasswortAendern(altes_passwort: string, neues_passwort: string): Promise<void> {
  return apiAnfrage('/auth/passwort', { methode: 'POST', body: { altes_passwort, neues_passwort } });
}

// R2. Eigene Felder [R-03]
export const FELD_OBJEKTE = ['firma', 'person', 'beschaeftigung', 'projekt', 'angebot', 'bestellung', 'lead'] as const;
export type FeldObjekt = (typeof FELD_OBJEKTE)[number];

export const FELD_DATENTYPEN = ['text', 'zahl', 'datum', 'ja_nein', 'auswahl', 'mehrfachauswahl'] as const;
export type FeldDatentyp = (typeof FELD_DATENTYPEN)[number];

export interface FeldDefinition {
  id: number;
  objekt: FeldObjekt;
  code: string;
  bezeichnung: string;
  uebersetzungen: Record<string, string> | null;
  datentyp: FeldDatentyp;
  auswahlliste: string | null;
  pflicht: boolean;
  aktiv: boolean;
  sortierung: number;
  erstellt_am?: string;
  erstellt_von?: PersonKurz | null;
  anzahl_werte?: number;
  anzahl_ohne_wert?: number | null;
}

export interface FeldDefinitionNeu {
  objekt: FeldObjekt;
  code: string;
  bezeichnung: string;
  uebersetzungen?: Record<string, string>;
  datentyp: FeldDatentyp;
  auswahlliste: string | null;
  pflicht: boolean;
  sortierung?: number;
}

export interface FeldDefinitionAenderung {
  bezeichnung?: string;
  uebersetzungen?: Record<string, string>;
  pflicht?: boolean;
  aktiv?: boolean;
  sortierung?: number;
}

export function felddefinitionenLaden(objekt: FeldObjekt | null, nurAktive: boolean, signal?: AbortSignal): Promise<FeldDefinition[]> {
  return apiAnfrage(mitParametern('/felddefinitionen', { objekt, nur_aktive: nurAktive }), { signal });
}

export function felddefinitionAnlegen(daten: FeldDefinitionNeu): Promise<FeldDefinition> {
  return apiAnfrage('/felddefinitionen', { methode: 'POST', body: daten });
}

export function felddefinitionAendern(id: number, daten: FeldDefinitionAenderung): Promise<FeldDefinition> {
  return apiAnfrage(`/felddefinitionen/${id}`, { methode: 'PATCH', body: daten });
}

export function felddefinitionLoeschen(id: number): Promise<void> {
  return apiAnfrage(`/felddefinitionen/${id}`, { methode: 'DELETE' });
}

// R3. Auswahllisten verwalten [R-03] [T-04]
/** Listen mit fester Reihenfolge (K-09, P-03): keine Sortierung in der Oberfläche. */
export const LISTEN_REIHENFOLGE_FEST: ReadonlySet<string> = new Set(['kundenstatus', 'projektphase']);

export function auswahllistenAlleLaden(signal?: AbortSignal): Promise<Auswahlliste[]> {
  return apiAnfrage('/auswahllisten?nur_aktive=false', { signal });
}

export function auswahllisteAnlegen(code: string, bezeichnung: string): Promise<Auswahlliste> {
  return apiAnfrage('/auswahllisten', { methode: 'POST', body: { code, bezeichnung } });
}

export function auswahllisteUmbenennen(liste: string, bezeichnung: string): Promise<Auswahlliste> {
  return apiAnfrage(`/auswahllisten/${encodeURIComponent(liste)}`, { methode: 'PATCH', body: { bezeichnung } });
}

export function auswahlwertNeu(liste: string, bezeichnung: string): Promise<Auswahlwert> {
  return apiAnfrage(`/auswahllisten/${encodeURIComponent(liste)}/werte`, { methode: 'POST', body: { bezeichnung } });
}

export interface AuswahlwertAenderung {
  bezeichnung?: string;
  uebersetzungen?: Record<string, string>;
  sortierung?: number;
  aktiv?: boolean;
}

export function auswahlwertAendern(liste: string, id: number, daten: AuswahlwertAenderung): Promise<Auswahlwert & { anzahl_verwendet?: number }> {
  return apiAnfrage(`/auswahllisten/${encodeURIComponent(liste)}/werte/${id}`, { methode: 'PATCH', body: daten });
}

export function auswahllisteReihenfolge(liste: string, ids: number[]): Promise<Auswahlliste> {
  return apiAnfrage(`/auswahllisten/${encodeURIComponent(liste)}/reihenfolge`, { methode: 'PUT', body: { ids } });
}

// Endpunkte Block P, Scheibe A laut backend/API-VERTRAG.md. Nur dokumentierte Pfade.
// [P-01] [P-02] [P-03] [P-04] [P-05] [P-06] [P-07] [P-11] [K-12] [K-21] [R-02] [R-03]
import { apiAnfrage, mitParametern } from './client';
import type {
  AehnlicherWert,
  Auswahlwert,
  BeteiligungEingabe,
  FirmaProjekt,
  ProjektAenderung,
  ProjektAusgabe,
  ProjektNeu,
  ProvisionEingabe,
  Seite,
  VerlaufAusgabe,
  WertVorschlagErgebnis,
} from './typen';

type Einzelwert = string | number | boolean | null | undefined;
type Parameter = Record<string, Einzelwert | readonly Einzelwert[]>;

export function projekteLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<ProjektAusgabe>> {
  return apiAnfrage(mitParametern('/projekte', parameter), { signal });
}

export function projektLaden(id: number | string, signal?: AbortSignal): Promise<ProjektAusgabe> {
  return apiAnfrage(`/projekte/${id}`, { signal });
}

export function projektAnlegen(daten: ProjektNeu): Promise<ProjektAusgabe> {
  return apiAnfrage('/projekte', { methode: 'POST', body: daten });
}

export function projektAendern(id: number, daten: ProjektAenderung): Promise<ProjektAusgabe> {
  return apiAnfrage(`/projekte/${id}`, { methode: 'PATCH', body: daten });
}

/** [P-01] [P-04] ersetzt die ganze Liste */
export function beteiligteSetzen(id: number, beteiligte: BeteiligungEingabe[]): Promise<ProjektAusgabe> {
  return apiAnfrage(`/projekte/${id}/beteiligte`, { methode: 'PUT', body: { beteiligte } });
}

/** [P-11] ersetzt die ganze Aufteilung */
export function provisionenSetzen(id: number, provisionen: ProvisionEingabe[]): Promise<ProjektAusgabe> {
  return apiAnfrage(`/projekte/${id}/provisionen`, { methode: 'PUT', body: { provisionen } });
}

export function projektVerlaufLaden(id: number, parameter: Parameter, signal?: AbortSignal): Promise<Seite<VerlaufAusgabe>> {
  return apiAnfrage(mitParametern(`/projekte/${id}/verlauf`, parameter), { signal });
}

/** [P-02] Projekte einer Firma mit Rolle */
export function firmaProjekteLaden(firmaId: number, signal?: AbortSignal): Promise<FirmaProjekt[]> {
  return apiAnfrage(`/firmen/${firmaId}/projekte`, { signal });
}

/** [P-07] [R-03] ähnliche aktive Werte einer Auswahlliste beim Tippen (z. B. Mitbewerber) */
export function aehnlicheAuswahlwerte(liste: string, text: string, signal?: AbortSignal): Promise<AehnlicherWert[]> {
  return apiAnfrage(mitParametern(`/auswahllisten/${liste}/aehnliche`, { text }), { signal });
}

/** [P-19] KI bewertet die Abschlusschance sofort; wahrscheinlichkeit_pct (Verkäufer) bleibt unverändert. */
export function kiBewerten(id: number): Promise<ProjektAusgabe> {
  return apiAnfrage(`/projekte/${id}/ki-bewertung`, { methode: 'POST' });
}

/** [R-03] neuen Wert anlegen (nur mit felder.verwalten); 409 auswahlwert_doppelt mit details {auswahlwert_id, code} */
export function auswahlwertAnlegen(liste: string, bezeichnung: string): Promise<Auswahlwert> {
  return apiAnfrage(`/auswahllisten/${encodeURIComponent(liste)}/werte`, { methode: 'POST', body: { bezeichnung } });
}

/** [R-03] Wert vorschlagen (jede angemeldete Person): vorhanden, angelegt oder Freigabe */
export function auswahlwertVorschlagen(liste: string, bezeichnung: string): Promise<WertVorschlagErgebnis> {
  return apiAnfrage(`/auswahllisten/${encodeURIComponent(liste)}/vorschlaege`, { methode: 'POST', body: { bezeichnung } });
}

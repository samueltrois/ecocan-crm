// Endpunkte Block K laut backend/API-VERTRAG.md (Scheiben A und B). Nur dokumentierte Pfade.
import { apiAnfrage, mitParametern } from './client';
import type {
  AehnlicheAntwort,
  AnsprechpartnerAusgabe,
  Auswahlliste,
  BeschaeftigungAusgabe,
  DokumentAusgabe,
  FirmaAenderung,
  FirmaAusgabe,
  FirmaNeu,
  FirmenwechselEingabe,
  FreigabeAusgabe,
  HeuteAnrufenEintrag,
  KonzernAusgabe,
  PersonAusgabe,
  PersonNeu,
  Seite,
  VerlaufAusgabe,
  VerlaufNeu,
} from './typen';

type Parameter = Record<string, string | number | boolean | null | undefined>;

// Auswahllisten [R-03] [T-04]
export function auswahllistenLaden(signal?: AbortSignal): Promise<Auswahlliste[]> {
  return apiAnfrage<Auswahlliste[]>('/auswahllisten?nur_aktive=true', { signal });
}

// Firmen [K-01] [K-02] [K-03] [K-08] [K-11] [K-12]
export function firmenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<FirmaAusgabe>> {
  return apiAnfrage(mitParametern('/firmen', parameter), { signal });
}

export function firmaLaden(id: number | string, signal?: AbortSignal): Promise<FirmaAusgabe> {
  return apiAnfrage(`/firmen/${id}`, { signal });
}

export function aehnlicheFirmen(name: string, signal?: AbortSignal): Promise<AehnlicheAntwort> {
  return apiAnfrage(mitParametern('/firmen/aehnliche', { name }), { signal });
}

export function firmaAnlegen(daten: FirmaNeu): Promise<FirmaAusgabe> {
  return apiAnfrage('/firmen', { methode: 'POST', body: daten });
}

export function firmaAendern(id: number, daten: FirmaAenderung & { konzern_id?: number | null }): Promise<FirmaAusgabe> {
  return apiAnfrage(`/firmen/${id}`, { methode: 'PATCH', body: daten });
}

// Firmenvorschläge und Freigaben [K-04]
export function firmaVorschlagen(daten: FirmaNeu): Promise<FreigabeAusgabe> {
  return apiAnfrage('/firmenvorschlaege', { methode: 'POST', body: daten });
}

export function freigabenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<FreigabeAusgabe>> {
  return apiAnfrage(mitParametern('/freigaben', parameter), { signal });
}

export function freigabeEntscheiden(
  id: number,
  eingabe: { entscheidung: 'freigeben' | 'ablehnen'; kommentar: string | null; aehnliche_bestaetigt: boolean },
): Promise<FreigabeAusgabe> {
  return apiAnfrage(`/freigaben/${id}/entscheiden`, { methode: 'POST', body: eingabe });
}

// Heute anrufen [K-09]
export function heuteAnrufenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<HeuteAnrufenEintrag>> {
  return apiAnfrage(mitParametern('/heute-anrufen', parameter), { signal });
}

// Ansprechpartner und Personen [K-05] [K-07]
export function ansprechpartnerLaden(firmaId: number, signal?: AbortSignal): Promise<AnsprechpartnerAusgabe[]> {
  return apiAnfrage(`/firmen/${firmaId}/ansprechpartner?ehemalige=true`, { signal });
}

export function personAnlegen(daten: PersonNeu): Promise<PersonAusgabe> {
  return apiAnfrage('/personen', { methode: 'POST', body: daten });
}

export function beschaeftigungAendern(
  id: number,
  daten: Partial<Omit<BeschaeftigungAusgabe, 'id' | 'person_id' | 'firma' | 'aktuell'>>,
): Promise<BeschaeftigungAusgabe> {
  return apiAnfrage(`/beschaeftigungen/${id}`, { methode: 'PATCH', body: daten });
}

export function firmenwechsel(personId: number, eingabe: FirmenwechselEingabe): Promise<PersonAusgabe> {
  return apiAnfrage(`/personen/${personId}/firmenwechsel`, { methode: 'POST', body: eingabe });
}

// Konzerne [K-06]
export function konzerneLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<KonzernAusgabe>> {
  return apiAnfrage(mitParametern('/konzerne', parameter), { signal });
}

export function konzernLaden(id: number | string, signal?: AbortSignal): Promise<KonzernAusgabe> {
  return apiAnfrage(`/konzerne/${id}`, { signal });
}

export function konzernFirmenLaden(
  id: number | string,
  parameter: Parameter,
  signal?: AbortSignal,
): Promise<Seite<FirmaAusgabe>> {
  return apiAnfrage(mitParametern(`/konzerne/${id}/firmen`, parameter), { signal });
}

export function konzernAnlegen(daten: { name: string; notiz: string | null }): Promise<KonzernAusgabe> {
  return apiAnfrage('/konzerne', { methode: 'POST', body: daten });
}

// Kontaktverlauf [K-10]
export function verlaufLaden(firmaId: number, parameter: Parameter, signal?: AbortSignal): Promise<Seite<VerlaufAusgabe>> {
  return apiAnfrage(mitParametern(`/firmen/${firmaId}/verlauf`, parameter), { signal });
}

export function verlaufAnlegen(daten: VerlaufNeu): Promise<VerlaufAusgabe> {
  return apiAnfrage('/verlauf', { methode: 'POST', body: daten });
}

// Dokumente [K-13]
export function dokumenteLaden(firmaId: number, parameter: Parameter, signal?: AbortSignal): Promise<Seite<DokumentAusgabe>> {
  return apiAnfrage(mitParametern('/dokumente', { ...parameter, firma_id: firmaId }), { signal });
}

export function dokumentHochladen(eingabe: {
  datei: File;
  firma_id: number;
  kategorie: string | null;
  beschreibung: string | null;
}): Promise<DokumentAusgabe> {
  const formular = new FormData();
  formular.append('datei', eingabe.datei);
  formular.append('firma_id', String(eingabe.firma_id));
  if (eingabe.kategorie) {
    formular.append('kategorie', eingabe.kategorie);
  }
  if (eingabe.beschreibung) {
    formular.append('beschreibung', eingabe.beschreibung);
  }
  return apiAnfrage('/dokumente', { methode: 'POST', body: formular });
}

export function dokumentDateiPfad(id: number): string {
  return `/dokumente/${id}/datei`;
}

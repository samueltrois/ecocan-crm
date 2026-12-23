// Endpunkte Block K laut backend/API-VERTRAG.md (Scheiben A, B und C). Nur dokumentierte Pfade.
import { apiAnfrage, mitParametern } from './client';
import type {
  AehnlicheAntwort,
  AnsprechpartnerAusgabe,
  Auswahlliste,
  BeschaeftigungAusgabe,
  DokumentAusgabe,
  EntwurfAusgabe,
  EntwurfKorrektur,
  LeadAenderung,
  LeadAusgabe,
  PersonAenderung,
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
import type { KiPositionEingabe } from './typenAngebot';

type Einzelwert = string | number | boolean | null | undefined;
type Parameter = Record<string, Einzelwert | readonly Einzelwert[]>;

// Auswahllisten [R-03] [T-04]. Auch inaktive Werte laden (Vertrag Block R, R2): gespeicherte Werte und Zusatzfelder
// zeigen ihre Bezeichnung; zur Auswahl bietet der AuswahlProvider nur aktive Werte an.
export function auswahllistenLaden(signal?: AbortSignal): Promise<Auswahlliste[]> {
  return apiAnfrage<Auswahlliste[]>('/auswahllisten?nur_aktive=false', { signal });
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

/** GET /freigaben/{id} (Block K). [A-03] liefert u. a. daten.begruendung, beantragt_von und beantragt_am. */
export function freigabeLaden(id: number, signal?: AbortSignal): Promise<FreigabeAusgabe> {
  return apiAnfrage(`/freigaben/${id}`, { signal });
}

export function freigabeEntscheiden(
  id: number,
  eingabe: {
    entscheidung: 'freigeben' | 'ablehnen';
    kommentar: string | null;
    aehnliche_bestaetigt?: boolean;
    /** [K-21] nur bei person_anlage: vorhandene Person verwenden */
    person_id?: number;
    /** [R-03] [P-07] nur bei auswahlwert_anlage: vorhandenen Wert zuordnen statt neu anlegen */
    auswahlwert_id?: number | null;
    /** [R-03] [P-07] nur beim Neuanlegen: Name korrigieren */
    bezeichnung?: string | null;
    /** [A-06] nur bei ki_angebot: korrigierte Positionsliste (optional) */
    positionen?: KiPositionEingabe[];
    /** [A-06] nur bei ki_angebot: bestätigter Lieferant für neue Artikel */
    lieferant_firma_id?: number | null;
  },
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

export function personenSuchen(parameter: Parameter, signal?: AbortSignal): Promise<Seite<PersonAusgabe>> {
  return apiAnfrage(mitParametern('/personen', parameter), { signal });
}

export function personLaden(id: number | string, signal?: AbortSignal): Promise<PersonAusgabe> {
  return apiAnfrage(`/personen/${id}`, { signal });
}

export function personAendern(id: number, daten: PersonAenderung): Promise<PersonAusgabe> {
  return apiAnfrage(`/personen/${id}`, { methode: 'PATCH', body: daten });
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

/** [A-07] GET /dokumente?angebot_id= (Ergänzung Block A, Scheibe B) */
export function angebotDokumenteLaden(angebotId: number, signal?: AbortSignal): Promise<Seite<DokumentAusgabe>> {
  return apiAnfrage(mitParametern('/dokumente', { angebot_id: angebotId, pro_seite: 100 }), { signal });
}

export function dokumentHochladen(eingabe: {
  datei: File;
  /** [K-13] mit Firma, [P-13] oder nur mit Projekt */
  firma_id?: number | null;
  projekt_id?: number | null;
  /** [P-18] zusätzlich zu Firma oder Projekt */
  reklamation_id?: number | null;
  /** [A-07] Dokument am Angebot (z. B. angebot_pdf); die Firma ist dann die des Angebots */
  angebot_id?: number | null;
  /** [B-01] Dokument zur Bestellung (Recht bestellung.bearbeiten) */
  bestellung_id?: number | null;
  kategorie: string | null;
  beschreibung: string | null;
}): Promise<DokumentAusgabe> {
  const formular = new FormData();
  formular.append('datei', eingabe.datei);
  if (eingabe.firma_id) {
    formular.append('firma_id', String(eingabe.firma_id));
  }
  if (eingabe.projekt_id) {
    formular.append('projekt_id', String(eingabe.projekt_id));
  }
  if (eingabe.reklamation_id) {
    formular.append('reklamation_id', String(eingabe.reklamation_id));
  }
  if (eingabe.angebot_id) {
    formular.append('angebot_id', String(eingabe.angebot_id));
  }
  if (eingabe.bestellung_id) {
    formular.append('bestellung_id', String(eingabe.bestellung_id));
  }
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

// Sprachnotiz und Entwürfe [K-21] [T-08]: gespeichert wird erst nach /bestaetigen.
export function sprachnotizSenden(eingabe: {
  text?: string;
  audio?: { blob: Blob; dateiname: string };
  firma_id?: number | null;
}): Promise<EntwurfAusgabe> {
  const formular = new FormData();
  if (eingabe.text) {
    formular.append('text', eingabe.text);
  }
  if (eingabe.audio) {
    formular.append('audio', eingabe.audio.blob, eingabe.audio.dateiname);
  }
  if (eingabe.firma_id) {
    formular.append('firma_id', String(eingabe.firma_id));
  }
  return apiAnfrage('/sprachnotizen', { methode: 'POST', body: formular });
}

export function entwurfLaden(id: number, signal?: AbortSignal): Promise<EntwurfAusgabe> {
  return apiAnfrage(`/entwuerfe/${id}`, { signal });
}

export function entwurfKorrigieren(id: number, korrektur: EntwurfKorrektur): Promise<EntwurfAusgabe> {
  return apiAnfrage(`/entwuerfe/${id}`, { methode: 'PATCH', body: korrektur });
}

export function entwurfBestaetigen(id: number): Promise<EntwurfAusgabe> {
  return apiAnfrage(`/entwuerfe/${id}/bestaetigen`, { methode: 'POST' });
}

export function entwurfVerwerfen(id: number): Promise<EntwurfAusgabe> {
  return apiAnfrage(`/entwuerfe/${id}/verwerfen`, { methode: 'POST' });
}

// Leads [K-12] [K-21]
export function leadsLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<LeadAusgabe>> {
  return apiAnfrage(mitParametern('/leads', parameter), { signal });
}

export function leadLaden(id: number | string, signal?: AbortSignal): Promise<LeadAusgabe> {
  return apiAnfrage(`/leads/${id}`, { signal });
}

export function leadAendern(id: number, daten: LeadAenderung): Promise<LeadAusgabe> {
  return apiAnfrage(`/leads/${id}`, { methode: 'PATCH', body: daten });
}

// Endpunkte Block P, Scheibe B laut backend/API-VERTRAG.md. Nur dokumentierte Pfade.
// [P-08] [P-09] [P-10] [P-11] [P-12] [P-13] [P-14] [R-02]; Scheibe C: [P-15] Löschen und Kalenderabgleich
import { apiAnfrage, mitParametern } from './client';
import type {
  Aufgabe,
  AufgabeAenderung,
  AufgabeNeu,
  Ausschreibung,
  AusschreibungAenderung,
  AusschreibungNeu,
  DokumentAusgabe,
  Einstellung,
  Foerderung,
  FoerderungAenderung,
  FoerderungNeu,
  KalenderAbgleich,
  Referenzliste,
  Reklamation,
  ReklamationAenderung,
  ReklamationNeu,
  Nachkalkulation,
  PipelineAmpel,
  Rechnung,
  RechnungAenderung,
  RechnungNeu,
  Seite,
  WiedervorlageEintrag,
} from './typen';

type Einzelwert = string | number | boolean | null | undefined;
type Parameter = Record<string, Einzelwert | readonly Einzelwert[]>;

// Wiedervorlagen [P-08]
export function wiedervorlagenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<WiedervorlageEintrag>> {
  return apiAnfrage(mitParametern('/wiedervorlagen', parameter), { signal });
}

// Pipeline-Ampel [P-09]
export function pipelineAmpelLaden(parameter: Parameter, signal?: AbortSignal): Promise<PipelineAmpel> {
  return apiAnfrage(mitParametern('/auswertungen/pipeline-ampel', parameter), { signal });
}

// Einstellungen [P-08] [P-09]
export function einstellungenLaden(signal?: AbortSignal): Promise<Einstellung[]> {
  return apiAnfrage('/einstellungen', { signal });
}

export function einstellungAendern(schluessel: string, wert: unknown): Promise<Einstellung> {
  return apiAnfrage(`/einstellungen/${encodeURIComponent(schluessel)}`, { methode: 'PATCH', body: { wert } });
}

// Rechnungen und Nachkalkulation [P-10] [P-11]
export function rechnungenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<Rechnung>> {
  return apiAnfrage(mitParametern('/rechnungen', parameter), { signal });
}

export function rechnungAnlegen(daten: RechnungNeu): Promise<Rechnung> {
  return apiAnfrage('/rechnungen', { methode: 'POST', body: daten });
}

export function rechnungAendern(id: number, daten: RechnungAenderung): Promise<Rechnung> {
  return apiAnfrage(`/rechnungen/${id}`, { methode: 'PATCH', body: daten });
}

export function rechnungLoeschen(id: number): Promise<void> {
  return apiAnfrage(`/rechnungen/${id}`, { methode: 'DELETE' });
}

export function nachkalkulationLaden(projektId: number, signal?: AbortSignal): Promise<Nachkalkulation> {
  return apiAnfrage(`/projekte/${projektId}/nachkalkulation`, { signal });
}

// Ausschreibungen [P-12]
export function ausschreibungenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<Ausschreibung>> {
  return apiAnfrage(mitParametern('/ausschreibungen', parameter), { signal });
}

export function ausschreibungAnlegen(daten: AusschreibungNeu): Promise<Ausschreibung> {
  return apiAnfrage('/ausschreibungen', { methode: 'POST', body: daten });
}

export function ausschreibungAendern(id: number, daten: AusschreibungAenderung): Promise<Ausschreibung> {
  return apiAnfrage(`/ausschreibungen/${id}`, { methode: 'PATCH', body: daten });
}

/** [P-12] für Fehleingaben (Scheibe C); das Protokoll behält die Ausschreibung */
export function ausschreibungLoeschen(id: number): Promise<void> {
  return apiAnfrage(`/ausschreibungen/${id}`, { methode: 'DELETE' });
}

// Aufgaben und Termine [P-14]
export function aufgabenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<Aufgabe>> {
  return apiAnfrage(mitParametern('/aufgaben', parameter), { signal });
}

export function aufgabeAnlegen(daten: AufgabeNeu): Promise<Aufgabe> {
  return apiAnfrage('/aufgaben', { methode: 'POST', body: daten });
}

export function aufgabeAendern(id: number, daten: AufgabeAenderung): Promise<Aufgabe> {
  return apiAnfrage(`/aufgaben/${id}`, { methode: 'PATCH', body: daten });
}

export function aufgabeErledigen(id: number): Promise<Aufgabe> {
  return apiAnfrage(`/aufgaben/${id}/erledigt`, { methode: 'POST' });
}

/** [P-15] löscht die Aufgabe und danach den Outlook-Eintrag (Scheibe C) */
export function aufgabeLoeschen(id: number): Promise<void> {
  return apiAnfrage(`/aufgaben/${id}`, { methode: 'DELETE' });
}

/** [P-15] Kalenderabgleich sofort für das eigene Konto */
export function kalenderAbgleichen(): Promise<KalenderAbgleich> {
  return apiAnfrage('/integrationen/outlook/kalender/abgleichen', { methode: 'POST' });
}

// Projektdokumente [P-13]
/** [B-01] Dokumente einer Bestellung (GET /dokumente?bestellung_id=) */
export function bestellungDokumenteLaden(bestellungId: number, parameter: Parameter, signal?: AbortSignal): Promise<Seite<DokumentAusgabe>> {
  return apiAnfrage(mitParametern('/dokumente', { ...parameter, bestellung_id: bestellungId }), { signal });
}

/** [P-18] Dokumente einer Reklamation */
export function reklamationDokumenteLaden(reklamationId: number, parameter: Parameter, signal?: AbortSignal): Promise<Seite<DokumentAusgabe>> {
  return apiAnfrage(mitParametern('/dokumente', { ...parameter, reklamation_id: reklamationId }), { signal });
}

export function projektDokumenteLaden(projektId: number, parameter: Parameter, signal?: AbortSignal): Promise<Seite<DokumentAusgabe>> {
  return apiAnfrage(mitParametern('/dokumente', { ...parameter, projekt_id: projektId }), { signal });
}

// Referenzliste [P-16] (Datei-Download über apiAdresse('/referenzliste?format=pdf|xlsx'))
export function referenzlisteLaden(signal?: AbortSignal): Promise<Referenzliste> {
  return apiAnfrage(mitParametern('/referenzliste', { format: 'json' }), { signal });
}

// Förderungen [P-17]
export function foerderungenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<Foerderung>> {
  return apiAnfrage(mitParametern('/foerderungen', parameter), { signal });
}

export function foerderungAnlegen(daten: FoerderungNeu): Promise<Foerderung> {
  return apiAnfrage('/foerderungen', { methode: 'POST', body: daten });
}

export function foerderungAendern(id: number, daten: FoerderungAenderung): Promise<Foerderung> {
  return apiAnfrage(`/foerderungen/${id}`, { methode: 'PATCH', body: daten });
}

// Reklamationen und Garantiefälle [P-18]
export function reklamationenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<Reklamation>> {
  return apiAnfrage(mitParametern('/reklamationen', parameter), { signal });
}

export function reklamationAnlegen(daten: ReklamationNeu): Promise<Reklamation> {
  return apiAnfrage('/reklamationen', { methode: 'POST', body: daten });
}

export function reklamationAendern(id: number, daten: ReklamationAenderung): Promise<Reklamation> {
  return apiAnfrage(`/reklamationen/${id}`, { methode: 'PATCH', body: daten });
}

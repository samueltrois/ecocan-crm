// Endpunkte Block K, Prio 2 laut backend/API-VERTRAG.md [K-14] bis [K-20] und Lücken aus dem Frontend.
import { apiAnfrage, mitParametern } from './client';
import type {
  AbgleichErgebnis,
  AnrufAusgabe,
  Benachrichtigung,
  BenutzerAuswahl,
  EmailAusgabe,
  ErkennenAntwort,
  FreigabeAusgabe,
  KarteAntwort,
  KartenEinstellungen,
  LeadUmwandlung,
  MailingAusgabe,
  MailingNeu,
  MailingVorschau,
  OutlookStatus,
  RechercheAntwort,
  Seite,
  Textvorlage,
  TextvorlageNeu,
  TourAusgabe,
  TourNeu,
  TourVorschlag,
  GeoPunkt,
  UidPruefung,
  UmwandlungAntwort,
  VerlaufAusgabe,
  VerlaufZusammenfassung,
  WaehlenAntwort,
} from './typen';

type Einzelwert = string | number | boolean | null | undefined;
type Parameter = Record<string, Einzelwert | readonly Einzelwert[]>;

// Lücken aus dem Frontend [K-09] [R-02] [K-04]
export function benutzerAuswahlLaden(alle = false, signal?: AbortSignal): Promise<BenutzerAuswahl[]> {
  return apiAnfrage(mitParametern('/benutzer/auswahl', { alle }), { signal });
}

export function benachrichtigungenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<Benachrichtigung>> {
  return apiAnfrage(mitParametern('/benachrichtigungen', parameter), { signal });
}

export function benachrichtigungenAnzahl(signal?: AbortSignal): Promise<{ ungelesen: number }> {
  return apiAnfrage('/benachrichtigungen/anzahl', { signal });
}

export function benachrichtigungGelesen(id: number, ungelesen = false): Promise<Benachrichtigung> {
  return apiAnfrage(mitParametern(`/benachrichtigungen/${id}/gelesen`, { ungelesen }), { methode: 'POST' });
}

export function alleBenachrichtigungenGelesen(): Promise<{ markiert: number }> {
  return apiAnfrage('/benachrichtigungen/alle-gelesen', { methode: 'POST' });
}

export function meineFreigabenLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<FreigabeAusgabe>> {
  return apiAnfrage(mitParametern('/freigaben', { ...parameter, meine: true }), { signal });
}

// [K-15]
export function verlaufZusammenfassen(id: number): Promise<VerlaufZusammenfassung> {
  return apiAnfrage(`/verlauf/${id}/zusammenfassen`, { methode: 'POST' });
}

// [K-14]
export function emailsLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<EmailAusgabe>> {
  return apiAnfrage(mitParametern('/emails', parameter), { signal });
}

export function emailLaden(id: number, signal?: AbortSignal): Promise<EmailAusgabe> {
  return apiAnfrage(`/emails/${id}`, { signal });
}

export function outlookStatusLaden(signal?: AbortSignal): Promise<OutlookStatus> {
  return apiAnfrage('/integrationen/outlook', { signal });
}

export function outlookVerbinden(): Promise<OutlookStatus> {
  return apiAnfrage('/integrationen/outlook/verbinden', { methode: 'POST' });
}

export function outlookTrennen(): Promise<void> {
  return apiAnfrage('/integrationen/outlook/verbinden', { methode: 'DELETE' });
}

export function outlookAbgleichen(): Promise<AbgleichErgebnis> {
  return apiAnfrage('/integrationen/outlook/abgleichen', { methode: 'POST' });
}

// [K-16]
export function firmaRecherchieren(eingabe: { name?: string; website?: string }): Promise<RechercheAntwort> {
  return apiAnfrage('/firmen/recherche', { methode: 'POST', body: eingabe });
}

export function uidPruefen(uid: string, signal?: AbortSignal): Promise<UidPruefung> {
  return apiAnfrage(`/uid/${encodeURIComponent(uid)}/pruefung`, { signal });
}

// [K-17]
export function telefonErkennen(nummer: string, signal?: AbortSignal): Promise<ErkennenAntwort> {
  return apiAnfrage(mitParametern('/telefon/erkennen', { nummer }), { signal });
}

export function telefonWaehlen(eingabe: { nummer: string; firma_id?: number; person_id?: number }): Promise<WaehlenAntwort> {
  return apiAnfrage('/telefon/waehlen', { methode: 'POST', body: eingabe });
}

export function testanruf(rufnummer: string): Promise<AnrufAusgabe> {
  return apiAnfrage('/telefon/testanruf', { methode: 'POST', body: { rufnummer } });
}

export function anrufeLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<AnrufAusgabe>> {
  return apiAnfrage(mitParametern('/anrufe', parameter), { signal });
}

export function anrufLaden(id: number, signal?: AbortSignal): Promise<AnrufAusgabe> {
  return apiAnfrage(`/anrufe/${id}`, { signal });
}

export function anrufNotiz(
  id: number,
  eingabe: { text: string; betreff?: string | null; firma_id?: number | null; person_id?: number | null },
): Promise<VerlaufAusgabe> {
  return apiAnfrage(`/anrufe/${id}/notiz`, { methode: 'POST', body: eingabe });
}

// [K-18]
export function karteEinstellungenLaden(signal?: AbortSignal): Promise<KartenEinstellungen> {
  return apiAnfrage('/karte/einstellungen', { signal });
}

export function karteFirmenLaden(parameter: Parameter, signal?: AbortSignal): Promise<KarteAntwort> {
  return apiAnfrage(mitParametern('/karte/firmen', parameter), { signal });
}

export function geokodieren(firmaIds?: number[]): Promise<{ ergaenzt: number; nicht_gefunden: number[] }> {
  return apiAnfrage('/karte/geokodieren', { methode: 'POST', body: firmaIds ? { firma_ids: firmaIds } : {} });
}

export function tourVorschlagen(eingabe: { firma_ids: number[]; start: GeoPunkt | null; rueckkehr: boolean }): Promise<TourVorschlag> {
  return apiAnfrage('/touren/vorschlag', { methode: 'POST', body: eingabe });
}

export function tourenLaden(parameter: Parameter, signal?: AbortSignal): Promise<TourAusgabe[]> {
  return apiAnfrage(mitParametern('/touren', parameter), { signal });
}

export function tourLaden(id: number, signal?: AbortSignal): Promise<TourAusgabe> {
  return apiAnfrage(`/touren/${id}`, { signal });
}

export function tourSpeichern(eingabe: TourNeu): Promise<TourAusgabe> {
  return apiAnfrage('/touren', { methode: 'POST', body: eingabe });
}

export function tourLoeschen(id: number): Promise<void> {
  return apiAnfrage(`/touren/${id}`, { methode: 'DELETE' });
}

// [K-19]
export function mailingsLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<MailingAusgabe>> {
  return apiAnfrage(mitParametern('/mailings', parameter), { signal });
}

export function mailingLaden(id: number | string, signal?: AbortSignal): Promise<MailingAusgabe> {
  return apiAnfrage(`/mailings/${id}`, { signal });
}

export function mailingAnlegen(daten: MailingNeu): Promise<MailingAusgabe> {
  return apiAnfrage('/mailings', { methode: 'POST', body: daten });
}

export function mailingAendern(id: number, daten: Partial<Omit<MailingNeu, 'textvorlage_id'>>): Promise<MailingAusgabe> {
  return apiAnfrage(`/mailings/${id}`, { methode: 'PATCH', body: daten });
}

export function mailingAbbrechen(id: number): Promise<MailingAusgabe> {
  return apiAnfrage(`/mailings/${id}/abbrechen`, { methode: 'POST' });
}

export function mailingVorschau(id: number, signal?: AbortSignal): Promise<MailingVorschau> {
  return apiAnfrage(`/mailings/${id}/empfaenger-vorschau`, { signal });
}

export function mailingSenden(id: number): Promise<MailingAusgabe> {
  return apiAnfrage(`/mailings/${id}/senden`, { methode: 'POST' });
}

export function platzhalterLaden(signal?: AbortSignal): Promise<Record<string, string>> {
  return apiAnfrage('/mailings/platzhalter', { signal });
}

/** GET /textvorlagen?art=&aktiv= ([A-07]: lesen mit angebot.bearbeiten, mailing.versenden oder textvorlagen.verwalten) */
export function textvorlagenLaden(art: string | undefined, signal?: AbortSignal, aktiv?: boolean): Promise<Textvorlage[]> {
  return apiAnfrage(mitParametern('/textvorlagen', { art, aktiv }), { signal });
}

/** [A-07] POST /textvorlagen – Recht textvorlagen.verwalten (geändert in Block A); 422 platzhalter_unbekannt */
export function textvorlageAnlegen(daten: TextvorlageNeu): Promise<Textvorlage> {
  return apiAnfrage('/textvorlagen', { methode: 'POST', body: daten });
}

/** [A-07] PATCH /textvorlagen/{id} – Recht textvorlagen.verwalten. Kein DELETE: Ausmustern über aktiv=false. */
export function textvorlageAendern(id: number, daten: Partial<TextvorlageNeu>): Promise<Textvorlage> {
  return apiAnfrage(`/textvorlagen/${id}`, { methode: 'PATCH', body: daten });
}

/** [A-07] Platzhalter je Verwendung mit Beispielwerten: {name: beispiel} */
export function textvorlagenPlatzhalter(verwendung: 'angebot' | 'mailing', signal?: AbortSignal): Promise<Record<string, string>> {
  return apiAnfrage(mitParametern('/textvorlagen/platzhalter', { verwendung }), { signal });
}

// [K-20]
export function leadUmwandeln(id: number, eingabe: LeadUmwandlung): Promise<UmwandlungAntwort> {
  return apiAnfrage(`/leads/${id}/umwandeln`, { methode: 'POST', body: eingabe });
}

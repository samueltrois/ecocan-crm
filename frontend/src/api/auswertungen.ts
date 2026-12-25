// Block W (backend/API-VERTRAG.md „# Block W“, W0–W8; architektur.md §15) [W-01] [W-02] [W-03] [W-04] [W-05] [K-06] [R-02]
// Auswertungen, Soll-Werte, Teams, Forecast, Pipeline, Lead-Quellen, Verlustgründe, Monatsberichte.
// [R-02] Die EK-/Margenschlüssel (EK_SCHLUESSEL) fehlen ohne preise.ek_sehen ganz; deshalb sind sie hier optional.
import { apiAnfrage, apiDatei, mitParametern, type ApiDatei } from './client';
import type { AmpelZeile, BenutzerKurz, Seite, Wert } from './typen';

type Parameter = Record<string, string | number | boolean | null | undefined>;

/** Kopf jeder Auswertungsantwort (W0). */
export interface AuswertungKopf {
  ist_basis: 'auftragseingang' | 'rechnung';
  nur_sichtbare_firmen: boolean;
  ek_sichtbar: boolean;
  nur_eigene: boolean;
  stichtag: string;
}

export interface Zeitraum {
  von: string;
  bis: string;
}

export interface TeamKurz {
  id: number;
  name: string;
}

// ---------- W1 Teams ----------
export interface Team {
  id: number;
  name: string;
  mitglieder: BenutzerKurz[];
}

export function teamsLaden(signal?: AbortSignal): Promise<Team[]> {
  return apiAnfrage('/teams', { signal });
}

export function teamAnlegen(name: string): Promise<Team> {
  return apiAnfrage('/teams', { methode: 'POST', body: { name } });
}

export function teamAendern(id: number, name: string): Promise<Team> {
  return apiAnfrage(`/teams/${id}`, { methode: 'PATCH', body: { name } });
}

export function teamLoeschen(id: number): Promise<void> {
  return apiAnfrage(`/teams/${id}`, { methode: 'DELETE' });
}

// ---------- W2 Soll-Werte ----------
export type SollEbene = 'gesamt' | 'team' | 'verkaeufer';

export interface SollMonat {
  monat: string;
  betrag: number | null;
}

export interface SollZeile {
  gj: number;
  ebene: SollEbene;
  benutzer: BenutzerKurz | null;
  team: TeamKurz | null;
  monate: SollMonat[];
  summe: number;
}

export interface SollUebersicht {
  gj: number;
  zeilen: SollZeile[];
  summe_verkaeufer: number;
  summe_teams: number;
}

export interface SollSetzen {
  gj: number;
  benutzer_id: number | null;
  team_id: number | null;
  monate: SollMonat[];
}

export function sollWerteLaden(parameter: { gj?: number; ebene?: SollEbene }, signal?: AbortSignal): Promise<SollUebersicht> {
  return apiAnfrage(mitParametern('/soll-werte', parameter), { signal });
}

export function sollWerteSetzen(daten: SollSetzen): Promise<SollZeile> {
  return apiAnfrage('/soll-werte', { methode: 'PUT', body: daten });
}

// ---------- W3 Ist-Soll ----------
export interface IstSollSumme {
  soll: number | null;
  soll_bis_stichtag: number | null;
  ist: number;
  auftragseingang: number;
  umsatz_rechnung: number;
  vorjahr_ist: number;
  vorjahr_auftragseingang: number;
  vorjahr_umsatz_rechnung: number;
  erreichung_pct: number | null;
  veraenderung_pct: number | null;
}

export interface IstSollMonat {
  monat: string;
  abgeschlossen: boolean;
  soll: number | null;
  ist: number;
  auftragseingang: number;
  umsatz_rechnung: number;
  vorjahr_ist: number;
  vorjahr_auftragseingang: number;
  vorjahr_umsatz_rechnung: number;
  erreichung_pct: number | null;
}

export interface IstSollZeile {
  benutzer?: BenutzerKurz;
  team?: TeamKurz;
  summe: IstSollSumme;
}

export interface IstSoll extends AuswertungKopf {
  gj: number;
  vorjahr: number;
  vergleich: 'zeitraum' | 'ganzes_jahr';
  zeitraum: Zeitraum;
  vorjahr_zeitraum: Zeitraum;
  ebene: SollEbene;
  benutzer: BenutzerKurz | null;
  team: TeamKurz | null;
  summe: IstSollSumme;
  monate: IstSollMonat[] | null;
  zeilen: IstSollZeile[] | null;
}

export interface IstSollParameter extends Parameter {
  gj?: number;
  ebene?: SollEbene;
  benutzer_id?: number;
  team_id?: number;
  vergleich?: 'zeitraum' | 'ganzes_jahr';
}

export function istSollLaden(parameter: IstSollParameter, signal?: AbortSignal): Promise<IstSoll> {
  return apiAnfrage(mitParametern('/auswertungen/ist-soll', parameter), { signal });
}

// ---------- W4 Umsatz und Marge ----------
export type UmsatzGruppe = 'verkaeufer' | 'team' | 'kunde' | 'konzern' | 'lieferant' | 'monat';

/** Werte einer Zeile; die EK-Schlüssel nur mit preise.ek_sehen. */
export interface UmsatzWerte {
  ist: number;
  auftragseingang: number;
  anzahl_bestellungen: number;
  umsatz_rechnung: number;
  anzahl_rechnungen: number;
  ek_bestellung?: number;
  marge_bestellung_eur?: number;
  marge_bestellung_pct?: number | null;
  anzahl_ohne_ek?: number;
  ek_rechnung?: number;
  marge_rechnung_eur?: number;
  marge_rechnung_pct?: number | null;
  /** §15.14: Kundenrechnungen ohne Lieferantenrechnung im Zeitraum; fehlt in alten Berichten (alte Berechnung) */
  marge_rechnung_anzahl_ohne_ek?: number;
  /** §15.14: Lieferantenrechnungen ohne Kundenrechnung im Zeitraum; fehlt in alten Berichten (alte Berechnung) */
  marge_rechnung_anzahl_ohne_umsatz?: number;
}

/** Die neun EK-Schlüssel (auswertung_dienst.EK_SCHLUESSEL). */
export const EK_SCHLUESSEL = [
  'ek_bestellung',
  'marge_bestellung_eur',
  'marge_bestellung_pct',
  'anzahl_ohne_ek',
  'ek_rechnung',
  'marge_rechnung_eur',
  'marge_rechnung_pct',
  'marge_rechnung_anzahl_ohne_ek',
  'marge_rechnung_anzahl_ohne_umsatz',
] as const;

export interface UmsatzZeile extends UmsatzWerte {
  art: string;
  verkaeufer?: BenutzerKurz;
  team?: TeamKurz;
  kunde?: { id: number; name: string };
  konzern?: { id: number; name: string };
  lieferant?: { id: number; name: string; sichtbar: boolean };
  monat?: string;
}

export interface UmsatzMarge extends AuswertungKopf, Seite<UmsatzZeile> {
  gruppe: UmsatzGruppe;
  zeitraum: Zeitraum;
  summe: UmsatzWerte;
}

export interface UmsatzParameter extends Parameter {
  gruppe?: UmsatzGruppe;
  gj?: number;
  von?: string;
  bis?: string;
  benutzer_id?: number;
  team_id?: number;
  kunde_id?: number;
  konzern_id?: number;
  lieferant_id?: number;
  sortierung?: string;
  seite?: number;
  pro_seite?: number;
}

export function umsatzMargeLaden(parameter: UmsatzParameter, signal?: AbortSignal): Promise<UmsatzMarge> {
  return apiAnfrage(mitParametern('/auswertungen/umsatz-marge', parameter), { signal });
}

// ---------- W5 Forecast und Pipeline ----------
export type ForecastGruppe = 'monat' | 'verkaeufer' | 'team' | 'gesamt';
export type ForecastUmfang = 'pipeline' | 'offen';

export interface PlanWerte {
  anzahl: number;
  budget: number;
  gewichteter_umsatz: number;
  /** Planwerte des Verkäufers, keine EK-Werte (Frage 41): auch ohne preise.ek_sehen sichtbar */
  erwartete_marge?: number;
  erwartete_marge_gewichtet?: number;
}

export interface ForecastZeile extends PlanWerte {
  art: string;
  monat?: string;
  verkaeufer?: BenutzerKurz;
  team?: TeamKurz;
}

export interface Forecast extends AuswertungKopf {
  gruppe: ForecastGruppe;
  umfang: ForecastUmfang;
  von: string | null;
  bis: string | null;
  summe: PlanWerte;
  zeilen: ForecastZeile[];
}

export interface ForecastParameter extends Parameter {
  gruppe?: ForecastGruppe;
  von?: string;
  bis?: string;
  umfang?: ForecastUmfang;
  benutzer_id?: number;
  team_id?: number;
}

export function forecastLaden(parameter: ForecastParameter, signal?: AbortSignal): Promise<Forecast> {
  return apiAnfrage(mitParametern('/auswertungen/forecast', parameter), { signal });
}

export interface PipelinePhase extends PlanWerte {
  phase: Wert;
  ist_pipeline: boolean;
  anzahl_ueberfaellig: number;
}

export interface PipelineSumme extends PlanWerte {
  anzahl_ueberfaellig: number;
}

export interface Pipeline extends AuswertungKopf {
  phasen: PipelinePhase[];
  summe_pipeline: PipelineSumme;
  summe_offen: PipelineSumme;
}

export function pipelineLaden(parameter: { benutzer_id?: number; team_id?: number }, signal?: AbortSignal): Promise<Pipeline> {
  return apiAnfrage(mitParametern('/auswertungen/pipeline', parameter), { signal });
}

// ---------- W6 Lead-Quellen ----------
export interface LeadQuellenWerte {
  leads: number;
  leads_umgewandelt: number;
  leads_verworfen: number;
  leads_offen: number;
  firmen_neu: number;
  projekte_neu: number;
  projekte_gewonnen: number;
  projekte_verloren: number;
  projekte_offen: number;
  gewinnquote_pct: number | null;
  ist: number;
  auftragseingang: number;
  umsatz_rechnung: number;
}

export interface LeadQuelleZeile extends LeadQuellenWerte {
  art: string;
  quelle?: Wert & { aktiv: boolean };
}

export interface LeadQuellen extends AuswertungKopf {
  zeitraum: Zeitraum;
  zeilen: LeadQuelleZeile[];
  summe: LeadQuellenWerte;
}

export interface ZeitraumParameter extends Parameter {
  gj?: number;
  von?: string;
  bis?: string;
}

export function leadQuellenLaden(parameter: ZeitraumParameter, signal?: AbortSignal): Promise<LeadQuellen> {
  return apiAnfrage(mitParametern('/auswertungen/lead-quellen', parameter), { signal });
}

// ---------- W7 Verlustgründe ----------
export interface VerlustWerte {
  anzahl: number;
  budget: number;
  vergabepreis_summe: number;
  anzahl_mit_vergabepreis: number;
}

export interface VerlustGrundZeile extends VerlustWerte {
  art: string;
  grund?: Wert;
  anteil_pct?: number | null;
}

export interface VerlustMitbewerberZeile extends VerlustWerte {
  art: string;
  mitbewerber?: Wert;
}

export interface Verlustgruende extends AuswertungKopf {
  zeitraum: Zeitraum;
  summe: VerlustWerte;
  je_grund: VerlustGrundZeile[];
  je_mitbewerber: VerlustMitbewerberZeile[];
}

export function verlustgruendeLaden(parameter: ZeitraumParameter & { benutzer_id?: number }, signal?: AbortSignal): Promise<Verlustgruende> {
  return apiAnfrage(mitParametern('/auswertungen/verlustgruende', parameter), { signal });
}

// ---------- Export (W0, Teil 2) ----------
export type ExportArt = 'ist-soll' | 'umsatz-marge' | 'forecast' | 'lead-quellen' | 'verlustgruende';

/** Gleiche Filter wie die Anzeige, dazu format=csv|xlsx; ohne Blättern (der Server liefert alle Zeilen). */
export function auswertungExportieren(art: ExportArt, parameter: Parameter, format: 'csv' | 'xlsx'): Promise<ApiDatei> {
  const ohneBlaettern: Parameter = { ...parameter, seite: undefined, pro_seite: undefined, format };
  return apiDatei(mitParametern(`/auswertungen/${art}`, ohneBlaettern));
}

// ---------- W8 Monatsbericht ----------
export interface BerichtKurz {
  id: number;
  monat: string;
  zeitraum: Zeitraum;
  erstellt_am: string;
  erstellt_von: BenutzerKurz | null;
  versendet_am: string | null;
  anzahl_versendet: number;
  anzahl_ausgelassen: number;
  anzahl_fehler: number;
  ki_status: 'ok' | 'fehler' | 'aus';
  /** KI-Adapter beim Erstellen (§15.13): `test`, `ollama`, `anthropic`; null = unbekannt oder abgeschaltet. Kann fehlen, bis das Backend ihn liefert. */
  ki_adapter: string | null;
}

export interface BerichtEmpfaenger {
  benutzer: BenutzerKurz;
  status: 'versendet' | 'fehler' | 'ausgelassen';
  grund: string | null;
  zeitpunkt: string | null;
}

export interface BerichtInhalt {
  version: number;
  monat: string;
  gj: number;
  stichtag: string;
  ist_basis: 'auftragseingang' | 'rechnung';
  ist_soll?: {
    monat?: Partial<IstSollMonat> | null;
    gj_kumuliert?: Partial<IstSollSumme> | null;
    je_verkaeufer?: IstSollZeile[];
    je_team?: IstSollZeile[];
  };
  umsatz_marge?: {
    gesamt_monat?: UmsatzWerte;
    gesamt_gj?: UmsatzWerte;
    top_kunden?: UmsatzZeile[];
    top_konzerne?: UmsatzZeile[];
    je_verkaeufer?: UmsatzZeile[];
  };
  forecast?: { naechste_monate?: ForecastZeile[]; je_verkaeufer?: ForecastZeile[] };
  pipeline?: { phasen?: PipelinePhase[]; summe_pipeline?: PipelineSumme; ampel?: AmpelZeile[] };
  lead_quellen?: LeadQuelleZeile[];
  verlust?: Partial<Verlustgruende>;
}

export interface Bericht extends BerichtKurz {
  ist_basis: 'auftragseingang' | 'rechnung';
  ek_sichtbar: boolean;
  inhalt: BerichtInhalt;
  ki_hinweise: { text: string }[];
  empfaenger: BerichtEmpfaenger[];
}

export function berichteLaden(parameter: { seite?: number; pro_seite?: number }, signal?: AbortSignal): Promise<Seite<BerichtKurz>> {
  return apiAnfrage(mitParametern('/berichte', parameter), { signal });
}

export function berichtLaden(id: number | string, signal?: AbortSignal): Promise<Bericht> {
  return apiAnfrage(`/berichte/${id}`, { signal });
}

export function monatsberichtErstellen(daten: { monat?: string; neu_berechnen: boolean; versenden: boolean }): Promise<Bericht> {
  return apiAnfrage('/berichte/monatsbericht', { methode: 'POST', body: daten });
}

export function berichtVersenden(id: number): Promise<Bericht> {
  return apiAnfrage(`/berichte/${id}/versenden`, { methode: 'POST' });
}

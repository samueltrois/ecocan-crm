// Endpunkte Block A, Scheibe A laut backend/API-VERTRAG.md. Nur dokumentierte Pfade.
// [A-01] [A-02] [A-03] [A-04] [A-05] [R-02]
import { apiAnfrage, apiDatei, mitParametern, type ApiDatei } from './client';
import type { FreigabeAusgabe, Seite } from './typen';
import type {
  AehnlichePosition,
  Angebot,
  AngebotAenderung,
  AngebotKurz,
  AngebotNeu,
  AnnahmeEingabe,
  AnnahmeSeite,
  Artikel,
  DuplizierenEingabe,
  Exportprofil,
  ExportprofilEingabe,
  ExportQuelle,
  FaktorEintrag,
  PositionEingabe,
  Produktgruppe,
  ProjektFaktor,
  VersandEingabe,
  VersandVorschau,
} from './typenAngebot';

type Einzelwert = string | number | boolean | null | undefined;
type Parameter = Record<string, Einzelwert | readonly Einzelwert[]>;

export function angeboteLaden(parameter: Parameter, signal?: AbortSignal): Promise<Seite<AngebotKurz>> {
  return apiAnfrage(mitParametern('/angebote', parameter), { signal });
}

export function angebotLaden(id: number | string, signal?: AbortSignal): Promise<Angebot> {
  return apiAnfrage(`/angebote/${id}`, { signal });
}

/** [A-01] Die Nummer vergibt der Server (A-JJJJ-NNN); nie ein Feld `nummer` senden. */
export function angebotAnlegen(daten: AngebotNeu): Promise<Angebot> {
  return apiAnfrage('/angebote', { methode: 'POST', body: daten });
}

export function angebotAendern(id: number, daten: AngebotAenderung): Promise<Angebot> {
  return apiAnfrage(`/angebote/${id}`, { methode: 'PATCH', body: daten });
}

/**
 * [A-02] Ersetzt die ganze Positionsliste. Vertragslücke: Der Vertrag nennt die Form des Bodys nicht;
 * wie bei PUT …/beteiligte und …/provisionen wird die Liste eingepackt: {"positionen": [...]}.
 */
export function positionenSetzen(id: number, positionen: PositionEingabe[]): Promise<Angebot> {
  return apiAnfrage(`/angebote/${id}/positionen`, { methode: 'PUT', body: { positionen } });
}

/** [A-02] rechnet Positionen mit Faktor aus Standard/Projekt neu; Antwort enthält zusätzlich `geaendert`. */
export function faktorenAnwenden(id: number): Promise<Angebot> {
  return apiAnfrage(`/angebote/${id}/faktoren-anwenden`, { methode: 'POST' });
}

/** [A-04] ähnliche frühere Positionen (nur sichtbare Firmen, R-02). Ohne text und artikel_id: 422. */
export function aehnlichePositionen(
  parameter: { text?: string; artikel_id?: number; ohne_angebot_id?: number; limit?: number },
  signal?: AbortSignal,
): Promise<AehnlichePosition[]> {
  return apiAnfrage(mitParametern('/angebotspositionen/aehnliche', parameter), { signal });
}

/** [A-05] */
export function angebotDuplizieren(id: number, eingabe: DuplizierenEingabe): Promise<Angebot> {
  return apiAnfrage(`/angebote/${id}/duplizieren`, { methode: 'POST', body: eingabe });
}

/** [A-03] */
export function freigabeAnfordern(id: number, kommentar: string | null): Promise<FreigabeAusgabe> {
  return apiAnfrage(`/angebote/${id}/freigabe-anfordern`, { methode: 'POST', body: { kommentar } });
}

// Produktgruppen und Faktoren [A-02]
export function produktgruppenLaden(signal?: AbortSignal): Promise<Produktgruppe[]> {
  return apiAnfrage('/produktgruppen', { signal });
}

export function produktgruppeAnlegen(daten: { code: string; name: string; aktiv?: boolean }): Promise<Produktgruppe> {
  return apiAnfrage('/produktgruppen', { methode: 'POST', body: daten });
}

export function produktgruppeAendern(id: number, daten: { code?: string; name?: string; aktiv?: boolean }): Promise<Produktgruppe> {
  return apiAnfrage(`/produktgruppen/${id}`, { methode: 'PATCH', body: daten });
}

/** [R-02] nur mit preise.ek_sehen aufrufen (sonst 403). */
export function faktorMatrixLaden(signal?: AbortSignal): Promise<FaktorEintrag[]> {
  return apiAnfrage('/produktgruppen/faktoren', { signal });
}

export function produktgruppeFaktorenSetzen(
  id: number,
  faktoren: { vertriebsweg: string; faktor: number }[],
): Promise<{ vertriebsweg: string; faktor: number }[]> {
  return apiAnfrage(`/produktgruppen/${id}/faktoren`, { methode: 'PUT', body: faktoren });
}

export function projektFaktorenLaden(projektId: number, signal?: AbortSignal): Promise<ProjektFaktor[]> {
  return apiAnfrage(`/projekte/${projektId}/faktoren`, { signal });
}

export function projektFaktorenSetzen(projektId: number, faktoren: { produktgruppe: string; faktor: number }[]): Promise<unknown> {
  return apiAnfrage(`/projekte/${projektId}/faktoren`, { methode: 'PUT', body: faktoren });
}

// Lexware-Export [A-01] (§12.11)
/**
 * POST /angebote/{id}/export: liefert die Datei. profil_id null = Standardprofil. Ein zweiter Export nur mit
 * erneut=true (sonst 409 bereits_exportiert). Danach sind die Positionen gesperrt.
 */
export function angebotExportieren(id: number, eingabe: { profil_id: number | null; erneut: boolean }): Promise<ApiDatei> {
  return apiDatei(`/angebote/${id}/export`, { methode: 'POST', body: eingabe });
}

export function exportprofileLaden(signal?: AbortSignal): Promise<Exportprofil[]> {
  return apiAnfrage('/lexware-exportprofile', { signal });
}

export function exportQuellenLaden(signal?: AbortSignal): Promise<ExportQuelle[]> {
  return apiAnfrage('/lexware-exportprofile/quellen', { signal });
}

export function exportprofilAnlegen(daten: ExportprofilEingabe): Promise<Exportprofil> {
  return apiAnfrage('/lexware-exportprofile', { methode: 'POST', body: daten });
}

export function exportprofilAendern(id: number, daten: Partial<ExportprofilEingabe>): Promise<Exportprofil> {
  return apiAnfrage(`/lexware-exportprofile/${id}`, { methode: 'PATCH', body: daten });
}

export function exportprofilLoeschen(id: number): Promise<void> {
  return apiAnfrage(`/lexware-exportprofile/${id}`, { methode: 'DELETE' });
}

// Versand [A-07] (§12.12)
export function versandVorschau(
  id: number,
  parameter: { textvorlage_id?: number | null; an_beschaeftigung_id?: number | null },
  signal?: AbortSignal,
): Promise<VersandVorschau> {
  return apiAnfrage(mitParametern(`/angebote/${id}/versand-vorschau`, parameter), { signal });
}

/** POST /angebote/{id}/versenden: Antwort ist das Angebot (status versendet, mails). */
export function angebotVersenden(id: number, eingabe: VersandEingabe): Promise<Angebot> {
  return apiAnfrage(`/angebote/${id}/versenden`, { methode: 'POST', body: eingabe });
}

// Artikel [A-04] [A-06] (§12.9): GET /artikel (Recht angebot.bearbeiten)
export function artikelSuchen(
  parameter: { suche?: string; lieferant_id?: number; produktgruppe?: string; aktiv?: boolean; seite?: number; pro_seite?: number },
  signal?: AbortSignal,
): Promise<Seite<Artikel>> {
  return apiAnfrage(mitParametern('/artikel', parameter), { signal });
}

// Nachfass [A-08] (§12.12)
export function nachfassStoppen(id: number): Promise<Angebot> {
  return apiAnfrage(`/angebote/${id}/nachfass-stoppen`, { methode: 'POST' });
}

/** 409 nachfass_ende, wenn alle Stufen gesendet sind. */
export function nachfassFortsetzen(id: number): Promise<Angebot> {
  return apiAnfrage(`/angebote/${id}/nachfass-fortsetzen`, { methode: 'POST' });
}

// KI aus Lieferanten-PDF [A-06] (§12.8): Recht angebot.bearbeiten UND preise.ek_sehen; Ergebnis ist eine Freigabe ki_angebot.
export function lieferantenPdfHochladen(id: number, datei: File, lieferantFirmaId: number | null = null): Promise<FreigabeAusgabe> {
  const formular = new FormData();
  formular.append('datei', datei);
  if (lieferantFirmaId !== null) formular.append('lieferant_firma_id', String(lieferantFirmaId));
  return apiAnfrage(`/angebote/${id}/lieferanten-pdf`, { methode: 'POST', body: formular });
}

// Öffentliche Annahmeseite [A-08] (§12.12): ohne Login, Token aus dem Link.
export function annahmeLaden(token: string, signal?: AbortSignal): Promise<AnnahmeSeite> {
  return apiAnfrage(`/annahme/${encodeURIComponent(token)}`, { signal });
}

export function annahmeSenden(token: string, eingabe: AnnahmeEingabe): Promise<AnnahmeSeite> {
  return apiAnfrage(`/annahme/${encodeURIComponent(token)}`, { methode: 'POST', body: eingabe });
}

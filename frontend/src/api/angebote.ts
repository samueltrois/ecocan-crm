// Endpunkte Block A, Scheibe A laut backend/API-VERTRAG.md. Nur dokumentierte Pfade.
// [A-01] [A-02] [A-03] [A-04] [A-05] [R-02]
import { apiAnfrage, mitParametern } from './client';
import type { FreigabeAusgabe, Seite } from './typen';
import type {
  AehnlichePosition,
  Angebot,
  AngebotAenderung,
  AngebotKurz,
  AngebotNeu,
  DuplizierenEingabe,
  FaktorEintrag,
  PositionEingabe,
  Produktgruppe,
  ProjektFaktor,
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

// Endpunkte Block B laut backend/API-VERTRAG.md. Nur dokumentierte Pfade. [B-01] [B-02] [B-03] [P-18] [R-02]
import { apiAnfrage, mitParametern } from './client';
import type { Einstellung, Seite } from './typen';
import type {
  Bestellung,
  BestellungAenderung,
  BestellungKurz,
  BestellungNeu,
  Bestellvorschlag,
  LieferantAuswahl,
  Lieferung,
  LieferungAenderung,
  LieferungNeu,
  Vergleich,
} from './typenBestellung';

type Einzelwert = string | number | boolean | null | undefined;
export type BestellParameter = Record<string, Einzelwert | readonly Einzelwert[]>;

export function bestellungenLaden(parameter: BestellParameter, signal?: AbortSignal): Promise<Seite<BestellungKurz>> {
  return apiAnfrage(mitParametern('/bestellungen', parameter), { signal });
}

/** [B-03] gleiche Filter wie die Liste; `vergleich` zeitraum | ganzes_jahr */
export function bestellVergleichLaden(parameter: BestellParameter, signal?: AbortSignal): Promise<Vergleich> {
  return apiAnfrage(mitParametern('/bestellungen/vergleich', parameter), { signal });
}

export function bestellungLaden(id: number | string, signal?: AbortSignal): Promise<Bestellung> {
  return apiAnfrage(`/bestellungen/${id}`, { signal });
}

export function bestellungAnlegen(daten: BestellungNeu): Promise<Bestellung> {
  return apiAnfrage('/bestellungen', { methode: 'POST', body: daten });
}

export function bestellungAendern(id: number, daten: BestellungAenderung): Promise<Bestellung> {
  return apiAnfrage(`/bestellungen/${id}`, { methode: 'PATCH', body: daten });
}

/** [B-01] Es gibt kein DELETE; Fehleingaben werden mit Grund storniert. */
export function bestellungStornieren(id: number, grund: string): Promise<Bestellung> {
  return apiAnfrage(`/bestellungen/${id}/stornieren`, { methode: 'POST', body: { grund } });
}

export function bestellLieferungenLaden(id: number, signal?: AbortSignal): Promise<Lieferung[]> {
  return apiAnfrage(`/bestellungen/${id}/lieferungen`, { signal });
}

export function lieferungAnlegen(bestellungId: number, daten: LieferungNeu): Promise<Lieferung> {
  return apiAnfrage(`/bestellungen/${bestellungId}/lieferungen`, { methode: 'POST', body: daten });
}

export function lieferungenLaden(parameter: BestellParameter, signal?: AbortSignal): Promise<Seite<Lieferung>> {
  return apiAnfrage(mitParametern('/lieferungen', parameter), { signal });
}

export function lieferungLaden(id: number | string, signal?: AbortSignal): Promise<Lieferung> {
  return apiAnfrage(`/lieferungen/${id}`, { signal });
}

export function lieferungAendern(id: number, daten: LieferungAenderung): Promise<Lieferung> {
  return apiAnfrage(`/lieferungen/${id}`, { methode: 'PATCH', body: daten });
}

export function lieferungLoeschen(id: number): Promise<void> {
  return apiAnfrage(`/lieferungen/${id}`, { methode: 'DELETE' });
}

/** [A-01] [B-01] nur bei Angebot im Status angenommen (sonst 409 angebot_status) */
export function bestellvorschlagLaden(angebotId: number, signal?: AbortSignal): Promise<Bestellvorschlag> {
  return apiAnfrage(`/angebote/${angebotId}/bestellvorschlag`, { signal });
}

/** Auswahl Lieferant (§13.6): Recht bestellung.bearbeiten oder angebot.bearbeiten */
export function lieferantenLaden(parameter: { suche?: string; limit?: number }, signal?: AbortSignal): Promise<LieferantAuswahl[]> {
  return apiAnfrage(mitParametern('/lieferanten', parameter), { signal });
}

/** [P-18] Vorschlag für garantie_monate (GET /einstellungen/{schluessel}, angemeldet) */
export function einstellungLaden(schluessel: string, signal?: AbortSignal): Promise<Einstellung> {
  return apiAnfrage(`/einstellungen/${encodeURIComponent(schluessel)}`, { signal });
}

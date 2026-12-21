// Zugriff auf die REST-API des Backends (T-05). Nur dokumentierte Endpunkte unter /api/v1.
// Die Sitzung läuft über ein httpOnly-Cookie, daher immer credentials: 'include'.

export const API_BASIS = '/api/v1';

/** Einheitliche Fehlerform der API: {code, meldung, details}. */
export interface ApiFehlerDaten {
  code: string;
  meldung: string;
  details?: unknown;
}

export class ApiFehler extends Error {
  readonly status: number;
  readonly code: string | null;
  readonly details: unknown;

  constructor(status: number, daten: Partial<ApiFehlerDaten> | null) {
    super(daten?.meldung ?? `HTTP ${status}`);
    this.name = 'ApiFehler';
    this.status = status;
    this.code = daten?.code ?? null;
    this.details = daten?.details;
  }
}

type Beobachter = (fehler: ApiFehler) => void;
const nichtAngemeldetBeobachter = new Set<Beobachter>();

/** Wird bei jeder 401-Antwort aufgerufen (Sitzung abgelaufen). */
export function beiNichtAngemeldet(beobachter: Beobachter): () => void {
  nichtAngemeldetBeobachter.add(beobachter);
  return () => {
    nichtAngemeldetBeobachter.delete(beobachter);
  };
}

async function fehlerLesen(antwort: Response): Promise<Partial<ApiFehlerDaten> | null> {
  try {
    const daten: unknown = await antwort.json();
    if (daten && typeof daten === 'object') {
      return daten as Partial<ApiFehlerDaten>;
    }
  } catch {
    // keine JSON-Antwort
  }
  return null;
}

export async function apiAnfrage<T>(
  pfad: string,
  optionen: { methode?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const kopf: Record<string, string> = { Accept: 'application/json' };
  if (optionen.body !== undefined) {
    kopf['Content-Type'] = 'application/json';
  }
  const antwort = await fetch(`${API_BASIS}${pfad}`, {
    method: optionen.methode ?? 'GET',
    credentials: 'include',
    headers: kopf,
    body: optionen.body === undefined ? undefined : JSON.stringify(optionen.body),
    signal: optionen.signal,
  });

  if (!antwort.ok) {
    const fehler = new ApiFehler(antwort.status, await fehlerLesen(antwort));
    if (antwort.status === 401) {
      nichtAngemeldetBeobachter.forEach((b) => b(fehler));
    }
    throw fehler;
  }
  if (antwort.status === 204) {
    return undefined as T;
  }
  return (await antwort.json()) as T;
}

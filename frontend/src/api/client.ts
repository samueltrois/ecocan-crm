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

type Einzelwert = string | number | boolean | null | undefined;

/**
 * Hängt Abfrageparameter an; leere Werte (undefined, null, '') werden weggelassen.
 * Listen werden wiederholt (z. B. `typ=a&typ=b`, [K-04] [K-18]).
 */
export function mitParametern(pfad: string, parameter: Record<string, Einzelwert | readonly Einzelwert[]>): string {
  const suche = new URLSearchParams();
  for (const [name, wert] of Object.entries(parameter)) {
    const werte: readonly Einzelwert[] = Array.isArray(wert) ? wert : [wert as Einzelwert];
    for (const w of werte) {
      if (w !== undefined && w !== null && w !== '') {
        suche.append(name, String(w));
      }
    }
  }
  const text = suche.toString();
  return text ? `${pfad}?${text}` : pfad;
}

/** Adresse einer Datei zum Herunterladen (gleiche Herkunft, das Sitzungs-Cookie geht mit). */
export function apiAdresse(pfad: string): string {
  return `${API_BASIS}${pfad}`;
}

export async function apiAnfrage<T>(
  pfad: string,
  optionen: { methode?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const kopf: Record<string, string> = { Accept: 'application/json' };
  // FormData (Datei-Upload, K-13): Content-Type samt Boundary setzt der Browser selbst.
  const istFormular = typeof FormData !== 'undefined' && optionen.body instanceof FormData;
  if (optionen.body !== undefined && !istFormular) {
    kopf['Content-Type'] = 'application/json';
  }
  const antwort = await fetch(`${API_BASIS}${pfad}`, {
    method: optionen.methode ?? 'GET',
    credentials: 'include',
    headers: kopf,
    body:
      optionen.body === undefined
        ? undefined
        : istFormular
          ? (optionen.body as FormData)
          : JSON.stringify(optionen.body),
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

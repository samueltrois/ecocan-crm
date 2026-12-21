// [R-01] Anmeldung gegen POST /auth/anmelden, GET /auth/ich, POST /auth/abmelden.
import { apiAnfrage } from './client';

export interface Rollenvorlage {
  code: string;
  bezeichnung: string;
}

export interface BenutzerIch {
  id: number | string;
  name: string;
  kuerzel: string;
  email: string | null;
  rollenvorlage: Rollenvorlage;
  /** wirksame Rechte (Rollenvorlage plus/minus Abweichungen je Person) */
  rechte: string[];
}

export async function anmelden(login: string, passwort: string): Promise<BenutzerIch> {
  const antwort = await apiAnfrage<{ benutzer: BenutzerIch }>('/auth/anmelden', {
    methode: 'POST',
    body: { login, passwort },
  });
  return antwort.benutzer;
}

export function ich(signal?: AbortSignal): Promise<BenutzerIch> {
  return apiAnfrage<BenutzerIch>('/auth/ich', { signal });
}

export async function abmelden(): Promise<void> {
  await apiAnfrage<undefined>('/auth/abmelden', { methode: 'POST' });
}

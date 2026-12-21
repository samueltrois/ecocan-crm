import { createContext, useContext } from 'react';
import type { BenutzerIch } from '../api/auth';

export type AnmeldeZustand = 'laden' | 'angemeldet' | 'abgemeldet';

export interface AuthWert {
  zustand: AnmeldeZustand;
  benutzer: BenutzerIch | null;
  anmelden: (login: string, passwort: string) => Promise<BenutzerIch>;
  abmelden: () => Promise<void>;
  /** [R-01] true, wenn die Person mindestens eines der Rechte hat (leere Liste = immer). */
  hatEinesDerRechte: (rechte: readonly string[]) => boolean;
}

export const AuthKontext = createContext<AuthWert | null>(null);

export function useAuth(): AuthWert {
  const wert = useContext(AuthKontext);
  if (!wert) {
    throw new Error('useAuth außerhalb von AuthProvider');
  }
  return wert;
}

export function hatEinesDerRechte(benutzer: BenutzerIch | null, rechte: readonly string[]): boolean {
  if (rechte.length === 0) {
    return benutzer !== null;
  }
  if (!benutzer) {
    return false;
  }
  return rechte.some((r) => benutzer.rechte.includes(r));
}

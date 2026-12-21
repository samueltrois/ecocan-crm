// [R-01] Hält die angemeldete Person samt wirksamen Rechten.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import * as authApi from '../api/auth';
import { ApiFehler, beiNichtAngemeldet } from '../api/client';
import type { BenutzerIch } from '../api/auth';
import { AuthKontext, hatEinesDerRechte, type AnmeldeZustand, type AuthWert } from './kontext';

export function AuthProvider({ children }: { children: ReactNode }) {
  const [benutzer, setBenutzer] = useState<BenutzerIch | null>(null);
  const [zustand, setZustand] = useState<AnmeldeZustand>('laden');

  useEffect(() => {
    const abbruch = new AbortController();
    authApi
      .ich(abbruch.signal)
      .then((b) => {
        setBenutzer(b);
        setZustand('angemeldet');
      })
      .catch((fehler: unknown) => {
        if (abbruch.signal.aborted) {
          return;
        }
        if (!(fehler instanceof ApiFehler) || fehler.status !== 401) {
          console.error(fehler);
        }
        setBenutzer(null);
        setZustand('abgemeldet');
      });
    return () => abbruch.abort();
  }, []);

  // Jede spätere 401-Antwort (Sitzung abgelaufen) meldet ab.
  useEffect(
    () =>
      beiNichtAngemeldet(() => {
        setBenutzer(null);
        setZustand('abgemeldet');
      }),
    [],
  );

  const anmelden = useCallback(async (login: string, passwort: string) => {
    const b = await authApi.anmelden(login, passwort);
    setBenutzer(b);
    setZustand('angemeldet');
    return b;
  }, []);

  const abmelden = useCallback(async () => {
    try {
      await authApi.abmelden();
    } catch (fehler) {
      // Auch wenn die Sitzung schon abgelaufen ist oder das Netz fehlt: lokal abmelden.
      if (!(fehler instanceof ApiFehler) || fehler.status !== 401) {
        console.error(fehler);
      }
    } finally {
      setBenutzer(null);
      setZustand('abgemeldet');
    }
  }, []);

  const wert = useMemo<AuthWert>(
    () => ({
      zustand,
      benutzer,
      anmelden,
      abmelden,
      hatEinesDerRechte: (rechte) => hatEinesDerRechte(benutzer, rechte),
    }),
    [zustand, benutzer, anmelden, abmelden],
  );

  return <AuthKontext.Provider value={wert}>{children}</AuthKontext.Provider>;
}

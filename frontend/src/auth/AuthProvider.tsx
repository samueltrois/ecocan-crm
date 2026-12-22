// [R-01] Hält die angemeldete Person samt wirksamen Rechten.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useLocation } from 'react-router';
import * as authApi from '../api/auth';
import { ApiFehler, beiNichtAngemeldet } from '../api/client';
import type { BenutzerIch } from '../api/auth';
import { istOeffentlicherPfad } from '../werkzeuge/serviceWorker';
import { AuthKontext, hatEinesDerRechte, type AnmeldeZustand, type AuthWert } from './kontext';

export function AuthProvider({ children }: { children: ReactNode }) {
  const [benutzer, setBenutzer] = useState<BenutzerIch | null>(null);
  const [zustand, setZustand] = useState<AnmeldeZustand>('laden');
  // [A-08] Auf öffentlichen Seiten (Annahmeseite) wird die Anmeldung nicht abgefragt: kein GET /auth/ich, keine 401.
  // Router-Pfad statt window.location, damit App und Tests (MemoryRouter) gleich arbeiten.
  const oeffentlich = istOeffentlicherPfad(useLocation().pathname);
  const nochPruefen = zustand === 'laden';

  useEffect(() => {
    if (oeffentlich || !nochPruefen) {
      return;
    }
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
  }, [oeffentlich, nochPruefen]);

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

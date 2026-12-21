// Lädt Daten von der API. Der Zustand wird nur in den Promise-Rückrufen gesetzt (react-hooks v7).
import { useCallback, useEffect, useEffectEvent, useState } from 'react';

export interface AnfrageErgebnis<T> {
  daten: T | null;
  fehler: unknown;
  laden: boolean;
  /** Lädt neu, ohne die alten Daten vorher zu verwerfen. */
  neuLaden: () => void;
}

interface Stand<T> {
  schluessel: string | null;
  daten: T | null;
  fehler: unknown;
}

/**
 * `schluessel` beschreibt die Anfrage (z. B. Pfad mit Filtern). Ändert er sich, wird neu geladen.
 * `null` = nichts laden.
 */
export function useAnfrage<T>(schluessel: string | null, lade: (signal: AbortSignal) => Promise<T>): AnfrageErgebnis<T> {
  const [stand, setStand] = useState<Stand<T>>({ schluessel: null, daten: null, fehler: null });
  const [zaehler, setZaehler] = useState(0);
  const ladeEreignis = useEffectEvent(lade);
  const voller = schluessel === null ? null : `${schluessel}#${zaehler}`;

  useEffect(() => {
    if (voller === null) {
      return;
    }
    const abbruch = new AbortController();
    ladeEreignis(abbruch.signal).then(
      (daten) => {
        if (!abbruch.signal.aborted) {
          setStand({ schluessel: voller, daten, fehler: null });
        }
      },
      (fehler: unknown) => {
        if (!abbruch.signal.aborted) {
          setStand((alt) => ({ schluessel: voller, daten: alt.daten, fehler }));
        }
      },
    );
    return () => abbruch.abort();
  }, [voller]);

  const neuLaden = useCallback(() => setZaehler((z) => z + 1), []);
  const aktuell = stand.schluessel === voller;
  return {
    daten: stand.daten,
    fehler: aktuell ? stand.fehler : null,
    laden: voller !== null && !aktuell,
    neuLaden,
  };
}

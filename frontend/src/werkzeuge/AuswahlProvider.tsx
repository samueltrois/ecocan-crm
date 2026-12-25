import { useMemo, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { auswahllistenLaden } from '../api/crm';
import type { Auswahlwert } from '../api/typen';
import { AuswahlKontext, type AuswahlWert } from './auswahlKontext';
import { useAnfrage } from './useAnfrage';

function text(wert: Auswahlwert, sprache: string): string {
  return wert.uebersetzungen?.[sprache] ?? wert.bezeichnung;
}

export function AuswahlProvider({ children }: { children: ReactNode }) {
  const { i18n } = useTranslation();
  const sprache = i18n.language;
  const { daten, fehler, laden, neuLaden } = useAnfrage('auswahllisten', auswahllistenLaden);

  const wert = useMemo<AuswahlWert>(() => {
    const listen = daten ?? [];
    const werte = (liste: string) =>
      [...(listen.find((l) => l.code === liste)?.werte ?? [])]
        .filter((w) => w.aktiv !== false)
        .sort((a, b) => a.sortierung - b.sortierung);
    return {
      listen,
      laden,
      erstLaden: laden && daten === null,
      ladefehler: Boolean(fehler) && daten === null,
      neuLaden,
      optionen: (liste) => werte(liste).map((w) => ({ value: w.code, label: text(w, sprache) })),
      bezeichnung: (liste, code) => {
        if (!code) {
          return '';
        }
        const w = listen.find((l) => l.code === liste)?.werte.find((x) => x.code === code);
        return w ? text(w, sprache) : code;
      },
    };
  }, [daten, fehler, laden, neuLaden, sprache]);

  return <AuswahlKontext.Provider value={wert}>{children}</AuswahlKontext.Provider>;
}

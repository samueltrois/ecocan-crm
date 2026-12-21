// [K-17] Telefonie: Klick zum Wählen und Telefonnotiz, gemeinsam für alle Ansichten.
import { createContext, useContext, type MouseEvent } from 'react';
import type { AnrufAusgabe } from '../api/typen';

export interface WaehlenBezug {
  firma_id?: number;
  person_id?: number;
  /** Anzeige im Anrufdialog */
  name?: string;
}

export interface TelefonWert {
  /** Wählen über POST /telefon/waehlen; danach Dialog für die Telefonnotiz. */
  waehlen: (nummer: string, bezug?: WaehlenBezug, optionen?: { telSchonOffen?: boolean }) => Promise<void>;
  /**
   * true, wenn bekannt ist, dass das Handy selbst wählt (Adapter tel_link bzw. keine Anlage). Dann bleibt der
   * tel:-Link sofort wirksam (Browser öffnen tel: nur direkt nach dem Tippen), der Anruf wird nebenbei gemeldet.
   */
  telLinkDirekt: () => boolean;
  /** Telefonnotiz zu einem vorhandenen Anruf erfassen. */
  notizErfassen: (anruf: AnrufAusgabe) => void;
}

export const TelefonKontext = createContext<TelefonWert | null>(null);

/**
 * Klick-Handler für tel:-Links. Ohne Telefon-Kontext bleibt der normale tel:-Link.
 * Mit Kontext wählt die Anlage (bzw. der Adapter entscheidet, ob tel: geöffnet wird).
 */
export function useWaehlen(): (ereignis: MouseEvent, nummer: string, bezug?: WaehlenBezug) => void {
  const telefon = useContext(TelefonKontext);
  return (ereignis, nummer, bezug) => {
    if (!telefon || ereignis.metaKey || ereignis.ctrlKey) return;
    if (telefon.telLinkDirekt()) {
      void telefon.waehlen(nummer, bezug, { telSchonOffen: true });
      return;
    }
    ereignis.preventDefault();
    void telefon.waehlen(nummer, bezug);
  };
}

export function useTelefon(): TelefonWert | null {
  return useContext(TelefonKontext);
}

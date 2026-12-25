// [R-03] [T-04] Auswahllisten (Status, Typen, A/B/C, Lead-Quelle, …) einmal je Sitzung vom Server.
import { createContext, useContext } from 'react';
import type { Auswahlliste } from '../api/typen';

export interface AuswahlOption {
  value: string;
  label: string;
}

export interface AuswahlWert {
  listen: Auswahlliste[];
  laden: boolean;
  /** Erstes Laden noch unterwegs: Optionen fehlen, Bezeichnungen wären Codes. Beim Neuladen und nach einem Fehler false. */
  erstLaden: boolean;
  /** Laden gescheitert und noch keine Liste da; mit `neuLaden` erneut versuchen. */
  ladefehler: boolean;
  /** Optionen einer Liste nach `sortierung`, Bezeichnung in der aktuellen Sprache. */
  optionen: (liste: string) => AuswahlOption[];
  /** Bezeichnung zu einem Code (z. B. Klassifizierung „a“ -> „A“). */
  bezeichnung: (liste: string, code: string | null | undefined) => string;
  /** [R-03] Listen neu laden, z. B. nach dem Anlegen eines neuen Werts. */
  neuLaden: () => void;
}

export const AuswahlKontext = createContext<AuswahlWert>({
  listen: [],
  laden: false,
  erstLaden: false,
  ladefehler: false,
  optionen: () => [],
  bezeichnung: (_liste, code) => code ?? '',
  neuLaden: () => undefined,
});

export function useAuswahl(): AuswahlWert {
  return useContext(AuswahlKontext);
}

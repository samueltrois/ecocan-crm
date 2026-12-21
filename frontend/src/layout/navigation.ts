import { ANSICHTEN, type Ansicht } from '../ansichten';

/** Gleiche Grenze wie Mantine-Breakpoint „sm“: darunter gilt die Handy-Ansicht (T-01). */
export const HANDY_MEDIA_QUERY = '(max-width: 47.99em)';

/** Ansichten, die in der Navigation erscheinen und für die die Person ein Recht hat. [R-01] */
export function sichtbareAnsichten(hatEinesDerRechte: (rechte: readonly string[]) => boolean): Ansicht[] {
  return ANSICHTEN.filter((a) => a.nav !== 'keine' && hatEinesDerRechte(a.rechte));
}

/** Aktiver Menüpunkt: längster Pfad, der zur Adresse passt. */
export function aktiverPfad(adresse: string, ansichten: readonly Ansicht[]): string | null {
  let treffer: string | null = null;
  for (const a of ansichten) {
    const passt = a.pfad === '/' ? adresse === '/' : adresse === a.pfad || adresse.startsWith(`${a.pfad}/`);
    if (passt && (treffer === null || a.pfad.length > treffer.length)) {
      treffer = a.pfad;
    }
  }
  return treffer;
}

/** Name der Ansicht in der Navigation, abhängig von den Rechten (z. B. [K-04] „Firma vorschlagen“). */
export function navigationsSchluessel(
  a: Ansicht,
  hatEinesDerRechte: (rechte: readonly string[]) => boolean,
): { titel: string; kurz: string } {
  if (a.ohneRecht && !hatEinesDerRechte([a.ohneRecht.fehlt])) {
    return { titel: a.ohneRecht.titelSchluessel, kurz: a.ohneRecht.kurzSchluessel };
  }
  return { titel: a.titelSchluessel, kurz: a.kurzSchluessel };
}

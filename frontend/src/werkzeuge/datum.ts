// Datumshilfen. Kalendertage immer aus lokalem Jahr/Monat/Tag bilden, nie über toISOString (UTC),
// sonst stimmt „heute“ um Mitternacht in Österreich nicht (K-09).

function zweistellig(n: number): string {
  return String(n).padStart(2, '0');
}

/** JJJJ-MM-TT des lokalen Kalendertags, verschoben um `tage` bzw. `monate`. */
export function lokalesDatum(tage = 0, monate = 0, basis: Date = new Date()): string {
  const d = new Date(basis.getFullYear(), basis.getMonth() + monate, basis.getDate() + tage);
  return `${d.getFullYear()}-${zweistellig(d.getMonth() + 1)}-${zweistellig(d.getDate())}`;
}

/** Datum (JJJJ-MM-TT) in der Schreibweise der Sprache. */
export function datumAnzeigen(wert: string | null | undefined, sprache: string): string {
  if (!wert) {
    return '';
  }
  const [j, m, t] = wert.slice(0, 10).split('-').map(Number);
  if (!j || !m || !t) {
    return wert;
  }
  return new Intl.DateTimeFormat(sprache, { day: '2-digit', month: '2-digit', year: 'numeric' }).format(new Date(j, m - 1, t));
}

/** Zeitpunkt (ISO mit Uhrzeit) in der Schreibweise der Sprache. */
export function zeitpunktAnzeigen(wert: string | null | undefined, sprache: string): string {
  if (!wert) {
    return '';
  }
  const d = new Date(wert);
  if (Number.isNaN(d.getTime())) {
    return wert;
  }
  return new Intl.DateTimeFormat(sprache, { dateStyle: 'medium', timeStyle: 'short' }).format(d);
}

// Datumshilfen. Kalendertage immer aus lokalem Jahr/Monat/Tag bilden, nie über toISOString (UTC),
// sonst stimmt „heute“ um Mitternacht in Österreich nicht (K-09).

/**
 * [T-04] Sprache für Datumsformate: Deutsch immer österreichisch („Jänner“). Nur für Datum und Uhrzeit: Zahlen und
 * Beträge bleiben bei `de`, weil de-AT sie anders schreibt („€ 1.234,50“, „1 234,5“ statt „1.234,50 €“, „1.234,5“).
 */
export function datumSprache(sprache: string): string {
  return sprache === 'de' ? 'de-AT' : sprache;
}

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
  return new Intl.DateTimeFormat(datumSprache(sprache), { day: '2-digit', month: '2-digit', year: 'numeric' }).format(new Date(j, m - 1, t));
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
  return new Intl.DateTimeFormat(datumSprache(sprache), { dateStyle: 'medium', timeStyle: 'short' }).format(d);
}

/**
 * [P-12] [P-14] Lokales Datum (JJJJ-MM-TT) und Uhrzeit (HH:MM) als ISO-Zeitpunkt mit dem Versatz der lokalen
 * Zeitzone an diesem Tag (Winter +01:00, Sommer +02:00 in Österreich). Nie über toISOString (UTC).
 */
export function zeitpunktAusLokal(datum: string, zeit: string): string | null {
  const d = /^(\d{4})-(\d{2})-(\d{2})$/.exec(datum);
  const z = /^(\d{2}):(\d{2})$/.exec(zeit);
  if (!d || !z) {
    return null;
  }
  const lokal = new Date(Number(d[1]), Number(d[2]) - 1, Number(d[3]), Number(z[1]), Number(z[2]));
  const versatz = -lokal.getTimezoneOffset();
  const vorzeichen = versatz >= 0 ? '+' : '-';
  const betrag = Math.abs(versatz);
  return `${datum}T${zeit}:00${vorzeichen}${zweistellig(Math.floor(betrag / 60))}:${zweistellig(betrag % 60)}`;
}

/** [P-12] [P-14] ISO-Zeitpunkt -> lokales Datum und Uhrzeit für zwei Eingabefelder. */
export function lokalAusZeitpunkt(wert: string | null | undefined): { datum: string; zeit: string } {
  if (!wert) {
    return { datum: '', zeit: '' };
  }
  const d = new Date(wert);
  if (Number.isNaN(d.getTime())) {
    return { datum: '', zeit: '' };
  }
  return {
    datum: lokalesDatum(0, 0, d),
    zeit: `${zweistellig(d.getHours())}:${zweistellig(d.getMinutes())}`,
  };
}

/** Uhrzeit (HH:MM) eines ISO-Zeitpunkts in der lokalen Zeitzone. */
export function uhrzeitAnzeigen(wert: string | null | undefined, sprache: string): string {
  if (!wert) {
    return '';
  }
  const d = new Date(wert);
  if (Number.isNaN(d.getTime())) {
    return '';
  }
  return new Intl.DateTimeFormat(datumSprache(sprache), { hour: '2-digit', minute: '2-digit' }).format(d);
}

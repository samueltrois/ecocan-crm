// [B-03] Geschäftsjahr 1.7. bis 30.6.; gj = Startjahr (2026 = 1.7.2026–30.6.2027).
// [P-18] Vorschau des Garantieendes wie in der Datenbank (lieferdatum + Monate, Monatsende begrenzt).

const DATUM = /^(\d{4})-(\d{2})-(\d{2})$/;

/** Geschäftsjahr eines lokalen Datums (nie über UTC). */
export function geschaeftsjahrVon(datum: Date): number {
  return datum.getMonth() >= 6 ? datum.getFullYear() : datum.getFullYear() - 1;
}

/** Geschäftsjahr aus JJJJ-MM-TT. */
export function geschaeftsjahrAusText(wert: string): number | null {
  const d = wert.slice(0, 10).match(DATUM);
  if (!d) return null;
  const jahr = Number(d[1]);
  return Number(d[2]) >= 7 ? jahr : jahr - 1;
}

/** „2026/27“ */
export function geschaeftsjahrKurz(gj: number): string {
  return `${gj}/${String((gj + 1) % 100).padStart(2, '0')}`;
}

/** Erster und letzter Tag des Geschäftsjahres als JJJJ-MM-TT. */
export function geschaeftsjahrGrenzen(gj: number): { von: string; bis: string } {
  return { von: `${gj}-07-01`, bis: `${gj + 1}-06-30` };
}

/**
 * Garantieende wie PostgreSQL `(lieferdatum + make_interval(months => n))::date`:
 * 31.1. + 1 Monat = 28./29.2. (Tag auf das Monatsende begrenzt).
 */
export function garantieBisVorschau(lieferdatum: string, monate: number): string | null {
  const d = lieferdatum.match(DATUM);
  if (!d || !Number.isInteger(monate) || monate < 0) return null;
  const gesamt = Number(d[1]) * 12 + (Number(d[2]) - 1) + monate;
  const jahr = Math.floor(gesamt / 12);
  const monat = gesamt % 12;
  const letzterTag = new Date(jahr, monat + 1, 0).getDate();
  const tag = Math.min(Number(d[3]), letzterTag);
  return `${jahr}-${String(monat + 1).padStart(2, '0')}-${String(tag).padStart(2, '0')}`;
}

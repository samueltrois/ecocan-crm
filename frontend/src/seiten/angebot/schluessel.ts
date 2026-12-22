// [T-04] Sprachschlüssel für Codes aus Block A (keine Template-Strings in t(), damit der Test sie prüfen kann).
import type { AngebotStatus } from '../../api/typenAngebot';

export const STATUS_SCHLUESSEL: Readonly<Record<AngebotStatus, string>> = {
  entwurf: 'angebote.status.entwurf',
  freigabe_noetig: 'angebote.status.freigabe_noetig',
  freigegeben: 'angebote.status.freigegeben',
  versendet: 'angebote.status.versendet',
  angenommen: 'angebote.status.angenommen',
  abgelehnt: 'angebote.status.abgelehnt',
  storniert: 'angebote.status.storniert',
};

export const SORTIERUNG_SCHLUESSEL: Readonly<Record<string, string>> = {
  '-datum': 'angebote.liste.sortierungen.-datum',
  datum: 'angebote.liste.sortierungen.datum',
  nummer: 'angebote.liste.sortierungen.nummer',
  '-geaendert_am': 'angebote.liste.sortierungen.-geaendert_am',
  gueltig_bis: 'angebote.liste.sortierungen.gueltig_bis',
};

/** [A-03] Gründe aus kalkulation.gruende bzw. freigabe.daten.gruende */
export const GRUND_SCHLUESSEL: Readonly<Record<string, string>> = {
  mindestmarge_fehlt: 'angebote.gruende.mindestmarge_fehlt',
  ek_fehlt: 'angebote.gruende.ek_fehlt',
  keine_positionen: 'angebote.gruende.keine_positionen',
  marge_zu_niedrig: 'angebote.gruende.marge_zu_niedrig',
  option_unter_mindestmarge: 'angebote.gruende.option_unter_mindestmarge',
};

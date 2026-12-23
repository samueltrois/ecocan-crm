// [T-06] [R-02] Synthetische Einträge des Änderungsprotokolls nach Vertrag R5 (keine echten Firmen).
import type { Protokolleintrag } from '../api/protokoll';

export function eintrag(teil: Partial<Protokolleintrag> & { id: number }): Protokolleintrag {
  return {
    zeitpunkt: '2026-12-23T09:14:02Z',
    benutzer: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' },
    kanal: 'web',
    tabelle: 'firma',
    datensatz_id: '12',
    aktion: 'UPDATE',
    geaenderte_felder: null,
    alt: null,
    neu: null,
    ...teil,
  };
}

/** Firma: Status chance (101) -> interesse (102), nächster Kontakt verschoben; eigenes Feld geändert. */
export const FIRMA_UPDATE = eintrag({
  id: 812,
  geaenderte_felder: ['status_id', 'naechster_kontakt', 'zusatzfelder'],
  alt: { id: 12, name: 'Beispiel Licht GmbH', status_id: 101, naechster_kontakt: '2026-12-01', zusatzfelder: { messe_kontakt: 'nein' } },
  neu: { id: 12, name: 'Beispiel Licht GmbH', status_id: 102, naechster_kontakt: '2027-01-15', zusatzfelder: { messe_kontakt: 'ja' } },
});

export const FIRMA_INSERT = eintrag({
  id: 700,
  aktion: 'INSERT',
  kanal: 'import',
  benutzer: null,
  neu: { id: 12, name: 'Beispiel Licht GmbH', ort: 'Musterstadt', aktiv: true },
});

/** Bestellung ohne preise.ek_sehen: ek_netto steht in geaenderte_felder, fehlt aber in alt und neu (R-02). */
export const BESTELLUNG_NUR_EK = eintrag({
  id: 900,
  tabelle: 'bestellung',
  datensatz_id: '5',
  geaenderte_felder: ['ek_netto'],
  alt: { id: 5, nummer: 'B-2026-001', vk_netto: 1000 },
  neu: { id: 5, nummer: 'B-2026-001', vk_netto: 1000 },
});

export const LIEFERUNG_DELETE = eintrag({
  id: 901,
  tabelle: 'lieferung',
  datensatz_id: '9',
  aktion: 'DELETE',
  kanal: null,
  alt: { id: 9, bestellung_id: 5, lieferdatum: '2026-11-30', vk_netto: 400 },
});

export function seite<T = Protokolleintrag>(eintraege: T[], gesamt = eintraege.length, nummer = 1, proSeite = 50) {
  return { eintraege, gesamt, seite: nummer, pro_seite: proSeite };
}

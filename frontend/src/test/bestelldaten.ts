// Synthetische Testdaten Block B (keine echten Firmennamen). [B-01] [B-02] [B-03] [P-18]
import type { Bestellung, BestellungKurz, Bestellvorschlag, Lieferung, Vergleich } from '../api/typenBestellung';

export const KUNDE = { id: 5, name: 'Testbau Nord GmbH' };
export const LIEFERANT = { id: 9, name: 'Leuchten Beispiel AG' };
export const PROJEKT_KURZ = { id: 7, nummer: 'P-2627-007', name: 'Hallenbeleuchtung Nord' };

const EK_FELDER = ['ek_netto', 'marge_eur', 'marge_pct', 'ek_aufgeteilt', 'anzahl_ohne_ek'];

/** [R-02] wie die API: EK- und Margenfelder entfernen (Felder fehlen ganz). */
export function ohneEk<T>(wert: T): T {
  if (Array.isArray(wert)) return wert.map((w: unknown) => ohneEk(w)) as T;
  if (wert && typeof wert === 'object') {
    return Object.fromEntries(
      Object.entries(wert as Record<string, unknown>)
        .filter(([k]) => !EK_FELDER.includes(k) && !k.startsWith('ek_') && !k.startsWith('marge_'))
        .map(([k, v]) => [k, ohneEk(v)]),
    ) as T;
  }
  return wert;
}

export function testBestellungKurz(id: number, extra: Partial<BestellungKurz> = {}): BestellungKurz {
  return {
    id,
    nummer: `B-2627-${String(id).padStart(3, '0')}`,
    geschaeftsjahr: 2026,
    bestelldatum: '2026-12-10',
    kunde: KUNDE,
    lieferant: { ...LIEFERANT, sichtbar: true },
    projekt: PROJEKT_KURZ,
    verkaeufer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    konditionen: '30 Tage netto',
    vk_netto: 18450,
    lieferstatus: 'offen',
    status: 'offen',
    anzahl_lieferungen: 0,
    ek_netto: 12900,
    marge_eur: 5550,
    marge_pct: 30.08,
    ...extra,
  };
}

export function testLieferung(id: number, extra: Partial<Lieferung> = {}): Lieferung {
  return {
    id,
    bestellung: { id: 3, nummer: 'B-2627-003', kunde: KUNDE, lieferant: LIEFERANT },
    lieferdatum: '2027-01-10',
    lieferschein_nr: `LS-${4700 + id}`,
    umfang: '1. Teil: 40 Hallenstrahler',
    projekt: PROJEKT_KURZ,
    projekt_abweichend: false,
    vk_netto: 9000,
    ek_netto: 6300,
    garantie_monate: 24,
    garantie_bis: '2029-01-10',
    in_garantie: true,
    reklamationen: 0,
    erstellt_am: '2027-01-10T10:00:00Z',
    geaendert_am: '2027-01-10T10:00:00Z',
    ...extra,
  };
}

export function testBestellung(id: number, extra: Partial<Bestellung> = {}): Bestellung {
  return {
    id,
    nummer: `B-2627-${String(id).padStart(3, '0')}`,
    geschaeftsjahr: 2026,
    kunde: KUNDE,
    lieferant: { ...LIEFERANT, sichtbar: true },
    projekt: PROJEKT_KURZ,
    angebot: null,
    verkaeufer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    bestelldatum: '2026-12-10',
    liefertermin: '2027-02-15',
    konditionen: '30 Tage netto',
    vk_netto: 18450,
    status: 'offen',
    lieferstatus: 'offen',
    storno_grund: null,
    anzahl_lieferungen: 0,
    letzte_lieferung: null,
    vk_aufgeteilt: 0,
    ek_netto: 12900,
    marge_eur: 5550,
    marge_pct: 30.08,
    ek_aufgeteilt: 0,
    lieferungen: [],
    projektwerte: [{ projekt: PROJEKT_KURZ, vk_netto: 18450, herkunft: 'rest', ek_netto: 12900 }],
    rechnungen: [],
    dokumente: 0,
    notiz: null,
    zusatzfelder: {},
    erstellt_am: '2026-12-10T09:00:00Z',
    geaendert_am: '2026-12-10T09:00:00Z',
    ...extra,
  };
}

export function testVergleich(extra: Partial<Vergleich> = {}): Vergleich {
  return {
    gj: 2026,
    vorjahr: 2025,
    vergleich: 'zeitraum',
    stichtag: '2026-12-15',
    zeitraum: { von: '2026-07-01', bis: '2026-12-15' },
    vorjahr_zeitraum: { von: '2025-07-01', bis: '2025-12-15' },
    aktuell: { anzahl: 14, vk_netto: 182400, ek_netto: 121300, marge_eur: 52100, marge_pct: 30.05, anzahl_ohne_ek: 2 },
    vorjahr_werte: { anzahl: 11, vk_netto: 150200, ek_netto: 99800, marge_eur: 46900, marge_pct: 31.97, anzahl_ohne_ek: 0 },
    veraenderung: { anzahl: 3, anzahl_pct: 27.27, vk_netto: 32200, vk_pct: 21.44, marge_eur: 5200, marge_eur_pct: 11.09, marge_pct_punkte: -1.92, ek_netto: 21500, ek_pct: 21.54, anzahl_ohne_ek: 2 },
    monate: [
      { monat: '2026-07', aktuell: { anzahl: 2, vk_netto: 24000, marge_eur: 7100 }, vorjahr_werte: { anzahl: 1, vk_netto: 9000, marge_eur: 2500 } },
      { monat: '2026-08', aktuell: { anzahl: 0, vk_netto: 0, marge_eur: 0 }, vorjahr_werte: { anzahl: 2, vk_netto: 15000, marge_eur: 4000 } },
    ],
    ...extra,
  };
}

export function testBestellvorschlag(extra: Partial<Bestellvorschlag> = {}): Bestellvorschlag {
  return {
    angebot: { id: 5, nummer: 'A-2627-005', firma: KUNDE, projekt: PROJEKT_KURZ, annahme_bemerkung: 'Bitte mit Option Notlicht' },
    vorschlag: { kunde_firma_id: 5, projekt_id: 7, verkaeufer_id: 1 },
    gruppen: [
      {
        lieferant: { id: 9, name: LIEFERANT.name, ist_lieferant: true },
        vk_netto: 15200,
        anzahl_positionen: 4,
        ek_netto: 10100,
        anzahl_ohne_ek: 0,
        optionen: [{ position_id: 81, pos_nr: 5, text: 'Notlichtmodul', vk_gesamt: 1200, ek_gesamt: 800 }],
      },
      { lieferant: null, vk_netto: 900, anzahl_positionen: 1, ek_netto: null, anzahl_ohne_ek: 1, optionen: [] },
    ],
    bestehende_bestellungen: [],
    ...extra,
  };
}

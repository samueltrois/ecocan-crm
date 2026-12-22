// Synthetische Freigabe `ki_angebot` nach API-Vertrag Block A („KI aus Lieferanten-PDF“). [A-06] Keine echten Daten.
import type { FreigabeAusgabe } from '../api/typen';
import type { KiDaten } from '../api/typenAngebot';

export function testKiDaten(): KiDaten {
  return {
    dokument_id: 31,
    adapter: 'test',
    lieferant: { firma_id: 20, name_erkannt: 'Leuchten Muster GmbH', uid_erkannt: 'ATU12345678' },
    hinweise: ['Seite 3 nicht lesbar'],
    positionen: [
      {
        zeile: 1,
        text_original: 'LED-PL. 60X60 4000K',
        text: 'LED-Panel 60×60, 4000 K',
        artikelnummer: 'P6060-40',
        hersteller: 'Muster',
        menge: 12,
        einheit: 'Stk',
        ek_einzel: 84.5,
        produktgruppe: 'leuchten',
        faktor: 1.45,
        faktor_quelle: 'standard',
        vk_einzel: 122.53,
        artikel_id: 9,
        artikel_kandidaten: [],
        artikel_aktion: 'verknuepfen',
        hinweise: [],
      },
      {
        zeile: 2,
        text_original: 'MONTAGEBUEGEL UNIV.',
        text: 'Montagebügel universal',
        artikelnummer: null,
        hersteller: null,
        menge: 12,
        einheit: 'Stk',
        ek_einzel: 7.2,
        produktgruppe: null,
        faktor: null,
        faktor_quelle: null,
        vk_einzel: null,
        artikel_id: null,
        artikel_kandidaten: [{ id: 11, artikelnummer: null, bezeichnung: 'Montagebügel Universal', aehnlichkeit: 0.71 }],
        artikel_aktion: 'neu',
        hinweise: ['faktor_fehlt'],
      },
    ],
  };
}

export function testKiFreigabe(id: number, extra: Partial<FreigabeAusgabe> = {}): FreigabeAusgabe {
  return {
    id,
    typ: 'ki_angebot',
    status: 'offen',
    erforderliches_recht: 'angebot.bearbeiten',
    daten: testKiDaten() as unknown as FreigabeAusgabe['daten'],
    bezug_tabelle: 'angebot',
    bezug_id: 5,
    bezug: { tabelle: 'angebot', id: 5, nummer: 'A-2627-005', firma: { id: 12, name: 'Muster Licht GmbH' } },
    ergebnis_tabelle: null,
    ergebnis_id: null,
    beantragt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    beantragt_am: '2026-12-22T10:00:00Z',
    entschieden_von: null,
    entschieden_am: null,
    kommentar: null,
    ...extra,
  };
}

/** [R-02] So liefert die API die Freigabe ohne preise.ek_sehen: ek_*, faktor* fehlen ganz. */
export function kiOhneEk(f: FreigabeAusgabe): FreigabeAusgabe {
  const d = f.daten as unknown as KiDaten;
  return {
    ...f,
    daten: {
      ...d,
      positionen: d.positionen.map((p) => {
        const rest: Record<string, unknown> = { ...p };
        delete rest.ek_einzel;
        delete rest.faktor;
        delete rest.faktor_quelle;
        return rest;
      }),
    } as unknown as FreigabeAusgabe['daten'],
  };
}

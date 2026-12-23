// Synthetische Angebots-Testdaten nach API-Vertrag Block A (Scheibe A) und eine Routen-Attrappe.
// [A-01] [A-02] [A-03] [A-04] [A-05] [R-02]
import type { AnsprechpartnerAusgabe, FreigabeAusgabe } from '../api/typen';
import type { AehnlichePosition, Angebot, AngebotKurz, AngebotPosition, Produktgruppe } from '../api/typenAngebot';
import type { TestAnfrage } from './hilfen';
import { seite } from './projektdaten';

export function testPosition(id: number, pos_nr: number, text: string, extra: Partial<AngebotPosition> = {}): AngebotPosition {
  return {
    id,
    pos_nr,
    artikel: null,
    produktgruppe: { code: 'leuchten', name: 'Leuchten' },
    text,
    menge: 12,
    einheit: 'Stk',
    vk_einzel: 122.53,
    rabatt_pct: 0,
    vk_gesamt: 1470.36,
    ist_optional: false,
    ek_einzel: 84.5,
    ek_gesamt: 1014,
    faktor: 1.45,
    faktor_quelle: 'standard',
    marge_pct: 31.03,
    ...extra,
  };
}

export function testAngebot(id: number, extra: Partial<Angebot> = {}): Angebot {
  return {
    id,
    nummer: `A-2627-${String(id).padStart(3, '0')}`,
    lexware_nummer: null,
    version: 1,
    firma: { id: 12, name: 'Muster Licht GmbH' },
    ansprechpartner: null,
    projekt: null,
    vorlage_angebot: null,
    vertriebsweg: { code: 'direkt', bezeichnung: 'direkt fakturiert' },
    datum: '2026-12-22',
    gueltig_bis: '2027-01-21',
    status: 'entwurf',
    abgelaufen: false,
    einleitung: null,
    schlusstext: null,
    ersteller: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    exportiert_am: null,
    versendet_am: null,
    bearbeitbar: true,
    nachfass: { stufe: 0, naechstes_am: null, stufen_gesamt: 2 },
    positionen: [
      testPosition(77, 1, 'LED-Panel 60×60, 4000 K'),
      testPosition(78, 2, 'Lichtsteuerung DALI', {
        produktgruppe: { code: 'lichtsteuerung', name: 'Lichtsteuerung' },
        menge: 1,
        vk_einzel: 450,
        vk_gesamt: 450,
        ek_einzel: 300,
        ek_gesamt: 300,
        faktor: null,
        faktor_quelle: null,
        marge_pct: 33.33,
      }),
    ],
    kalkulation: {
      vk_netto: 1920.36,
      vk_optional: 0,
      anzahl_pflicht: 2,
      anzahl_ohne_ek: 0,
      ek_netto: 1314,
      marge_eur: 606.36,
      marge_pct: 31.6,
      min_marge_pct_optional: null,
      mindestmarge_pct: 20,
      unter_mindestmarge: false,
      gruende: [],
    },
    freigabe: null,
    zusatzfelder: {},
    erstellt_am: '2026-12-22T09:00:00Z',
    geaendert_am: '2026-12-22T09:00:00Z',
    ...extra,
  };
}

/** [R-02] So liefert die API ein Angebot ohne preise.ek_sehen: EK, Faktor, Marge fehlen ganz. */
export function ohneEk(a: Angebot): Angebot {
  return {
    ...a,
    positionen: a.positionen.map((p) => ({
      id: p.id,
      pos_nr: p.pos_nr,
      artikel: p.artikel,
      produktgruppe: p.produktgruppe,
      text: p.text,
      menge: p.menge,
      einheit: p.einheit,
      vk_einzel: p.vk_einzel,
      rabatt_pct: p.rabatt_pct,
      vk_gesamt: p.vk_gesamt,
      ist_optional: p.ist_optional,
    })),
    kalkulation: {
      vk_netto: a.kalkulation.vk_netto,
      vk_optional: a.kalkulation.vk_optional,
      anzahl_pflicht: a.kalkulation.anzahl_pflicht,
      // [R-02] E2 (§14.13): anzahl_ohne_ek fehlt ohne preise.ek_sehen
    },
  };
}

export function kurz(a: Angebot): AngebotKurz {
  return {
    id: a.id,
    nummer: a.nummer,
    lexware_nummer: a.lexware_nummer,
    firma: a.firma,
    projekt: a.projekt,
    datum: a.datum,
    gueltig_bis: a.gueltig_bis,
    status: a.status,
    abgelaufen: a.abgelaufen,
    summe_netto: a.kalkulation.vk_netto,
    ersteller: a.ersteller,
    versendet_am: a.versendet_am,
    nachfass: { naechstes_am: null },
  };
}

export const PRODUKTGRUPPEN: Produktgruppe[] = [
  { id: 1, code: 'leuchten', name: 'Leuchten', aktiv: true },
  { id: 2, code: 'lichtsteuerung', name: 'Lichtsteuerung', aktiv: true },
  { id: 3, code: 'zubehoer', name: 'Zubehör', aktiv: true },
];

export function testAehnliche(extra: Partial<AehnlichePosition> = {}): AehnlichePosition {
  return {
    angebot: { id: 3, nummer: 'A-2627-003', datum: '2026-11-12', status: 'angenommen' },
    firma: { id: 15, name: 'Beta Bau AG' },
    gleicher_artikel: false,
    aehnlichkeit: 0.71,
    artikel_id: null,
    produktgruppe: null,
    text: 'LED-Hallenstrahler 150 W',
    menge: 20,
    einheit: 'Stk',
    vk_einzel: 189,
    rabatt_pct: 5,
    vk_einzel_netto: 179.55,
    ek_einzel: 120,
    faktor: null,
    marge_pct: 33.17,
    ...extra,
  };
}

export function testMindestmargeFreigabe(id: number, extra: Partial<FreigabeAusgabe> = {}): FreigabeAusgabe {
  return {
    id,
    typ: 'mindestmarge',
    status: 'offen',
    erforderliches_recht: 'angebot.marge_freigeben',
    daten: {
      stand: 'abc',
      vk_netto: 1548,
      ek_netto: 1300,
      marge_pct: 16,
      min_marge_pct_optional: null,
      mindestmarge_pct: 20,
      gruende: ['marge_zu_niedrig'],
      anzahl_ohne_ek: 0,
      angebot_nummer: 'A-2627-005',
      begruendung: 'Folgeauftrag in Aussicht',
    },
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

const NICHT_GEFUNDEN: [number, unknown] = [404, { code: 'nicht_gefunden', meldung: 'x', details: null }];

/**
 * Routen-Attrappe für Angebote. `angebote` ist der Datenstand; Schreibende Aufrufe landen im Protokoll.
 * Mit `eigene` lassen sich einzelne Antworten vorgeben (z. B. Fehler).
 */
export function angebotRouten(
  protokoll: TestAnfrage[],
  angebote: Angebot[],
  o: { eigene?: (a: TestAnfrage) => [number, unknown] | undefined; aehnliche?: AehnlichePosition[] } = {},
) {
  const daten = new Map(angebote.map((a) => [a.id, a]));
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const eigen = o.eigene?.(a);
    if (eigen) return eigen;
    if (a.pfad === '/angebote' && a.methode === 'GET') return [200, seite([...daten.values()].map(kurz))];
    if (a.pfad === '/produktgruppen' && a.methode === 'GET') return [200, PRODUKTGRUPPEN];
    if (a.pfad === '/angebotspositionen/aehnliche' && a.methode === 'GET') return [200, o.aehnliche ?? []];
    const m = a.pfad.match(/^\/angebote\/(\d+)(\/[a-z-]+)?$/);
    if (m) {
      const angebot = daten.get(Number(m[1]));
      if (!angebot) return NICHT_GEFUNDEN;
      if (!m[2] && a.methode === 'GET') return [200, angebot];
      if (!m[2] && a.methode === 'PATCH') {
        const neu = { ...angebot, ...(a.body as object), geaendert_am: '2026-12-22T11:00:00Z' } as Angebot;
        daten.set(angebot.id, neu);
        return [200, neu];
      }
      if (m[2] === '/positionen' && a.methode === 'PUT') {
        const neu = { ...angebot, status: 'entwurf' as const, geaendert_am: '2026-12-22T12:00:00Z' };
        daten.set(angebot.id, neu);
        return [200, neu];
      }
    }
    return undefined;
  };
}

/** Ansprechpartner einer Firma (GET /firmen/{id}/ansprechpartner), synthetisch. */
export function testAnsprechpartner(beschaeftigungId: number, name: string, email: string | null = 'kontakt@example.invalid'): AnsprechpartnerAusgabe {
  const [vorname = '', nachname = name] = name.split(' ');
  return {
    beschaeftigung_id: beschaeftigungId,
    person: { id: beschaeftigungId + 1000, name },
    anrede: null,
    titel: null,
    vorname,
    nachname,
    mobil: null,
    funktion: null,
    abteilung: null,
    telefon: null,
    email,
    ist_hauptkontakt: false,
    von: null,
    bis: null,
    aktuell: true,
  };
}

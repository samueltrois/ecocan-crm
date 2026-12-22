// Synthetische Projekt-Testdaten nach API-Vertrag Block P, Scheibe A.
import type { ProjektAusgabe } from '../api/typen';

export function testProjekt(id: number, name: string, extra: Partial<ProjektAusgabe> = {}): ProjektAusgabe {
  return {
    id,
    nummer: `P-2627-${String(id).padStart(3, '0')}`,
    fremdreferenz: null,
    name,
    beschreibung: null,
    phase: { code: 'anfrage', bezeichnung: 'Anfrage' },
    phase_seit: '2026-12-01',
    ist_offen: true,
    ist_pipeline: true,
    verantwortlich: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    vertriebsweg: null,
    rechnungsempfaenger: null,
    lead_quelle: null,
    tippgeber_firma: null,
    tippgeber_person: null,
    budgetpreis: null,
    wahrscheinlichkeit_pct: null,
    marge_pct: null,
    vergabemonat: null,
    umsetzung_von: null,
    umsetzung_bis: null,
    gewichteter_umsatz: null,
    erwartete_marge: null,
    erwartete_marge_gewichtet: null,
    ki_wahrscheinlichkeit_pct: null,
    ki_begruendung: null,
    ki_bewertet_am: null,
    wiedervorlage_am: '2027-01-15',
    wiedervorlage_notiz: null,
    wiedervorlage_ueberfaellig: false,
    verlustgrund: null,
    mitbewerber: null,
    mitbewerber_vorschlag: null,
    vergabepreis: null,
    beteiligte: [],
    provisionen: [],
    erstellt_am: '2026-12-01T09:00:00Z',
    erstellt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    geaendert_am: '2026-12-01T09:00:00Z',
    ...extra,
  };
}

export function seite<T>(eintraege: T[], gesamt = eintraege.length) {
  return { eintraege, gesamt, seite: 1, pro_seite: 200 };
}

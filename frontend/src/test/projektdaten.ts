// Synthetische Projekt-Testdaten nach API-Vertrag Block P, Scheibe A.
import type { Aufgabe, Ausschreibung, Foerderung, Rechnung, ProjektAusgabe, Reklamation, WiedervorlageEintrag } from '../api/typen';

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
    verbrauch_alt_kwh_jahr: null,
    verbrauch_neu_kwh_jahr: null,
    co2_faktor_g_kwh: null,
    als_referenz_freigegeben: false,
    einsparung_kwh_jahr: null,
    einsparung_co2_kg_jahr: null,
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

// Block P, Scheibe B (synthetisch) [P-08] [P-10] [P-12] [P-14]
export function testAufgabe(id: number, titel: string, extra: Partial<Aufgabe> = {}): Aufgabe {
  return {
    id,
    art: 'aufgabe',
    titel,
    beschreibung: null,
    faellig_am: '2027-01-10',
    beginn: null,
    ende: null,
    ort: null,
    faellig: '2027-01-10',
    ueberfaellig: false,
    verantwortlich: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    projekt: null,
    firma: null,
    person: null,
    erledigt_am: null,
    erledigt: false,
    outlook_event_id: null,
    outlook_sync_am: null,
    erstellt_am: '2026-12-01T09:00:00Z',
    erstellt_von: null,
    geaendert_am: '2026-12-01T09:00:00Z',
    ...extra,
  };
}

export function testWiedervorlage(projektId: number, name: string, extra: Partial<WiedervorlageEintrag> = {}): WiedervorlageEintrag {
  return {
    projekt_id: projektId,
    nummer: `P-2627-${String(projektId).padStart(3, '0')}`,
    name,
    phase: { code: 'angebot', bezeichnung: 'Angebot' },
    verantwortlich: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    auftraggeber: null,
    wiedervorlage_am: '2026-12-22',
    wiedervorlage_notiz: null,
    ueberfaellig: false,
    ueberfaellig_tage: 0,
    budgetpreis: null,
    ...extra,
  };
}

export function testRechnung(id: number, art: 'ausgang' | 'eingang', betrag: number, extra: Partial<Rechnung> = {}): Rechnung {
  return {
    id,
    art,
    nummer: `RE-2026-${String(id).padStart(4, '0')}`,
    firma: art === 'ausgang' ? { id: 5, name: 'Testbau Nord GmbH' } : { id: 20, name: 'Leuchten Beispiel KG' },
    projekt: { id: 7, nummer: 'P-2627-007', name: 'Hallenbeleuchtung Nord' },
    rechnungsdatum: '2026-12-01',
    betrag_netto: betrag,
    ist_gutschrift: betrag < 0,
    geschaeftsjahr: 2026,
    quelle: 'manuell',
    erstellt_am: '2026-12-01T09:00:00Z',
    geaendert_am: '2026-12-01T09:00:00Z',
    ...extra,
  };
}

export function testAusschreibung(id: number, bezeichnung: string, extra: Partial<Ausschreibung> = {}): Ausschreibung {
  return {
    id,
    projekt: { id: 7, nummer: 'P-2627-007', name: 'Hallenbeleuchtung Nord' },
    bezeichnung,
    ausschreibende_firma: null,
    abgabefrist: '2027-01-20T12:00:00+01:00',
    erinnerung_tage_vorher: [7, 2],
    abgegeben_am: null,
    notiz: null,
    tage_bis_frist: 29,
    status: 'offen',
    erstellt_am: '2026-12-01T09:00:00Z',
    geaendert_am: '2026-12-01T09:00:00Z',
    ...extra,
  };
}

// Block P, Scheibe C (synthetisch) [P-17] [P-18]
export function testFoerderung(id: number, extra: Partial<Foerderung> = {}): Foerderung {
  return {
    id,
    projekt: { id: 7, nummer: 'P-2627-007', name: 'Hallenbeleuchtung Nord' },
    programm: { code: 'beispielprogramm', bezeichnung: 'Beispielprogramm Licht' },
    status: 'geplant',
    frist_antrag: '2027-02-01',
    frist_nachweis: null,
    betrag_beantragt: 12000,
    betrag_bewilligt: null,
    notiz: null,
    naechste_frist: { art: 'antrag', datum: '2027-02-01', tage: 41 },
    erstellt_am: '2026-12-01T09:00:00Z',
    geaendert_am: '2026-12-01T09:00:00Z',
    ...extra,
  };
}

export function testReklamation(id: number, extra: Partial<Reklamation> = {}): Reklamation {
  return {
    id,
    art: 'reklamation',
    firma: { id: 5, name: 'Testbau Nord GmbH' },
    projekt: { id: 7, nummer: 'P-2627-007', name: 'Hallenbeleuchtung Nord' },
    lieferung_id: null,
    lieferant: null,
    gemeldet_am: '2026-12-20',
    beschreibung: 'Zwei Leuchten flackern',
    status: 'offen',
    offen: true,
    erledigt_am: null,
    verantwortlich: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    dokumente: 0,
    erstellt_am: '2026-12-20T09:00:00Z',
    geaendert_am: '2026-12-20T09:00:00Z',
    ...extra,
  };
}

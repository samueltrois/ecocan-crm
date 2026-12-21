import type { FirmaAusgabe } from '../api/typen';

// Synthetische Testdaten
export function testFirma(id: number, name: string, extra: Partial<FirmaAusgabe> = {}): FirmaAusgabe {
  return {
    id,
    name,
    ist_gemeinde: false,
    uid: null,
    firmenbuchnummer: null,
    konzern: null,
    strasse: null,
    plz: '1010',
    ort: 'Wien',
    land: 'AT',
    telefon: null,
    email: null,
    website: null,
    status: { code: 'interesse', bezeichnung: 'Interesse' },
    naechster_kontakt: '2027-01-15',
    klassifizierung: null,
    lead_quelle: null,
    typen: [{ code: 'kunde', bezeichnung: 'Kunde' }],
    betreuer: null,
    aktiv: true,
    ...extra,
  };
}


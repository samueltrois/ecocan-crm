import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { LeadAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

// Synthetische Testdaten
function lead(id: number, extra: Partial<LeadAusgabe> = {}): LeadAusgabe {
  return {
    id,
    eingang_am: '2026-12-20T09:00:00Z',
    kanal: 'sprachnotiz',
    quelle: { code: 'kundentipp', bezeichnung: 'Kundentipp' },
    tippgeber_firma: { id: 5, name: 'Testbau Nord GmbH' },
    tippgeber_person: { id: 8, name: 'Herr Tippmann' },
    firmenname: 'Musterhallen GmbH',
    kontaktname: null,
    email: null,
    telefon: '+43111222',
    nachricht: 'baut neue Halle',
    firma: null,
    projekt_id: null,
    zugewiesen_an: null,
    status: 'neu',
    erstellt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    erstellt_am: '2026-12-20T09:00:00Z',
    geaendert_am: '2026-12-20T09:00:00Z',
    ...extra,
  };
}

function routen(protokoll: TestAnfrage[], o: { patch?: () => [number, unknown]; detail?: LeadAusgabe } = {}) {
  let aktuell = o.detail ?? lead(4);
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/leads' && a.methode === 'GET') {
      return [200, { eintraege: [aktuell], gesamt: 1, seite: 1, pro_seite: 20 }];
    }
    if (a.pfad === '/leads/4' && a.methode === 'GET') return [200, aktuell];
    if (a.pfad === '/leads/4' && a.methode === 'PATCH') {
      if (o.patch) return o.patch();
      aktuell = { ...aktuell, ...(a.body as Partial<LeadAusgabe>) };
      return [200, aktuell];
    }
    return undefined;
  };
}

const listenAbfragen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/leads' && a.methode === 'GET');

describe('k12: Leads-Eingang', () => {
  it('k12 k21: Liste zeigt Kundentipp mit Tippgeber, Standardfilter Status neu', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/leads');
    const karte = within(await screen.findByTestId('lead'));
    expect(karte.getByText('Musterhallen GmbH')).toBeInTheDocument();
    expect(karte.getByText('Kundentipp')).toBeInTheDocument();
    expect(karte.getByText('Tipp von Testbau Nord GmbH')).toBeInTheDocument();
    expect(karte.getByText(de.leads.status.neu)).toBeInTheDocument();
    expect(listenAbfragen(protokoll)[0]?.parameter.get('status')).toBe('neu');
  });

  it('k12: Filter nach Status und Lead-Quelle gehen an die API', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/leads');
    await screen.findByTestId('lead');
    await waitFor(() => expect(screen.getByLabelText(de.leads.filter.quelle)).toHaveTextContent('Kundentipp'));
    await user.selectOptions(screen.getByLabelText(de.leads.filter.quelle), 'kundentipp');
    await waitFor(() => expect(listenAbfragen(protokoll).at(-1)?.parameter.get('quelle')).toBe('kundentipp'));
    await user.selectOptions(screen.getByLabelText(de.leads.filter.status), 'alle');
    await waitFor(() => expect(listenAbfragen(protokoll).at(-1)?.parameter.has('status')).toBe(false));
    expect(listenAbfragen(protokoll).at(-1)?.parameter.get('quelle')).toBe('kundentipp');
  });

  it('k12 k21: Detail zeigt Verweis auf Tippgeber-Firma und -Person', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/leads');
    await user.click(await screen.findByRole('button', { name: 'Lead Musterhallen GmbH öffnen' }));
    const detail = within(await screen.findByTestId('lead-detail'));
    expect(detail.getByTestId('tippgeber-firma')).toHaveAttribute('href', '/firmen/5');
    expect(detail.getByTestId('tippgeber-person')).toHaveAttribute('href', '/personen/8');
    expect(detail.getByText('baut neue Halle')).toBeInTheDocument();
    expect(detail.getByText(de.leads.kanal.sprachnotiz)).toBeInTheDocument();
    expect(detail.getByRole('link', { name: '+43111222' })).toHaveAttribute('href', 'tel:+43111222');
  });

  it('k12: Status ändern sendet PATCH und lädt die Liste neu', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    const detail = within(await screen.findByTestId('lead-detail'));
    await user.selectOptions(detail.getByLabelText(de.leads.statusAendern), 'in_bearbeitung');
    await user.click(detail.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ status: 'in_bearbeitung' }));
    expect(await detail.findByRole('status')).toHaveTextContent(de.leads.statusGespeichert);
    await waitFor(() => expect(listenAbfragen(protokoll).length).toBeGreaterThanOrEqual(2));
  });

  it('k12: 409 lead_umgewandelt wird verständlich gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { patch: () => [409, { code: 'lead_umgewandelt', meldung: 'x', details: null }] }),
    });
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    const detail = within(await screen.findByTestId('lead-detail'));
    await user.selectOptions(detail.getByLabelText(de.leads.statusAendern), 'verworfen');
    await user.click(detail.getByRole('button', { name: de.allgemein.speichern }));
    expect(await detail.findByRole('alert')).toHaveTextContent(de.fehler.api.lead_umgewandelt);
  });

  it('k12: ohne firma.bearbeiten kein Status-Ändern', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.vorschlagen']), routen: routen([]) });
    appRendern('/leads?lead=4');
    await screen.findByTestId('lead-detail');
    expect(screen.queryByLabelText(de.leads.statusAendern)).not.toBeInTheDocument();
  });

  it('k12: umgewandelter Lead hat keine Statusänderung', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], { detail: lead(4, { status: 'umgewandelt' }) }) });
    appRendern('/leads?lead=4');
    await screen.findByTestId('lead-detail');
    expect(screen.queryByLabelText(de.leads.statusAendern)).not.toBeInTheDocument();
  });

  it('k12 t01: am Handy (375 px) öffnet das Detail als Blatt von unten', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/leads');
    await user.click(await screen.findByRole('button', { name: 'Lead Musterhallen GmbH öffnen' }));
    expect(await screen.findByTestId('lead-detail')).toBeInTheDocument();
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });
});

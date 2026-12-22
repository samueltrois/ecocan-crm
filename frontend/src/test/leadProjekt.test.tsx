import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { LeadAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

// Synthetischer Kundentipp
function lead(extra: Partial<LeadAusgabe> = {}): LeadAusgabe {
  return {
    id: 4,
    eingang_am: '2026-12-21T09:00:00Z',
    kanal: 'sprachnotiz',
    quelle: { code: 'kundentipp', bezeichnung: 'Kundentipp' },
    tippgeber_firma: { id: 5, name: 'Testbau Nord GmbH' },
    tippgeber_person: null,
    firmenname: 'Musterhallen Bau GmbH',
    kontaktname: null,
    email: null,
    telefon: null,
    nachricht: 'neue Halle',
    firma: null,
    projekt_id: null,
    zugewiesen_an: null,
    status: 'neu',
    erstellt_von: null,
    erstellt_am: '2026-12-21T09:00:00Z',
    geaendert_am: '2026-12-21T09:00:00Z',
    dubletten_hinweis: [{ id: 5, name: 'Musterhallen Bau GmbH', plz: '8010', ort: 'Graz', grund: 'name', aehnlichkeit: 0.9, sichtbar: true }],
    ...extra,
  };
}

function routen(protokoll: TestAnfrage[]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/leads' && a.methode === 'GET') return [200, { eintraege: [lead()], gesamt: 1, seite: 1, pro_seite: 20 }];
    if (a.pfad === '/leads/4' && a.methode === 'GET') return [200, lead()];
    if (a.pfad === '/leads/4/umwandeln') {
      const mitProjekt = Boolean((a.body as { projekt?: unknown }).projekt);
      return [200, { lead: lead({ status: 'umgewandelt' }), ergebnis: 'umgewandelt', firma: { id: 5, name: 'Musterhallen Bau GmbH' }, freigabe_id: null, verlauf_id: 12, projekt_id: mitProjekt ? 7 : null }];
    }
    return undefined;
  };
}

const umwandeln = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/leads/4/umwandeln');

describe('k12 k21 p03: Lead umwandeln mit Projekt', () => {
  it('k12 k21: mit Projekt sendet Name, Phase, Verantwortlichen und Wiedervorlage, aber weder Lead-Quelle noch Tippgeber (übernimmt der Server)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    await user.click(await screen.findByRole('button', { name: de.leads.dubletten.verwenden }));
    const bereich = within(await screen.findByTestId('lead-umwandeln'));
    await user.click(bereich.getByLabelText(de.projekte.lead.mitProjekt));
    const projekt = within(bereich.getByTestId('lead-projekt'));
    expect(projekt.getByText(new RegExp(de.projekte.lead.hinweis.slice(0, 30)))).toBeInTheDocument();
    expect(projekt.getByLabelText(de.projekte.felder.name, { exact: false })).toHaveValue('Musterhallen Bau GmbH');
    // Pflicht: Wiedervorlage bei offener Phase
    await user.click(bereich.getByRole('button', { name: de.leads.umwandeln.ausfuehren }));
    expect(projekt.getByText(de.projekte.pflicht.wiedervorlage)).toBeInTheDocument();
    expect(umwandeln(protokoll)).toHaveLength(0);
    fireEvent.change(projekt.getByLabelText(de.projekte.felder.wiedervorlageAm, { exact: false }), { target: { value: '2027-01-20' } });
    await user.click(bereich.getByRole('button', { name: de.leads.umwandeln.ausfuehren }));
    await waitFor(() => expect(umwandeln(protokoll)).toHaveLength(1));
    const body = umwandeln(protokoll)[0]?.body as { projekt: Record<string, unknown> };
    expect(body).toMatchObject({ firma_id: 5, firma: null, notiz_uebernehmen: true });
    expect(body.projekt).toEqual({
      name: 'Musterhallen Bau GmbH',
      phase: 'anfrage',
      verantwortlich_id: 1,
      wiedervorlage_am: '2027-01-20',
      vertriebsweg: null,
      budgetpreis: null,
      wahrscheinlichkeit_pct: null,
    });
    expect(body.projekt).not.toHaveProperty('lead_quelle');
    expect(body.projekt).not.toHaveProperty('tippgeber_firma_id');
    const ergebnis = await screen.findByTestId('umwandlung-ergebnis');
    expect(within(ergebnis).getByRole('link', { name: de.projekte.lead.zumProjekt })).toHaveAttribute('href', '/projekte/7');
  });

  it('r01: ohne projekt.bearbeiten keine Projekt-Option; ohne Häkchen kein Feld projekt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF.filter((r) => r !== 'projekt.bearbeiten')), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    await user.click(await screen.findByRole('button', { name: de.leads.dubletten.verwenden }));
    const bereich = within(await screen.findByTestId('lead-umwandeln'));
    expect(bereich.queryByLabelText(de.projekte.lead.mitProjekt)).not.toBeInTheDocument();
    await user.click(bereich.getByRole('button', { name: de.leads.umwandeln.ausfuehren }));
    await waitFor(() => expect(umwandeln(protokoll)).toHaveLength(1));
    expect(umwandeln(protokoll)[0]?.body).toEqual({ firma_id: 5, firma: null, notiz_uebernehmen: true });
  });
});

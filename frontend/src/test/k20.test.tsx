import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { LeadAusgabe } from '../api/typen';
import { apiAttrappe, auswahlBereit, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const RECHTE_INNENDIENST = ['firma.lesen_alle', 'firma.anlegen', 'firma.bearbeiten', 'firma.vorschlagen'];

// Synthetische Website-Anfrage
function lead(extra: Partial<LeadAusgabe> = {}): LeadAusgabe {
  return {
    id: 4,
    eingang_am: '2026-12-21T09:00:00Z',
    kanal: 'website',
    quelle: { code: 'website', bezeichnung: 'Website' },
    tippgeber_firma: null,
    tippgeber_person: null,
    firmenname: 'Musterhallen Bau GmbH',
    kontaktname: 'Max Beispiel',
    email: 'max@musterhallen.example',
    telefon: '+43316000111',
    nachricht: 'Bitte um Angebot Hallenbeleuchtung',
    firma: null,
    projekt_id: null,
    zugewiesen_an: null,
    status: 'neu',
    erstellt_von: null,
    erstellt_am: '2026-12-21T09:00:00Z',
    geaendert_am: '2026-12-21T09:00:00Z',
    dubletten_hinweis: [
      { id: 5, name: 'Musterhallen Bau GmbH', plz: '8010', ort: 'Graz', grund: 'email_domain', aehnlichkeit: null, sichtbar: true },
      { id: null, name: 'Musterhallen Bau KG', plz: '1010', ort: 'Wien', grund: 'name', aehnlichkeit: 0.71, sichtbar: false },
    ],
    ...extra,
  };
}

function routen(protokoll: TestAnfrage[], umwandeln?: (a: TestAnfrage, n: number) => [number, unknown]) {
  let n = 0;
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/leads' && a.methode === 'GET') return [200, { eintraege: [lead()], gesamt: 1, seite: 1, pro_seite: 20 }];
    if (a.pfad === '/leads/4' && a.methode === 'GET') return [200, lead()];
    if (a.pfad === '/leads/4/umwandeln') {
      n += 1;
      return (
        umwandeln?.(a, n) ?? [
          200,
          { lead: lead({ status: 'umgewandelt' }), ergebnis: 'umgewandelt', firma: { id: 5, name: 'Musterhallen Bau GmbH' }, freigabe_id: null, verlauf_id: 12 },
        ]
      );
    }
    if (a.pfad === '/konzerne') return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 200 }];
    return undefined;
  };
}

const umwandelnAnfragen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/leads/4/umwandeln');

describe('k20: Website-Anfragen als Lead', () => {
  it('k20: Lead zeigt Dublettenhinweis; nicht sichtbare Firmen ohne Link', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/leads?lead=4');
    const hinweis = within(await screen.findByTestId('lead-dubletten'));
    const zeilen = hinweis.getAllByTestId('lead-dublette');
    expect(within(zeilen[0] as HTMLElement).getByRole('link', { name: 'Musterhallen Bau GmbH' })).toHaveAttribute('href', '/firmen/5');
    expect(within(zeilen[0] as HTMLElement).getByText(de.leads.dubletten.grund.email_domain)).toBeInTheDocument();
    expect(within(zeilen[1] as HTMLElement).queryByRole('link')).not.toBeInTheDocument();
    expect(within(zeilen[1] as HTMLElement).getByText(de.treffer.nichtSichtbar)).toBeInTheDocument();
  });

  it('k20: „Diese Firma verwenden“ wandelt in die vorhandene Firma um (firma_id, Notiz übernehmen)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    await user.click(await screen.findByRole('button', { name: de.leads.dubletten.verwenden }));
    const bereich = within(await screen.findByTestId('lead-umwandeln'));
    expect(bereich.getByTestId('sprachnotiz-firma')).toHaveTextContent('Musterhallen Bau GmbH');
    await user.click(bereich.getByRole('button', { name: de.leads.umwandeln.ausfuehren }));
    await waitFor(() =>
      expect(umwandelnAnfragen(protokoll)[0]?.body).toEqual({ firma_id: 5, firma: null, notiz_uebernehmen: true }),
    );
    expect(await screen.findByTestId('umwandlung-ergebnis')).toHaveTextContent(de.leads.umwandeln.umgewandelt);
  });

  it('k20 k03: neue Firma aus dem Lead; 409 aehnliche_firmen verlangt Bestätigung, dann erneut mit aehnliche_bestaetigt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen(protokoll, (_a, n) =>
        n === 1
          ? [409, { code: 'aehnliche_firmen', meldung: 'x', details: { treffer: [{ id: 5, name: 'Musterhallen Bau GmbH', plz: '8010', ort: 'Graz', aehnlichkeit: 0.9, sichtbar: true }] } }]
          : [201, { lead: lead({ status: 'umgewandelt' }), ergebnis: 'umgewandelt', firma: { id: 66, name: 'Musterhallen Bau GmbH' }, freigabe_id: null, verlauf_id: 13 }],
      ),
    });
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    await user.click(await screen.findByRole('button', { name: de.leads.umwandeln.knopf }));
    const bereich = within(await screen.findByTestId('lead-umwandeln'));
    // vorausgefüllt aus der Anfrage
    expect(bereich.getByLabelText(de.firmaFormular.name, { exact: false })).toHaveValue('Musterhallen Bau GmbH');
    expect(bereich.getByLabelText(de.firmaFormular.telefon)).toHaveValue('+43316000111');
    await user.selectOptions(await auswahlBereit(bereich.getByLabelText(de.firmaFormular.status, { exact: false })), 'interesse');
    fireEvent.change(bereich.getByLabelText(de.firmaFormular.naechsterKontakt, { exact: false }), { target: { value: '2027-01-15' } });
    await user.click(bereich.getByRole('button', { name: de.leads.umwandeln.ausfuehren }));
    expect(await bereich.findByTestId('umwandeln-aehnliche')).toBeInTheDocument();
    expect(bereich.getByRole('button', { name: de.leads.umwandeln.ausfuehren })).toBeDisabled();
    await user.click(bereich.getByLabelText(de.firmaAnlegen.bestaetigen));
    await user.click(bereich.getByRole('button', { name: de.leads.umwandeln.ausfuehren }));
    await waitFor(() => expect(umwandelnAnfragen(protokoll)).toHaveLength(2));
    expect(umwandelnAnfragen(protokoll)[0]?.body).toMatchObject({ firma_id: null, firma: { name: 'Musterhallen Bau GmbH', lead_quelle: 'website', aehnliche_bestaetigt: false } });
    expect(umwandelnAnfragen(protokoll)[1]?.body).toMatchObject({ firma: { aehnliche_bestaetigt: true, status: 'interesse', naechster_kontakt: '2027-01-15' } });
    expect(await screen.findByTestId('umwandlung-ergebnis')).toHaveTextContent('Musterhallen Bau GmbH');
  });

  it('k20 k04: ohne firma.anlegen wird es eine Freigabe (freigabe_beantragt)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, () => [200, { lead: lead({ status: 'in_bearbeitung' }), ergebnis: 'freigabe_beantragt', firma: null, freigabe_id: 9, verlauf_id: null }]),
    });
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    await user.click(await screen.findByRole('button', { name: de.leads.umwandeln.knopf }));
    const bereich = within(await screen.findByTestId('lead-umwandeln'));
    await user.click(bereich.getByRole('radio', { name: de.leads.umwandeln.neu }));
    expect(bereich.getByTestId('umwandeln-vorschlag-hinweis')).toBeInTheDocument();
    await user.selectOptions(await auswahlBereit(bereich.getByLabelText(de.firmaFormular.status, { exact: false })), 'interesse');
    fireEvent.change(bereich.getByLabelText(de.firmaFormular.naechsterKontakt, { exact: false }), { target: { value: '2027-01-15' } });
    await user.click(bereich.getByRole('button', { name: de.leads.umwandeln.vorschlagen }));
    const ergebnis = await screen.findByTestId('umwandlung-ergebnis');
    expect(ergebnis).toHaveTextContent(de.leads.umwandeln.freigabeBeantragt);
    expect(within(ergebnis).getByRole('link')).toHaveAttribute('href', '/freigaben/meine');
  });

  it('k20 k02: 409 dublette_uid sperrt die Umwandlung und zeigt die vorhandene Firma', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen([], () => [409, { code: 'dublette_uid', meldung: 'x', details: { feld: 'uid', wert: 'ATU99000002', treffer: [{ id: 5, name: 'Musterhallen Bau GmbH', plz: '8010', ort: 'Graz', aehnlichkeit: 1, sichtbar: true }] } }]),
    });
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    await user.click(await screen.findByRole('button', { name: de.leads.umwandeln.knopf }));
    const bereich = within(await screen.findByTestId('lead-umwandeln'));
    await user.selectOptions(await auswahlBereit(bereich.getByLabelText(de.firmaFormular.status, { exact: false })), 'interesse');
    fireEvent.change(bereich.getByLabelText(de.firmaFormular.naechsterKontakt, { exact: false }), { target: { value: '2027-01-15' } });
    await user.click(bereich.getByRole('button', { name: de.leads.umwandeln.ausfuehren }));
    expect(await bereich.findByRole('alert')).toHaveTextContent(de.fehler.api.dublette_uid);
    expect(bereich.getByTestId('umwandeln-dublette')).toHaveTextContent('Musterhallen Bau GmbH');
  });
});

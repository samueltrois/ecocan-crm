import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';

// Synthetische Testdaten
const KONZERN = { id: 3, name: 'Muster Holding', notiz: 'Dachgesellschaft', anzahl_firmen: 2, name_normalisiert: 'muster' };
const GESELLSCHAFTEN = [
  testFirma(1, 'Muster Licht GmbH', { konzern: { id: 3, name: 'Muster Holding' } }),
  testFirma(2, 'Muster Bau GmbH', { konzern: { id: 3, name: 'Muster Holding' }, ort: 'Graz', plz: '8010' }),
];

function routen(protokoll: TestAnfrage[], extra: (a: TestAnfrage) => [number, unknown] | undefined = () => undefined) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const sonder = extra(a);
    if (sonder) return sonder;
    if (a.pfad === '/konzerne' && a.methode === 'GET') return [200, { eintraege: [KONZERN], gesamt: 1, seite: 1, pro_seite: 50 }];
    if (a.pfad === '/konzerne' && a.methode === 'POST') return [201, { ...KONZERN, id: 4, name: 'Neu Gruppe', anzahl_firmen: 0 }];
    if (a.pfad === '/konzerne/3') return [200, KONZERN];
    if (a.pfad === '/konzerne/3/firmen') return [200, { eintraege: GESELLSCHAFTEN, gesamt: 2, seite: 1, pro_seite: 50 }];
    if (a.pfad === '/konzerne/4') return [200, { ...KONZERN, id: 4, name: 'Neu Gruppe', anzahl_firmen: 0 }];
    if (a.pfad === '/konzerne/4/firmen') return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 50 }];
    // Konzernumsatz [K-06] [W-02] steht in k06Konzernumsatz.test.tsx; hier antwortet der Server mit 403
    if (a.pfad === '/auswertungen/umsatz-marge') return [403, { code: 'keine_berechtigung', meldung: 'x', details: { recht: 'auswertung.alle' } }];
    return undefined;
  };
}

describe('k06: Konzerne', () => {
  it('k06: Konzernliste ist über die Navigation erreichbar und zeigt Anzahl der Gesellschaften', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/konzerne');
    expect(within(await screen.findByTestId('seitenleiste')).getByRole('link', { name: de.ansichten.konzerne.titel })).toHaveAttribute(
      'href',
      '/konzerne',
    );
    const karte = within(await screen.findByTestId('konzern'));
    expect(karte.getByRole('link', { name: 'Muster Holding' })).toHaveAttribute('href', '/konzerne/3');
    expect(karte.getByText('2 Gesellschaften')).toBeInTheDocument();
  });

  it('k06: Konzern zeigt seine Gesellschaften als eigene Firmen; antwortet die Auswertung mit 403, fehlt die Kachel Konzernumsatz', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/konzerne/3');
    expect(await screen.findByRole('heading', { level: 1, name: 'Muster Holding' })).toBeInTheDocument();
    const firmen = await screen.findAllByTestId('konzern-firma');
    expect(firmen).toHaveLength(2);
    expect(within(firmen[0] as HTMLElement).getByRole('link', { name: 'Muster Licht GmbH' })).toHaveAttribute('href', '/firmen/1');
    expect(within(firmen[1] as HTMLElement).getByRole('link', { name: 'Muster Bau GmbH' })).toHaveAttribute('href', '/firmen/2');
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/auswertungen/umsatz-marge').length).toBeGreaterThan(0));
    await new Promise((r) => setTimeout(r, 0));
    expect(screen.queryByTestId('konzernumsatz')).not.toBeInTheDocument();
    expect(screen.queryByText(/€|EUR/)).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('k06: neuen Konzern anlegen (firma.bearbeiten) und 409 konzern_vorhanden melden', async () => {
    const protokoll: TestAnfrage[] = [];
    let erster = true;
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, (a) => {
        if (a.pfad === '/konzerne' && a.methode === 'POST' && erster) {
          erster = false;
          return [409, { code: 'konzern_vorhanden', meldung: 'x', details: { treffer: [{ id: 3, name: 'Muster Holding' }] } }];
        }
        return undefined;
      }),
    });
    const user = userEvent.setup();
    appRendern('/konzerne');
    await user.click(await screen.findByRole('button', { name: de.konzerne.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.konzerne.name, { exact: false }), 'Muster Holding AG');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    const meldung = await dialog.findByRole('alert');
    expect(meldung).toHaveTextContent(de.fehler.api.konzern_vorhanden);
    expect(within(meldung).getByRole('link', { name: 'Muster Holding' })).toHaveAttribute('href', '/konzerne/3');

    await user.clear(dialog.getByLabelText(de.konzerne.name, { exact: false }));
    await user.type(dialog.getByLabelText(de.konzerne.name, { exact: false }), 'Neu Gruppe');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    expect(await screen.findByRole('heading', { level: 1, name: 'Neu Gruppe' })).toBeInTheDocument();
    await waitFor(() =>
      expect(protokoll.filter((a) => a.pfad === '/konzerne' && a.methode === 'POST')[1]?.body).toEqual({ name: 'Neu Gruppe', notiz: null }),
    );
  });

  it('k06: ohne firma.bearbeiten kein Anlegen-Knopf', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.vorschlagen']), routen: routen([]) });
    appRendern('/konzerne');
    await screen.findByTestId('konzern');
    expect(screen.queryByRole('button', { name: de.konzerne.anlegen })).not.toBeInTheDocument();
  });
});

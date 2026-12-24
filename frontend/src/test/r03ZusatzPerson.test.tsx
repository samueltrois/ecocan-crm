// [R-03] Zusatzfelder an Person und Beschäftigung (Block R, R2; §14.8): Person-Detail, Beschäftigung bearbeiten
// (PATCH /beschaeftigungen/{id}), Ansprechpartner anlegen (POST /personen mit beschaeftigung) und Firmenwechsel.
// Gemockte API, synthetische Daten.
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { PersonAusgabe } from '../api/typen';
import type { FeldDefinition } from '../api/verwaltung';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';

const def = (id: number, objekt: FeldDefinition['objekt'], code: string, bezeichnung: string, datentyp: FeldDefinition['datentyp'], extra: Partial<FeldDefinition> = {}): FeldDefinition => ({
  id,
  objekt,
  code,
  bezeichnung,
  uebersetzungen: {},
  datentyp,
  auswahlliste: null,
  pflicht: false,
  aktiv: true,
  sortierung: 10,
  ...extra,
});

const DEFS = [
  def(1, 'person', 'geburtstag', 'Geburtstag', 'datum'),
  def(2, 'beschaeftigung', 'entscheider', 'Entscheider', 'ja_nein', { pflicht: true }),
];

function person(extra: Partial<PersonAusgabe> = {}): PersonAusgabe {
  return {
    id: 1,
    anrede: null,
    titel: null,
    vorname: 'Anna',
    nachname: 'Beispiel',
    name: 'Anna Beispiel',
    mobil: null,
    notiz: null,
    zusatzfelder: { geburtstag: '1980-05-04' },
    zusatzfelder_inaktiv: {},
    zusatzfelder_fehlend: [],
    beschaeftigungen: [
      {
        id: 7,
        person_id: 1,
        firma: { id: 5, name: 'Neue Testbau GmbH' },
        funktion: 'Einkauf',
        abteilung: null,
        telefon: null,
        email: null,
        ist_hauptkontakt: true,
        von: null,
        bis: null,
        aktuell: true,
        zusatzfelder: {},
        zusatzfelder_fehlend: ['entscheider'],
      },
    ],
    ...extra,
  };
}

function routen(protokoll: TestAnfrage[]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/felddefinitionen') return [200, DEFS.filter((d) => d.objekt === a.parameter.get('objekt'))];
    if (a.pfad === '/personen/1' && a.methode === 'GET') return [200, person()];
    if (a.pfad === '/personen/1' && a.methode === 'PATCH') return [200, person()];
    if (a.pfad === '/beschaeftigungen/7') return [200, person().beschaeftigungen[0]];
    if (a.pfad === '/firmen/5' && a.methode === 'GET') return [200, testFirma(5, 'Neue Testbau GmbH')];
    if (a.pfad === '/firmen/5/ansprechpartner') return [200, []];
    if (a.pfad === '/personen' && a.methode === 'POST') return [201, person()];
    if (a.pfad === '/konzerne') return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 200 }];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

describe('r03: Zusatzfelder an Person und Beschäftigung', () => {
  it('[R-03] Person-Detail zeigt Werte der Person und je Beschäftigung „Pflichtangabe fehlt“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/personen/1');
    expect(await screen.findByTestId('zusatzwert-geburtstag')).toHaveTextContent('04.05.1980');
    const karte = within(screen.getByTestId('beschaeftigung'));
    expect(await karte.findByTestId('zusatzfelder-fehlend')).toHaveTextContent('Pflichtangabe fehlt: Entscheider');
  });

  it('[R-03] Person bearbeiten: PATCH /personen/{id} mit nur dem geänderten Zusatzfeld', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/personen/1');
    await user.click(await screen.findByRole('button', { name: de.person.bearbeiten }));
    const dialog = within(await screen.findByRole('dialog'));
    fireEvent.change(await dialog.findByLabelText('Geburtstag'), { target: { value: '1980-05-14' } });
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/personen/1')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/personen/1')[0]?.body).toMatchObject({ zusatzfelder: { geburtstag: '1980-05-14' } });
  });

  it('[R-03] Beschäftigung: „Weitere Angaben bearbeiten“ prüft Pflicht und sendet PATCH /beschaeftigungen/{id}', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/personen/1');
    const karte = within(await screen.findByTestId('beschaeftigung'));
    await user.click(await karte.findByRole('button', { name: de.person.zusatzBearbeiten }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.selectOptions(await dialog.findByLabelText('Entscheider', { exact: false }), 'true');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/beschaeftigungen/7')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/beschaeftigungen/7')[0]?.body).toEqual({ zusatzfelder: { entscheider: true } });
  });

  it('[R-03] ohne firma.bearbeiten kein Bearbeiten der Beschäftigungs-Felder', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: routen([]) });
    appRendern('/personen/1');
    const karte = within(await screen.findByTestId('beschaeftigung'));
    await karte.findByTestId('zusatzfelder-fehlend');
    expect(karte.queryByRole('button', { name: de.person.zusatzBearbeiten })).not.toBeInTheDocument();
  });

  it('[R-03] Ansprechpartner anlegen: Pflichtfeld der Beschäftigung wird geprüft; POST /personen mit zusatzfelder für Person und Beschäftigung', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=ansprechpartner');
    await user.click(await screen.findByRole('button', { name: de.ansprechpartner.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.ansprechpartner.felder.nachname, { exact: false }), 'Neu');
    await dialog.findByText(de.ansprechpartner.zusatzBeschaeftigung);
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    expect(await dialog.findByText(de.fehler.api.zusatzfeld_pflicht)).toBeInTheDocument();
    expect(anfragen(protokoll, 'POST', '/personen')).toHaveLength(0);
    fireEvent.change(dialog.getByLabelText('Geburtstag'), { target: { value: '1990-01-02' } });
    await user.selectOptions(dialog.getByLabelText('Entscheider', { exact: false }), 'false');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/personen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/personen')[0]?.body).toMatchObject({
      nachname: 'Neu',
      zusatzfelder: { geburtstag: '1990-01-02' },
      beschaeftigung: { firma_id: 5, zusatzfelder: { entscheider: false } },
    });
  });
});

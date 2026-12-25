// [P-08] [P-07] Scheitert im Pflichtdialog das Laden einer Auswahl, steht das da, mit „Erneut laden“; Eingaben bleiben.
// Gemockte API, synthetische Daten.
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { ProjektAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, auswahlBereit, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testProjekt } from './projektdaten';

const FEHLER: [number, unknown] = [500, { code: 'intern', meldung: 'x', details: null }];

/** `pfad` scheitert `anzahl` Mal, danach antwortet die Attrappe wie sonst. */
function routen(protokoll: TestAnfrage[], projekt: ProjektAusgabe, pfad: string, anzahl: number) {
  let rest = anzahl;
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === pfad && rest > 0) {
      rest -= 1;
      return FEHLER;
    }
    return a.pfad === '/projekte/7' ? [200, projekt] : undefined;
  };
}
const patches = (p: TestAnfrage[]) => p.filter((a) => a.methode === 'PATCH').map((a) => a.body);

describe('p08: Ladefehler im Pflichtdialog', () => {
  it('[P-08] Personen: Meldung mit „Erneut laden“, auch nach zweitem Fehler; Eingaben bleiben, danach ein PATCH mit allem', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const projekt = testProjekt(7, 'Halle Nord', { phase: { code: 'verloren', bezeichnung: 'Verloren' }, ist_offen: false, verantwortlich: null, wiedervorlage_am: null });
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, projekt, '/benutzer/auswahl', 2) });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    const phase = (await screen.findAllByTestId('phase-auswahl'))[0] as HTMLElement;
    await within(phase).findByRole('option', { name: 'Angebot' });
    await user.selectOptions(phase, 'angebot');
    const dialog = within(await screen.findByTestId('phasen-dialog'));
    expect(await dialog.findByRole('alert')).toHaveTextContent(de.projekte.pflichtDialog.personenFehler);
    fireEvent.change(dialog.getByLabelText(de.projekte.felder.wiedervorlageAm, { exact: false }), { target: { value: '2027-01-20' } });
    await user.type(dialog.getByLabelText(de.projekte.felder.wiedervorlageNotiz), 'Rückruf');

    const anfragen = () => protokoll.filter((a) => a.pfad === '/benutzer/auswahl').length;
    const vorher = anfragen();
    await user.click(dialog.getByRole('button', { name: de.allgemein.erneutLaden }));
    await waitFor(() => expect(anfragen()).toBe(vorher + 1));
    await user.click(await dialog.findByRole('button', { name: de.allgemein.erneutLaden }));
    const person = await auswahlBereit(dialog.getByLabelText(de.projekte.felder.verantwortlich, { exact: false }));
    await within(person).findByRole('option', { name: 'Anna Beispiel (AB)' });
    expect(dialog.queryByText(de.projekte.pflichtDialog.personenFehler)).not.toBeInTheDocument();
    expect(patches(protokoll)).toHaveLength(0);

    await user.selectOptions(person, '2');
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    await waitFor(() => expect(patches(protokoll)).toEqual([{ phase: 'angebot', verantwortlich_id: 2, wiedervorlage_am: '2027-01-20', wiedervorlage_notiz: 'Rückruf' }]));
  });

  it('[P-07] Verlustgrund: Meldung mit „Erneut laden“; Vergabepreis und gespeicherter Grund bleiben', async () => {
    const protokoll: TestAnfrage[] = [];
    const projekt = testProjekt(7, 'Halle Nord', { phase: { code: 'verloren', bezeichnung: 'Verloren' }, ist_offen: false, verlustgrund: { code: 'preis', bezeichnung: 'Preis zu hoch' } });
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, projekt, '/auswahllisten', 1) });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    const verlust = within(await screen.findByTestId('projekt-verlust'));
    await user.click(verlust.getByRole('button', { name: de.projekte.verlust.bearbeiten }));
    expect(await verlust.findByRole('alert')).toHaveTextContent(de.projekte.verlust.gruendeFehler);
    await user.type(verlust.getByLabelText(de.projekte.verlust.vergabepreis), '105000');
    await user.click(verlust.getByRole('button', { name: de.allgemein.erneutLaden }));
    await waitFor(() => expect(verlust.getByLabelText(de.projekte.verlust.grund, { exact: false })).toHaveDisplayValue('Preis zu hoch'));
    expect(verlust.queryByRole('alert')).not.toBeInTheDocument();
    expect(verlust.getByLabelText(de.projekte.verlust.vergabepreis)).toHaveValue('105000');
  });
});

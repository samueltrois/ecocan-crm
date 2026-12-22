// [P-12] Ausschreibungen mit Abgabefrist und Erinnerung (gegen API-Vertrag Block P, Scheibe B, gemockt).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { erinnerungenLesen, fristStufe } from '../seiten/projekt/Ausschreibungen';
import { zeitpunktAusLokal } from '../werkzeuge/datum';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';
import { seite, testAusschreibung, testProjekt } from './projektdaten';

const LISTE = [
  testAusschreibung(1, 'LV Beleuchtung Halle 3', { tage_bis_frist: 2, ausschreibende_firma: { id: 5, name: 'Testbau Nord GmbH' } }),
  testAusschreibung(2, 'LV Außenbeleuchtung', { tage_bis_frist: 40 }),
  testAusschreibung(3, 'LV Parkdeck', { tage_bis_frist: -1, status: 'frist_abgelaufen' }),
  testAusschreibung(4, 'LV Büro', { status: 'abgegeben', abgegeben_am: '2026-12-20T10:00:00+01:00' }),
];

function routen(protokoll: TestAnfrage[], liste = LISTE) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, testProjekt(7, 'Hallenbeleuchtung Nord')];
    if (a.pfad === '/ausschreibungen' && a.methode === 'GET') return [200, seite(liste)];
    if (a.pfad === '/ausschreibungen' && a.methode === 'POST') return [201, testAusschreibung(9, 'neu')];
    if (/^\/ausschreibungen\/\d+$/.test(a.pfad) && a.methode === 'PATCH') return [200, testAusschreibung(1, 'x')];
    if (a.pfad === '/firmen' && a.methode === 'GET') return [200, seite([testFirma(5, 'Testbau Nord GmbH')])];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

describe('p12: Ausschreibungen', () => {
  it('p12: Liste des Projekts; Frist bald orange, abgelaufen rot, abgegeben grün', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/projekte/7?abschnitt=ausschreibungen');
    const karten = await screen.findAllByTestId('ausschreibung');
    expect(karten.map((k) => k.getAttribute('data-stufe'))).toEqual(['bald', 'offen', 'abgelaufen', 'abgegeben']);
    expect(within(karten[0] as HTMLElement).getByText('Frist in 2 Tagen')).toBeInTheDocument();
    expect(within(karten[0] as HTMLElement).getByRole('link', { name: 'Testbau Nord GmbH' })).toHaveAttribute('href', '/firmen/5');
    expect(within(karten[2] as HTMLElement).getByText(de.ausschreibungen.status.abgelaufen)).toBeInTheDocument();
    expect(within(karten[3] as HTMLElement).getByText(de.ausschreibungen.status.abgegeben)).toBeInTheDocument();
    expect(anfragen(protokoll, 'GET', '/ausschreibungen')[0]?.parameter.get('projekt_id')).toBe('7');
  });

  it('p12: anlegen mit Abgabefrist (Datum + Uhrzeit mit Zeitzone), Firma und mehreren Erinnerungen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, []) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=ausschreibungen');
    await user.click(await screen.findByRole('button', { name: de.ausschreibungen.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(new RegExp(de.ausschreibungen.bezeichnung)), 'LV Beleuchtung Halle 3');
    await user.type(dialog.getByLabelText(de.ausschreibungen.firma), 'Testbau');
    await user.click(await dialog.findByRole('listitem', { name: /Testbau Nord GmbH/ }));
    await user.type(dialog.getByLabelText(/Abgabefrist \(Datum\)/), '2027-01-20');
    const erinnerung = dialog.getByLabelText(de.ausschreibungen.erinnerungen);
    await user.clear(erinnerung);
    await user.type(erinnerung, '2, 14, 7, 7');
    await user.click(dialog.getByRole('button', { name: de.ausschreibungen.speichern }));
    expect(await dialog.findByText(de.ausschreibungen.pflicht.erinnerungen)).toBeInTheDocument();
    await user.clear(erinnerung);
    await user.type(erinnerung, '2, 14, 7');
    await user.click(dialog.getByRole('button', { name: de.ausschreibungen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/ausschreibungen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/ausschreibungen')[0]?.body).toEqual({
      projekt_id: 7,
      bezeichnung: 'LV Beleuchtung Halle 3',
      ausschreibende_firma_id: 5,
      abgabefrist: zeitpunktAusLokal('2027-01-20', '12:00'),
      erinnerung_tage_vorher: [14, 7, 2],
      notiz: null,
    });
  });

  it('p12: als abgegeben markieren setzt abgegeben_am, zurücknehmen setzt null', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=ausschreibungen');
    await user.click(await screen.findByRole('button', { name: de.ausschreibungen.abgegebenFuer.replace('{{bezeichnung}}', 'LV Beleuchtung Halle 3') }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/ausschreibungen/1')).toHaveLength(1));
    expect((anfragen(protokoll, 'PATCH', '/ausschreibungen/1')[0]?.body as { abgegeben_am: string }).abgegeben_am).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00[+-]\d{2}:\d{2}$/);
    await user.click(screen.getByRole('button', { name: de.ausschreibungen.abgabeZuruecknehmenFuer.replace('{{bezeichnung}}', 'LV Büro') }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/ausschreibungen/4')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/ausschreibungen/4')[0]?.body).toEqual({ abgegeben_am: null });
  });

  it('p12 r01: ohne projekt.bearbeiten nur lesen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: routen([]) });
    appRendern('/projekte/7?abschnitt=ausschreibungen');
    await screen.findAllByTestId('ausschreibung');
    expect(screen.queryByRole('button', { name: de.ausschreibungen.anlegen })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /als abgegeben markieren/ })).not.toBeInTheDocument();
  });

  it('p12: Erinnerungen lesen und Fristfarbe', () => {
    expect(erinnerungenLesen('7, 2')).toEqual([7, 2]);
    expect(erinnerungenLesen('0 30')).toEqual([30, 0]);
    expect(erinnerungenLesen('')).toEqual([]);
    expect(erinnerungenLesen('366')).toBeNull();
    expect(erinnerungenLesen('-1')).toBeNull();
    expect(erinnerungenLesen('2, 2')).toBeNull();
    expect(fristStufe(testAusschreibung(1, 'x', { tage_bis_frist: 10, erinnerung_tage_vorher: [14] }))).toBe('bald');
    expect(fristStufe(testAusschreibung(1, 'x', { tage_bis_frist: 10, erinnerung_tage_vorher: [2] }))).toBe('offen');
  });
});

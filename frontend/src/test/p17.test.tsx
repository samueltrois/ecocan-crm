// [P-17] Förderungen je Projekt mit Fristen (API-Vertrag Block P, Scheibe C, gemockt). Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Foerderung } from '../api/typen';
import { fristStufeFoerderung } from '../seiten/projekt/Foerderungen';
import { apiAttrappe, auswahlBereit, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite, testFoerderung, testProjekt } from './projektdaten';

const LISTE = [
  testFoerderung(1, { naechste_frist: { art: 'antrag', datum: '2026-12-27', tage: 5 }, frist_antrag: '2026-12-27' }),
  testFoerderung(2, { status: 'bewilligt', frist_nachweis: '2026-12-19', naechste_frist: { art: 'nachweis', datum: '2026-12-19', tage: -3 }, betrag_bewilligt: 9000 }),
  testFoerderung(3, { naechste_frist: { art: 'antrag', datum: '2027-02-01', tage: 41 } }),
  testFoerderung(4, { status: 'abgelehnt', naechste_frist: null, programm: { code: 'sonstiges', bezeichnung: 'Sonstiges' }, notiz: 'Landesprogramm Beispiel' }),
];

function routen(protokoll: TestAnfrage[], liste: Foerderung[] = LISTE) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, testProjekt(7, 'Hallenbeleuchtung Nord')];
    if (a.pfad === '/foerderungen' && a.methode === 'GET') return [200, seite(liste)];
    if (a.pfad === '/foerderungen' && a.methode === 'POST') return [201, testFoerderung(9)];
    if (/^\/foerderungen\/\d+$/.test(a.pfad) && a.methode === 'PATCH') return [200, testFoerderung(1)];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

describe('p17: Förderungen je Projekt', () => {
  it('p17: Tab listet die Förderungen des Projekts; aktive Frist bald orange, überfällig rot; Beträge und Status', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    await user.click(await screen.findByRole('tab', { name: de.projekte.abschnitte.foerderungen }));
    const karten = await screen.findAllByTestId('foerderung');
    expect(anfragen(protokoll, 'GET', '/foerderungen')[0]?.parameter.get('projekt_id')).toBe('7');
    expect(karten).toHaveLength(4);
    expect(karten[0]).toHaveAttribute('data-stufe', 'bald');
    expect(karten[0]).toHaveTextContent(de.foerderungen.fristIn.replace('{{art}}', de.foerderungen.fristArt.antrag).replace('{{tage}}', '5'));
    expect(karten[1]).toHaveAttribute('data-stufe', 'ueberfaellig');
    expect(karten[1]).toHaveTextContent(de.foerderungen.fristUeberfaellig.replace('{{art}}', de.foerderungen.fristArt.nachweis).replace('{{tage}}', '3'));
    expect(karten[1]).toHaveTextContent(de.foerderungen.status.bewilligt);
    expect(karten[1]).toHaveTextContent(/9\.000,00\s€/);
    expect(karten[2]).toHaveAttribute('data-stufe', 'normal');
    expect(karten[3]).toHaveAttribute('data-stufe', 'keine');
    expect(karten[3]).toHaveTextContent('Landesprogramm Beispiel');
    expect(karten[0]).toHaveTextContent('Beispielprogramm Licht');
    expect(karten[0]).toHaveTextContent(/12\.000,00\s€/);
  });

  it('p17: anlegen mit Programm aus der Liste foerderprogramm, Status, Fristen und Beträgen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, []) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=foerderungen');
    await user.click(await screen.findByRole('button', { name: de.foerderungen.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.click(dialog.getByRole('button', { name: de.foerderungen.speichern }));
    expect(await dialog.findByText(de.foerderungen.pflicht.programm)).toBeInTheDocument();
    await user.selectOptions(await auswahlBereit(dialog.getByLabelText(new RegExp(de.foerderungen.felder.programm))), 'beispielprogramm');
    await user.type(dialog.getByLabelText(de.foerderungen.felder.fristAntrag), '2027-02-01');
    await user.type(dialog.getByLabelText(de.foerderungen.felder.betragBeantragt), '12.000');
    await user.type(dialog.getByLabelText(de.foerderungen.felder.notiz), 'Antrag über Planer');
    await user.click(dialog.getByRole('button', { name: de.foerderungen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/foerderungen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/foerderungen')[0]?.body).toEqual({
      projekt_id: 7,
      programm: 'beispielprogramm',
      status: 'geplant',
      frist_antrag: '2027-02-01',
      frist_nachweis: null,
      betrag_beantragt: 12000,
      betrag_bewilligt: null,
      notiz: 'Antrag über Planer',
    });
  });

  it('p17: bearbeiten sendet nur geänderte Felder (Status beantragt, Nachweisfrist)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testFoerderung(3)]) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=foerderungen');
    await user.click(await screen.findByRole('button', { name: de.foerderungen.bearbeitenFuer.replace('{{programm}}', 'Beispielprogramm Licht') }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.selectOptions(dialog.getByLabelText(new RegExp(de.foerderungen.felder.status)), 'beantragt');
    await user.type(dialog.getByLabelText(de.foerderungen.felder.fristNachweis), '2027-09-30');
    await user.click(dialog.getByRole('button', { name: de.foerderungen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/foerderungen/3')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/foerderungen/3')[0]?.body).toEqual({ status: 'beantragt', frist_nachweis: '2027-09-30' });
  });

  it('p17 r01: ohne projekt.bearbeiten nur lesen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: routen([]) });
    appRendern('/projekte/7?abschnitt=foerderungen');
    await screen.findAllByTestId('foerderung');
    expect(screen.queryByRole('button', { name: de.foerderungen.anlegen })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.foerderungen.bearbeitenFuer.replace('{{programm}}', 'Beispielprogramm Licht') })).not.toBeInTheDocument();
  });

  it('p17: Fristfarbe – überfällig < 0, bald ≤ 7 Tage (größte Erinnerungsstufe), keine ohne aktive Frist', () => {
    expect(fristStufeFoerderung(testFoerderung(1, { naechste_frist: { art: 'antrag', datum: '2026-12-21', tage: -1 } }))).toBe('ueberfaellig');
    expect(fristStufeFoerderung(testFoerderung(1, { naechste_frist: { art: 'antrag', datum: '2026-12-22', tage: 0 } }))).toBe('bald');
    expect(fristStufeFoerderung(testFoerderung(1, { naechste_frist: { art: 'antrag', datum: '2026-12-29', tage: 7 } }))).toBe('bald');
    expect(fristStufeFoerderung(testFoerderung(1, { naechste_frist: { art: 'antrag', datum: '2026-12-30', tage: 8 } }))).toBe('normal');
    expect(fristStufeFoerderung(testFoerderung(1, { naechste_frist: null }))).toBe('keine');
  });
});

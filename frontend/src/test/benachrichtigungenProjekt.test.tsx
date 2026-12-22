// [P-12] [P-15] [P-17] [P-18] Benachrichtigungen mit projekt_id verlinken auf das Projekt (Block P, Scheibe C).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Benachrichtigung } from '../api/typen';
import { benachrichtigungZiel } from '../layout/Benachrichtigungen';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite, testFoerderung, testProjekt } from './projektdaten';

function b(art: string, bezug_tabelle: string | null, bezug_id: number | null, projekt_id: number | null): Benachrichtigung {
  return { id: 1, art, titel: 'x', text: null, bezug_tabelle, bezug_id, projekt_id, erstellt_am: '2026-12-22T06:05:00Z', gelesen_am: null };
}

describe('p12 p15 p17 p18: Benachrichtigung führt zum Projekt', () => {
  it('p12: Ausschreibungsfrist -> Projekt, Abschnitt Ausschreibungen', () => {
    expect(benachrichtigungZiel(b('ausschreibung_frist', 'ausschreibung', 3, 7), false)).toBe('/projekte/7?abschnitt=ausschreibungen');
  });

  it('p17: Förderfrist -> Projekt, Abschnitt Förderungen', () => {
    expect(benachrichtigungZiel(b('foerderung_frist', 'foerderung', 4, 7), false)).toBe('/projekte/7?abschnitt=foerderungen');
  });

  it('p15: Kalenderkonflikt und in Outlook gelöscht -> Aufgaben des Projekts; ohne Projekt -> meine Aufgaben', () => {
    expect(benachrichtigungZiel(b('kalender_konflikt', 'aufgabe', 12, 7), false)).toBe('/projekte/7?abschnitt=aufgaben');
    expect(benachrichtigungZiel(b('kalender_geloescht', 'aufgabe', 12, 7), false)).toBe('/projekte/7?abschnitt=aufgaben');
    expect(benachrichtigungZiel(b('kalender_konflikt', 'aufgabe', 12, null), false)).toBe('/wiedervorlagen');
  });

  it('p18: Garantieablauf -> Lieferung in ihrer Bestellung (Block B); Projekt als Ersatzziel, ohne Projekt nur die Lieferung', () => {
    expect(benachrichtigungZiel(b('garantie_ablauf', 'lieferung', 30, 7), false)).toBe('/lieferungen/30?projekt=7');
    expect(benachrichtigungZiel(b('garantie_ablauf', 'lieferung', 30, null), false)).toBe('/lieferungen/30');
    expect(benachrichtigungZiel(b('sonstiges', 'reklamation', 2, 7), false)).toBe('/projekte/7?abschnitt=reklamationen');
  });

  it('p12 p15 p17 p18: die neuen Arten haben Texte', () => {
    expect(de.benachrichtigungen.art.kalender_konflikt).toBeTruthy();
    expect(de.benachrichtigungen.art.kalender_geloescht).toBeTruthy();
    expect(de.benachrichtigungen.art.foerderung_frist).toBeTruthy();
    expect(de.benachrichtigungen.art.garantie_ablauf).toBeTruthy();
  });

  it('p17: Klick in der Glocke öffnet das Projekt im Abschnitt Förderungen', async () => {
    const protokoll: TestAnfrage[] = [];
    const nachricht = { ...b('foerderung_frist', 'foerderung', 4, 7), titel: 'Antragsfrist in 7 Tagen' };
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => {
        protokoll.push(a);
        if (a.pfad === '/benachrichtigungen/anzahl') return [200, { ungelesen: 1 }];
        if (a.pfad === '/benachrichtigungen') return [200, seite([nachricht])];
        if (a.pfad === '/benachrichtigungen/1/gelesen') return [200, { ...nachricht, gelesen_am: '2026-12-22T07:00:00Z' }];
        if (a.pfad === '/projekte/7') return [200, testProjekt(7, 'Hallenbeleuchtung Nord')];
        if (a.pfad === '/foerderungen') return [200, seite([testFoerderung(4)])];
        return undefined;
      },
    });
    const user = userEvent.setup();
    appRendern('/heute');
    await user.click(await screen.findByRole('button', { name: 'Benachrichtigungen, 1 ungelesen' }));
    const liste = within(await screen.findByTestId('benachrichtigungen-liste'));
    expect(await liste.findByText(new RegExp(de.benachrichtigungen.art.foerderung_frist))).toBeInTheDocument();
    await user.click(liste.getByRole('button', { name: 'Antragsfrist in 7 Tagen öffnen' }));
    expect(await screen.findAllByTestId('foerderung')).toHaveLength(1);
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/foerderungen' && a.parameter.get('projekt_id') === '7')).toBe(true));
  });
});

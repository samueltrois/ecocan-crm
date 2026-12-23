// [R-01] [R-03] Verwaltung-Übersicht und Navigation nach Rechten (Block R, R4; architektur.md §14.5). Gemockte API,
// synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, de, testBenutzer, type TestAnfrage } from './hilfen';

function routen(protokoll: TestAnfrage[], inhaber: unknown[] = []) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/rechte/inhaber') return [200, inhaber];
    return undefined;
  };
}

const kacheln = () => screen.queryAllByTestId(/^kachel-/).map((k) => k.getAttribute('data-testid'));

describe('r01: Verwaltung-Übersicht mit Kacheln je Recht', () => {
  it('[R-01] [R-03] nur felder.verwalten: Menüpunkt Verwaltung, nur die Kacheln Eigene Felder und Auswahllisten, keine Abfrage der Rechte-Inhaber', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['felder.verwalten']), routen: routen(protokoll) });
    appRendern('/verwaltung');
    expect(await screen.findByTestId('kachel-felder')).toHaveAttribute('href', '/verwaltung/felder');
    expect(kacheln()).toEqual(['kachel-felder', 'kachel-auswahllisten']);
    expect(within(screen.getByTestId('seitenleiste')).getByRole('link', { name: de.ansichten.verwaltung.titel })).toBeInTheDocument();
    expect(protokoll.some((a) => a.pfad === '/rechte/inhaber')).toBe(false);
    expect(screen.queryByTestId('hinweis-felder-niemand')).not.toBeInTheDocument();
  });

  it('[R-01] [W-03] benutzer.verwalten: Kacheln Benutzer und Rechte, Rollenvorlagen, Teams; Hinweis, solange niemand felder.verwalten hat', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['benutzer.verwalten']), routen: routen(protokoll, []) });
    appRendern('/verwaltung');
    const hinweis = await screen.findByTestId('hinweis-felder-niemand');
    expect(hinweis).toHaveTextContent(de.verwaltung.niemandFelder);
    expect(within(hinweis).getByRole('link', { name: de.verwaltung.zuBenutzern })).toHaveAttribute('href', '/verwaltung/benutzer');
    expect(protokoll.find((a) => a.pfad === '/rechte/inhaber')?.parameter.get('recht')).toBe('felder.verwalten');
    expect(kacheln()).toEqual(['kachel-verwaltungBenutzer', 'kachel-rollenvorlagen', 'kachel-teams']);
  });

  it('[R-03] Hinweis verschwindet, sobald eine Person felder.verwalten hat', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['benutzer.verwalten']), routen: routen(protokoll, [{ id: 2, kuerzel: 'AB', name: 'Anna Beispiel' }]) });
    appRendern('/verwaltung');
    await screen.findByTestId('kachel-verwaltungBenutzer');
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/rechte/inhaber')).toBe(true));
    expect(screen.queryByTestId('hinweis-felder-niemand')).not.toBeInTheDocument();
  });

  it('[R-01] ohne eines der sechs Rechte: kein Menüpunkt Verwaltung, Adresse zeigt „Keine Berechtigung“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle', 'import.ausfuehren']) });
    appRendern('/verwaltung');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
    expect(within(screen.getByTestId('seitenleiste')).queryByRole('link', { name: de.ansichten.verwaltung.titel })).not.toBeInTheDocument();
  });

  it.each([['protokoll.lesen'], ['dsgvo.ausfuehren'], ['textvorlagen.verwalten'], ['einstellungen.verwalten']])(
    '[R-01] [T-06] Verwaltung erscheint auch mit %s',
    async (recht) => {
      apiAttrappe({ angemeldet: testBenutzer([recht]) });
      appRendern('/');
      expect(await within(await screen.findByTestId('seitenleiste')).findByRole('link', { name: de.ansichten.verwaltung.titel })).toBeInTheDocument();
    },
  );

  it('[R-01] Unterseiten stehen nicht mehr einzeln in der Navigation (nav: keine)', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['benutzer.verwalten', 'felder.verwalten', 'einstellungen.verwalten', 'textvorlagen.verwalten']) });
    appRendern('/');
    const leiste = within(await screen.findByTestId('seitenleiste'));
    for (const titel of [de.ansichten.einstellungen.titel, de.ansichten.textvorlagen.titel, de.ansichten.produktgruppen.titel, de.ansichten.felder.titel, de.ansichten.verwaltungBenutzer.titel]) {
      expect(leiste.queryByRole('link', { name: titel })).not.toBeInTheDocument();
    }
  });
});

describe('r01: Auswertungen und Berichte nach Rechten (R4)', () => {
  it('[R-01] auswertung.eigene zeigt Auswertungen, ohne bericht.empfangen keine Berichte', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['auswertung.eigene']) });
    appRendern('/');
    const leiste = within(await screen.findByTestId('seitenleiste'));
    expect(leiste.getByRole('link', { name: de.ansichten.auswertungen.titel })).toBeInTheDocument();
    expect(leiste.queryByRole('link', { name: de.ansichten.berichte.titel })).not.toBeInTheDocument();
  });

  it('[R-01] auswertung.alle und bericht.empfangen zeigen beide Menüpunkte', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['auswertung.alle', 'bericht.empfangen']) });
    appRendern('/');
    const leiste = within(await screen.findByTestId('seitenleiste'));
    expect(leiste.getByRole('link', { name: de.ansichten.auswertungen.titel })).toBeInTheDocument();
    expect(leiste.getByRole('link', { name: de.ansichten.berichte.titel })).toBeInTheDocument();
  });

  it('[R-01] ohne Rechte: weder Auswertungen noch Berichte, /berichte zeigt „Keine Berechtigung“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']) });
    appRendern('/berichte');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
    const leiste = within(screen.getByTestId('seitenleiste'));
    expect(leiste.queryByRole('link', { name: de.ansichten.auswertungen.titel })).not.toBeInTheDocument();
    expect(leiste.queryByRole('link', { name: de.ansichten.berichte.titel })).not.toBeInTheDocument();
  });
});

// [W-03] [R-01] Teams pflegen (Vertrag Block W, W1; §15.9) und Team im Benutzerformular. Synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { BenutzerAusgabe } from '../api/verwaltung';
import { apiAttrappe, appRendern, de, testBenutzer, type TestAnfrage } from './hilfen';

const ADMIN = testBenutzer(['benutzer.verwalten']);
const TEAMS = [
  { id: 5, name: 'Team Süd', mitglieder: [{ id: 2, kuerzel: 'TVK', name: 'Viktor Probe' }] },
  { id: 6, name: 'Team Nord', mitglieder: [] },
];
const PERSON: BenutzerAusgabe = {
  id: 2, kuerzel: 'TVK', vorname: 'Viktor', nachname: 'Probe', name: 'Viktor Probe', email: null,
  rollenvorlage: { code: 'verkauf', bezeichnung: 'Verkauf' }, team_id: 5, ist_verkaeufer: true, nebenstelle: null, sprache: 'de',
  aktiv: true, hat_login: false, abweichungen: [], rechte: [], rechte_detail: [],
};

function routen(protokoll: TestAnfrage[], extra: (a: TestAnfrage) => [number, unknown] | undefined = () => undefined) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const sonder = extra(a);
    if (sonder) return sonder;
    if (a.pfad === '/teams' && a.methode === 'GET') return [200, TEAMS];
    if (a.pfad === '/teams' && a.methode === 'POST') return [201, { id: 7, name: (a.body as { name: string }).name, mitglieder: [] }];
    if (a.pfad === '/rechte') return [200, []];
    if (a.pfad === '/benutzer/2' && a.methode === 'GET') return [200, PERSON];
    if (a.pfad === '/benutzer/2' && a.methode === 'PATCH') return [200, { ...PERSON, ...(a.body as object) }];
    return undefined;
  };
}

describe('w03: Teams', () => {
  it('[W-03] Teams mit Mitgliedern (nur Anzeige); neues Team anlegen per POST mit getrimmtem Namen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: ADMIN, routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/teams');
    const teams = await screen.findAllByTestId('team');
    expect(teams).toHaveLength(2);
    expect(within(teams[0] as HTMLElement).getByTestId('team-mitglieder')).toHaveTextContent('TVK · Viktor Probe');
    await user.type(screen.getByLabelText(de.teams.name), '  Team West ');
    await user.click(screen.getByRole('button', { name: de.teams.anlegen }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'POST')?.body).toEqual({ name: 'Team West' }));
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/teams' && a.methode === 'GET').length).toBeGreaterThan(1));
  });

  it('[W-03] 409 team_vorhanden erscheint am Namensfeld', async () => {
    apiAttrappe({ angemeldet: ADMIN, routen: routen([], (a) => (a.methode === 'POST' ? [409, { code: 'team_vorhanden', meldung: 'x', details: null }] : undefined)) });
    const user = userEvent.setup();
    appRendern('/verwaltung/teams');
    await screen.findAllByTestId('team');
    await user.type(screen.getByLabelText(de.teams.name), 'team süd');
    await user.click(screen.getByRole('button', { name: de.teams.anlegen }));
    expect(await screen.findByText(de.fehler.api.team_vorhanden)).toBeInTheDocument();
  });

  it('[W-03] [R-01] Löschen eines benutzten Teams: 409 team_in_verwendung mit Anzahl Mitglieder und Soll-Werte', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: ADMIN,
      routen: routen(protokoll, (a) => (a.methode === 'DELETE' ? [409, { code: 'team_in_verwendung', meldung: 'x', details: { benutzer: 2, soll_werte: 12 } }] : undefined)),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/teams');
    await screen.findAllByTestId('team');
    await user.click(screen.getByRole('button', { name: 'Team Team Süd löschen' }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.click(dialog.getByRole('button', { name: de.teams.loeschen }));
    const hinweis = await dialog.findByTestId('team-in-verwendung');
    expect(hinweis).toHaveTextContent('2 Mitglieder, 12 Soll-Werte');
    expect(protokoll.find((a) => a.methode === 'DELETE')?.pfad).toBe('/teams/5');
  });

  it('[W-03] umbenennen per PATCH', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: ADMIN, routen: routen(protokoll, (a) => (a.methode === 'PATCH' ? [200, { ...TEAMS[1], name: 'Team Ost' }] : undefined)) });
    const user = userEvent.setup();
    appRendern('/verwaltung/teams');
    await screen.findAllByTestId('team');
    await user.click(screen.getByRole('button', { name: 'Team Team Nord umbenennen' }));
    const feld = screen.getByDisplayValue('Team Nord');
    await user.clear(feld);
    await user.type(feld, 'Team Ost');
    await user.click(screen.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'PATCH')).toMatchObject({ pfad: '/teams/6', body: { name: 'Team Ost' } }));
  });

  it('[W-03] [R-01] ohne benutzer.verwalten ist die Seite gesperrt', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['einstellungen.verwalten']), routen: routen([]) });
    appRendern('/verwaltung/teams');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
  });

  it('[W-03] [R-01] Benutzerformular: Team wählen sendet team_id per PATCH; „Kein Team“ sendet null', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: ADMIN, routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/benutzer/2');
    await user.click(await screen.findByRole('button', { name: de.verwaltung.benutzer.stammdatenBearbeiten }));
    const dialog = within(await screen.findByRole('dialog'));
    const team = dialog.getByLabelText(de.verwaltung.benutzer.team) as HTMLSelectElement;
    await waitFor(() => expect(within(team).getByRole('option', { name: 'Team Nord' })).toBeInTheDocument());
    expect(team.value).toBe('5');
    await user.selectOptions(team, '6');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ team_id: 6 }));
  });
});

import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer } from './hilfen';

describe('Anmeldung [R-01]', () => {
  it('[R-01] ohne Anmeldung führt jede Ansicht auf die Anmeldeseite', async () => {
    apiAttrappe({ angemeldet: null });
    appRendern('/firmen');
    expect(await screen.findByRole('heading', { name: de.anmeldung.titel })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: de.ansichten.firmen.titel })).not.toBeInTheDocument();
  });

  it('[R-01] Login-Seite meldet bei 401 einen Fehler', async () => {
    const fetchAttrappe = apiAttrappe({ angemeldet: null });
    const user = userEvent.setup();
    appRendern('/');

    await user.type(await screen.findByLabelText(de.anmeldung.login, { exact: false }), 'tv');
    await user.type(screen.getByLabelText(de.anmeldung.passwort, { exact: false }), 'falsch');
    await user.click(screen.getByRole('button', { name: de.anmeldung.absenden }));

    expect(await screen.findByRole('alert')).toHaveTextContent(de.anmeldung.fehler.ungueltig);
    expect(screen.queryByRole('heading', { name: de.ansichten.heute.titel })).not.toBeInTheDocument();

    const anmeldeAufruf = fetchAttrappe.mock.calls.find(([url]) => url === '/api/v1/auth/anmelden');
    expect(anmeldeAufruf?.[1]).toMatchObject({ method: 'POST', credentials: 'include' });
    expect(JSON.parse(String(anmeldeAufruf?.[1]?.body))).toEqual({ login: 'tv', passwort: 'falsch' });
  });

  it.each([
    [{ retry_after: 721 }, 'noch etwa 13 Minuten gesperrt'],
    [{ retry_after: 42 }, 'noch etwa 1 Minute gesperrt'],
    [null, 'Bitte später erneut versuchen'],
  ])('[R-01] [T-02] Sperre nach zu vielen Versuchen (429, details %j) nennt Grund und Wartezeit', async (details, text) => {
    apiAttrappe({ angemeldet: null, anmeldung: [429, { code: 'zu_viele_versuche', meldung: 'x', details }] });
    const user = userEvent.setup();
    appRendern('/');
    await user.type(await screen.findByLabelText(de.anmeldung.login, { exact: false }), 'tv');
    await user.type(screen.getByLabelText(de.anmeldung.passwort, { exact: false }), 'falsch');
    await user.click(screen.getByRole('button', { name: de.anmeldung.absenden }));
    const meldung = await screen.findByRole('alert');
    expect(meldung).toHaveTextContent('Zu viele fehlgeschlagene Anmeldeversuche');
    expect(meldung).toHaveTextContent(text);
    expect(meldung).toHaveTextContent('auch mit richtigem Passwort');
  });

  it('[R-01] nach erfolgreicher Anmeldung erscheint „Heute anrufen“', async () => {
    apiAttrappe({ angemeldet: null, nachAnmeldung: testBenutzer(RECHTE_VERKAUF) });
    const user = userEvent.setup();
    appRendern('/');

    await user.type(await screen.findByLabelText(de.anmeldung.login, { exact: false }), 'tv');
    await user.type(screen.getByLabelText(de.anmeldung.passwort, { exact: false }), 'richtig');
    await user.click(screen.getByRole('button', { name: de.anmeldung.absenden }));

    expect(await screen.findByRole('heading', { name: de.ansichten.heute.titel })).toBeInTheDocument();
  });

  it('[R-01] nach der Anmeldung geht es zur ursprünglich aufgerufenen Ansicht', async () => {
    apiAttrappe({ angemeldet: null, nachAnmeldung: testBenutzer(RECHTE_VERKAUF) });
    const user = userEvent.setup();
    appRendern('/projekte');

    await user.type(await screen.findByLabelText(de.anmeldung.login, { exact: false }), 'tv');
    await user.type(screen.getByLabelText(de.anmeldung.passwort, { exact: false }), 'richtig');
    await user.click(screen.getByRole('button', { name: de.anmeldung.absenden }));

    expect(await screen.findByRole('heading', { name: de.ansichten.projekte.titel })).toBeInTheDocument();
  });

  it('[R-01] bestehende Sitzung (GET /auth/ich) überspringt die Anmeldeseite', async () => {
    const fetchAttrappe = apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    appRendern('/');
    expect(await screen.findByRole('heading', { name: de.ansichten.heute.titel })).toBeInTheDocument();
    const ichAufruf = fetchAttrappe.mock.calls.find(([url]) => url === '/api/v1/auth/ich');
    expect(ichAufruf?.[1]).toMatchObject({ credentials: 'include' });
  });

  it('[R-01] Abmelden ruft POST /auth/abmelden und zeigt wieder die Anmeldeseite', async () => {
    const fetchAttrappe = apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    const user = userEvent.setup();
    appRendern('/');

    await user.click(await screen.findByRole('button', { name: de.benutzer.menue }));
    await user.click(await screen.findByRole('menuitem', { name: de.benutzer.abmelden }));

    expect(await screen.findByRole('heading', { name: de.anmeldung.titel })).toBeInTheDocument();
    await waitFor(() =>
      expect(fetchAttrappe.mock.calls.some(([url, init]) => url === '/api/v1/auth/abmelden' && init?.method === 'POST')).toBe(
        true,
      ),
    );
  });
});

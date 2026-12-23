// [R-01] Eigenes Passwort ändern über das Benutzermenü (POST /auth/passwort, Block R, R1). Gemockte API.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, de, testBenutzer, type TestAnfrage } from './hilfen';

async function dialogOeffnen(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('button', { name: de.benutzer.menue }));
  await user.click(await screen.findByRole('menuitem', { name: de.benutzer.passwortAendern }));
  return within(await screen.findByRole('dialog', { name: de.verwaltung.passwort.titel }));
}

describe('r01: eigenes Passwort ändern', () => {
  it('[R-01] jede angemeldete Person (ohne Verwaltungsrecht): prüft Länge und Wiederholung, sendet altes und neues Passwort', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer([]),
      routen: (a) => {
        protokoll.push(a);
        return a.pfad === '/auth/passwort' ? [204, null] : undefined;
      },
    });
    const user = userEvent.setup();
    appRendern('/');
    const dialog = await dialogOeffnen(user);
    await user.type(dialog.getByLabelText(de.verwaltung.passwort.alt), 'alt-passwort');
    await user.type(dialog.getByLabelText(de.verwaltung.passwort.neu), 'kurz');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.passwort.speichern }));
    expect(await dialog.findByText(de.verwaltung.passwort.zuKurz)).toBeInTheDocument();
    await user.type(dialog.getByLabelText(de.verwaltung.passwort.neu), '-neu-lang');
    await user.type(dialog.getByLabelText(de.verwaltung.passwort.wiederholung), 'anders');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.passwort.speichern }));
    expect(await dialog.findByText(de.verwaltung.passwort.ungleich)).toBeInTheDocument();
    expect(protokoll.filter((a) => a.pfad === '/auth/passwort')).toHaveLength(0);
    await user.clear(dialog.getByLabelText(de.verwaltung.passwort.wiederholung));
    await user.type(dialog.getByLabelText(de.verwaltung.passwort.wiederholung), 'kurz-neu-lang');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.passwort.speichern }));
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/auth/passwort')).toHaveLength(1));
    expect(protokoll.find((a) => a.pfad === '/auth/passwort')).toMatchObject({ methode: 'POST', body: { altes_passwort: 'alt-passwort', neues_passwort: 'kurz-neu-lang' } });
    expect(await dialog.findByText(de.verwaltung.passwort.geaendert)).toBeInTheDocument();
  });

  it('[R-01] 422 passwort_falsch erscheint am Feld „Bisheriges Passwort“', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(['firma.lesen_alle']),
      routen: (a) => (a.pfad === '/auth/passwort' ? [422, { code: 'passwort_falsch', meldung: 'x', details: null }] : undefined),
    });
    const user = userEvent.setup();
    appRendern('/');
    const dialog = await dialogOeffnen(user);
    await user.type(dialog.getByLabelText(de.verwaltung.passwort.alt), 'falsch');
    await user.type(dialog.getByLabelText(de.verwaltung.passwort.neu), 'neues-passwort');
    await user.type(dialog.getByLabelText(de.verwaltung.passwort.wiederholung), 'neues-passwort');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.passwort.speichern }));
    expect(await dialog.findByText(de.fehler.api.passwort_falsch)).toBeInTheDocument();
    expect(dialog.getByLabelText(de.verwaltung.passwort.alt).getAttribute('aria-describedby') ?? '').toMatch(/error/);
  });
});

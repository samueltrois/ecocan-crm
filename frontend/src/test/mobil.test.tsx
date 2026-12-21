import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer } from './hilfen';

describe('Handy-Ansicht [T-01] [K-21]', () => {
  it('[T-01] Handy zeigt untere Navigation mit Hauptpunkten und „Mehr“, keine Seitenleiste', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    appRendern('/');

    const unten = within(await screen.findByTestId('untere-navigation'));
    expect(unten.getByRole('link', { name: de.ansichten.heute.kurz })).toBeInTheDocument();
    expect(unten.getByRole('link', { name: de.ansichten.firmen.kurz })).toBeInTheDocument();
    expect(unten.getByRole('link', { name: de.ansichten.projekte.kurz })).toBeInTheDocument();
    expect(unten.getByRole('link', { name: de.ansichten.wiedervorlagen.kurz })).toBeInTheDocument();
    expect(unten.getByRole('button', { name: de.navigation.mehr })).toBeInTheDocument();
    expect(screen.queryByTestId('seitenleiste')).not.toBeInTheDocument();
  });

  it('[T-01] „Mehr“ öffnet die weiteren Ansichten, gefiltert nach Rechten [R-01]', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    const user = userEvent.setup();
    appRendern('/');

    await user.click(await screen.findByRole('button', { name: de.navigation.mehr }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByRole('link', { name: de.ansichten.bestellungen.titel })).toBeInTheDocument();
    expect(dialog.getByRole('link', { name: de.ansichten.karte.titel })).toBeInTheDocument();
    expect(dialog.queryByRole('link', { name: de.ansichten.verwaltung.titel })).not.toBeInTheDocument();
  });

  it('[K-21] [T-01] Handy zeigt immer den Knopf „Sprachnotiz“, er öffnet die Sprachnotiz im Vollbild', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    const user = userEvent.setup();
    appRendern('/firmen');

    const knopf = await screen.findByRole('button', { name: de.sprachnotiz.knopf });
    expect(knopf).toBeVisible();
    // schwebend über der unteren Leiste, unabhängig vom Seiteninhalt
    expect(knopf).toHaveStyle({ position: 'fixed' });
    expect(screen.getByTestId('untere-navigation')).toBeInTheDocument();
    await user.click(knopf);
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByTestId('sprachnotiz-eingabe')).toBeInTheDocument();
    expect(dialog.getByLabelText(de.sprachnotiz.textEingeben)).toBeInTheDocument();
  });

  it('[K-21] Sprachnotiz-Knopf ist auf jeder Handy-Ansicht da (auch Detailseiten)', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    appRendern('/projekte/42');
    expect(await screen.findByRole('heading', { name: de.ansichten.projektDetail.titel })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: de.sprachnotiz.knopf })).toBeInTheDocument();
  });

  it('[T-01] PC zeigt Seitenleiste statt unterer Navigation', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    appRendern('/');
    expect(await screen.findByTestId('seitenleiste')).toBeInTheDocument();
    expect(screen.queryByTestId('untere-navigation')).not.toBeInTheDocument();
  });
});

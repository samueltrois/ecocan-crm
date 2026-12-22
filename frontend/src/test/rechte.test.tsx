import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer } from './hilfen';

async function seitenleiste() {
  return within(await screen.findByTestId('seitenleiste'));
}

describe('Menüpunkte nach Rechten [R-01]', () => {
  it('[R-01] Menüpunkt Verwaltung fehlt ohne Recht benutzer.verwalten', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    appRendern('/');
    const leiste = await seitenleiste();
    expect(leiste.getByRole('link', { name: de.ansichten.heute.titel })).toBeInTheDocument();
    expect(leiste.queryByRole('link', { name: de.ansichten.verwaltung.titel })).not.toBeInTheDocument();
  });

  it('[R-01] Menüpunkt Verwaltung erscheint mit Recht benutzer.verwalten', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['benutzer.verwalten']) });
    appRendern('/');
    const leiste = await seitenleiste();
    expect(leiste.getByRole('link', { name: de.ansichten.verwaltung.titel })).toBeInTheDocument();
  });

  it('[R-01] Import nur mit import.ausfuehren', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['import.ausfuehren']) });
    appRendern('/');
    const leiste = await seitenleiste();
    expect(leiste.getByRole('link', { name: de.ansichten.import.titel })).toBeInTheDocument();
    expect(leiste.queryByRole('link', { name: de.ansichten.verwaltung.titel })).not.toBeInTheDocument();
  });

  it.each(['firma.anlegen', 'angebot.marge_freigeben', 'person.freigeben'])(
    '[R-01] [K-04] [A-03] [K-21] Freigaben sichtbar mit %s',
    async (recht) => {
      apiAttrappe({ angemeldet: testBenutzer([recht]) });
      appRendern('/');
      const leiste = await seitenleiste();
      expect(leiste.getByRole('link', { name: de.ansichten.freigaben.titel })).toBeInTheDocument();
    },
  );

  it('[R-01] Import fehlt für Verkauf; Freigaben nur wegen KI-Freigaben aus Lieferanten-PDF [A-06]', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    appRendern('/');
    const leiste = await seitenleiste();
    expect(leiste.queryByRole('link', { name: de.ansichten.import.titel })).not.toBeInTheDocument();
    expect(leiste.getByRole('link', { name: de.ansichten.freigaben.titel })).toBeInTheDocument();
  });

  it('[R-01] ohne Freigabe- und Angebotsrecht keine Freigaben im Menü', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF.filter((r) => r !== 'angebot.bearbeiten')) });
    appRendern('/');
    const leiste = await seitenleiste();
    expect(leiste.queryByRole('link', { name: de.ansichten.freigaben.titel })).not.toBeInTheDocument();
  });

  it('[R-01] direkter Aufruf von /verwaltung ohne Recht zeigt „Keine Berechtigung“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    appRendern('/verwaltung');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: de.ansichten.verwaltung.titel })).not.toBeInTheDocument();
  });

  it('[R-01] Geschäftsführung sieht Verwaltung, aber nicht Import (Rollenvorlage laut Architektur)', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF, { code: 'geschaeftsfuehrung', bezeichnung: 'Geschäftsführung' }),
    });
    appRendern('/');
    const leiste = await seitenleiste();
    expect(leiste.getByRole('link', { name: de.ansichten.verwaltung.titel })).toBeInTheDocument();
    expect(leiste.getByRole('link', { name: de.ansichten.freigaben.titel })).toBeInTheDocument();
    expect(leiste.queryByRole('link', { name: de.ansichten.import.titel })).not.toBeInTheDocument();
  });
});

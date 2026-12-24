import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, auswahlBereit, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';

function routen(protokoll: TestAnfrage[], projekte: unknown[]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/firmen/9' && a.methode === 'GET') return [200, testFirma(9, 'Elektro Beispiel GmbH')];
    if (a.pfad === '/firmen/9/projekte') return [200, projekte];
    return undefined;
  };
}

describe('p02: Firma zeigt ihre Projekte mit Rolle', () => {
  it('p02: Tab „Projekte“ listet je Projekt und Rolle eine Zeile mit Phase, Rechnungsempfänger und Link', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, [
        { projekt_id: 7, nummer: 'P-2627-001', name: 'Hallenbeleuchtung Nord', rolle: { code: 'elektriker', bezeichnung: 'Elektriker' }, phase: { code: 'auftrag', bezeichnung: 'Auftrag' }, ist_rechnungsempfaenger: true },
        { projekt_id: 7, nummer: 'P-2627-001', name: 'Hallenbeleuchtung Nord', rolle: { code: 'lieferant', bezeichnung: 'Lieferant' }, phase: { code: 'auftrag', bezeichnung: 'Auftrag' }, ist_rechnungsempfaenger: false },
        { projekt_id: 3, nummer: 'P-2526-014', name: 'Turnsaal Süd', rolle: { code: 'planer', bezeichnung: 'Planer' }, phase: { code: 'verloren', bezeichnung: 'Verloren' }, ist_rechnungsempfaenger: false },
      ]),
    });
    const user = userEvent.setup();
    appRendern('/firmen/9');
    await user.click(await screen.findByRole('tab', { name: de.firmaDetail.abschnitte.projekte }));
    const zeilen = await screen.findAllByTestId('firma-projekt');
    expect(zeilen).toHaveLength(3);
    const erste = within(zeilen[0] as HTMLElement);
    expect(erste.getByRole('link', { name: 'Hallenbeleuchtung Nord' })).toHaveAttribute('href', '/projekte/7');
    expect(erste.getByText('Elektriker')).toBeInTheDocument();
    expect(erste.getByText('Auftrag')).toBeInTheDocument();
    expect(erste.getByText(de.projekte.firma.rechnungsempfaenger)).toBeInTheDocument();
    expect(within(zeilen[1] as HTMLElement).getByText('Lieferant')).toBeInTheDocument();
    expect(within(zeilen[2] as HTMLElement).getByText('Planer')).toBeInTheDocument();
    expect(within(zeilen[2] as HTMLElement).getByText('Verloren')).toBeInTheDocument();
  });

  it('p02: ohne Projekte ein klarer Hinweis', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], []) });
    appRendern('/firmen/9?abschnitt=projekte');
    expect(await screen.findByText(de.projekte.firma.leer)).toBeInTheDocument();
  });

  it('p01 p02: „Projekt anlegen“ aus dem Firmen-Tab wählt die Firma vor (mit Rolle)', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], []) });
    const user = userEvent.setup();
    appRendern('/firmen/9?abschnitt=projekte');
    await user.click(await screen.findByRole('link', { name: de.projekte.anlegen }));
    expect(await screen.findByRole('heading', { level: 1, name: de.ansichten.projektAnlegen.titel })).toBeInTheDocument();
    expect(screen.getByText('Elektro Beispiel GmbH')).toBeInTheDocument();
    const rolle = await auswahlBereit(screen.getByLabelText(de.projekte.felder.firmaRolle));
    expect(rolle).toHaveValue('auftraggeber');
    expect(rolle).toHaveDisplayValue('Auftraggeber');
  });
});

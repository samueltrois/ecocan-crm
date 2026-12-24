// Befunde aus der Browserprüfung Block P: [T-01] Etiketten am Handy vollständig, [P-03] [T-04] Name der Phasenauswahl,
// [P-01] [R-03] kein veralteter Rollen-Hinweis. Nur synthetische Daten.
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer } from './hilfen';
import { seite, testProjekt, testWiedervorlage } from './projektdaten';

const PROJEKT = testProjekt(7, 'Hallenbeleuchtung Nord mit sehr langem Projektnamen für schmale Bildschirme', {
  verantwortlich: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
  beteiligte: [
    { id: 3, firma: { id: 5, name: 'Testbau Nord GmbH' }, rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' }, ansprechpartner: null, ist_rechnungsempfaenger: true, notiz: null },
  ],
});

function routen() {
  return (a: { pfad: string; methode: string }): [number, unknown] | undefined => {
    if (a.pfad === '/projekte' && a.methode === 'GET') return [200, seite([PROJEKT])];
    if (a.pfad === '/projekte/7') return [200, PROJEKT];
    if (a.pfad === '/wiedervorlagen') return [200, seite([testWiedervorlage(7, PROJEKT.name)])];
    if (/^\/firmen\/\d+\/ansprechpartner$/.test(a.pfad)) return [200, []];
    return undefined;
  };
}

describe('p01 r03: Beteiligten-Editor', () => {
  it('r03: kein veralteter Hinweis „Neue Rollen legt die Verwaltung an“ neben „Neuer Wert …“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen() });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=beteiligte');
    await user.click(await screen.findByRole('button', { name: de.projekte.beteiligte.bearbeiten }));
    await screen.findAllByTestId('beteiligung-bearbeiten');
    // Zuerst auf die geladenen Auswahllisten warten, sonst wäre der fehlende Hinweis kein Beweis.
    expect((await screen.findAllByRole('button', { name: de.auswahlwerte.neu })).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Neue Rollen legt die Verwaltung an/)).not.toBeInTheDocument();
  });
});

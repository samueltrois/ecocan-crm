// Befunde aus der Browserprüfung Block P: [T-01] Etiketten am Handy vollständig, [P-03] [T-04] Name der Phasenauswahl,
// [P-01] [R-03] kein veralteter Rollen-Hinweis. Nur synthetische Daten.
import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, bildschirmSetzen, RECHTE_VERKAUF, testBenutzer } from './hilfen';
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

describe('t01: Etiketten auf Karten am Handy', () => {
  it('t01 p03: Projektkarte – Kürzel steht in einer umbrechenden Zeile unter dem Titel, nicht neben ihm', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen() });
    appRendern('/projekte');
    const karte = await screen.findByTestId('projekt-karte');
    const etiketten = within(karte).getByTestId('karte-etiketten');
    expect(etiketten).toHaveTextContent('TV');
    expect(within(etiketten).queryByRole('link')).not.toBeInTheDocument();
  });

  it('t01 p08: Wiedervorlage – Kürzel und Phase stehen in einer eigenen Zeile unter dem Titel', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen() });
    appRendern('/wiedervorlagen');
    // Kürzel erscheint bei Anzeige fremder Wiedervorlagen; die Phase immer
    const karte = (await screen.findAllByTestId('wiedervorlage'))[0] as HTMLElement;
    const etiketten = within(karte).getByTestId('karte-etiketten');
    expect(etiketten).toHaveTextContent(testWiedervorlage(7, 'x').phase.bezeichnung);
    expect(within(etiketten).queryByRole('link')).not.toBeInTheDocument();
  });
});


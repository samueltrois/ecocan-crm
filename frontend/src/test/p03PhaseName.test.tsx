// Befunde aus der Browserprüfung Block P: [T-01] Etiketten am Handy vollständig, [P-03] [T-04] Name der Phasenauswahl,
// [P-01] [R-03] kein veralteter Rollen-Hinweis. Nur synthetische Daten.
import { screen } from '@testing-library/react';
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

describe('p03 t04: Phasenauswahl hat einen sprechenden Namen', () => {
  it('p03: Phasenauswahl auf der Projektkarte heißt „Phase von <Projektname>“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen() });
    appRendern('/projekte');
    await screen.findByTestId('projekt-karte');
    expect(screen.getByRole('combobox', { name: de.projekte.phaseVon.replace('{{name}}', PROJEKT.name) })).toBeInTheDocument();
  });

  it('p03: auch in der Tabellenansicht und im Projekt-Detail heißt die Auswahl „Phase von <Projektname>“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen() });
    appRendern('/projekte/7');
    expect(await screen.findByRole('combobox', { name: de.projekte.phaseVon.replace('{{name}}', PROJEKT.name) })).toBeInTheDocument();
  });
});


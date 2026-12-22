// [A-04] [R-02] Artikel-Auswahl in der Position (GET /artikel?suche=), gegen API-Vertrag Block A (gemockt).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Artikel, PositionEingabe } from '../api/typenAngebot';
import { angebotRouten, ohneEk, testAngebot, testPosition } from './angebotdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite } from './projektdaten';

const OHNE_EK = RECHTE_VERKAUF.filter((r) => r !== 'preise.ek_sehen');
const ARTIKEL: Artikel = {
  id: 9, lieferant: { id: 20, name: 'Leuchten Muster GmbH' }, artikelnummer: 'P6060-40', hersteller: 'Muster',
  bezeichnung: 'LED-Panel 60×60, 4000 K', produktgruppe: { code: 'leuchten', name: 'Leuchten' }, einheit: 'Stk', aktiv: true, ek_listenpreis: 84.5,
};
/** [R-02] So liefert die API den Artikel ohne preise.ek_sehen: ek_listenpreis fehlt ganz. */
const ARTIKEL_OHNE_EK: Artikel = Object.fromEntries(Object.entries(ARTIKEL).filter(([k]) => k !== 'ek_listenpreis')) as unknown as Artikel;

function routen(protokoll: TestAnfrage[], ekSehen = true) {
  const a = testAngebot(5);
  return angebotRouten(protokoll, [ekSehen ? a : ohneEk(a)], {
    eigene: (x) => (x.pfad === '/artikel' ? [200, seite([ekSehen ? ARTIKEL : ARTIKEL_OHNE_EK])] : undefined),
  });
}
const puts = (p: TestAnfrage[]) => p.filter((x) => x.methode === 'PUT');

describe('a04: Artikel-Auswahl in der Position', () => {
  it('[A-04] Artikel suchen und übernehmen: artikel_id, Text, Einheit, Produktgruppe und Listen-EK (mit EK-Recht)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await screen.findAllByTestId('position-zeile');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.hinzufuegen }));
    await user.click(screen.getByRole('button', { name: 'Artikel wählen für Position 3' }));
    const suche = within(await screen.findByTestId('artikel-suche'));
    await user.type(suche.getByLabelText(de.angebote.artikel.suche, { exact: false }), 'P6060');
    const treffer = within(await suche.findByTestId('artikel-treffer'));
    expect(treffer.getByText(/P6060-40 · Muster · Leuchten Muster GmbH/)).toBeInTheDocument();
    expect(treffer.getByTestId('artikel-ek')).toHaveTextContent('84,50');
    const abfrage = protokoll.filter((x) => x.pfad === '/artikel').at(-1)?.parameter;
    expect(abfrage?.get('suche')).toBe('P6060');
    expect(abfrage?.get('aktiv')).toBe('true');
    await user.click(treffer.getByRole('button', { name: `${ARTIKEL.bezeichnung} übernehmen` }));
    expect(screen.getByLabelText('Text Position 3')).toHaveValue(ARTIKEL.bezeichnung);
    expect(screen.getByLabelText('EK Position 3')).toHaveValue('84,5');
    expect(screen.getByLabelText('Produktgruppe Position 3')).toHaveValue('leuchten');
    expect(screen.getAllByTestId('artikel-verknuepft').at(-1)).toHaveTextContent('P6060-40');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.speichern }));
    await waitFor(() => expect(puts(protokoll)).toHaveLength(1));
    const neu = (puts(protokoll)[0]?.body as { positionen: PositionEingabe[] }).positionen[2];
    expect(neu).toMatchObject({ id: null, artikel_id: 9, produktgruppe: 'leuchten', einheit: 'Stk', ek_einzel: 84.5, text: ARTIKEL.bezeichnung });
  });

  it('[A-04] Verknüpfung einer gespeicherten Position lösen sendet artikel_id null', async () => {
    const protokoll: TestAnfrage[] = [];
    const a = testAngebot(5, { positionen: [testPosition(77, 1, 'LED-Panel', { artikel: { id: 9, artikelnummer: 'P6060-40', hersteller: 'Muster', bezeichnung: 'LED-Panel 60×60' } })] });
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten(protokoll, [a]) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    expect(await screen.findByTestId('artikel-verknuepft')).toHaveTextContent('P6060-40 · LED-Panel 60×60');
    await user.click(screen.getByRole('button', { name: 'Artikel-Verknüpfung von Position 1 lösen' }));
    await user.click(screen.getByRole('button', { name: de.angebote.pos.speichern }));
    await waitFor(() => expect(puts(protokoll)).toHaveLength(1));
    expect((puts(protokoll)[0]?.body as { positionen: PositionEingabe[] }).positionen[0]).toMatchObject({ id: 77, artikel_id: null });
  });

  it('[A-04] [R-02] ohne preise.ek_sehen kein Listen-EK, auch wenn die API ihn (fehlerhaft) liefert; kein ek_einzel im Body', async () => {
    const protokoll: TestAnfrage[] = [];
    const a = ohneEk(testAngebot(5));
    apiAttrappe({
      angemeldet: testBenutzer(OHNE_EK),
      routen: angebotRouten(protokoll, [a], { eigene: (x) => (x.pfad === '/artikel' ? [200, seite([ARTIKEL])] : undefined) }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await screen.findAllByTestId('position-zeile');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.hinzufuegen }));
    await user.click(screen.getByRole('button', { name: 'Artikel wählen für Position 3' }));
    const suche = within(await screen.findByTestId('artikel-suche'));
    await user.type(suche.getByLabelText(de.angebote.artikel.suche, { exact: false }), 'Panel');
    const treffer = within(await suche.findByTestId('artikel-treffer'));
    expect(treffer.queryByTestId('artikel-ek')).not.toBeInTheDocument();
    expect(treffer.queryByText(/84,50/)).not.toBeInTheDocument();
    await user.click(treffer.getByRole('button', { name: `${ARTIKEL.bezeichnung} übernehmen` }));
    await user.type(screen.getByLabelText('VK Position 3'), '130');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.speichern }));
    await waitFor(() => expect(puts(protokoll)).toHaveLength(1));
    const neu = (puts(protokoll)[0]?.body as { positionen: PositionEingabe[] }).positionen[2];
    expect(neu).toMatchObject({ artikel_id: 9, vk_einzel: 130 });
    expect(neu).not.toHaveProperty('ek_einzel');
    expect(neu).not.toHaveProperty('faktor');
  });

  it('[A-04] [T-01] am Handy: Artikel-Auswahl in der Positionskarte bedienbar', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await screen.findAllByTestId('position-karte');
    await user.click(screen.getByRole('button', { name: 'Artikel wählen für Position 1' }));
    expect(await screen.findByTestId('artikel-suche')).toBeInTheDocument();
  });
});

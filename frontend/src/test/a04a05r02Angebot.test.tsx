import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { PositionEingabe } from '../api/typenAngebot';
import { apiAttrappe, appRendern, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { angebotRouten, ohneEk, testAehnliche, testAngebot, testMindestmargeFreigabe } from './angebotdaten';
import { testFirma } from './testdaten';
import { seite, testProjekt } from './projektdaten';

const OHNE_EK = RECHTE_VERKAUF.filter((r) => r !== 'preise.ek_sehen');
const puts = (p: TestAnfrage[]) => p.filter((a) => a.methode === 'PUT');
const aehnlicheAbfragen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/angebotspositionen/aehnliche');

describe('a04: ähnliche frühere Positionen beim Tippen', () => {
  it('a04: Tippen zeigt ähnliche Positionen mit Preis, Firma und Angebot; Übernehmen setzt Text, Einheit, VK und Rabatt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [testAngebot(5)], { aehnliche: [testAehnliche({ gleicher_artikel: true })] }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await screen.findAllByTestId('position-zeile');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.hinzufuegen }));
    await user.type(screen.getByLabelText('Text Position 3'), 'Hallenstr');
    const vorschlag = within(await screen.findByTestId('aehnliche-position'));
    expect(vorschlag.getByText('LED-Hallenstrahler 150 W')).toBeInTheDocument();
    expect(vorschlag.getByRole('link', { name: 'A-2627-003' })).toHaveAttribute('href', '/angebote/3');
    expect(vorschlag.getByText(/Beta Bau AG/)).toBeInTheDocument();
    expect(vorschlag.getByText(/VK 189,00/)).toBeInTheDocument();
    expect(vorschlag.getByText(/Rabatt 5 % \(netto 179,55/)).toBeInTheDocument();
    expect(vorschlag.getByText(de.angebote.aehnliche.gleicherArtikel)).toBeInTheDocument();
    expect(vorschlag.getByTestId('aehnliche-ek')).toHaveTextContent('EK 120,00');
    const abfrage = aehnlicheAbfragen(protokoll).at(-1)?.parameter;
    expect(abfrage?.get('text')).toBe('Hallenstr');
    expect(abfrage?.get('ohne_angebot_id')).toBe('5');

    await user.click(vorschlag.getByRole('button', { name: de.angebote.aehnliche.uebernehmen }));
    expect(screen.getByLabelText('Text Position 3')).toHaveValue('LED-Hallenstrahler 150 W');
    expect(screen.getByLabelText('VK Position 3')).toHaveValue('189');
    expect(screen.getByLabelText('Rabatt % Position 3')).toHaveValue('5');
    expect(screen.getByLabelText('EK Position 3')).toHaveValue('120');
    await user.type(screen.getByLabelText('Menge Position 3'), '0');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.speichern }));
    await waitFor(() => expect(puts(protokoll)).toHaveLength(1));
    const neu = (puts(protokoll)[0]?.body as { positionen: PositionEingabe[] }).positionen[2];
    // VK direkt: nie Faktor und VK zugleich
    expect(neu).toMatchObject({ id: null, text: 'LED-Hallenstrahler 150 W', menge: 10, vk_einzel: 189, rabatt_pct: 5, ek_einzel: 120, faktor: null });
  });

  it('a04: unter drei Zeichen keine Anfrage (die API verlangt text oder artikel_id)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten(protokoll, [testAngebot(5)], { aehnliche: [testAehnliche()] }) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await screen.findAllByTestId('position-zeile');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.hinzufuegen }));
    await user.type(screen.getByLabelText('Text Position 3'), 'LE');
    await new Promise((r) => setTimeout(r, 500));
    expect(aehnlicheAbfragen(protokoll)).toHaveLength(0);
  });
});

describe('a05: Angebot duplizieren', () => {
  it('a05: Zielfirma, Mengenfaktor und Menge je Position (0 = weglassen); nur geänderte Mengen gehen mit; danach das neue Angebot', async () => {
    const protokoll: TestAnfrage[] = [];
    const neu = testAngebot(9, { vorlage_angebot: { id: 5, nummer: 'A-2627-005' }, firma: { id: 15, name: 'Beta Bau AG' } });
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [testAngebot(5), neu], {
        eigene: (a) => {
          if (a.pfad === '/angebote/5/duplizieren') return [201, neu];
          if (a.pfad === '/firmen' && a.methode === 'GET') return [200, seite([testFirma(15, 'Beta Bau AG')])];
          if (a.pfad === '/firmen/15/ansprechpartner') return [200, []];
          return undefined;
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.duplizieren.knopf }));
    const dialog = within(await screen.findByTestId('duplizieren-dialog'));
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.andereFirma }));
    await user.type(dialog.getByLabelText(de.angebote.duplizieren.zielfirma), 'Beta');
    await user.click(await dialog.findByText('Beta Bau AG'));
    await user.clear(dialog.getByLabelText(de.angebote.duplizieren.mengenfaktor, { exact: false }));
    await user.type(dialog.getByLabelText(de.angebote.duplizieren.mengenfaktor, { exact: false }), '2');
    await user.type(dialog.getByLabelText('Neue Menge Position 2'), '0');
    await user.click(dialog.getByRole('button', { name: de.angebote.duplizieren.senden }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/angebote/5/duplizieren')).toBe(true));
    expect(protokoll.find((a) => a.pfad === '/angebote/5/duplizieren')?.body).toEqual({
      firma_id: 15,
      vertriebsweg: null,
      mengenfaktor: 2,
      mengen: { '78': 0 },
      preise: 'uebernehmen',
    });
    expect(await screen.findByText('Angebot A-2627-009 ist angelegt (dupliziert aus A-2627-005).')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'A-2627-005' })).toHaveAttribute('href', '/angebote/5');
  });

  it('a05: alle Positionen auf 0 wird vor dem Senden abgefangen; „neu berechnen“ gibt es nur mit EK-Recht', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(OHNE_EK), routen: angebotRouten(protokoll, [ohneEk(testAngebot(5))]) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.duplizieren.knopf }));
    const dialog = within(await screen.findByTestId('duplizieren-dialog'));
    expect(dialog.queryByText(de.angebote.duplizieren.preiseNeu)).not.toBeInTheDocument();
    await user.type(dialog.getByLabelText('Neue Menge Position 1'), '0');
    await user.type(dialog.getByLabelText('Neue Menge Position 2'), '0');
    await user.click(dialog.getByRole('button', { name: de.angebote.duplizieren.senden }));
    expect(await dialog.findByText(de.fehler.api.keine_positionen)).toBeInTheDocument();
    expect(protokoll.some((a) => a.pfad === '/angebote/5/duplizieren')).toBe(false);
  });
});

describe('r02: Angebot ohne preise.ek_sehen', () => {
  it('r02 a02 a03: kein EK, Faktor, Herkunft, Marge oder Mindestmarge-Hinweis – auch wenn die API sie (fehlerhaft) liefert', async () => {
    const protokoll: TestAnfrage[] = [];
    // Absichtlich MIT EK-Feldern und „unter Mindestmarge“: die Oberfläche richtet sich nach dem Recht.
    const a = testAngebot(5, {
      kalkulation: { ...testAngebot(5).kalkulation, unter_mindestmarge: true, gruende: ['marge_zu_niedrig'], marge_pct: 12 },
    });
    apiAttrappe({ angemeldet: testBenutzer(OHNE_EK), routen: angebotRouten(protokoll, [a], { aehnliche: [testAehnliche()] }) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await screen.findAllByTestId('position-zeile');
    for (const text of [de.angebote.pos.ek, de.angebote.pos.faktor, de.angebote.pos.marge, de.angebote.kalkulation.ekNetto, de.angebote.kalkulation.mindestmarge]) {
      expect(screen.queryByText(text)).not.toBeInTheDocument();
    }
    expect(screen.queryByTestId('faktor-herkunft')).not.toBeInTheDocument();
    expect(screen.queryByTestId('unter-mindestmarge')).not.toBeInTheDocument();
    expect(screen.queryByTestId('mindestmarge-erreicht')).not.toBeInTheDocument();
    expect(screen.queryByTestId('marge')).not.toBeInTheDocument();
    expect(screen.queryByText(/31 %/)).not.toBeInTheDocument();
    expect(screen.queryByText(/12 %/)).not.toBeInTheDocument();
    expect(screen.queryByText(/84,5/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText('EK Position 1')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Faktor Position 1')).not.toBeInTheDocument();
    expect(screen.getByTestId('vk-netto')).toHaveTextContent('1.920,36');

    // A-04 ohne EK-Recht: Preis ja, EK/Faktor/Marge nein
    await user.type(screen.getByLabelText('Text Position 1'), ' Halle');
    const vorschlag = within(await screen.findByTestId('aehnliche-position'));
    expect(vorschlag.getByText(/VK 189,00/)).toBeInTheDocument();
    expect(vorschlag.queryByTestId('aehnliche-ek')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: de.angebote.pos.speichern }));
    await waitFor(() => expect(puts(protokoll)).toHaveLength(1));
    for (const p of (puts(protokoll)[0]?.body as { positionen: Record<string, unknown>[] }).positionen) {
      expect(p).not.toHaveProperty('ek_einzel');
      expect(p).not.toHaveProperty('faktor');
    }
    // Faktor-Endpunkte werden nie aufgerufen
    expect(protokoll.some((x) => x.pfad.includes('/faktoren'))).toBe(false);
  });

  it('r02 a03: ohne EK-Recht ist „Freigabe anfordern“ im Entwurf immer da, ohne jede Aussage zur Marge', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(OHNE_EK),
      routen: angebotRouten(protokoll, [ohneEk(testAngebot(5))], {
        eigene: (a) => (a.pfad === '/angebote/5/freigabe-anfordern' ? [201, testMindestmargeFreigabe(41)] : undefined),
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const kalk = within(await screen.findByTestId('kalkulation'));
    expect(kalk.getByText(de.angebote.freigabe.hinweisOhneEk)).toBeInTheDocument();
    await user.click(kalk.getByRole('button', { name: de.angebote.freigabe.anfordern }));
    await user.click(await screen.findByRole('button', { name: de.angebote.freigabe.anfordernSenden }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/angebote/5/freigabe-anfordern')).toBe(true));
  });

  it('r02 a02: Projekt-Reiter „Faktoren“ fehlt ohne EK-Recht, und es gibt keine Anfrage an die Faktoren', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(OHNE_EK),
      routen: angebotRouten(protokoll, [], { eigene: (a) => (a.pfad === '/projekte/7' ? [200, testProjekt(7, 'Halle Nord')] : undefined) }),
    });
    appRendern('/projekte/7?abschnitt=faktoren');
    expect(await screen.findByRole('tab', { name: de.projekte.abschnitte.angebote })).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: de.projekte.abschnitte.faktoren })).not.toBeInTheDocument();
    expect(protokoll.some((x) => x.pfad.includes('/faktoren'))).toBe(false);
  });

  it('r02 a03: in der Freigaben-Liste ohne EK-Recht weder EK, Marge noch Gründe', async () => {
    const rechte = RECHTE_GF.filter((r) => r !== 'preise.ek_sehen');
    apiAttrappe({
      angemeldet: testBenutzer(rechte),
      routen: (a) => (a.pfad === '/freigaben' && a.methode === 'GET' ? [200, seite([testMindestmargeFreigabe(40)])] : undefined),
    });
    appRendern('/freigaben?typ=mindestmarge');
    const karte = within(await screen.findByTestId('freigabe'));
    expect(karte.getByRole('link', { name: 'Angebot A-2627-005' })).toBeInTheDocument();
    expect(karte.queryByText('16 %')).not.toBeInTheDocument();
    expect(karte.queryByText(de.angebote.kalkulation.ekNetto, { exact: false })).not.toBeInTheDocument();
    expect(karte.queryByText(de.angebote.gruende.marge_zu_niedrig)).not.toBeInTheDocument();
  });
});

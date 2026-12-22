import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { PositionEingabe } from '../api/typenAngebot';
import { neueReihe, positionFuerPut, reiheAusPosition, vkEingeben, faktorEingeben } from '../seiten/angebot/positionsZeilen';
import { zahlLesen } from '../seiten/projekt/werkzeug';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { angebotRouten, testAngebot, testPosition } from './angebotdaten';
import { testProjekt } from './projektdaten';

const puts = (p: TestAnfrage[]) => p.filter((a) => a.methode === 'PUT');
const gesendet = (p: TestAnfrage[]) => (puts(p).at(-1)?.body as { positionen: PositionEingabe[] }).positionen;

describe('a02: Preisregel beim Speichern (eine Funktion)', () => {
  it('a02: Standard-/Projektfaktor bleibt automatisch (EK, ohne Faktor und VK); manueller Faktor = EK + Faktor; VK direkt = EK + VK', () => {
    const auto = reiheAusPosition(testPosition(1, 1, 'A'), true);
    expect(positionFuerPut(auto, true)).toMatchObject({ id: 1, ek_einzel: 84.5, faktor: null, vk_einzel: null, produktgruppe: 'leuchten' });
    const manuell = reiheAusPosition(testPosition(2, 2, 'B', { faktor_quelle: 'manuell', faktor: 1.6 }), true);
    expect(positionFuerPut(manuell, true)).toMatchObject({ ek_einzel: 84.5, faktor: 1.6, vk_einzel: null });
    const direkt = reiheAusPosition(testPosition(3, 3, 'C', { faktor: null, faktor_quelle: null, vk_einzel: 129 }), true);
    expect(positionFuerPut(direkt, true)).toMatchObject({ ek_einzel: 84.5, faktor: null, vk_einzel: 129 });
  });

  it('a02: Faktor eingeben macht die Position „manuell“ und leert den VK; VK eingeben macht sie „VK direkt“ und leert den Faktor', () => {
    const r = faktorEingeben(reiheAusPosition(testPosition(1, 1, 'A'), true), '1,455');
    expect(positionFuerPut(r, true)).toMatchObject({ faktor: 1.455, vk_einzel: null });
    const v = vkEingeben(r, '130', true);
    expect(positionFuerPut(v, true)).toMatchObject({ faktor: null, vk_einzel: 130 });
    expect(positionFuerPut(vkEingeben(v, '', true), true)).toMatchObject({ faktor: null, vk_einzel: null });
  });

  it('a02 r02: ohne preise.ek_sehen fehlen die Schlüssel ek_einzel und faktor; der VK wird immer mitgeschickt', () => {
    const r = reiheAusPosition(testPosition(1, 1, 'A'), false);
    const body = positionFuerPut(r, false);
    expect(body).not.toHaveProperty('ek_einzel');
    expect(body).not.toHaveProperty('faktor');
    expect(body).toMatchObject({ vk_einzel: 122.53 });
  });

  it('a02: Prüfungen vor dem Senden (Text, Menge, Faktor ohne EK) und Nachkommastellen laut Vertrag', () => {
    expect(positionFuerPut({ ...neueReihe(), text: ' ' }, true)).toMatchObject({ feld: 'text' });
    expect(positionFuerPut({ ...neueReihe(), text: 'x', menge: '0' }, true)).toMatchObject({ feld: 'menge' });
    expect(positionFuerPut(faktorEingeben({ ...neueReihe(), text: 'x' }, '1,4'), true)).toMatchObject({ feld: 'ek' });
    expect(zahlLesen('84,5025', 4)).toBe(84.5025);
    expect(zahlLesen('84,50251', 4)).toBeUndefined();
    // Faktor: Punkt = Dezimalzeichen; Menge: Punkt = Tausendertrennzeichen
    expect(zahlLesen('1.455', 3, true)).toBe(1.455);
    expect(zahlLesen('1.500', 3)).toBe(1500);
    expect(positionFuerPut({ ...neueReihe(), text: 'x', menge: '1.500', vk: '10' }, true)).toMatchObject({ menge: 1500 });
    expect(positionFuerPut(faktorEingeben({ ...neueReihe(), text: 'x', ek: '10' }, '1.455'), true)).toMatchObject({ faktor: 1.455 });
    expect(zahlLesen('1.234', 4)).toBe(1234);
  });
});

describe('a02: Faktoren im Angebot-Editor', () => {
  it('a02 t01: am PC Tabelle mit Herkunft des Faktors (Standard, VK direkt) und Aufschlag bei VK direkt', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], [testAngebot(5)]) });
    appRendern('/angebote/5');
    const zeilen = await screen.findAllByTestId('position-zeile');
    expect(within(zeilen[0] as HTMLElement).getByTestId('faktor-herkunft')).toHaveTextContent(de.angebote.pos.herkunft.standard);
    expect(within(zeilen[0] as HTMLElement).getByText('1,45')).toBeInTheDocument();
    expect(within(zeilen[1] as HTMLElement).getByTestId('faktor-herkunft')).toHaveTextContent(de.angebote.pos.herkunft.vkDirekt);
    expect(within(zeilen[1] as HTMLElement).getByText('Aufschlag 1,5')).toBeInTheDocument();
    expect(screen.queryByTestId('position-karte')).not.toBeInTheDocument();
  });

  it('a02 t01: am Handy (375 px) Positionen als Karten mit beschrifteten Feldern', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], [testAngebot(5)]) });
    appRendern('/angebote/5');
    const karten = await screen.findAllByTestId('position-karte');
    expect(karten).toHaveLength(2);
    expect(within(karten[0] as HTMLElement).getByLabelText('Faktor Position 1')).toBeInTheDocument();
    expect(screen.queryByTestId('positionen-tabelle')).not.toBeInTheDocument();
  });

  it('a02: Faktor an einer Position ändern sendet die ganze Liste; die Herkunft zeigt „Faktor an der Position“', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten(protokoll, [testAngebot(5)]) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const faktor = await screen.findByLabelText('Faktor Position 1');
    await user.type(faktor, '1,6');
    expect(within(screen.getAllByTestId('position-zeile')[0] as HTMLElement).getByTestId('faktor-herkunft')).toHaveTextContent(de.angebote.pos.herkunft.position);
    await user.click(screen.getByRole('button', { name: de.angebote.pos.speichern }));
    await waitFor(() => expect(puts(protokoll)).toHaveLength(1));
    expect(puts(protokoll)[0]?.pfad).toBe('/angebote/5/positionen');
    expect(gesendet(protokoll)).toEqual([
      { id: 77, artikel_id: null, produktgruppe: 'leuchten', text: 'LED-Panel 60×60, 4000 K', menge: 12, einheit: 'Stk', rabatt_pct: 0, ist_optional: false, ek_einzel: 84.5, faktor: 1.6, vk_einzel: null },
      { id: 78, artikel_id: null, produktgruppe: 'lichtsteuerung', text: 'Lichtsteuerung DALI', menge: 1, einheit: 'Stk', rabatt_pct: 0, ist_optional: false, ek_einzel: 300, faktor: null, vk_einzel: 450 },
    ]);
  });

  it('a02: 422 preis_fehlt zeigt an der Position „Kein Faktor hinterlegt“ und mit einstellungen.verwalten den Weg in die Verwaltung', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: angebotRouten(protokoll, [testAngebot(5)], {
        eigene: (a) =>
          a.methode === 'PUT' ? [422, { code: 'preis_fehlt', meldung: 'x', details: { pos_nr: 3, grund: 'faktor_fehlt' } }] : undefined,
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await screen.findAllByTestId('position-zeile');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.hinzufuegen }));
    await user.type(screen.getByLabelText('Text Position 3'), 'Zubehör Montageset');
    await user.selectOptions(screen.getByLabelText('Produktgruppe Position 3'), 'zubehoer');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.speichern }));
    const hinweis = await screen.findByTestId('kein-faktor');
    expect(within(screen.getAllByTestId('position-zeile')[2] as HTMLElement).getByTestId('kein-faktor')).toBe(hinweis);
    expect(hinweis).toHaveTextContent(de.angebote.pos.keinFaktor);
    expect(within(hinweis).getByRole('link', { name: de.angebote.pos.zurVerwaltung })).toHaveAttribute('href', '/verwaltung/produktgruppen');
    expect(screen.getByText(/Position 3 hat keinen Preis/)).toBeInTheDocument();
    expect(gesendet(protokoll)[2]).toMatchObject({ id: null, produktgruppe: 'zubehoer', ek_einzel: null, faktor: null, vk_einzel: null });
  });

  it('a02: ohne einstellungen.verwalten kein Link in die Verwaltung', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten([], [testAngebot(5)], {
        eigene: (a) => (a.methode === 'PUT' ? [422, { code: 'preis_fehlt', meldung: 'x', details: { pos_nr: 1, grund: 'faktor_fehlt' } }] : undefined),
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.type(await screen.findByLabelText('Text Position 1'), ' neu');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.speichern }));
    expect(await screen.findByTestId('kein-faktor')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: de.angebote.pos.zurVerwaltung })).not.toBeInTheDocument();
  });

  it('a02: „Faktoren neu anwenden“ ruft den Endpunkt und nennt die neu berechneten Positionen; gesperrt bei ungespeicherten Änderungen', async () => {
    const protokoll: TestAnfrage[] = [];
    const nachher = testAngebot(5, { geaendert_am: '2026-12-22T13:00:00Z', geaendert: [1] });
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [testAngebot(5)], { eigene: (a) => (a.pfad === '/angebote/5/faktoren-anwenden' && a.methode === 'POST' ? [200, nachher] : undefined) }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const knopf = await screen.findByRole('button', { name: de.angebote.pos.faktorenAnwenden });
    await user.type(screen.getByLabelText('Menge Position 1'), '0');
    expect(knopf).toBeDisabled();
    await user.click(screen.getByRole('button', { name: de.angebote.pos.verwerfen }));
    expect(screen.getByRole('button', { name: de.angebote.pos.faktorenAnwenden })).toBeEnabled();
    await user.click(screen.getByRole('button', { name: de.angebote.pos.faktorenAnwenden }));
    expect(await screen.findByTestId('faktoren-angewendet')).toHaveTextContent('Position 1');
  });

  it('a02: Positionen eines versendeten Angebots sind nur lesbar (bearbeitbar = false)', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], [testAngebot(5, { status: 'versendet', bearbeitbar: false })]) });
    appRendern('/angebote/5');
    await screen.findAllByTestId('position-zeile');
    expect(screen.getByText(de.angebote.gesperrt)).toBeInTheDocument();
    expect(screen.queryByLabelText('Text Position 1')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.angebote.pos.speichern })).not.toBeInTheDocument();
  });
});

describe('a02: Produktgruppen und Faktoren verwalten, Projektfaktoren', () => {
  it('a02: Verwaltung zeigt Standardfaktoren je Vertriebsweg und speichert sie je Produktgruppe (PUT ersetzt die Liste)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: angebotRouten(protokoll, [], {
        eigene: (a) => {
          if (a.pfad === '/produktgruppen/faktoren') {
            return [200, [
              { produktgruppe: 'leuchten', vertriebsweg: 'direkt', faktor: 1.45 },
              { produktgruppe: { code: 'leuchten', name: 'Leuchten' }, vertriebsweg: { code: 'elektriker', bezeichnung: 'über Elektriker' }, faktor: 1.3 },
            ]];
          }
          if (a.pfad === '/produktgruppen/1/faktoren' && a.methode === 'PUT') return [200, a.body];
          return undefined;
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/produktgruppen');
    const direkt = await screen.findByLabelText('Faktor Leuchten, direkt fakturiert');
    expect(direkt).toHaveValue('1,45');
    expect(screen.getByLabelText('Faktor Leuchten, über Elektriker')).toHaveValue('1,3');
    await user.clear(direkt);
    await user.type(direkt, '1,5');
    await user.click(screen.getByRole('button', { name: 'Leuchten speichern' }));
    await waitFor(() => expect(puts(protokoll)).toHaveLength(1));
    expect(puts(protokoll)[0]?.body).toEqual([
      { vertriebsweg: 'direkt', faktor: 1.5 },
      { vertriebsweg: 'elektriker', faktor: 1.3 },
    ]);
  });

  it('a02: neue Produktgruppe anlegen; 409 code_doppelt wird verständlich angezeigt', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: angebotRouten([], [], {
        eigene: (a) => {
          if (a.pfad === '/produktgruppen/faktoren') return [200, []];
          if (a.pfad === '/produktgruppen' && a.methode === 'POST') return [409, { code: 'code_doppelt', meldung: 'x', details: null }];
          return undefined;
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/produktgruppen');
    await user.type(await screen.findByLabelText(de.produktgruppen.code, { exact: false }), 'leuchten');
    await user.type(screen.getAllByLabelText(de.produktgruppen.name)[0] as HTMLElement, 'Leuchten');
    await user.click(screen.getByRole('button', { name: de.produktgruppen.anlegen }));
    expect(await screen.findByText(de.fehler.api.code_doppelt)).toBeInTheDocument();
  });

  it('a02 r01: die Verwaltung der Faktoren ist nur mit einstellungen.verwalten erreichbar', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], []) });
    appRendern('/verwaltung/produktgruppen');
    expect(await screen.findByText(de.fehler.keineBerechtigung.titel)).toBeInTheDocument();
  });

  it('a02: Projekt-Reiter „Faktoren“: Projektfaktor je Produktgruppe speichern (leer = Standard)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [], {
        eigene: (a) => {
          if (a.pfad === '/projekte/7') return [200, testProjekt(7, 'Halle Nord', { vertriebsweg: { code: 'direkt', bezeichnung: 'direkt fakturiert' } })];
          if (a.pfad === '/projekte/7/faktoren' && a.methode === 'GET') return [200, [{ produktgruppe: 'leuchten', faktor: 1.38 }]];
          if (a.pfad === '/projekte/7/faktoren' && a.methode === 'PUT') return [200, a.body];
          return undefined;
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=faktoren');
    expect(await screen.findByLabelText('Projektfaktor für Leuchten')).toHaveValue('1,38');
    await user.type(screen.getByLabelText('Projektfaktor für Zubehör'), '1,4');
    await user.click(screen.getByRole('button', { name: de.projekte.faktoren.speichern }));
    await waitFor(() => expect(puts(protokoll)).toHaveLength(1));
    expect(puts(protokoll)[0]?.body).toEqual([
      { produktgruppe: 'leuchten', faktor: 1.38 },
      { produktgruppe: 'zubehoer', faktor: 1.4 },
    ]);
  });
});

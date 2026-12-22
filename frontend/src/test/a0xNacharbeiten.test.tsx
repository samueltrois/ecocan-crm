// Nacharbeiten aus Scheibe A gegen den inzwischen geschlossenen Vertrag Block A (gemockte API).
// [A-03] Begründung, beantragt_von/am · [A-04] Übernehmen verknüpft Artikel und Produktgruppe ·
// [A-05] Duplizieren: fehlend = wie Vorlage, null = leeren · [A-08] nachfass_tage wie vom Server · [R-02] ohne daten.stand
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Einstellung } from '../api/typen';
import type { PositionEingabe } from '../api/typenAngebot';
import { angebotRouten, ohneEk, testAehnliche, testAngebot, testAnsprechpartner, testMindestmargeFreigabe } from './angebotdaten';
import { apiAttrappe, appRendern, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite } from './projektdaten';

const OHNE_EK = RECHTE_GF.filter((r) => r !== 'preise.ek_sehen');

describe('A-03 Begründung des Antragstellers', () => {
  it('[A-03] Freigaben-Liste zeigt Begründung, angefordert von und am', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: (a) => (a.pfad === '/freigaben' && a.methode === 'GET' ? [200, seite([testMindestmargeFreigabe(40)])] : undefined),
    });
    appRendern('/freigaben?typ=mindestmarge');
    const karte = within(await screen.findByTestId('freigabe'));
    expect(karte.getByTestId('freigabe-begruendung')).toHaveTextContent('Folgeauftrag in Aussicht');
    expect(karte.getByText(/Angefordert von Test Verkauf am/)).toBeInTheDocument();
  });

  it('[A-03] [R-02] ohne preise.ek_sehen: daten nur {angebot_nummer, begruendung} (kein stand) – Karte zeigt Begründung, kein EK', async () => {
    const f = testMindestmargeFreigabe(41, { daten: { angebot_nummer: 'A-2627-005', begruendung: 'Kunde wichtig' } });
    apiAttrappe({
      angemeldet: testBenutzer(OHNE_EK),
      routen: (a) => (a.pfad === '/freigaben' && a.methode === 'GET' ? [200, seite([f])] : undefined),
    });
    appRendern('/freigaben?typ=mindestmarge');
    const karte = within(await screen.findByTestId('freigabe'));
    expect(karte.getByTestId('freigabe-begruendung')).toHaveTextContent('Kunde wichtig');
    expect(karte.queryByText(de.angebote.kalkulation.ekNetto)).not.toBeInTheDocument();
    expect(karte.queryByText(de.freigaben.mindestmarge.gruende)).not.toBeInTheDocument();
  });

  it('[A-03] Angebot zeigt Antrag: Begründung aus GET /freigaben/{id}, angefordert von und am', async () => {
    const protokoll: TestAnfrage[] = [];
    const a = testAngebot(5, {
      status: 'freigabe_noetig',
      freigabe: { id: 40, status: 'offen', entschieden_von: null, entschieden_am: null, kommentar: null, gilt_fuer_aktuellen_stand: true },
    });
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [a], {
        eigene: (x) => (x.pfad === '/freigaben/40' && x.methode === 'GET' ? [200, testMindestmargeFreigabe(40)] : undefined),
      }),
    });
    appRendern('/angebote/5');
    const antrag = await screen.findByTestId('freigabe-antrag');
    expect(await within(antrag).findByText('Begründung: Folgeauftrag in Aussicht')).toBeInTheDocument();
    expect(within(antrag).getByText(/Angefordert von Test Verkauf am/)).toBeInTheDocument();
  });
});

describe('A-04 Übernehmen verknüpft Artikel', () => {
  it('[A-04] „Übernehmen“ setzt artikel_id und produktgruppe der früheren Position', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [testAngebot(5)], {
        aehnliche: [testAehnliche({ gleicher_artikel: true, artikel_id: 9, produktgruppe: { code: 'zubehoer', name: 'Zubehör' } })],
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await screen.findAllByTestId('position-zeile');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.hinzufuegen }));
    await user.type(screen.getByLabelText('Text Position 3'), 'Hallenstr');
    const vorschlag = within(await screen.findByTestId('aehnliche-position'));
    await user.click(vorschlag.getByRole('button', { name: de.angebote.aehnliche.uebernehmen }));
    expect(screen.getByLabelText('Produktgruppe Position 3')).toHaveValue('zubehoer');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.speichern }));
    await waitFor(() => expect(protokoll.filter((x) => x.methode === 'PUT')).toHaveLength(1));
    const neu = (protokoll.find((x) => x.methode === 'PUT')?.body as { positionen: PositionEingabe[] }).positionen[2];
    expect(neu).toMatchObject({ artikel_id: 9, produktgruppe: 'zubehoer', vk_einzel: 189, faktor: null });
  });
});

describe('A-05 Duplizieren an dieselbe Firma', () => {
  function aufbau(protokoll: TestAnfrage[]) {
    const vorlage = testAngebot(5, {
      ansprechpartner: { id: 34, person_id: 1034, name: 'Maria Beispiel', email: 'maria@example.invalid' },
      projekt: { id: 7, nummer: 'P-2627-007', name: 'Halle Nord' },
    });
    const neu = testAngebot(9, { vorlage_angebot: { id: 5, nummer: 'A-2627-005' } });
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [vorlage, neu], {
        eigene: (a) => {
          if (a.pfad === '/angebote/5/duplizieren') return [201, neu];
          if (a.pfad === '/firmen/12/ansprechpartner') return [200, [testAnsprechpartner(34, 'Maria Beispiel'), testAnsprechpartner(35, 'Paul Muster')]];
          return undefined;
        },
      }),
    });
  }
  const body = (p: TestAnfrage[]) => p.find((a) => a.pfad === '/angebote/5/duplizieren')?.body as Record<string, unknown>;

  it('[A-05] ohne Auswahl fehlen ansprechpartner_id und projekt_id im Body (= wie Vorlage), nie null', async () => {
    const protokoll: TestAnfrage[] = [];
    aufbau(protokoll);
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.duplizieren.knopf }));
    const dialog = within(await screen.findByTestId('duplizieren-dialog'));
    expect(dialog.getByLabelText(de.angebote.felder.ansprechpartner)).toHaveDisplayValue('wie Vorlage (Maria Beispiel)');
    await user.click(dialog.getByRole('button', { name: de.angebote.duplizieren.senden }));
    await waitFor(() => expect(body(protokoll)).toBeDefined());
    expect(body(protokoll)).not.toHaveProperty('ansprechpartner_id');
    expect(body(protokoll)).not.toHaveProperty('projekt_id');
    expect(body(protokoll).firma_id).toBeNull();
  });

  it('[A-05] „Ohne Ansprechpartner“ und „Ohne Projekt“ senden ausdrücklich null; andere Person sendet ihre Id', async () => {
    const protokoll: TestAnfrage[] = [];
    aufbau(protokoll);
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.duplizieren.knopf }));
    const dialog = within(await screen.findByTestId('duplizieren-dialog'));
    await user.selectOptions(dialog.getByLabelText(de.angebote.felder.ansprechpartner), de.angebote.duplizieren.ohneAnsprechpartner);
    await user.selectOptions(dialog.getByLabelText(de.angebote.felder.projekt), de.angebote.duplizieren.ohneProjekt);
    await user.click(dialog.getByRole('button', { name: de.angebote.duplizieren.senden }));
    await waitFor(() => expect(body(protokoll)).toBeDefined());
    expect(body(protokoll)).toHaveProperty('ansprechpartner_id', null);
    expect(body(protokoll)).toHaveProperty('projekt_id', null);
  });

  it('[A-05] andere Person derselben Firma: ansprechpartner_id gesetzt, projekt_id fehlt', async () => {
    const protokoll: TestAnfrage[] = [];
    aufbau(protokoll);
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.duplizieren.knopf }));
    const dialog = within(await screen.findByTestId('duplizieren-dialog'));
    await user.selectOptions(await dialog.findByLabelText(de.angebote.felder.ansprechpartner), 'Paul Muster');
    await user.click(dialog.getByRole('button', { name: de.angebote.duplizieren.senden }));
    await waitFor(() => expect(body(protokoll)).toBeDefined());
    expect(body(protokoll)).toHaveProperty('ansprechpartner_id', 35);
    expect(body(protokoll)).not.toHaveProperty('projekt_id');
  });
});

describe('A-08 nachfass_tage', () => {
  it('[A-08] Einstellungsseite zeigt nach dem Speichern den Wert des Servers (aufsteigend sortiert)', async () => {
    const protokoll: TestAnfrage[] = [];
    const nachfass: Einstellung = {
      schluessel: 'nachfass_tage', wert: [7, 14], beschreibung: null, kennungen: 'A-08', geaendert_am: '2026-12-01T09:00:00Z',
      geaendert_von: null, startwert_unbestaetigt: false, typ: 'liste_ganzzahl', min: 1, max: 365,
    };
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: (a) => {
        protokoll.push(a);
        if (a.pfad === '/einstellungen' && a.methode === 'GET') return [200, [nachfass]];
        // Server sortiert aufsteigend; gleicher geaendert_am, damit nur der Wert die Anzeige bestimmt
        if (a.pfad === '/einstellungen/nachfass_tage' && a.methode === 'PATCH') return [200, { ...nachfass, wert: [3, 10, 21] }];
        return undefined;
      },
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/einstellungen');
    const zeile = within(await screen.findByTestId('einstellung'));
    const feld = zeile.getByLabelText(de.einstellungen.wert);
    expect(feld).toHaveValue('7, 14');
    await user.clear(feld);
    await user.type(feld, '21, 3, 10');
    await user.click(zeile.getByRole('button', { name: `${de.einstellungen.namen.nachfass_tage} speichern` }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ wert: [3, 10, 21] }));
    await waitFor(() => expect(within(screen.getByTestId('einstellung')).getByLabelText(de.einstellungen.wert)).toHaveValue('3, 10, 21'));
  });
});

describe('R-02 ohne daten.stand', () => {
  it('[R-02] [A-03] Angebot ohne EK-Recht mit offener Freigabe: Antrag ohne stand wird angezeigt, keine Marge', async () => {
    const a = ohneEk(
      testAngebot(5, {
        status: 'freigabe_noetig',
        freigabe: { id: 41, status: 'offen', entschieden_von: null, entschieden_am: null, kommentar: null, gilt_fuer_aktuellen_stand: true },
      }),
    );
    apiAttrappe({
      angemeldet: testBenutzer(OHNE_EK),
      routen: angebotRouten([], [a], {
        eigene: (x) =>
          x.pfad === '/freigaben/41'
            ? [200, testMindestmargeFreigabe(41, { daten: { angebot_nummer: 'A-2627-005', begruendung: 'Kunde wichtig' } })]
            : undefined,
      }),
    });
    appRendern('/angebote/5');
    expect(await screen.findByText('Begründung: Kunde wichtig')).toBeInTheDocument();
    expect(screen.queryByTestId('marge')).not.toBeInTheDocument();
    expect(screen.queryByTestId('ek-netto')).not.toBeInTheDocument();
  });
});

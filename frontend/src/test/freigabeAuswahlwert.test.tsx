import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { FreigabeAusgabe } from '../api/typen';
import { benachrichtigungZiel } from '../layout/Benachrichtigungen';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

// Synthetische Testdaten nach Vertrag „Freigabe neuer Auswahlwerte“
function freigabe(extra: Partial<FreigabeAusgabe> = {}): FreigabeAusgabe {
  return {
    id: 4,
    typ: 'auswahlwert_anlage',
    status: 'offen',
    erforderliches_recht: 'felder.verwalten',
    daten: { liste: 'mitbewerber', bezeichnung: 'Licht Beispiel', ziel_spalte: 'mitbewerber_id', weitere_bezuege: [8] },
    bezug_tabelle: 'projekt',
    bezug_id: 7,
    ergebnis_tabelle: null,
    ergebnis_id: null,
    beantragt_von: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' },
    beantragt_am: '2026-12-20T08:00:00Z',
    entschieden_von: null,
    entschieden_am: null,
    kommentar: null,
    ...extra,
  };
}

function routen(protokoll: TestAnfrage[], aehnliche: unknown[]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/freigaben' && a.methode === 'GET') return [200, { eintraege: [freigabe()], gesamt: 1, seite: 1, pro_seite: 20 }];
    if (a.pfad === '/auswahllisten/mitbewerber/aehnliche') return [200, aehnliche];
    if (a.pfad === '/freigaben/4/entscheiden') {
      return [200, freigabe({ status: 'freigegeben', ergebnis_tabelle: 'auswahlwert', ergebnis_id: 501 })];
    }
    return undefined;
  };
}

const NUR_FELDER = ['felder.verwalten'];
const entscheidungen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/freigaben/4/entscheiden');

describe('r03 p07: Freigabe neuer Mitbewerber (auswahlwert_anlage)', () => {
  it('r03: mit felder.verwalten ist die Freigaben-Ansicht erreichbar und zeigt die Liste, die Projekte und ähnliche Werte', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(NUR_FELDER), routen: routen(protokoll, [{ id: 501, code: 'licht_beispiel_ag', bezeichnung: 'Licht Beispiel AG', aehnlichkeit: 0.8 }]) });
    appRendern('/freigaben');
    const karte = within(await screen.findByTestId('freigabe'));
    expect(karte.getByText('Licht Beispiel')).toBeInTheDocument();
    expect(karte.getByText(de.freigaben.auswahlwert.listen.mitbewerber)).toBeInTheDocument();
    expect(karte.getByText('Betroffene Projekte: 2')).toBeInTheDocument();
    expect(karte.getAllByRole('link', { name: /Projekt öffnen/ }).map((l) => l.getAttribute('href'))).toEqual(['/projekte/7', '/projekte/8']);
    expect(await within(await karte.findByTestId('auswahlwert-aehnliche')).findByText('Licht Beispiel AG')).toBeInTheDocument();
    const anfrage = protokoll.find((a) => a.pfad === '/freigaben');
    expect(anfrage?.parameter.get('typ')).toBe('auswahlwert_anlage');
  });

  it('r03 p07: vorhandenen Wert zuordnen sendet auswahlwert_id (keine Doppeleinträge)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(NUR_FELDER), routen: routen(protokoll, [{ id: 501, code: 'licht_beispiel_ag', bezeichnung: 'Licht Beispiel AG', aehnlichkeit: 0.8 }]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const karte = within(await screen.findByTestId('freigabe'));
    await within(await karte.findByTestId('auswahlwert-aehnliche')).findByText('Licht Beispiel AG');
    // Bei ähnlichen Werten ist „Vorhandenen zuordnen“ vorgewählt, der ähnlichste Wert steht in der Auswahl.
    expect(karte.getByLabelText(de.freigaben.auswahlwert.wert)).toHaveValue('501');
    await user.click(karte.getByRole('button', { name: de.freigaben.freigeben }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    expect(entscheidungen(protokoll)[0]?.body).toEqual({ entscheidung: 'freigeben', kommentar: null, auswahlwert_id: 501, bezeichnung: null });
    expect(await screen.findByText('„Licht Beispiel“ ist freigegeben.')).toBeInTheDocument();
  });

  it('r03 p07: neu anlegen mit korrigiertem Namen sendet bezeichnung', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(NUR_FELDER), routen: routen(protokoll, []) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const karte = within(await screen.findByTestId('freigabe'));
    expect(await karte.findByText(de.freigaben.auswahlwert.keineAehnlichen)).toBeInTheDocument();
    const name = karte.getByLabelText(de.freigaben.auswahlwert.bezeichnung);
    await user.clear(name);
    await user.type(name, 'Licht Beispiel GmbH');
    await user.click(karte.getByRole('button', { name: de.freigaben.freigeben }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    expect(entscheidungen(protokoll)[0]?.body).toEqual({ entscheidung: 'freigeben', kommentar: null, auswahlwert_id: null, bezeichnung: 'Licht Beispiel GmbH' });
  });

  it('r03: ablehnen sendet weder Wert noch Namen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(NUR_FELDER), routen: routen(protokoll, []) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const karte = within(await screen.findByTestId('freigabe'));
    await karte.findByText(de.freigaben.auswahlwert.keineAehnlichen);
    await user.click(karte.getByRole('button', { name: de.freigaben.ablehnen }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    expect(entscheidungen(protokoll)[0]?.body).toEqual({ entscheidung: 'ablehnen', kommentar: null });
  });

  it('r03: ohne felder.verwalten und ohne andere Freigaberechte keine Freigaben-Ansicht', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF.filter((r) => r !== 'angebot.bearbeiten')) });
    appRendern('/freigaben');
    expect(await screen.findByText(de.fehler.keineBerechtigung.titel)).toBeInTheDocument();
  });

  it('r03: Benachrichtigung recht_vergeben führt zur Verwaltung', () => {
    const ziel = benachrichtigungZiel(
      { id: 1, art: 'recht_vergeben', titel: 'Recht felder.verwalten vergeben', text: null, bezug_tabelle: 'freigabe', bezug_id: 4, gelesen_am: null, erstellt_am: '2026-12-20T08:00:00Z' } as never,
      false,
    );
    expect(ziel).toBe('/verwaltung');
  });

  it('p07 k04: „Meine Vorschläge“ zeigt den vorgeschlagenen Mitbewerber mit Weg zurück zum Projekt', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], []) });
    appRendern('/freigaben/meine');
    const karte = within(await screen.findByTestId('mein-vorschlag'));
    expect(karte.getByText('Licht Beispiel')).toBeInTheDocument();
    expect(karte.getByText(new RegExp(de.meineVorschlaege.typ.auswahlwert_anlage))).toBeInTheDocument();
    expect(karte.getByRole('link', { name: de.meineVorschlaege.oeffnen })).toHaveAttribute('href', '/projekte/7');
  });
});

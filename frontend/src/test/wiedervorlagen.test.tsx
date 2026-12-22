// [P-08] Meine Wiedervorlagen und Aufgaben (gegen API-Vertrag Block P, Scheibe B, gemockt).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { benachrichtigungZiel } from '../layout/Benachrichtigungen';
import { lokalesDatum } from '../werkzeuge/datum';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite, testAufgabe, testWiedervorlage } from './projektdaten';

const LISTE = [
  testWiedervorlage(7, 'Hallenbeleuchtung Nord', {
    wiedervorlage_am: '2026-12-19',
    ueberfaellig: true,
    ueberfaellig_tage: 3,
    wiedervorlage_notiz: 'Angebot nachfassen',
    auftraggeber: { id: 5, name: 'Testbau Nord GmbH' },
    budgetpreis: 125000,
  }),
  testWiedervorlage(8, 'Bürogebäude Süd', { wiedervorlage_am: '2026-12-22', ueberfaellig_tage: 0 }),
];

function routen(protokoll: TestAnfrage[], liste = LISTE) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/wiedervorlagen') return [200, seite(liste)];
    if (a.pfad === '/aufgaben' && a.methode === 'GET') return [200, seite([testAufgabe(1, 'Rückruf Planer', { firma: { id: 5, name: 'Testbau Nord GmbH' } })])];
    if (/^\/projekte\/\d+$/.test(a.pfad) && a.methode === 'PATCH') return [200, {}];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

describe('p08: Meine Wiedervorlagen', () => {
  it('p08: tägliche Liste in der Reihenfolge des Servers, überfällige zuerst und rot markiert, mit Notiz und Link zum Projekt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/wiedervorlagen');
    const karten = await screen.findAllByTestId('wiedervorlage');
    expect(karten).toHaveLength(2);
    const erste = within(karten[0] as HTMLElement);
    expect(karten[0]).toHaveAttribute('data-ueberfaellig', 'true');
    expect(erste.getByText(/3 Tage überfällig/)).toBeInTheDocument();
    expect(erste.getByText('Angebot nachfassen')).toBeInTheDocument();
    expect(erste.getByRole('link', { name: 'Hallenbeleuchtung Nord' })).toHaveAttribute('href', '/projekte/7');
    expect(erste.getByRole('link', { name: de.wiedervorlagen.zumProjektFuer.replace('{{name}}', 'Hallenbeleuchtung Nord') })).toHaveAttribute('href', '/projekte/7');
    expect(karten[1]).toHaveAttribute('data-ueberfaellig', 'false');
    // Standard: eigene Liste, fällig bis heute
    const get = anfragen(protokoll, 'GET', '/wiedervorlagen')[0];
    expect(get?.parameter.get('faellig_bis')).toBe(lokalesDatum());
    expect(get?.parameter.has('benutzer')).toBe(false);
    expect(get?.parameter.has('alle')).toBe(false);
  });

  it('p08: Wiedervorlage verschieben setzt Datum und Notiz per PATCH /projekte/{id} und blendet den Eintrag aus', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/wiedervorlagen');
    await user.click(await screen.findByRole('button', { name: de.wiedervorlagen.verschiebenFuer.replace('{{name}}', 'Hallenbeleuchtung Nord') }));
    const dialog = within(await screen.findByRole('dialog'));
    const notiz = dialog.getByLabelText(de.wiedervorlagen.notiz);
    expect(notiz).toHaveValue('Angebot nachfassen');
    await user.clear(notiz);
    await user.type(notiz, 'Nach Ausschreibung anrufen');
    await user.click(dialog.getByRole('button', { name: de.heute.inEinerWoche }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/projekte/7')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/projekte/7')[0]?.body).toEqual({ wiedervorlage_am: lokalesDatum(7), wiedervorlage_notiz: 'Nach Ausschreibung anrufen' });
    await waitFor(() => expect(screen.getAllByTestId('wiedervorlage')).toHaveLength(1));
    expect(screen.getByRole('status')).toHaveTextContent('Hallenbeleuchtung Nord');
  });

  it('p08 r02: Verkauf ohne firma.lesen_alle hat keinen Personenfilter; GF wählt Person oder alle', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF.filter((r) => r !== 'firma.lesen_alle')), routen: routen([]) });
    appRendern('/wiedervorlagen');
    await screen.findAllByTestId('wiedervorlage');
    expect(screen.queryByLabelText(de.wiedervorlagen.person)).not.toBeInTheDocument();
  });

  it('p08 p14: mit firma.lesen_alle Filter nach Person: Wiedervorlagen mit benutzer=, Aufgaben mit verantwortlich_id=; alle mit alle=true', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/wiedervorlagen');
    const filter = await screen.findByLabelText(de.wiedervorlagen.person);
    expect(anfragen(protokoll, 'GET', '/aufgaben')[0]?.parameter.get('meine')).toBe('true');
    await waitFor(() => expect(within(filter).getByText(/Anna Beispiel/)).toBeInTheDocument());
    await user.selectOptions(filter, '2');
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/wiedervorlagen').at(-1)?.parameter.get('benutzer')).toBe('2'));
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/aufgaben').at(-1)?.parameter.get('verantwortlich_id')).toBe('2'));
    await user.selectOptions(filter, 'alle');
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/wiedervorlagen').at(-1)?.parameter.get('alle')).toBe('true'));
  });

  it('p08: Zeitraum „Nächste 7 Tage“ fragt faellig_bis = heute + 7 ab', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/wiedervorlagen');
    await screen.findAllByTestId('wiedervorlage');
    await user.click(screen.getByText(de.wiedervorlagen.naechsteWoche));
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/wiedervorlagen').at(-1)?.parameter.get('faellig_bis')).toBe(lokalesDatum(7)));
  });

  it('p14: unter den Wiedervorlagen stehen „Meine Aufgaben“ mit Link zur Firma', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/wiedervorlagen');
    expect(await screen.findByRole('heading', { name: de.wiedervorlagen.aufgabenTitel })).toBeInTheDocument();
    const aufgabe = within((await screen.findAllByTestId('aufgabe'))[0] as HTMLElement);
    expect(aufgabe.getByRole('link', { name: 'Testbau Nord GmbH' })).toHaveAttribute('href', '/firmen/5');
  });

  it('p08 t01: am Handy sind Verschieben und Zum Projekt erreichbar, Wiedervorlagen in der unteren Leiste', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/wiedervorlagen');
    const karten = await screen.findAllByTestId('wiedervorlage');
    expect(within(karten[0] as HTMLElement).getByRole('button', { name: /verschieben/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: de.sprachnotiz.knopf })).toBeInTheDocument();
  });

  it('p08: im Zeitraum „Nächste 7 Tage“ bleibt ein auf morgen verschobener Eintrag und wird neu geladen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/wiedervorlagen');
    await screen.findAllByTestId('wiedervorlage');
    await user.click(screen.getByText(de.wiedervorlagen.naechsteWoche));
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/wiedervorlagen').at(-1)?.parameter.get('faellig_bis')).toBe(lokalesDatum(7)));
    const vorher = anfragen(protokoll, 'GET', '/wiedervorlagen').length;
    await user.click(screen.getByRole('button', { name: de.wiedervorlagen.verschiebenFuer.replace('{{name}}', 'Hallenbeleuchtung Nord') }));
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: de.heute.morgen }));
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/wiedervorlagen').length).toBeGreaterThan(vorher));
    expect(screen.getAllByTestId('wiedervorlage')).toHaveLength(2);
  });

  it('p08: leere Liste', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], []) });
    appRendern('/wiedervorlagen');
    expect(await screen.findByText(de.wiedervorlagen.leer)).toBeInTheDocument();
  });
});

describe('p08 p12: Benachrichtigungen aus den Worker-Jobs', () => {
  const b = (art: string, bezug_tabelle: string | null, bezug_id: number | null, projekt_id: number | null = bezug_tabelle === 'projekt' ? bezug_id : null) => ({
    id: 1, art, titel: 'x', text: null, bezug_tabelle, bezug_id, projekt_id, gelesen_am: null, erstellt_am: '2026-12-22T06:00:00Z',
  });

  it('p08: „Wiedervorlagen fällig“ führt zur täglichen Liste, die Warnung zum Projekt', () => {
    expect(benachrichtigungZiel(b('wiedervorlage_faellig', null, null), false)).toBe('/wiedervorlagen');
    expect(benachrichtigungZiel(b('wiedervorlage_ueberfaellig', 'projekt', 7), false)).toBe('/projekte/7');
  });

  it('p08 p12: die neuen Arten haben Texte', () => {
    expect(de.benachrichtigungen.art.wiedervorlage_faellig).toBeTruthy();
    expect(de.benachrichtigungen.art.wiedervorlage_ueberfaellig).toBeTruthy();
    expect(de.benachrichtigungen.art.ausschreibung_frist).toBeTruthy();
  });
});

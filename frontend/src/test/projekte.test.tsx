import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { ProjektAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite, testProjekt } from './projektdaten';

const OHNE_PROJEKT = RECHTE_VERKAUF.filter((r) => r !== 'projekt.bearbeiten');

function routen(protokoll: TestAnfrage[], projekte: ProjektAusgabe[], o: { patch?: (a: TestAnfrage) => [number, unknown] | undefined } = {}) {
  const daten = new Map(projekte.map((p) => [p.id, p]));
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte' && a.methode === 'GET') return [200, seite([...daten.values()])];
    const m = a.pfad.match(/^\/projekte\/(\d+)$/);
    if (m && a.methode === 'GET') {
      const p = daten.get(Number(m[1]));
      return p ? [200, p] : [404, { code: 'nicht_gefunden', meldung: 'x', details: null }];
    }
    if (m && a.methode === 'PATCH') {
      const eigene = o.patch?.(a);
      if (eigene) return eigene;
      const alt = daten.get(Number(m[1]));
      if (!alt) return [404, { code: 'nicht_gefunden', meldung: 'x', details: null }];
      const body = a.body as Record<string, unknown>;
      const neu = { ...alt, ...(typeof body.phase === 'string' ? { phase: { code: body.phase, bezeichnung: body.phase } } : {}) };
      daten.set(alt.id, neu);
      return [200, neu];
    }
    if (a.pfad === '/auswahllisten/mitbewerber/aehnliche' && a.methode === 'GET') {
      const text = (a.parameter.get('text') ?? '').toLowerCase();
      return [200, text.startsWith('licht') ? [{ id: 501, code: 'licht_beispiel', bezeichnung: 'Licht Beispiel AG', aehnlichkeit: 0.6 }] : []];
    }
    return undefined;
  };
}

const patches = (p: TestAnfrage[]) => p.filter((a) => a.methode === 'PATCH');
const listenAbfragen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/projekte' && a.methode === 'GET');

describe('p03: Projektliste und Pipeline', () => {
  it('p03: am PC Pipeline mit einer Spalte je Phase, Projekte in ihrer Phase, Laden mit pro_seite 200', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, [
        testProjekt(1, 'Hallenbeleuchtung Nord', { budgetpreis: 125000, wahrscheinlichkeit_pct: 40, gewichteter_umsatz: 50000 }),
        testProjekt(2, 'Turnsaal Süd', { phase: { code: 'angebot', bezeichnung: 'Angebot' } }),
      ]),
    });
    appRendern('/projekte');
    expect(await screen.findByRole('heading', { name: de.ansichten.projekte.titel })).toBeInTheDocument();
    const spalten = await screen.findAllByTestId('kanban-spalte');
    expect(spalten.map((s) => s.getAttribute('data-phase'))).toEqual([
      'anfrage', 'lichtplanung', 'angebot', 'verhandlung', 'auftrag', 'lieferung', 'abgeschlossen', 'verloren',
    ]);
    const anfrage = within(screen.getByRole('region', { name: 'Anfrage' }));
    expect(await anfrage.findByText('Hallenbeleuchtung Nord')).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'Angebot' })).getByText('Turnsaal Süd')).toBeInTheDocument();
    expect(listenAbfragen(protokoll).at(-1)?.parameter.get('pro_seite')).toBe('200');
  });

  it('p03: Filter Phase, Verantwortlich (nur meine), offen und Suche gehen an die API', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testProjekt(1, 'Hallenbeleuchtung Nord')]) });
    const user = userEvent.setup();
    appRendern('/projekte');
    await screen.findByText('Hallenbeleuchtung Nord');
    await waitFor(() => expect(screen.getByLabelText(de.projekte.filter.phase)).toHaveTextContent('Verhandlung'));
    await user.selectOptions(screen.getByLabelText(de.projekte.filter.phase), 'verhandlung');
    await user.selectOptions(screen.getByLabelText(de.projekte.filter.verantwortlich), 'ich');
    await user.selectOptions(screen.getByLabelText(de.projekte.filter.offen), 'true');
    await user.type(screen.getByLabelText(de.projekte.suche), 'Halle');
    await waitFor(() => expect(listenAbfragen(protokoll).at(-1)?.parameter.get('suche')).toBe('Halle'));
    const letzte = listenAbfragen(protokoll).at(-1)?.parameter;
    expect(letzte?.getAll('phase')).toEqual(['verhandlung']);
    expect(letzte?.get('verantwortlich_id')).toBe('1');
    expect(letzte?.get('offen')).toBe('true');
  });

  it('p03 t01: am Handy Karten statt Pipeline; Phasenwechsel über die Auswahl auf der Karte (ohne Drag-and-Drop)', async () => {
    bildschirmSetzen('handy');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testProjekt(1, 'Hallenbeleuchtung Nord')]) });
    const user = userEvent.setup();
    appRendern('/projekte');
    const karte = within(await screen.findByTestId('projekt-karte'));
    expect(screen.queryByTestId('kanban')).not.toBeInTheDocument();
    const auswahl = karte.getByLabelText('Phase von Hallenbeleuchtung Nord');
    await waitFor(() => expect(auswahl).toHaveTextContent('Angebot'));
    await user.selectOptions(auswahl, 'angebot');
    // Verantwortlicher und Wiedervorlage sind schon da: kein Dialog, nur die Phase wird gesendet.
    await waitFor(() => expect(patches(protokoll)).toHaveLength(1));
    expect(patches(protokoll)[0]?.pfad).toBe('/projekte/1');
    expect(patches(protokoll)[0]?.body).toEqual({ phase: 'angebot' });
    expect(screen.queryByTestId('phasen-dialog')).not.toBeInTheDocument();
  });

  it('p03 p08: Wechsel in eine offene Phase ohne Verantwortlichen und Wiedervorlage fragt beide im Dialog ab (ein PATCH)', async () => {
    const protokoll: TestAnfrage[] = [];
    const p = testProjekt(3, 'Lager West', {
      phase: { code: 'abgeschlossen', bezeichnung: 'Abgeschlossen' },
      ist_offen: false,
      verantwortlich: null,
      wiedervorlage_am: null,
    });
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [p]) });
    const user = userEvent.setup();
    appRendern('/projekte?ansicht=liste');
    const zeile = within(await screen.findByTestId('projekt-zeile'));
    const auswahl = zeile.getByLabelText('Phase von Lager West');
    await waitFor(() => expect(auswahl).toHaveTextContent('Verhandlung'));
    await user.selectOptions(auswahl, 'verhandlung');
    const dialog = within(await screen.findByTestId('phasen-dialog'));
    expect(patches(protokoll)).toHaveLength(0);
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    expect(dialog.getByText(de.projekte.pflicht.verantwortlich)).toBeInTheDocument();
    expect(dialog.getByText(de.projekte.pflicht.wiedervorlage)).toBeInTheDocument();
    expect(patches(protokoll)).toHaveLength(0);
    const verantwortlich = dialog.getByLabelText(de.projekte.felder.verantwortlich, { exact: false });
    await waitFor(() => expect(verantwortlich).toHaveTextContent('Anna Beispiel'));
    await user.selectOptions(verantwortlich, '2');
    fireEvent.change(dialog.getByLabelText(de.projekte.felder.wiedervorlageAm, { exact: false }), { target: { value: '2027-02-01' } });
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    await waitFor(() => expect(patches(protokoll)).toHaveLength(1));
    expect(patches(protokoll)[0]?.body).toEqual({ phase: 'verhandlung', verantwortlich_id: 2, wiedervorlage_am: '2027-02-01' });
    await waitFor(() => expect(screen.queryByTestId('phasen-dialog')).not.toBeInTheDocument());
  });

  it('p03 p08: meldet der Server wiedervorlage_fehlt, öffnet sich der Dialog mit dem fehlenden Feld statt eines Abbruchs', async () => {
    const protokoll: TestAnfrage[] = [];
    let erster = true;
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, [testProjekt(1, 'Hallenbeleuchtung Nord')], {
        patch: () => {
          if (!erster) return undefined;
          erster = false;
          return [422, { code: 'wiedervorlage_fehlt', meldung: 'x', details: { feld: 'wiedervorlage_am', phase: 'angebot' } }];
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/projekte?ansicht=liste');
    const auswahl = within(await screen.findByTestId('projekt-zeile')).getByLabelText('Phase von Hallenbeleuchtung Nord');
    await waitFor(() => expect(auswahl).toHaveTextContent('Angebot'));
    await user.selectOptions(auswahl, 'angebot');
    const dialog = within(await screen.findByTestId('phasen-dialog'));
    expect(dialog.getByText(de.fehler.api.wiedervorlage_fehlt)).toBeInTheDocument();
    fireEvent.change(dialog.getByLabelText(de.projekte.felder.wiedervorlageAm, { exact: false }), { target: { value: '2027-03-01' } });
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    await waitFor(() => expect(patches(protokoll)).toHaveLength(2));
    expect(patches(protokoll)[1]?.body).toEqual({ phase: 'angebot', wiedervorlage_am: '2027-03-01' });
  });

  it('r01 p03: ohne projekt.bearbeiten kein „Projekt anlegen“ und keine Phasenänderung', async () => {
    apiAttrappe({ angemeldet: testBenutzer(OHNE_PROJEKT), routen: routen([], [testProjekt(1, 'Hallenbeleuchtung Nord')]) });
    appRendern('/projekte?ansicht=liste');
    const auswahl = within(await screen.findByTestId('projekt-zeile')).getByLabelText('Phase von Hallenbeleuchtung Nord');
    expect(auswahl).toBeDisabled();
    expect(screen.queryByRole('link', { name: de.projekte.anlegen })).not.toBeInTheDocument();
  });
});

describe('p07: Verlust mit Grund, Mitbewerber und Vergabepreis', () => {
  async function aufVerlorenWechseln(rechte: string[]) {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(rechte), routen: routen(protokoll, [testProjekt(1, 'Hallenbeleuchtung Nord')]) });
    const user = userEvent.setup();
    appRendern('/projekte?ansicht=liste');
    const auswahl = within(await screen.findByTestId('projekt-zeile')).getByLabelText('Phase von Hallenbeleuchtung Nord');
    await waitFor(() => expect(auswahl).toHaveTextContent('Verloren'));
    await user.selectOptions(auswahl, 'verloren');
    const dialog = within(await screen.findByTestId('phasen-dialog'));
    return { protokoll, user, dialog };
  }

  it('p07: Grund ist Pflicht; vorhandener Mitbewerber per Ähnlichkeitssuche, Vergabepreis und Bemerkung gehen in einem PATCH', async () => {
    const { protokoll, user, dialog } = await aufVerlorenWechseln(RECHTE_VERKAUF);
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    expect(dialog.getByText(de.projekte.pflicht.verlustgrund)).toBeInTheDocument();
    expect(patches(protokoll)).toHaveLength(0);

    await user.selectOptions(dialog.getByLabelText(de.projekte.verlust.grund, { exact: false }), 'preis');
    await user.type(dialog.getByLabelText(de.projekte.verlust.mitbewerber), 'Licht Bei');
    await user.click(await dialog.findByRole('listitem', { name: 'Licht Beispiel AG übernehmen' }));
    expect(dialog.getByTestId('mitbewerber-gewaehlt')).toHaveTextContent('Licht Beispiel AG');
    expect(protokoll.some((a) => a.pfad === '/auswahllisten/mitbewerber/aehnliche' && a.parameter.get('text') === 'Licht Bei')).toBe(true);
    await user.type(dialog.getByLabelText(de.projekte.verlust.vergabepreis), '98.000');
    await user.type(dialog.getByLabelText(de.projekte.verlust.bemerkung), 'Mitbewerber war günstiger');
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    await waitFor(() => expect(patches(protokoll)).toHaveLength(1));
    expect(patches(protokoll)[0]?.body).toEqual({
      phase: 'verloren',
      verlustgrund: 'preis',
      mitbewerber: 'licht_beispiel',
      mitbewerber_vorschlag: null,
      vergabepreis: 98000,
      verlust_bemerkung: 'Mitbewerber war günstiger',
    });
  });

  it('p07 r03: neuer Mitbewerber ohne felder.verwalten -> Hinweis „wird nach Freigabe eingetragen“, gesendet als mitbewerber_vorschlag', async () => {
    const { protokoll, user, dialog } = await aufVerlorenWechseln(RECHTE_VERKAUF);
    await user.selectOptions(dialog.getByLabelText(de.projekte.verlust.grund, { exact: false }), 'technik');
    await user.type(dialog.getByLabelText(de.projekte.verlust.mitbewerber), 'Neonwerk Muster');
    expect(await dialog.findByTestId('mitbewerber-neu')).toHaveTextContent(de.projekte.verlust.mitbewerberFreigabe);
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    await waitFor(() => expect(patches(protokoll)).toHaveLength(1));
    expect(patches(protokoll)[0]?.body).toMatchObject({
      phase: 'verloren',
      verlustgrund: 'technik',
      mitbewerber: null,
      mitbewerber_vorschlag: 'Neonwerk Muster',
      vergabepreis: null,
      verlust_bemerkung: null,
    });
  });

  it('p07 r03: mit felder.verwalten wird der neue Mitbewerber direkt eingetragen (Hinweis ohne Freigabe)', async () => {
    const { dialog, user } = await aufVerlorenWechseln([...RECHTE_VERKAUF, 'felder.verwalten']);
    await user.type(dialog.getByLabelText(de.projekte.verlust.mitbewerber), 'Neonwerk Muster');
    const hinweis = await dialog.findByTestId('mitbewerber-neu');
    expect(hinweis).toHaveTextContent(de.projekte.verlust.mitbewerberDirekt);
    expect(hinweis).not.toHaveTextContent(de.projekte.verlust.mitbewerberFreigabe);
  });
});

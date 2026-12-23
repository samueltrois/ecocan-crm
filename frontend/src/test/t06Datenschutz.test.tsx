// [T-06] [R-01] Verwaltung „Datenschutz“: Löschfristen und DSGVO-Vorgänge (architektur.md §14.11, Vertrag R6).
// Gemockte API, ausgedachte Testdaten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { DsgvoVorgang, Loeschregel } from '../api/dsgvo';
import { apiAttrappe, appRendern, bildschirmSetzen, de, testBenutzer, type TestAnfrage } from './hilfen';

const RECHT = ['dsgvo.ausfuehren'];

const REGELN: Loeschregel[] = [
  { objekt: 'lead_verworfen', frist_monate: null, bezugsdatum: 'Statuswechsel auf verworfen', aktion: 'loeschen', aktiv: false },
  { objekt: 'anruf', frist_monate: 24, bezugsdatum: 'beginn', aktion: 'loeschen', aktiv: true },
];

const VORGAENGE: DsgvoVorgang[] = [
  { id: 9, person_id: 41, art: 'loeschung', angefordert_am: '2026-12-23T11:00:00Z', erledigt_am: '2026-12-23T11:00:00Z', erledigt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' }, ergebnis: 'anonymisiert: 1 Person, 4 Anrufe', notiz: 'Anfrage per Mail' },
  { id: 8, person_id: 41, art: 'auskunft', angefordert_am: '2026-12-22T09:00:00Z', erledigt_am: '2026-12-22T09:00:00Z', erledigt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' }, ergebnis: null, notiz: null },
];

function routen(p: TestAnfrage[], patch?: (a: TestAnfrage) => [number, unknown]) {
  let regeln = REGELN;
  return (a: TestAnfrage): [number, unknown] | undefined => {
    p.push(a);
    if (a.pfad === '/loeschregeln' && a.methode === 'GET') return [200, regeln];
    if (a.pfad.startsWith('/loeschregeln/') && a.methode === 'PATCH') {
      if (patch) return patch(a);
      const objekt = a.pfad.split('/')[2];
      regeln = regeln.map((r) => (r.objekt === objekt ? { ...r, ...(a.body as object) } : r));
      return [200, regeln.find((r) => r.objekt === objekt)];
    }
    if (a.pfad === '/dsgvo-vorgaenge') return [200, { eintraege: VORGAENGE, gesamt: 60, seite: Number(a.parameter.get('seite') ?? 1), pro_seite: 25 }];
    return undefined;
  };
}

async function regelKarte(objekt: string) {
  const karte = await waitFor(() => {
    const el = screen.queryAllByTestId('loeschregel').find((k) => k.getAttribute('data-objekt') === objekt);
    if (!el) throw new Error(`Regel ${objekt} fehlt`);
    return el;
  });
  return within(karte);
}

describe('t06: Löschfristen', () => {
  it('[T-06] leere Frist erscheint deutlich als „noch nicht festgelegt“ mit Hinweis, dass nichts gelöscht wird', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHT), routen: routen([]) });
    appRendern('/verwaltung/datenschutz');
    const offen = await regelKarte('lead_verworfen');
    expect(offen.getByText(de.dsgvo.loeschregeln.objekte.lead_verworfen)).toBeInTheDocument();
    expect(offen.getByTestId('frist-offen')).toHaveTextContent(de.dsgvo.loeschregeln.nichtFestgelegt);
    expect(offen.getByRole('switch')).toBeDisabled();
    expect(screen.getByTestId('fristen-offen-hinweis')).toHaveTextContent(de.dsgvo.loeschregeln.offenHinweis_one);
    const gesetzt = await regelKarte('anruf');
    expect(gesetzt.queryByTestId('frist-offen')).not.toBeInTheDocument();
    expect(gesetzt.getByText(de.dsgvo.loeschregeln.aktivText.replace('{{monate}}', '24'))).toBeInTheDocument();
  });

  it('[T-06] Frist setzen und aktivieren sendet PATCH {frist_monate, aktiv}', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHT), routen: routen(p) });
    const user = userEvent.setup();
    appRendern('/verwaltung/datenschutz');
    const karte = await regelKarte('lead_verworfen');
    await user.type(karte.getByLabelText(de.dsgvo.loeschregeln.frist), '12');
    await user.click(karte.getByRole('switch'));
    await user.click(karte.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(p.some((a) => a.methode === 'PATCH')).toBe(true));
    const patch = p.find((a) => a.methode === 'PATCH');
    expect(patch?.pfad).toBe('/loeschregeln/lead_verworfen');
    expect(patch?.body).toEqual({ frist_monate: 12, aktiv: true });
    expect(await screen.findByText(de.dsgvo.loeschregeln.gespeichert)).toBeInTheDocument();
  });

  it('[T-06] Frist leeren schaltet die Regel mit ab (aktiv nur mit Frist, Vertrag R6)', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHT), routen: routen(p) });
    const user = userEvent.setup();
    appRendern('/verwaltung/datenschutz');
    const karte = await regelKarte('anruf');
    await user.clear(karte.getByLabelText(de.dsgvo.loeschregeln.frist));
    expect(karte.getByRole('switch')).toBeDisabled();
    await user.click(karte.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(p.find((a) => a.methode === 'PATCH')?.body).toEqual({ frist_monate: null, aktiv: false }));
  });

  it('[T-06] 422 validierung der API wird angezeigt', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHT),
      routen: routen([], () => [422, { code: 'validierung', meldung: 'x', details: { feld: 'frist_monate' } }]),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/datenschutz');
    const karte = await regelKarte('lead_verworfen');
    await user.type(karte.getByLabelText(de.dsgvo.loeschregeln.frist), '6');
    await user.click(karte.getByRole('button', { name: de.allgemein.speichern }));
    expect(await karte.findByRole('alert')).toBeInTheDocument();
  });
});

describe('t06: DSGVO-Vorgänge', () => {
  it('[T-06] Liste mit Art, Person (Link), erledigt von, Ergebnis; Filter Art und Seitenblättern gehen an die API', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHT), routen: routen(p) });
    const user = userEvent.setup();
    appRendern('/verwaltung/datenschutz');
    const tabelle = await screen.findByTestId('vorgaenge-tabelle');
    const zeilen = within(tabelle).getAllByTestId('dsgvo-vorgang');
    expect(zeilen).toHaveLength(2);
    const z = within(zeilen[0] as HTMLElement);
    expect(z.getByText(de.dsgvo.arten.loeschung)).toBeInTheDocument();
    expect(z.getByRole('link', { name: de.dsgvo.vorgaenge.person.replace('{{id}}', '41') })).toHaveAttribute('href', '/personen/41');
    expect(z.getByText('Test Verkauf (TV)')).toBeInTheDocument();
    expect(z.getByText(/anonymisiert: 1 Person/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: de.liste.weiter }));
    await waitFor(() => expect(p.filter((a) => a.pfad === '/dsgvo-vorgaenge').at(-1)?.parameter.get('seite')).toBe('2'));
    await user.selectOptions(screen.getByLabelText(de.dsgvo.vorgaenge.art), 'auskunft');
    await waitFor(() => expect(p.filter((a) => a.pfad === '/dsgvo-vorgaenge').at(-1)?.parameter.get('art')).toBe('auskunft'));
    expect(p.filter((a) => a.pfad === '/dsgvo-vorgaenge').at(-1)?.parameter.get('seite')).toBe('1');
  });

  it('[T-06] [T-01] am Handy Karten statt Tabelle', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHT), routen: routen([]) });
    appRendern('/verwaltung/datenschutz');
    const karten = await screen.findByTestId('vorgaenge-karten');
    expect(within(karten).getAllByTestId('dsgvo-vorgang')).toHaveLength(2);
    expect(screen.queryByTestId('vorgaenge-tabelle')).not.toBeInTheDocument();
  });
});

describe('r01: Bereich Datenschutz nur mit dsgvo.ausfuehren', () => {
  it('[R-01] [T-06] Kachel „Datenschutz“ in der Verwaltung mit dsgvo.ausfuehren', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHT), routen: routen([]) });
    appRendern('/verwaltung');
    expect(await screen.findByTestId('kachel-datenschutz')).toHaveAttribute('href', '/verwaltung/datenschutz');
  });

  it('[R-01] ohne dsgvo.ausfuehren: keine Kachel, Adresse zeigt „Keine Berechtigung“, keine Anfrage', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['protokoll.lesen', 'benutzer.verwalten']), routen: routen(p) });
    appRendern('/verwaltung');
    await screen.findByTestId('kachel-protokoll');
    expect(screen.queryByTestId('kachel-datenschutz')).not.toBeInTheDocument();
    appRendern('/verwaltung/datenschutz');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
    expect(p.some((a) => a.pfad.startsWith('/loeschregeln') || a.pfad === '/dsgvo-vorgaenge')).toBe(false);
  });
});

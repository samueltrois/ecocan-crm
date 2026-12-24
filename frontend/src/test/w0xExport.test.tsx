// [W-01] [W-02] [W-03] [W-04] [R-02] Export-Knöpfe der Auswertungen (Vertrag Block W, W0 „Export“). Gemockte API.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { dateiSpeichern } from '../werkzeuge/herunterladen';
import { forecast, istSoll, leadQuellen, pipeline, umsatzMarge, umsatzZeile, verlustgruende } from './auswertungdaten';
import { apiAttrappe, appRendern, de, RECHTE_GF, testBenutzer, type TestAnfrage } from './hilfen';

vi.mock('../werkzeuge/herunterladen', () => ({ dateiSpeichern: vi.fn() }));

const ANZEIGE: Record<string, () => unknown> = {
  'ist-soll': () => istSoll(),
  'umsatz-marge': () => umsatzMarge([umsatzZeile({ kunde: { id: 7, name: 'Muster Licht GmbH' } })]),
  forecast: () => forecast(),
  pipeline: () => pipeline(),
  'pipeline-ampel': () => ({ schwelle_rot: null, verkaeufer: [] }),
  'lead-quellen': () => leadQuellen(),
  verlustgruende: () => verlustgruende(),
};

function routen(protokoll: TestAnfrage[], exportAntwort: (a: TestAnfrage) => Response | [number, unknown]) {
  return (a: TestAnfrage): Response | [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.parameter.has('format')) return exportAntwort(a);
    if (a.pfad === '/teams') return [200, []];
    const anzeige = ANZEIGE[a.pfad.replace('/auswertungen/', '')];
    return anzeige ? [200, anzeige()] : undefined;
  };
}

const datei = (name: string | null) => new Response('Name;Wert', { status: 200, headers: name ? { 'Content-Disposition': `attachment; filename="${name}"` } : {} });

/** Abfrage ohne format und Blättern, sortiert. */
function filter(a: TestAnfrage | undefined): string[] {
  return [...(a?.parameter.entries() ?? [])].filter(([k]) => !['format', 'seite', 'pro_seite'].includes(k)).map(([k, w]) => `${k}=${w}`).sort();
}

beforeEach(() => vi.mocked(dateiSpeichern).mockClear());

describe('w0x: Export der Auswertungen', () => {
  it.each([
    ['[W-01]', 'istSoll', 'ist-soll', de.auswertung.istSoll.titel],
    ['[W-02]', 'umsatz', 'umsatz-marge', de.auswertung.umsatz.titel],
    ['[W-03]', 'pipeline', 'forecast', de.auswertung.forecast.titel],
    ['[W-04]', 'leads', 'lead-quellen', de.auswertung.leads.titel],
    ['[W-04]', 'leads', 'verlustgruende', de.auswertung.verlust.titel],
  ])('%s Reiter %s: %s als CSV und Excel mit denselben Filtern wie die Anzeige, ohne Blättern', async (_k, reiter, art, titel) => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll, (a) => datei(`auswertung-${art}-2026.${a.parameter.get('format')}`)) });
    const user = userEvent.setup();
    appRendern(`/auswertungen?reiter=${reiter}`);
    await user.click(await screen.findByRole('button', { name: `${titel} als CSV exportieren` }));
    await waitFor(() => expect(dateiSpeichern).toHaveBeenCalledTimes(1));
    await user.click(await screen.findByRole('button', { name: `${titel} als Excel exportieren` }));
    await waitFor(() => expect(dateiSpeichern).toHaveBeenCalledTimes(2));
    expect(vi.mocked(dateiSpeichern).mock.calls.map((c) => c[1])).toEqual([`auswertung-${art}-2026.csv`, `auswertung-${art}-2026.xlsx`]);
    const zumPfad = protokoll.filter((a) => a.pfad === `/auswertungen/${art}`);
    const anzeige = zumPfad.find((a) => !a.parameter.has('format'));
    const exporte = zumPfad.filter((a) => a.parameter.has('format'));
    expect(exporte.map((a) => a.parameter.get('format'))).toEqual(['csv', 'xlsx']);
    for (const e of exporte) {
      expect(filter(e)).toEqual(filter(anzeige));
      expect(e.parameter.has('seite')).toBe(false);
      expect(e.parameter.has('pro_seite')).toBe(false);
    }
  });

  it('[W-02] geänderte Gruppe und Sortierung gehen in den Export; ohne Dateinamen vom Server gibt es einen Ersatznamen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll, () => datei(null)) });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=umsatz');
    await screen.findAllByTestId('umsatz-zeile');
    await user.selectOptions(screen.getByLabelText(de.auswertung.gruppe.titel), 'kunde');
    await user.selectOptions(screen.getByLabelText(de.auswertung.sortierung.titel), 'name');
    await user.click(screen.getByRole('button', { name: `${de.auswertung.umsatz.titel} als CSV exportieren` }));
    await waitFor(() => expect(dateiSpeichern).toHaveBeenCalledTimes(1));
    expect(vi.mocked(dateiSpeichern).mock.calls[0]?.[1]).toBe('auswertung-umsatz-marge.csv');
    const e = protokoll.find((a) => a.parameter.has('format'));
    expect(e?.parameter.get('gruppe')).toBe('kunde');
    expect(e?.parameter.get('sortierung')).toBe('name');
  });

  it('[W-02] 422 zu_viele_zeilen erscheint als Meldung, es wird keine Datei gespeichert; mit anderem Filter verschwindet sie', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([], () => [422, { code: 'zu_viele_zeilen', meldung: 'x', details: null }]) });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=umsatz');
    await screen.findAllByTestId('umsatz-zeile');
    await user.click(screen.getByRole('button', { name: `${de.auswertung.umsatz.titel} als Excel exportieren` }));
    const bereich = within(screen.getByTestId('export-umsatz-marge'));
    expect(await bereich.findByRole('alert')).toHaveTextContent(de.fehler.api.zu_viele_zeilen);
    expect(dateiSpeichern).not.toHaveBeenCalled();
    await user.selectOptions(screen.getByLabelText(de.auswertung.gruppe.titel), 'kunde');
    await waitFor(() => expect(bereich.queryByRole('alert')).not.toBeInTheDocument());
  });
});

// [W-01] Soll-Werte pflegen (Vertrag Block W, W2; §15.4) und Einstellung Ist-Basis (W10). Synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { SollZeile } from '../api/auswertungen';
import { jahressollVerteilen, monateDesGj } from '../seiten/verwaltung/SollWerte';
import { geschaeftsjahrVon } from '../werkzeuge/geschaeftsjahr';
import { euroText } from './auswertungdaten';
import { apiAttrappe, appRendern, de, testBenutzer, type TestAnfrage } from './hilfen';

const GJ = geschaeftsjahrVon(new Date());

function zeile(teil: Partial<SollZeile>, betraege: (number | null)[] = Array(12).fill(null)): SollZeile {
  const monate = monateDesGj(GJ).map((monat, i) => ({ monat, betrag: betraege[i] ?? null }));
  return { gj: GJ, ebene: 'gesamt', benutzer: null, team: null, monate, summe: betraege.reduce<number>((s, b) => s + (b ?? 0), 0), ...teil };
}

function routen(protokoll: TestAnfrage[], put: (a: TestAnfrage) => [number, unknown] = () => [200, zeile({})]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/soll-werte' && a.methode === 'GET')
      return [
        200,
        {
          gj: Number(a.parameter.get('gj')),
          zeilen: [
            zeile({}, Array(12).fill(25000)),
            zeile({ ebene: 'verkaeufer', benutzer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' } }, [10000, 10000, null, null, null, null, null, null, null, null, null, null]),
          ],
          summe_verkaeufer: 20000,
          summe_teams: 0,
        },
      ];
    if (a.pfad === '/soll-werte' && a.methode === 'PUT') return put(a);
    if (a.pfad === '/teams') return [200, [{ id: 5, name: 'Team Süd', mitglieder: [] }]];
    if (a.pfad === '/einstellungen') return [200, [{ schluessel: 'auswertung_ist_basis', wert: 'auftragseingang', beschreibung: null, kennungen: 'W-01', geaendert_am: null, geaendert_von: null, startwert_unbestaetigt: true, typ: 'auswahl', min: null, max: null, werte: ['auftragseingang', 'rechnung'] }]];
    if (a.pfad === '/einstellungen/auswertung_ist_basis') return [200, { schluessel: 'auswertung_ist_basis', wert: (a.body as { wert: string }).wert, beschreibung: null, kennungen: 'W-01', geaendert_am: '2026-12-23T10:00:00Z', geaendert_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' }, startwert_unbestaetigt: false, typ: 'auswahl', min: null, max: null, werte: ['auftragseingang', 'rechnung'] }];
    return undefined;
  };
}

describe('w01: Soll-Werte', () => {
  it('[W-01] Monate eines Geschäftsjahres: Juli bis Juni als JJJJ-MM (GJ 2026: 2027-01 ist Jänner 2027)', () => {
    const m = monateDesGj(2026);
    expect(m).toHaveLength(12);
    expect(m[0]).toBe('2026-07');
    expect(m[6]).toBe('2027-01');
    expect(m[11]).toBe('2027-06');
  });

  it('[W-01] Jahressoll gleichmäßig verteilen: auf Cent, Rundungsdifferenz in den Juni, Summe = Jahressoll', () => {
    const v = jahressollVerteilen(100000);
    expect(v.slice(0, 11).every((x) => x === 8333.33)).toBe(true);
    expect(v[11]).toBe(8333.37);
    expect(Math.round(v.reduce((s, x) => s + x, 0) * 100)).toBe(10000000);
  });

  it('[W-01] Seite: Gesamtziel mit Summen der Verkäufer- und Teamziele als Hinweis, Teams aus GET /teams, Verkäufer-Zeilen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['einstellungen.verwalten']), routen: routen([]) });
    appRendern('/verwaltung/soll-werte');
    const zeilen = await screen.findAllByTestId('soll-zeile');
    expect(zeilen.map((z) => z.getAttribute('data-ebene'))).toEqual(['gesamt', 'team', 'verkaeufer']);
    expect(zeilen[0]).toHaveTextContent(euroText(300000));
    expect(within(zeilen[0] as HTMLElement).getByTestId('soll-hinweis-summen')).toHaveTextContent(euroText(20000));
    expect(zeilen[1]).toHaveTextContent('Team Süd');
    expect(zeilen[2]).toHaveTextContent('Test Verkauf (TV)');
  });

  it('[W-01] Verteilen und speichern: PUT nur mit geänderten Monaten, geleertes Feld = betrag null', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['einstellungen.verwalten']), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/soll-werte');
    await screen.findAllByTestId('soll-zeile');
    await user.click(screen.getByRole('button', { name: 'Soll für Test Verkauf (TV) bearbeiten' }));
    const editor = within(await screen.findByTestId('soll-editor'));
    await user.type(editor.getByLabelText(de.soll.jahressoll), '120000');
    await user.click(editor.getByRole('button', { name: 'Jahressoll für Test Verkauf (TV) gleichmäßig verteilen' }));
    // Juli wieder leeren -> null (vorher 10000)
    const juli = editor.getAllByRole('textbox').find((e) => e.getAttribute('data-monat') === `${GJ}-07`) as HTMLInputElement;
    await user.clear(juli);
    await user.click(editor.getByRole('button', { name: 'Soll für Test Verkauf (TV) speichern' }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'PUT')).toHaveLength(1));
    const body = protokoll.find((a) => a.methode === 'PUT')?.body as { gj: number; benutzer_id: number; team_id: null; monate: { monat: string; betrag: number | null }[] };
    expect(body.gj).toBe(GJ);
    expect(body.benutzer_id).toBe(1);
    expect(body.team_id).toBeNull();
    // August war 10000 und bleibt 10000 -> nicht gesendet; Juli null; die übrigen zehn Monate 10000
    expect(body.monate).toHaveLength(11);
    expect(body.monate[0]).toEqual({ monat: `${GJ}-07`, betrag: null });
    expect(body.monate.some((m) => m.monat === `${GJ}-08`)).toBe(false);
    expect(body.monate.at(-1)).toEqual({ monat: `${GJ + 1}-06`, betrag: 10000 });
  });

  it('[W-01] 422 kein_verkaeufer wird verständlich angezeigt', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(['einstellungen.verwalten']),
      routen: routen([], () => [422, { code: 'kein_verkaeufer', meldung: 'x', details: null }]),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/soll-werte');
    await screen.findAllByTestId('soll-zeile');
    await user.click(screen.getByRole('button', { name: 'Soll für Test Verkauf (TV) bearbeiten' }));
    const editor = within(await screen.findByTestId('soll-editor'));
    const juni = editor.getAllByRole('textbox').find((e) => e.getAttribute('data-monat') === `${GJ + 1}-06`) as HTMLInputElement;
    await user.type(juni, '500');
    await user.click(editor.getByRole('button', { name: 'Soll für Test Verkauf (TV) speichern' }));
    expect(await editor.findByRole('alert')).toHaveTextContent(de.fehler.api.kein_verkaeufer);
  });

  it('[W-01] [R-01] Kachel Soll-Werte nur mit einstellungen.verwalten; ohne Recht „Keine Berechtigung“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['einstellungen.verwalten']), routen: routen([]) });
    appRendern('/verwaltung');
    expect(await screen.findByTestId('kachel-sollWerte')).toHaveAttribute('href', '/verwaltung/soll-werte');
  });

  it('[W-01] ohne einstellungen.verwalten ist die Seite gesperrt', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['auswertung.alle']), routen: routen([]) });
    appRendern('/verwaltung/soll-werte');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
  });

  it('[W-01] [W-02] Einstellung Ist-Basis als Auswahl ohne „nicht festgelegt“, PATCH mit dem gewählten Wert', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['einstellungen.verwalten']), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/einstellungen');
    const karte = within(await screen.findByTestId('einstellung'));
    expect(karte.getByText(de.einstellungen.namen.auswertung_ist_basis)).toBeInTheDocument();
    expect(karte.getByTestId('einstellung-hinweis')).toHaveTextContent('Auftragseingang');
    const auswahl = karte.getByLabelText(de.einstellungen.wert);
    expect(within(auswahl).getAllByRole('option').map((o) => o.textContent)).toEqual([de.einstellungen.auswahlWerte.auftragseingang, de.einstellungen.auswahlWerte.rechnung]);
    await user.selectOptions(auswahl, 'rechnung');
    await user.click(karte.getByRole('button', { name: `${de.einstellungen.namen.auswertung_ist_basis} speichern` }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ wert: 'rechnung' }));
  });
});

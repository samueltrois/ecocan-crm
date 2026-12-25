// [W-03] [P-06] [P-09] [R-02] [T-01] Reiter Forecast & Pipeline und Forecast-Kachel der Übersicht (Vertrag Block W, W5).
// Gemockte API, synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { euroText, forecast, istSoll, pipeline, planWerte } from './auswertungdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const TV = { id: 1, kuerzel: 'TV', name: 'Test Verkauf' };

function routen(protokoll: TestAnfrage[], antwort: (a: TestAnfrage) => [number, unknown] | undefined = () => undefined) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const sonder = antwort(a);
    if (sonder) return sonder;
    if (a.pfad === '/auswertungen/pipeline') return [200, pipeline()];
    if (a.pfad === '/auswertungen/ist-soll') return [200, istSoll()];
    if (a.pfad === '/auswertungen/pipeline-ampel') return [200, { schwelle_rot: 2, verkaeufer: [] }];
    if (a.pfad === '/teams') return [200, [{ id: 5, name: 'Team Süd', mitglieder: [] }]];
    if (a.pfad === '/auswertungen/forecast') {
      const gruppe = a.parameter.get('gruppe');
      const umfang = a.parameter.get('umfang') === 'offen' ? 'offen' : 'pipeline';
      if (gruppe === 'verkaeufer') return [200, forecast({ gruppe, umfang, summe: planWerte(7), zeilen: [{ art: 'eintrag', verkaeufer: TV, ...planWerte(7) }] })];
      if (gruppe === 'team')
        return [200, forecast({ gruppe, umfang, summe: planWerte(9), zeilen: [{ art: 'eintrag', team: { id: 5, name: 'Team Süd' }, ...planWerte(6) }, { art: 'ohne_team', ...planWerte(3) }] })];
      if (gruppe === 'gesamt') return [200, forecast({ gruppe, umfang, summe: planWerte(9), zeilen: [{ art: 'eintrag', ...planWerte(9) }] })];
      return [200, forecast({ umfang })];
    }
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], pfad: string) => p.filter((a) => a.pfad === `/auswertungen/${pfad}`);
const forecastBereich = () => within(screen.getByTestId('forecast'));

describe('w03: Forecast und Pipeline', () => {
  it('[W-03] Übersicht: Forecast-Kachel zählt nur die ersten drei Monate, nicht Überfällige, Spätere oder ohne Monat', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    appRendern('/auswertungen');
    const kachel = await screen.findByTestId('kachel-forecast');
    // 1 + 2 + 3 Projekte = 24.000 € gewichtet
    expect(within(kachel).getByTestId('kachel-forecast-wert')).toHaveTextContent(euroText(24000));
    expect(kachel).toHaveTextContent('6 Projekte');
    expect(kachel).toHaveTextContent(euroText(60000));
  });

  it('[W-03] [P-09] [T-04] Einzahl: „1 Projekt“, „von 1 Verkäufer“, „Rot ab 1 überfälligen Wiedervorlage“; Mehrzahl auch bei 0', async () => {
    const einProjekt = { ...pipeline(), summe_pipeline: { ...planWerte(1), anzahl_ueberfaellig: 0 }, summe_offen: { ...planWerte(0), anzahl_ueberfaellig: 0 } };
    const tv = { id: 1, kuerzel: 'TV', name: 'Test Verkauf' };
    const ampel = {
      schwelle_rot: 1,
      verkaeufer: [{ benutzer: tv, anzahl_pipeline: 1, volumen_pipeline: 1000, volumen_pipeline_gewichtet: 500, anzahl_offen: 1, volumen: 1000, volumen_gewichtet: 500, anzahl_ueberfaellig: 1, rot: true }],
    };
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen([], (a) => {
        if (a.pfad === '/auswertungen/pipeline') return [200, einProjekt];
        if (a.pfad === '/auswertungen/pipeline-ampel') return [200, ampel];
        if (a.pfad === '/auswertungen/forecast') return [200, forecast({ zeilen: [{ art: 'eintrag', monat: '2026-12', ...planWerte(1) }, { art: 'eintrag', monat: '2027-01', ...planWerte(0) }] })];
        return undefined;
      }),
    });
    const { unmount } = appRendern('/auswertungen');
    expect(await screen.findByTestId('kachel-forecast')).toHaveTextContent(/ 1 Projekt ·/);
    expect(await screen.findByTestId('kachel-rote-ampeln')).toHaveTextContent(/von 1 Verkäufer$/);
    expect(await screen.findByText('Rot ab 1 überfälligen Wiedervorlage.')).toBeInTheDocument();
    unmount();
    appRendern('/auswertungen?reiter=pipeline');
    expect(await screen.findByTestId('kachel-pipeline')).toHaveTextContent(/1 Projekt ·/);
    expect(screen.getByTestId('kachel-offen')).toHaveTextContent(/0 Projekte ·/);
    expect(await screen.findByTestId('kachel-forecast')).toHaveTextContent(/ 1 Projekt ·/);
  });

  it('[W-03] [P-06] Pipeline je Phase in der Reihenfolge des Servers mit leeren Phasen, Summe Pipeline und Summe aller offenen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    appRendern('/auswertungen?reiter=pipeline');
    const zeilen = await screen.findAllByTestId('pipeline-phase');
    expect(zeilen.map((z) => z.querySelector('td')?.textContent)).toEqual([
      'Anfrage', 'Lichtplanung', 'Angebot', 'Verhandlung', de.auswertung.pipeline.summePipeline, 'Auftrag', 'Lieferung',
    ]);
    expect(zeilen[4]).toHaveTextContent(euroText(40000));
    expect(screen.getByTestId('pipeline-phase-summe')).toHaveTextContent(euroText(60000));
    expect(screen.getByTestId('kachel-pipeline-wert')).toHaveTextContent(euroText(40000));
    expect(screen.getByTestId('kachel-offen-wert')).toHaveTextContent(euroText(60000));
    expect(screen.getByTestId('kachel-offen')).toHaveTextContent('3 überfällig');
    // Forecast und Pipeline kennen kein Geschäftsjahr
    expect(screen.queryByLabelText(de.auswertung.geschaeftsjahr)).not.toBeInTheDocument();
  });

  it('[W-03] Forecast je Monat mit Sonderzeilen und Summe; Gruppe Verkäufer, Team, Gesamt und Umfang gehen als Parameter mit', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=pipeline');
    const zeilen = await screen.findAllByTestId('forecast-zeile');
    expect(zeilen).toHaveLength(15);
    expect(zeilen[0]).toHaveTextContent('Dezember 2026');
    expect(zeilen[12]).toHaveTextContent(de.auswertung.sonderzeile.ueberfaellig);
    expect(zeilen[13]).toHaveTextContent(de.auswertung.sonderzeile.spaeter);
    expect(zeilen[14]).toHaveTextContent(de.auswertung.sonderzeile.ohne_monat);
    expect(screen.getByTestId('forecast-zeile-summe')).toHaveTextContent(euroText(1278 * 4000));
    // Standardansicht und Kachel teilen sich eine Anfrage
    expect(anfragen(protokoll, 'forecast')).toHaveLength(1);

    const gruppe = forecastBereich().getByLabelText(de.auswertung.gruppe.titel);
    await user.selectOptions(gruppe, 'verkaeufer');
    expect(await forecastBereich().findByText('Test Verkauf (TV)')).toBeInTheDocument();
    await user.selectOptions(gruppe, 'team');
    expect(await forecastBereich().findByText(de.auswertung.sonderzeile.ohne_team)).toBeInTheDocument();
    expect(forecastBereich().getByText('Team Süd')).toBeInTheDocument();
    await user.selectOptions(gruppe, 'gesamt');
    await waitFor(() => expect(screen.getAllByTestId('forecast-zeile')).toHaveLength(1));
    expect(screen.getByTestId('forecast-zeile')).toHaveTextContent(de.auswertung.ebene.gesamt);
    expect(screen.queryByTestId('forecast-zeile-summe')).not.toBeInTheDocument();
    await user.click(screen.getByRole('radio', { name: de.auswertung.forecast.umfangOffen }));
    await waitFor(() => expect(anfragen(protokoll, 'forecast').at(-1)?.parameter.get('umfang')).toBe('offen'));
    expect(anfragen(protokoll, 'forecast').at(-1)?.parameter.get('gruppe')).toBe('gesamt');
  });

  it('[W-03] [P-09] Filter Verkäufer bzw. Team gilt für Pipeline, Forecast und Ampel; einer schließt den anderen aus', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=pipeline');
    await screen.findAllByTestId('pipeline-phase');
    await screen.findByRole('option', { name: 'Anna Beispiel (AB)' });
    await user.selectOptions(screen.getByLabelText(de.auswertung.filter.verkaeufer), '2');
    await waitFor(() => expect(anfragen(protokoll, 'pipeline').at(-1)?.parameter.get('benutzer_id')).toBe('2'));
    expect(anfragen(protokoll, 'forecast').at(-1)?.parameter.get('benutzer_id')).toBe('2');
    // Die Ampel (Block P) nennt den Filter `benutzer`
    expect(anfragen(protokoll, 'pipeline-ampel').at(-1)?.parameter.get('benutzer')).toBe('2');
    await screen.findByRole('option', { name: 'Team Süd' });
    await user.selectOptions(screen.getByLabelText(de.auswertung.filter.team), '5');
    await waitFor(() => expect(anfragen(protokoll, 'pipeline').at(-1)?.parameter.get('team_id')).toBe('5'));
    for (const pfad of ['pipeline', 'forecast', 'pipeline-ampel']) {
      const letzte = anfragen(protokoll, pfad).at(-1);
      expect(letzte?.parameter.get('team_id'), pfad).toBe('5');
      expect(letzte?.parameter.has('benutzer_id'), pfad).toBe(false);
      expect(letzte?.parameter.has('benutzer'), pfad).toBe(false);
    }
  });

  it('[W-03] [R-02] Planmargen bleiben ohne preise.ek_sehen sichtbar (Frage 41); fehlen die Schlüssel, entfallen die Spalten ohne Fehler', async () => {
    let mitMarge = true;
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF.filter((r) => r !== 'preise.ek_sehen')),
      routen: routen([], (a) => (a.pfad === '/auswertungen/forecast' ? [200, forecast({ ek_sichtbar: false }, mitMarge)] : undefined)),
    });
    const { unmount } = appRendern('/auswertungen?reiter=pipeline');
    await screen.findAllByTestId('forecast-zeile');
    expect(forecastBereich().getByText(de.auswertung.spalten.erwarteteMarge)).toBeInTheDocument();
    unmount();
    mitMarge = false;
    appRendern('/auswertungen?reiter=pipeline');
    await screen.findAllByTestId('forecast-zeile');
    expect(forecastBereich().queryByText(de.auswertung.spalten.erwarteteMarge)).not.toBeInTheDocument();
    expect(forecastBereich().queryByText(de.auswertung.spalten.erwarteteMargeGewichtet)).not.toBeInTheDocument();
    expect(within(screen.getByTestId('reiter-pipeline')).queryByRole('alert')).not.toBeInTheDocument();
  });

  it('[W-03] [R-02] nur auswertung.eigene: keine Filter, keine Gruppe Team, keine Anfrage an /teams, Hinweis „nur eigene Zahlen“', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, (a) => (a.pfad === '/auswertungen/pipeline' ? [200, pipeline({ nur_eigene: true })] : undefined)),
    });
    appRendern('/auswertungen?reiter=pipeline');
    await screen.findAllByTestId('forecast-zeile');
    expect(screen.queryByLabelText(de.auswertung.filter.verkaeufer)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(de.auswertung.filter.team)).not.toBeInTheDocument();
    expect(forecastBereich().queryByRole('option', { name: de.auswertung.gruppe.team })).not.toBeInTheDocument();
    expect(await screen.findByTestId('hinweis-nur-eigene')).toBeInTheDocument();
    expect(protokoll.some((a) => a.pfad === '/teams')).toBe(false);
  });

  it('[W-03] [R-02] 403 erscheint als neutraler Hinweis', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], (a) => (a.pfad === '/auswertungen/pipeline' ? [403, { code: 'keine_berechtigung', meldung: 'x', details: { recht: 'auswertung.alle' } }] : undefined)),
    });
    appRendern('/auswertungen?reiter=pipeline');
    expect(await screen.findByTestId('hinweis-kein-zugriff')).toHaveTextContent('auswertung.alle');
    expect(screen.queryByTestId('kachel-pipeline')).not.toBeInTheDocument();
  });

  it('[W-03] [T-01] am Handy: Phasen und Monate als Karten statt Tabellen', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    appRendern('/auswertungen?reiter=pipeline');
    expect((await screen.findAllByTestId('forecast-zeile'))[0]?.tagName).not.toBe('TR');
    expect((await screen.findAllByTestId('pipeline-phase'))[0]?.tagName).not.toBe('TR');
    expect(screen.queryByTestId('auswertung-tabelle')).not.toBeInTheDocument();
  });
});

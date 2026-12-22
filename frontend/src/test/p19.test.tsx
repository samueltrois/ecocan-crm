// [P-19] KI-Bewertung der Abschlusschance zusätzlich zur Schätzung des Verkäufers (API-Vertrag Block P, Scheibe C, gemockt).
// Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { ProjektAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testProjekt } from './projektdaten';

const PROJEKT = testProjekt(7, 'Hallenbeleuchtung Nord', {
  phase: { code: 'angebot', bezeichnung: 'Angebot' },
  budgetpreis: 100000,
  wahrscheinlichkeit_pct: 60,
  ki_wahrscheinlichkeit_pct: 35,
  ki_begruendung: 'Seit 40 Tagen kein Kontakt, Wiedervorlage überfällig.',
  ki_bewertet_am: '2026-12-21T03:00:00Z',
});

function routen(protokoll: TestAnfrage[], start: ProjektAusgabe = PROJEKT, bewertung?: [number, unknown]) {
  let aktuell = start;
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, aktuell];
    if (a.pfad === '/projekte/7/ki-bewertung' && a.methode === 'POST') {
      if (bewertung) return bewertung;
      aktuell = { ...aktuell, ki_wahrscheinlichkeit_pct: 55, ki_begruendung: 'Kontakt vor 3 Tagen, Budget vorhanden.', ki_bewertet_am: '2026-12-22T09:15:00Z' };
      return [200, aktuell];
    }
    return undefined;
  };
}

describe('p19: KI-Abschlusschance im Forecast', () => {
  it('p19: Verkäufer-Schätzung und KI-Schätzung nebeneinander, KI deutlich gekennzeichnet, mit Begründung und „bewertet am“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/projekte/7');
    const verkauf = await screen.findByTestId('forecast-verkauf');
    expect(verkauf).toHaveTextContent(de.projekte.forecast.verkaufTitel);
    expect(verkauf).toHaveTextContent('60 %');
    const ki = screen.getByTestId('forecast-ki');
    expect(ki).toHaveTextContent(de.projekte.forecast.kiTitel);
    expect(ki).toHaveTextContent(de.projekte.forecast.kiHinweis);
    expect(ki).toHaveTextContent('35 %');
    expect(ki).toHaveTextContent('Seit 40 Tagen kein Kontakt');
    expect(ki).toHaveTextContent(de.projekte.forecast.kiBewertetAm.replace('{{zeitpunkt}}', ''));
    expect(ki).toHaveTextContent(/21\.12\.2026/);
    // beide in derselben Karte
    expect(within(screen.getByTestId('forecast-chance')).getByTestId('forecast-ki')).toBe(ki);
  });

  it('p19: „KI neu bewerten“ sendet POST /projekte/{id}/ki-bewertung, zeigt die neue KI-Schätzung; die Schätzung des Verkäufers bleibt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    const ki = within(await screen.findByTestId('forecast-ki'));
    await user.click(ki.getByRole('button', { name: de.projekte.forecast.kiNeu }));
    await waitFor(() => expect(screen.getByTestId('forecast-ki')).toHaveTextContent('55 %'));
    expect(screen.getByTestId('forecast-ki')).toHaveTextContent('Budget vorhanden');
    expect(protokoll.filter((a) => a.pfad === '/projekte/7/ki-bewertung' && a.methode === 'POST')).toHaveLength(1);
    expect(protokoll.some((a) => a.methode === 'PATCH')).toBe(false);
    expect(protokoll.find((a) => a.pfad === '/projekte/7/ki-bewertung')?.body).toBeUndefined();
    expect(screen.getByTestId('forecast-verkauf')).toHaveTextContent('60 %');
  });

  it('p19: ohne bisherige Bewertung „Noch keine KI-Schätzung“ und Knopf „KI bewerten“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], testProjekt(7, 'Lager West')) });
    appRendern('/projekte/7');
    const ki = within(await screen.findByTestId('forecast-ki'));
    expect(ki.getByText(de.projekte.forecast.kiKeine)).toBeInTheDocument();
    expect(ki.getByRole('button', { name: de.projekte.forecast.kiNeu })).toBeInTheDocument();
    expect(screen.getByTestId('forecast-verkauf')).toHaveTextContent(de.projekte.forecast.verkaufKeine);
  });

  it('p19: 503 ki_nicht_konfiguriert wird in der Karte verständlich gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], PROJEKT, [503, { code: 'ki_nicht_konfiguriert', meldung: 'x', details: null }]),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    const ki = within(await screen.findByTestId('forecast-ki'));
    await user.click(ki.getByRole('button', { name: de.projekte.forecast.kiNeu }));
    expect(await ki.findByText(de.fehler.api.ki_nicht_konfiguriert)).toBeInTheDocument();
  });

  it('p19 r01: ohne projekt.bearbeiten kein „KI neu bewerten“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: routen([]) });
    appRendern('/projekte/7');
    const ki = within(await screen.findByTestId('forecast-ki'));
    expect(ki.queryByRole('button', { name: de.projekte.forecast.kiNeu })).not.toBeInTheDocument();
  });
});

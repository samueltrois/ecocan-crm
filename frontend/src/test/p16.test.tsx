// [P-16] Energie- und CO₂-Einsparung je Projekt, Referenzliste auf Knopfdruck (API-Vertrag Block P, Scheibe C, gemockt).
// Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { ProjektAusgabe, Referenzliste } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testProjekt } from './projektdaten';

const MIT_FAKTOR = testProjekt(7, 'Hallenbeleuchtung Nord', {
  verbrauch_alt_kwh_jahr: 120000,
  verbrauch_neu_kwh_jahr: 45000,
  co2_faktor_g_kwh: 250,
  einsparung_kwh_jahr: 75000,
  einsparung_co2_kg_jahr: 18750,
  als_referenz_freigegeben: true,
});

function routen(protokoll: TestAnfrage[], start: ProjektAusgabe) {
  let aktuell = start;
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, aktuell];
    if (a.pfad === '/projekte/7' && a.methode === 'PATCH') {
      const neu = { ...aktuell, ...(a.body as Partial<ProjektAusgabe>) };
      const alt = neu.verbrauch_alt_kwh_jahr;
      const neuV = neu.verbrauch_neu_kwh_jahr;
      const kwh = alt !== null && neuV !== null ? alt - neuV : null;
      aktuell = { ...neu, einsparung_kwh_jahr: kwh, einsparung_co2_kg_jahr: kwh !== null && neu.co2_faktor_g_kwh !== null ? (kwh * neu.co2_faktor_g_kwh) / 1000 : null };
      return [200, aktuell];
    }
    return undefined;
  };
}

const patches = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/projekte/7' && a.methode === 'PATCH');

describe('p16: Energie und CO₂ im Projekt', () => {
  it('p16: Verbrauch alt/neu, Faktor und die vom Server berechnete Einsparung in kWh und CO₂; Referenz freigegeben', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], MIT_FAKTOR) });
    appRendern('/projekte/7');
    const energie = within(await screen.findByTestId('projekt-energie'));
    expect(energie.getByTestId('energie-alt')).toHaveTextContent('120.000');
    expect(energie.getByTestId('energie-neu')).toHaveTextContent('45.000');
    expect(energie.getByTestId('energie-faktor')).toHaveTextContent('250');
    expect(energie.getByTestId('einsparung-kwh')).toHaveTextContent('75.000');
    expect(energie.getByTestId('einsparung-co2')).toHaveTextContent('18.750');
    expect(energie.getByTestId('energie-referenz')).toHaveTextContent(de.projekte.energie.referenzJa);
  });

  it('p16: ohne CO₂-Faktor steht „Faktor fehlt“ statt einer CO₂-Zahl', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { ...MIT_FAKTOR, co2_faktor_g_kwh: null, einsparung_co2_kg_jahr: null }),
    });
    appRendern('/projekte/7');
    const energie = within(await screen.findByTestId('projekt-energie'));
    expect(energie.getByTestId('einsparung-co2')).toHaveTextContent(de.projekte.energie.faktorFehlt);
    expect(energie.getByTestId('einsparung-kwh')).toHaveTextContent('75.000');
  });

  it('p16: Bearbeiten sendet nur die geänderten Energiefelder; danach zeigt die Ansicht die neue Einsparung', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, testProjekt(7, 'Lager West')) });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    const bereich = within(await screen.findByTestId('projekt-energie'));
    expect(bereich.getByTestId('einsparung-kwh')).toHaveTextContent(de.projekte.energie.nochOffen);
    await user.click(bereich.getByRole('button', { name: de.projekte.energie.bearbeiten }));
    const form = within(screen.getByTestId('energie-bearbeiten'));
    await user.type(form.getByLabelText(de.projekte.energie.alt), '100.000');
    await user.type(form.getByLabelText(de.projekte.energie.neu), '40000,5');
    await user.type(form.getByLabelText(de.projekte.energie.faktor), '-1');
    await user.click(form.getByRole('button', { name: de.projekte.speichern }));
    expect(await form.findByText(de.projekte.energie.ungueltig)).toBeInTheDocument();
    expect(patches(protokoll)).toHaveLength(0);
    await user.clear(form.getByLabelText(de.projekte.energie.faktor));
    await user.type(form.getByLabelText(de.projekte.energie.faktor), '300');
    await user.click(form.getByLabelText(de.projekte.energie.referenz));
    await user.click(form.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(patches(protokoll)).toHaveLength(1));
    expect(patches(protokoll)[0]?.body).toEqual({
      verbrauch_alt_kwh_jahr: 100000,
      verbrauch_neu_kwh_jahr: 40000.5,
      co2_faktor_g_kwh: 300,
      als_referenz_freigegeben: true,
    });
    const neu = within(await screen.findByTestId('projekt-energie'));
    await waitFor(() => expect(neu.getByTestId('einsparung-kwh')).toHaveTextContent('59.999,5'));
  });

  it('p16 r01: ohne projekt.bearbeiten nur lesen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: routen([], MIT_FAKTOR) });
    appRendern('/projekte/7');
    const energie = within(await screen.findByTestId('projekt-energie'));
    expect(energie.queryByRole('button', { name: de.projekte.energie.bearbeiten })).not.toBeInTheDocument();
  });
});

const REFERENZEN: Referenzliste = {
  erstellt_am: '2026-12-22T10:00:00+01:00',
  eintraege: [
    { projekt_id: 7, nummer: 'P-2627-007', name: 'Hallenbeleuchtung Nord', auftraggeber: { id: 5, name: 'Testbau Nord GmbH' }, ort: 'Graz', umsetzung_bis: '2026-10-31', einsparung_kwh_jahr: 75000, einsparung_co2_kg_jahr: 18750, co2_faktor_fehlt: false },
    { projekt_id: 8, nummer: 'P-2627-008', name: 'Bürolicht Süd', auftraggeber: null, ort: null, umsetzung_bis: null, einsparung_kwh_jahr: 5000, einsparung_co2_kg_jahr: null, co2_faktor_fehlt: true },
  ],
  summe: { einsparung_kwh_jahr: 80000, einsparung_co2_kg_jahr: 18750, projekte: 2, projekte_mit_co2: 1 },
};

describe('p16: Referenzliste auf Knopfdruck', () => {
  it('p16: Knopf lädt GET /referenzliste?format=json und zeigt Tabelle mit Summenzeile und „CO₂: n von m Projekten“', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(['firma.lesen_alle']),
      routen: (a) => {
        protokoll.push(a);
        return a.pfad === '/referenzliste' ? [200, REFERENZEN] : undefined;
      },
    });
    const user = userEvent.setup();
    appRendern('/referenzliste');
    const bereich = within(await screen.findByTestId('referenzliste'));
    expect(protokoll.some((a) => a.pfad === '/referenzliste')).toBe(false);
    await user.click(bereich.getByRole('button', { name: de.referenzliste.anzeigen }));
    const zeilen = await bereich.findAllByTestId('referenz');
    expect(protokoll.find((a) => a.pfad === '/referenzliste')?.parameter.get('format')).toBe('json');
    expect(zeilen).toHaveLength(2);
    expect(zeilen[0]).toHaveTextContent('P-2627-007');
    expect(zeilen[0]).toHaveTextContent('Testbau Nord GmbH');
    expect(zeilen[0]).toHaveTextContent('Graz');
    expect(zeilen[0]).toHaveTextContent('18.750');
    expect(zeilen[1]).toHaveTextContent(de.projekte.energie.faktorFehlt);
    const summe = bereich.getByTestId('referenz-summe');
    expect(summe).toHaveTextContent('80.000');
    expect(summe).toHaveTextContent(de.referenzliste.co2Anteil.replace('{{mit}}', '1').replace('{{gesamt}}', '2'));
  });

  it('p16: Download als PDF und Excel über GET /referenzliste?format=pdf|xlsx', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']) });
    appRendern('/referenzliste');
    const bereich = within(await screen.findByTestId('referenzliste'));
    expect(bereich.getByRole('link', { name: de.referenzliste.pdf })).toHaveAttribute('href', '/api/v1/referenzliste?format=pdf');
    expect(bereich.getByRole('link', { name: de.referenzliste.excel })).toHaveAttribute('href', '/api/v1/referenzliste?format=xlsx');
  });

  it('p16: leere Referenzliste wird erklärt', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(['firma.lesen_alle']),
      routen: (a) => (a.pfad === '/referenzliste' ? [200, { ...REFERENZEN, eintraege: [], summe: { einsparung_kwh_jahr: 0, einsparung_co2_kg_jahr: 0, projekte: 0, projekte_mit_co2: 0 } }] : undefined),
    });
    const user = userEvent.setup();
    appRendern('/referenzliste');
    const bereich = within(await screen.findByTestId('referenzliste'));
    await user.click(bereich.getByRole('button', { name: de.referenzliste.anzeigen }));
    expect(await bereich.findByText(de.referenzliste.leer)).toBeInTheDocument();
  });
});

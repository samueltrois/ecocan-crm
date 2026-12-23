// [W-02] [R-02] [T-01] Reiter Umsatz & Marge (Vertrag Block W, W4; §15.5). Gemockte API, synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { EK_SCHLUESSEL, type UmsatzMarge, type UmsatzZeile } from '../api/auswertungen';
import { euroText, umsatzMarge, umsatzZeile } from './auswertungdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const VERKAEUFER = [
  umsatzZeile({ verkaeufer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' } }),
  umsatzZeile({ verkaeufer: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' }, ist: 5000, auftragseingang: 5000 }),
  umsatzZeile({ art: 'partneranteile', ist: 0, auftragseingang: 0, umsatz_rechnung: 1200 }),
  umsatzZeile({ art: 'nicht_zugeordnet', ist: 300, auftragseingang: 300 }),
];

/** Zeilen ohne die sieben EK-Schlüssel (wie ohne_ek() im Backend). */
function ohneEk(z: UmsatzZeile): UmsatzZeile {
  return Object.fromEntries(Object.entries(z).filter(([k]) => !(EK_SCHLUESSEL as readonly string[]).includes(k))) as unknown as UmsatzZeile;
}

function routen(protokoll: TestAnfrage[], antwort: (a: TestAnfrage) => UmsatzMarge | undefined = () => undefined) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad !== '/auswertungen/umsatz-marge') return undefined;
    return [200, antwort(a) ?? umsatzMarge(VERKAEUFER)];
  };
}

const umsatzAnfragen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/auswertungen/umsatz-marge');
const tabelle = () => screen.getByTestId('auswertung-tabelle');
const spaltenCodes = () => [...tabelle().querySelectorAll('thead th')].map((th) => th.getAttribute('data-spalte'));

describe('w02: Umsatz und Marge', () => {
  it('[W-02] je Verkäufer: beide Größen, Ist-Basis hervorgehoben, Sonderzeilen mit Text, Summenzeile; mit EK-Recht beide Margen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    appRendern('/auswertungen?reiter=umsatz');
    const zeilen = await screen.findAllByTestId('umsatz-zeile');
    expect(zeilen).toHaveLength(4);
    expect(zeilen[0]).toHaveTextContent('Test Verkauf (TV)');
    expect(zeilen[0]).toHaveTextContent(euroText(12000));
    expect(zeilen[2]).toHaveTextContent(de.auswertung.sonderzeile.partneranteile);
    expect(zeilen[3]).toHaveTextContent(de.auswertung.sonderzeile.nicht_zugeordnet);
    expect(screen.getByTestId('umsatz-zeile-summe')).toHaveTextContent(euroText(17300));
    expect(spaltenCodes()).toEqual([
      'name', 'auftragseingang', 'anzahl_bestellungen', 'umsatz_rechnung', 'anzahl_rechnungen',
      'ek_bestellung', 'marge_bestellung_eur', 'marge_bestellung_pct', 'anzahl_ohne_ek', 'ek_rechnung', 'marge_rechnung_eur', 'marge_rechnung_pct',
    ]);
    expect(tabelle().querySelector('th[data-spalte="auftragseingang"]')).toHaveTextContent(de.auswertung.istBasisKurz);
    expect(tabelle().querySelector('th[data-spalte="umsatz_rechnung"]')).not.toHaveTextContent(de.auswertung.istBasisKurz);
    expect(screen.getAllByTestId('ist-basis')[0]).toHaveTextContent('Ist-Basis: Auftragseingang');
    expect(umsatzAnfragen(protokoll)[0]?.parameter.get('gruppe')).toBe('verkaeufer');
    const sortierung = screen.getByLabelText(de.auswertung.sortierung.titel);
    expect(within(sortierung).getByRole('option', { name: de.auswertung.sortierung.marge_bestellung_eur })).toBeInTheDocument();
  });

  it('[W-02] [R-02] ohne preise.ek_sehen fehlen die EK-Schlüssel: keine EK-/Margenspalten, keine Sortierung nach Marge, kein Fehler', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF.filter((r) => r !== 'preise.ek_sehen')),
      routen: routen([], () => umsatzMarge(VERKAEUFER.map(ohneEk), {}, false)),
    });
    appRendern('/auswertungen?reiter=umsatz');
    await screen.findAllByTestId('umsatz-zeile');
    expect(spaltenCodes()).toEqual(['name', 'auftragseingang', 'anzahl_bestellungen', 'umsatz_rechnung', 'anzahl_rechnungen']);
    expect(screen.queryByText(de.auswertung.spalten.margeBestellung)).not.toBeInTheDocument();
    const sortierung = screen.getByLabelText(de.auswertung.sortierung.titel);
    expect(within(sortierung).queryByRole('option', { name: de.auswertung.sortierung.marge_bestellung_eur })).not.toBeInTheDocument();
    expect(within(sortierung).queryByRole('option', { name: de.auswertung.sortierung.marge_rechnung_eur })).not.toBeInTheDocument();
    expect(within(screen.getByTestId('reiter-umsatz')).queryByRole('alert')).not.toBeInTheDocument();
  });

  it('[W-02] Gruppe Kunde, Konzern, Lieferant: Links auf Firma/Konzern, Lieferant ohne Sicht ohne Link; Sortierung geht als Parameter mit', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen(protokoll, (a) => {
        const g = a.parameter.get('gruppe');
        if (g === 'kunde') return umsatzMarge([umsatzZeile({ kunde: { id: 7, name: 'Muster Licht GmbH' } })], { gruppe: 'kunde' });
        if (g === 'konzern') return umsatzMarge([umsatzZeile({ konzern: { id: 3, name: 'Muster Holding' } }), umsatzZeile({ art: 'ohne_konzern' })], { gruppe: 'konzern' });
        if (g === 'lieferant')
          return umsatzMarge(
            [umsatzZeile({ lieferant: { id: 9, name: 'Beispiel Leuchten AG', sichtbar: true } }), umsatzZeile({ lieferant: { id: 10, name: 'Verdeckt Lieferant', sichtbar: false } })],
            { gruppe: 'lieferant' },
          );
        return undefined;
      }),
    });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=umsatz');
    await screen.findAllByTestId('umsatz-zeile');
    const gruppe = screen.getByLabelText(de.auswertung.gruppe.titel);
    await user.selectOptions(gruppe, 'kunde');
    expect(await screen.findByRole('link', { name: 'Muster Licht GmbH' })).toHaveAttribute('href', '/firmen/7');
    await user.selectOptions(gruppe, 'konzern');
    expect(await screen.findByRole('link', { name: 'Muster Holding' })).toHaveAttribute('href', '/konzerne/3');
    expect(screen.getByText(de.auswertung.sonderzeile.ohne_konzern)).toBeInTheDocument();
    await user.selectOptions(gruppe, 'lieferant');
    expect(await screen.findByRole('link', { name: 'Beispiel Leuchten AG' })).toHaveAttribute('href', '/firmen/9');
    expect(screen.getByText('Verdeckt Lieferant')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Verdeckt Lieferant' })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText(de.auswertung.sortierung.titel), '-marge_rechnung_eur');
    await waitFor(() => expect(umsatzAnfragen(protokoll).at(-1)?.parameter.get('sortierung')).toBe('-marge_rechnung_eur'));
    expect(umsatzAnfragen(protokoll).at(-1)?.parameter.get('gruppe')).toBe('lieferant');
  });

  it('[W-02] Ist-Basis „rechnung“: Umsatz laut Rechnungen ist hervorgehoben', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([], () => umsatzMarge(VERKAEUFER, { ist_basis: 'rechnung' })) });
    appRendern('/auswertungen?reiter=umsatz');
    await screen.findAllByTestId('umsatz-zeile');
    expect(tabelle().querySelector('th[data-spalte="umsatz_rechnung"]')).toHaveTextContent(de.auswertung.istBasisKurz);
    expect(tabelle().querySelector('th[data-spalte="auftragseingang"]')).not.toHaveTextContent(de.auswertung.istBasisKurz);
  });

  it('[W-02] [R-02] nur auswertung.eigene: Gruppe „Team“ wird nicht angeboten (403 laut Vertrag), Hinweis „nur eigene Zahlen“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], () => umsatzMarge(VERKAEUFER.slice(0, 1), { nur_eigene: true })) });
    appRendern('/auswertungen?reiter=umsatz');
    await screen.findAllByTestId('umsatz-zeile');
    const gruppe = screen.getByLabelText(de.auswertung.gruppe.titel);
    expect(within(gruppe).queryByRole('option', { name: de.auswertung.gruppe.team })).not.toBeInTheDocument();
    expect(within(gruppe).getByRole('option', { name: de.auswertung.gruppe.kunde })).toBeInTheDocument();
    expect(screen.getByTestId('hinweis-nur-eigene')).toBeInTheDocument();
  });

  it('[W-02] Seitenblättern: seite und pro_seite gehen an den Server', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll, (a) => umsatzMarge(VERKAEUFER, { gesamt: 120, seite: Number(a.parameter.get('seite') ?? 1) })) });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=umsatz');
    await screen.findAllByTestId('umsatz-zeile');
    await user.click(screen.getByRole('button', { name: '2' }));
    await waitFor(() => expect(umsatzAnfragen(protokoll).at(-1)?.parameter.get('seite')).toBe('2'));
    expect(umsatzAnfragen(protokoll).at(-1)?.parameter.get('pro_seite')).toBe('50');
  });

  it('[W-02] [T-01] am Handy: Zeilen als Karten mit Summenkarte', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    appRendern('/auswertungen?reiter=umsatz');
    expect(await screen.findAllByTestId('umsatz-zeile')).toHaveLength(4);
    expect(screen.getByTestId('umsatz-zeile-summe')).toHaveTextContent(de.auswertung.summe);
    expect(screen.queryByTestId('auswertung-tabelle')).not.toBeInTheDocument();
  });
});

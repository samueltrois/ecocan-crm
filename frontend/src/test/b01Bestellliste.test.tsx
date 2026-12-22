// [B-01] [B-03] [R-02] [T-01] Bestellliste mit Filtern und Vorjahresvergleich (API-Vertrag Block B, gemockt). Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { geschaeftsjahrKurz, geschaeftsjahrVon } from '../werkzeuge/geschaeftsjahr';
import { ohneEk, testBestellungKurz, testVergleich } from './bestelldaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite } from './projektdaten';

const RECHTE_OHNE_EK = RECHTE_VERKAUF.filter((r) => r !== 'preise.ek_sehen');
const LISTE = [
  testBestellungKurz(1),
  testBestellungKurz(2, { projekt: null, ek_netto: null, marge_eur: null, marge_pct: null, lieferstatus: 'teilgeliefert', lieferant: { id: 11, name: 'Fremdlieferant Beispiel KG', sichtbar: false } }),
];

function routen(protokoll: TestAnfrage[], mitEk = true) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const antwort = <T,>(w: T): T => (mitEk ? w : ohneEk(w));
    if (a.pfad === '/bestellungen' && a.methode === 'GET') return [200, antwort(seite(LISTE))];
    if (a.pfad === '/bestellungen/vergleich') return [200, antwort(testVergleich())];
    if (a.pfad === '/lieferanten') return [200, [{ id: 9, name: 'Leuchten Beispiel AG', ort: 'Graz' }]];
    if (a.pfad === '/konzerne') return [200, seite([{ id: 4, name: 'Beispiel Holding', notiz: null, anzahl_firmen: 3 }])];
    return undefined;
  };
}

const letzte = (p: TestAnfrage[], pfad: string) => p.filter((a) => a.pfad === pfad && a.methode === 'GET').at(-1);

describe('b01: Bestellliste', () => {
  it('b01 b03: PC – Tabelle mit allen Spalten, Geschäftsjahr steht auf dem laufenden GJ, „ohne Projekt“, EK fehlt, Lieferant nur verlinkt wenn sichtbar', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/bestellungen');
    const zeilen = await screen.findAllByTestId('bestellung-zeile');
    expect(zeilen).toHaveLength(2);
    const gj = String(geschaeftsjahrVon(new Date()));
    expect(letzte(protokoll, '/bestellungen')?.parameter.get('gj')).toBe(gj);
    expect(letzte(protokoll, '/bestellungen')?.parameter.get('sortierung')).toBe('-bestelldatum');
    expect(screen.getByLabelText(de.bestellungen.filter.geschaeftsjahr)).toHaveDisplayValue(geschaeftsjahrKurz(Number(gj)));
    for (const spalte of ['nummer', 'datum', 'kunde', 'lieferant', 'projekt', 'konditionen', 'ek', 'vk', 'marge', 'verkaeufer', 'lieferstatus'] as const) {
      expect(screen.getByRole('columnheader', { name: de.bestellungen.felder[spalte] })).toBeInTheDocument();
    }
    const erste = within(zeilen[0] as HTMLElement);
    expect(erste.getByRole('link', { name: 'B-2627-001' })).toHaveAttribute('href', '/bestellungen/1');
    expect(erste.getByRole('link', { name: 'Leuchten Beispiel AG' })).toBeInTheDocument();
    expect(zeilen[0]).toHaveTextContent('30 Tage netto');
    expect(zeilen[0]).toHaveTextContent(/12\.900,00/);
    expect(zeilen[0]).toHaveTextContent(/18\.450,00/);
    expect(zeilen[0]).toHaveTextContent(/5\.550,00.*30,1 %/);
    expect(zeilen[0]).toHaveTextContent('TV');
    expect(zeilen[0]).toHaveTextContent(de.bestellungen.lieferstatus.offen);
    const zweite = within(zeilen[1] as HTMLElement);
    expect(zweite.getByText(de.bestellungen.ohneProjekt)).toBeInTheDocument();
    expect(zweite.getByTestId('ek-fehlt')).toHaveTextContent(de.bestellungen.ekFehlt);
    expect(zweite.getByText('Fremdlieferant Beispiel KG')).toBeInTheDocument();
    expect(zweite.queryByRole('link', { name: 'Fremdlieferant Beispiel KG' })).not.toBeInTheDocument();
    expect(zeilen[1]).toHaveTextContent(de.bestellungen.lieferstatus.teilgeliefert);
  });

  it('b01 r02: mit preise.ek_sehen Sortierung nach EK und Marge', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/bestellungen');
    await screen.findAllByTestId('bestellung-zeile');
    await user.selectOptions(screen.getByLabelText(de.bestellungen.filter.sortierung), '-ek_netto');
    await waitFor(() => expect(letzte(protokoll, '/bestellungen')?.parameter.get('sortierung')).toBe('-ek_netto'));
    await user.selectOptions(screen.getByLabelText(de.bestellungen.filter.sortierung), '-marge_pct');
    await waitFor(() => expect(letzte(protokoll, '/bestellungen')?.parameter.get('sortierung')).toBe('-marge_pct'));
  });

  it('b01 t01: Handy – Karten statt Tabelle', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/bestellungen');
    const karten = await screen.findAllByTestId('bestellung-karte');
    expect(karten).toHaveLength(2);
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(karten[0]).toHaveTextContent('B-2627-001');
    expect(karten[0]).toHaveTextContent('Testbau Nord GmbH');
    expect(karten[0]).toHaveTextContent('30 Tage netto');
    expect(karten[1]).toHaveTextContent(de.bestellungen.ohneProjekt);
    bildschirmSetzen('pc');
  });

  it('b03: Filter Geschäftsjahr, Lieferstatus (wiederholbar), ohne Projekt, Lieferant (GET /lieferanten), Konzern, Datum von/bis gehen an Liste und Vergleich', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/bestellungen');
    await screen.findAllByTestId('bestellung-zeile');
    const vorjahr = geschaeftsjahrVon(new Date()) - 1;
    await user.selectOptions(screen.getByLabelText(de.bestellungen.filter.geschaeftsjahr), String(vorjahr));
    await user.click(screen.getByRole('checkbox', { name: de.bestellungen.lieferstatus.offen }));
    await user.click(screen.getByRole('checkbox', { name: de.bestellungen.lieferstatus.teilgeliefert }));
    await user.click(screen.getByRole('checkbox', { name: de.bestellungen.filter.ohneProjekt }));
    await user.type(screen.getByLabelText(de.bestellungen.filter.lieferant), 'Leu');
    await user.click(await screen.findByRole('listitem', { name: de.bestellungen.wahl.waehlen.replace('{{name}}', 'Leuchten Beispiel AG') }));
    await waitFor(() => expect(letzte(protokoll, '/bestellungen')?.parameter.get('lieferant_id')).toBe('9'));
    await user.type(screen.getByLabelText(de.bestellungen.filter.konzern), 'Beis');
    await user.click(await screen.findByRole('listitem', { name: de.bestellungen.wahl.waehlen.replace('{{name}}', 'Beispiel Holding') }));
    await user.type(screen.getByLabelText(de.bestellungen.filter.datumVon), '2026-09-01');
    await user.type(screen.getByLabelText(de.bestellungen.filter.datumBis), '2026-11-30');
    await waitFor(() => expect(letzte(protokoll, '/bestellungen')?.parameter.get('datum_bis')).toBe('2026-11-30'));
    for (const pfad of ['/bestellungen', '/bestellungen/vergleich']) {
      const p = letzte(protokoll, pfad)?.parameter;
      expect(p?.get('gj')).toBe(String(vorjahr));
      expect(p?.getAll('lieferstatus')).toEqual(['offen', 'teilgeliefert']);
      expect(p?.get('ohne_projekt')).toBe('true');
      expect(p?.get('lieferant_id')).toBe('9');
      expect(p?.get('konzern_id')).toBe('4');
      expect(p?.get('datum_von')).toBe('2026-09-01');
      expect(p?.get('datum_bis')).toBe('2026-11-30');
    }
    expect(letzte(protokoll, '/lieferanten')?.parameter.get('suche')).toBe('Leu');
    expect(letzte(protokoll, '/bestellungen/vergleich')?.parameter.get('sortierung')).toBeNull();
  });

  it('b03: Vorjahresvergleich – Kacheln Anzahl, VK und Marge mit Vorjahr und Veränderung, Zeiträume, Monatsreihe; EK-Kachel, Umschalten auf ganzes Jahr, Stichtag', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/bestellungen');
    const anzahl = await screen.findByTestId('kachel-anzahl');
    expect(within(anzahl).getByTestId('kachel-anzahl-aktuell')).toHaveTextContent('14');
    expect(within(anzahl).getByTestId('kachel-anzahl-vorjahr')).toHaveTextContent('11');
    expect(within(anzahl).getByTestId('kachel-anzahl-veraenderung')).toHaveTextContent(/\+3.*\+27,3 %/);
    const vk = screen.getByTestId('kachel-vk');
    expect(vk).toHaveTextContent(/182\.400,00/);
    expect(vk).toHaveTextContent(/150\.200,00/);
    expect(vk).toHaveTextContent(/\+32\.200,00.*\+21,4 %/);
    const marge = screen.getByTestId('kachel-marge');
    expect(marge).toHaveTextContent(/52\.100,00.*30,1 %/);
    expect(marge).toHaveTextContent(/-1,92/);
    expect(marge).toHaveTextContent(de.bestellungen.vergleich.ohneEk.replace('{{anzahl}}', '2'));
    const ek = screen.getByTestId('kachel-ek');
    expect(ek).toHaveTextContent(/121\.300,00/);
    expect(ek).toHaveTextContent(/99\.800,00/);
    expect(ek).toHaveTextContent(/\+21\.500,00.*\+21,5 %/);
    expect(screen.getByTestId('vergleich-zeitraum')).toHaveTextContent(/01\.07\.2026.*15\.12\.2026.*01\.07\.2025.*15\.12\.2025/);
    expect(within(screen.getByTestId('monatsreihe')).getAllByTestId('monat')).toHaveLength(2);
    expect(letzte(protokoll, '/bestellungen/vergleich')?.parameter.get('vergleich')).toBeNull();
    await user.click(screen.getByRole('radio', { name: de.bestellungen.vergleich.ganzesJahr }));
    await waitFor(() => expect(letzte(protokoll, '/bestellungen/vergleich')?.parameter.get('vergleich')).toBe('ganzes_jahr'));
    expect(letzte(protokoll, '/bestellungen/vergleich')?.parameter.get('stichtag')).toBeNull();
    await user.type(screen.getByLabelText(de.bestellungen.vergleich.stichtag), '2026-12-15');
    await waitFor(() => expect(letzte(protokoll, '/bestellungen/vergleich')?.parameter.get('stichtag')).toBe('2026-12-15'));
    expect(letzte(protokoll, '/bestellungen')?.parameter.get('stichtag')).toBeNull();
  });

  it('b03: Veränderung in Prozent bei Vorjahr 0 als „–“', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => {
        if (a.pfad === '/bestellungen/vergleich') {
          const v = testVergleich();
          return [200, { ...v, vorjahr_werte: { ...v.vorjahr_werte, anzahl: 0 }, veraenderung: { ...v.veraenderung, anzahl: 14, anzahl_pct: null } }];
        }
        if (a.pfad === '/bestellungen') return [200, seite([])];
        return undefined;
      },
    });
    appRendern('/bestellungen');
    expect(await screen.findByTestId('kachel-anzahl-veraenderung')).toHaveTextContent(/\+14 \(–\)/);
    expect(await screen.findByText(de.bestellungen.leer)).toBeInTheDocument();
  });

  it('r02 b01: ohne preise.ek_sehen keine EK- und Marge-Spalten, keine Sortierung nach Marge, keine Marge-Kachel', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_OHNE_EK), routen: routen(protokoll, false) });
    appRendern('/bestellungen');
    const zeilen = await screen.findAllByTestId('bestellung-zeile');
    expect(screen.queryByRole('columnheader', { name: de.bestellungen.felder.ek })).not.toBeInTheDocument();
    expect(screen.queryByRole('columnheader', { name: de.bestellungen.felder.marge })).not.toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: de.bestellungen.felder.vk })).toBeInTheDocument();
    expect(zeilen[0]).not.toHaveTextContent(/12\.900/);
    expect(screen.queryByTestId('ek-fehlt')).not.toBeInTheDocument();
    const sortierung = screen.getByLabelText(de.bestellungen.filter.sortierung);
    expect(within(sortierung).queryByRole('option', { name: de.bestellungen.sortierung.margeEur })).not.toBeInTheDocument();
    expect(within(sortierung).queryByRole('option', { name: de.bestellungen.sortierung.margePct })).not.toBeInTheDocument();
    expect(within(sortierung).queryByRole('option', { name: de.bestellungen.sortierung.ekAb })).not.toBeInTheDocument();
    expect(screen.queryByTestId('kachel-ek')).not.toBeInTheDocument();
    expect(await screen.findByTestId('kachel-vk')).toBeInTheDocument();
    expect(screen.queryByTestId('kachel-marge')).not.toBeInTheDocument();
    expect(screen.getByTestId('monatsreihe')).not.toHaveTextContent(/Marge/);
    expect(protokoll.some((a) => /marge|ek_netto/.test(a.parameter.get('sortierung') ?? ''))).toBe(false);
  });

  it('r01 b01: Navigation „Bestellungen“ für jede angemeldete Person (Lesen ohne eigenes Recht, §13.10); Lieferantenfilter ohne Bestellrecht über die Firmensuche', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: routen(protokoll, false) });
    appRendern('/bestellungen');
    await screen.findAllByTestId('bestellung-zeile');
    expect(screen.getByRole('link', { name: de.ansichten.bestellungen.titel })).toBeInTheDocument();
    expect(screen.getByLabelText(de.bestellungen.filter.lieferant)).toBeInTheDocument();
    expect(protokoll.some((a) => a.pfad === '/lieferanten')).toBe(false);
  });
  it('b03: Stichtag und Datumsfilter außerhalb 2000–2099 werden nicht gesendet und am Feld erklärt; 422 an query.gj verständlich', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => {
        if (a.pfad === '/bestellungen/vergleich') {
          protokoll.push(a);
          return [422, { code: 'validierung', meldung: 'x', details: [{ feld: 'query.gj', fehler: 'less_than_equal', hinweis: 'x' }] }];
        }
        return routen(protokoll)(a);
      },
    });
    const user = userEvent.setup();
    appRendern('/bestellungen');
    expect(await screen.findByText(de.fehler.grenzen.gj)).toBeInTheDocument();
    const stichtag = screen.getByLabelText(de.bestellungen.vergleich.stichtag);
    expect(stichtag).toHaveAttribute('min', '2000-01-01');
    expect(stichtag).toHaveAttribute('max', '2099-12-31');
    await user.type(stichtag, '2100-01-01');
    expect(await screen.findByText(de.fehler.grenzen.stichtag)).toBeInTheDocument();
    const von = screen.getByLabelText(de.bestellungen.filter.datumVon);
    expect(von).toHaveAttribute('max', '2099-12-31');
    await user.type(von, '1999-12-31');
    expect(await screen.findByText(de.fehler.grenzen.datumFilter)).toBeInTheDocument();
    expect(protokoll.some((a) => a.parameter.get('stichtag') === '2100-01-01')).toBe(false);
    expect(protokoll.some((a) => a.parameter.get('datum_von') === '1999-12-31')).toBe(false);
    const gj = screen.getByLabelText(de.bestellungen.filter.geschaeftsjahr);
    const jahre = within(gj).getAllByRole('option').map((o) => Number((o as HTMLOptionElement).value)).filter(Boolean);
    expect(jahre.every((j) => j >= 2000 && j <= 2098)).toBe(true);
  });
});

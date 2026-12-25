// [W-02] [W-05] [K-06] [P-10] [R-02] [T-01] Rechnungsmarge nur mit Gegenstück ehrlich anzeigen (docs/architektur.md §15.14).
// Gemockte API, synthetische Daten.
import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { EK_SCHLUESSEL, type Bericht, type UmsatzMarge, type UmsatzWerte } from '../api/auswertungen';
import type { Nachkalkulation, Rechnung } from '../api/typen';
import { bericht, euroText, umsatzMarge, umsatzZeile } from './auswertungdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, testBenutzer } from './hilfen';
import { testProjekt, testRechnung } from './projektdaten';
import { testFirma } from './testdaten';

const OHNE_EK_RECHT = RECHTE_GF.filter((r) => r !== 'preise.ek_sehen');
const NEUE = ['marge_rechnung_anzahl_ohne_ek', 'marge_rechnung_anzahl_ohne_umsatz'];
const ALLE_HINWEISE = /Gegenstück|alte Berechnung|vorläufig/i;

/** Entfernt Schlüssel in allen Ebenen (alte Berichte bzw. ohne EK-Recht). */
function ohne<T>(wert: T, schluessel: readonly string[]): T {
  return JSON.parse(JSON.stringify(wert, (k, v: unknown) => (schluessel.includes(k) ? undefined : v))) as T;
}

const tv = { id: 1, kuerzel: 'TV', name: 'Test Verkauf' };
const ab = { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' };
const LEER: Partial<UmsatzWerte> = { marge_rechnung_eur: 0, marge_rechnung_pct: null };

function umsatz(antwort: UmsatzMarge, rechte = RECHTE_GF) {
  apiAttrappe({ angemeldet: testBenutzer(rechte), routen: (a) => (a.pfad === '/auswertungen/umsatz-marge' ? [200, antwort] : undefined) });
  appRendern('/auswertungen?reiter=umsatz');
}

const margeIn = (el: HTMLElement) => within(el).getByTestId('rechnungsmarge');
const hinweiseIn = (el: HTMLElement) => within(el).queryAllByTestId('ohne-gegenstueck').map((h) => h.textContent);

describe('w02: Rechnungsmarge mit fehlenden Rechnungen', () => {
  it('[W-02] „–“ mit Hinweis nur bei Marge 0, Prozent null und Anzahl > 0; Betrag ungleich 0 bleibt; Einzahl und Mehrzahl; Summe vom Server', async () => {
    const antwort = umsatzMarge([
      umsatzZeile({ verkaeufer: tv, ...LEER, marge_rechnung_anzahl_ohne_ek: 1 }),
      umsatzZeile({ verkaeufer: ab, marge_rechnung_eur: -700, marge_rechnung_pct: null, marge_rechnung_anzahl_ohne_ek: 2, marge_rechnung_anzahl_ohne_umsatz: 1 }),
      umsatzZeile({ art: 'nicht_zugeordnet', ...LEER }),
      umsatzZeile({ art: 'partneranteile', ...LEER, marge_rechnung_anzahl_ohne_umsatz: 3 }),
    ]);
    antwort.summe = { ...antwort.summe, marge_rechnung_eur: -700, marge_rechnung_pct: null, marge_rechnung_anzahl_ohne_ek: 2, marge_rechnung_anzahl_ohne_umsatz: 4 };
    umsatz(antwort);
    const [z0, z1, z2, z3] = (await screen.findAllByTestId('umsatz-zeile')) as [HTMLElement, HTMLElement, HTMLElement, HTMLElement];
    expect(margeIn(z0).textContent).toBe('–');
    expect(hinweiseIn(z0)).toEqual(['1 Kundenrechnung ohne Gegenstück im Zeitraum']);
    expect(margeIn(z1)).toHaveTextContent(euroText(-700));
    expect(hinweiseIn(z1)).toEqual(['2 Kundenrechnungen ohne Gegenstück im Zeitraum', '1 Lieferantenrechnung ohne Gegenstück im Zeitraum']);
    expect(margeIn(z2)).toHaveTextContent(euroText(0));
    expect(hinweiseIn(z2)).toEqual([]);
    expect(margeIn(z3).textContent).toBe('–');
    expect(hinweiseIn(z3)).toEqual(['3 Lieferantenrechnungen ohne Gegenstück im Zeitraum']);
    // Zeilen zusammen: 3 Kundenrechnungen; die Summe zählt jede Rechnung einmal (§15.14).
    const summe = screen.getByTestId('umsatz-zeile-summe');
    expect(margeIn(summe)).toHaveTextContent(euroText(-700));
    expect(hinweiseIn(summe)).toEqual(['2 Kundenrechnungen ohne Gegenstück im Zeitraum', '4 Lieferantenrechnungen ohne Gegenstück im Zeitraum']);
    expect(screen.getByText(de.auswertung.rechnungsmarge.erklaerung)).toBeInTheDocument();
    expect(screen.queryByTestId('alte-berechnung')).not.toBeInTheDocument();
  });

  it('[W-02] Antwort ohne die beiden Anzahlen: Werte wie bisher, kein Hinweis, keine Kennzeichnung, kein Fehler', async () => {
    umsatz(ohne(umsatzMarge([umsatzZeile({ verkaeufer: tv, ...LEER })]), NEUE));
    const zeile = (await screen.findAllByTestId('umsatz-zeile'))[0] as HTMLElement;
    expect(margeIn(zeile)).toHaveTextContent(euroText(0));
    expect(screen.getByTestId('reiter-umsatz')).not.toHaveTextContent(ALLE_HINWEISE);
  });

  it('[W-02] [R-02] ohne EK-Recht erscheint nichts davon', async () => {
    umsatz(umsatzMarge([umsatzZeile({ verkaeufer: tv }, false)], {}, false), OHNE_EK_RECHT);
    await screen.findAllByTestId('umsatz-zeile');
    expect(screen.getByTestId('reiter-umsatz')).not.toHaveTextContent(ALLE_HINWEISE);
    expect(screen.queryByTestId('rechnungsmarge')).not.toBeInTheDocument();
  });

  it('[W-02] [T-01] am Handy: Hinweis steht sichtbar in der Karte und in der Summenkarte', async () => {
    bildschirmSetzen('handy');
    const antwort = umsatzMarge([umsatzZeile({ verkaeufer: tv, ...LEER, marge_rechnung_anzahl_ohne_ek: 1 })]);
    antwort.summe = { ...antwort.summe, ...LEER, marge_rechnung_anzahl_ohne_ek: 1 };
    umsatz(antwort);
    const karte = (await screen.findAllByTestId('umsatz-zeile'))[0] as HTMLElement;
    expect(karte.tagName).not.toBe('TR');
    for (const k of [karte, screen.getByTestId('umsatz-zeile-summe')]) {
      expect(margeIn(k).textContent).toBe('–');
      expect(hinweiseIn(k)).toEqual(['1 Kundenrechnung ohne Gegenstück im Zeitraum']);
    }
  });
});

describe('k06: Konzernkachel', () => {
  function konzern(werte: Partial<UmsatzWerte>, mitEk = true) {
    const antwort = umsatzMarge([umsatzZeile({ konzern: { id: 3, name: 'Muster Holding' } }, mitEk)], { gruppe: 'konzern' }, mitEk);
    antwort.summe = { ...antwort.summe, ...werte };
    apiAttrappe({
      angemeldet: testBenutzer(mitEk ? RECHTE_GF : OHNE_EK_RECHT),
      routen: (a) => {
        if (a.pfad === '/konzerne/3') return [200, { id: 3, name: 'Muster Holding', notiz: null, anzahl_firmen: 1, name_normalisiert: 'muster' }];
        if (a.pfad === '/konzerne/3/firmen') return [200, { eintraege: [testFirma(1, 'Muster Licht GmbH')], gesamt: 1, seite: 1, pro_seite: 50 }];
        if (a.pfad === '/auswertungen/umsatz-marge') return [200, antwort];
        return undefined;
      },
    });
    appRendern('/konzerne/3');
  }

  it('[K-06] [W-02] Kachel: „–“ mit beiden Anzahlen, die Bestellmarge bleibt', async () => {
    konzern({ ...LEER, marge_rechnung_anzahl_ohne_ek: 2, marge_rechnung_anzahl_ohne_umsatz: 1 });
    const kachel = await screen.findByTestId('konzernumsatz-marge');
    expect(within(kachel).getByTestId('konzernumsatz-marge-wert')).toHaveTextContent(euroText(4000));
    expect(kachel).toHaveTextContent('33,33 % · Marge laut Rechnungen: –');
    expect(hinweiseIn(kachel)).toEqual(['2 Kundenrechnungen ohne Gegenstück im Zeitraum', '1 Lieferantenrechnung ohne Gegenstück im Zeitraum']);
  });

  it('[K-06] [R-02] ohne EK-Recht weder Margenkachel noch Hinweis', async () => {
    konzern({}, false);
    await screen.findByTestId('konzernumsatz-ist');
    expect(screen.queryByTestId('konzernumsatz-marge')).not.toBeInTheDocument();
    expect(screen.getByTestId('konzernumsatz')).not.toHaveTextContent(ALLE_HINWEISE);
  });
});

describe('w05: Rechnungsmarge im Monatsbericht', () => {
  async function umsatzTeil(b: Bericht, rechte = RECHTE_GF): Promise<HTMLElement> {
    apiAttrappe({ angemeldet: testBenutzer(rechte), routen: (a) => (a.pfad === '/berichte/4' ? [200, b] : undefined) });
    appRendern('/berichte/4');
    return screen.findByTestId('bericht-umsatz');
  }

  it('[W-05] neuer Bericht: Anzahlen und „–“, keine Kennzeichnung „alte Berechnung“', async () => {
    const b = bericht();
    const monat = b.inhalt.umsatz_marge?.gesamt_monat;
    if (!monat) throw new Error('Testdaten unvollständig');
    Object.assign(monat, LEER, { marge_rechnung_anzahl_ohne_ek: 1 });
    const teil = await umsatzTeil(b);
    const zeile = within(teil).getAllByTestId('bericht-umsatz-gesamt')[0] as HTMLElement;
    expect(margeIn(zeile).textContent).toBe('–');
    expect(hinweiseIn(zeile)).toEqual(['1 Kundenrechnung ohne Gegenstück im Zeitraum']);
    expect(teil).not.toHaveTextContent(/alte Berechnung/i);
  });

  it.each(['pc', 'handy'] as const)('[W-05] [T-01] alter Bericht mit EK-Recht (%s): gekennzeichnet und erklärt, Werte bleiben stehen', async (geraet) => {
    if (geraet === 'handy') bildschirmSetzen('handy');
    const teil = await umsatzTeil(ohne(bericht(), NEUE));
    expect(within(teil).getByTestId('hinweis-alte-berechnung')).toHaveTextContent(de.auswertung.rechnungsmarge.altErklaerung);
    expect(within(teil).getAllByTestId('alte-berechnung').length).toBeGreaterThanOrEqual(8);
    const zeile = within(teil).getAllByTestId('bericht-umsatz-gesamt')[0] as HTMLElement;
    expect(margeIn(zeile)).toHaveTextContent(euroText(3000));
    expect(teil).not.toHaveTextContent(/im Zeitraum/);
  });

  it('[W-05] [R-02] Bericht ohne EK-Schlüssel gilt nicht als alt und zeigt keinen Hinweis', async () => {
    const teil = await umsatzTeil({ ...ohne(bericht(), EK_SCHLUESSEL), ek_sichtbar: false }, OHNE_EK_RECHT);
    expect(teil).not.toHaveTextContent(ALLE_HINWEISE);
  });
});

describe('p10: Nachkalkulation vorläufig', () => {
  async function block(rechnungen: Rechnung[], ek = true): Promise<HTMLElement> {
    const nk: Nachkalkulation = {
      projekt_id: 7,
      nummer: 'P-2627-007',
      kundenrechnungen: 20000,
      ...(ek ? { lieferantenrechnungen: 0, materialmarge: 20000 } : {}),
      ek_sichtbar: ek,
      aufteilung: [{ benutzer: tv, partner_firma: null, anteil_pct: 100, ...(ek ? { materialmarge_anteil: 20000 } : {}), zuordnung: 'provision' }],
      rechnungen,
    };
    apiAttrappe({
      angemeldet: testBenutzer(ek ? RECHTE_GF : OHNE_EK_RECHT),
      routen: (a) => {
        if (a.pfad === '/projekte/7') return [200, testProjekt(7, 'Hallenbeleuchtung Nord')];
        if (a.pfad === '/projekte/7/nachkalkulation') return [200, nk];
        return undefined;
      },
    });
    appRendern('/projekte/7?abschnitt=rechnungen');
    return screen.findByTestId('nachkalkulation');
  }

  it.each([
    ['Lieferantenrechnung', [testRechnung(1, 'ausgang', 20000)], de.rechnungen.vorlaeufigOhneLieferanten],
    ['Kundenrechnung', [testRechnung(3, 'eingang', 14000)], de.rechnungen.vorlaeufigOhneKunden],
  ])('[P-10] fehlt jede %s: Materialmarge und Margenanteil „vorläufig“, die fehlende Art ist genannt', async (_art, rechnungen, text) => {
    const nk = await block(rechnungen);
    expect(within(nk).getByTestId('hinweis-vorlaeufig')).toHaveTextContent(text);
    expect(within(nk).getAllByTestId('vorlaeufig')).toHaveLength(2);
    expect(within(nk).getByRole('columnheader', { name: /Anteil Marge/ })).toHaveTextContent(de.rechnungen.vorlaeufig);
    expect(within(nk).getByTestId('materialmarge')).toHaveTextContent(euroText(20000));
  });

  it.each([
    ['beide Arten', [testRechnung(1, 'ausgang', 20000), testRechnung(3, 'eingang', 14000)], true],
    ['keine Rechnung', [], true],
    ['[R-02] ohne EK-Recht', [testRechnung(1, 'ausgang', 20000)], false],
  ])('[P-10] %s: kein Hinweis', async (_fall, rechnungen, ek) => {
    expect(await block(rechnungen, ek)).not.toHaveTextContent(ALLE_HINWEISE);
  });
});

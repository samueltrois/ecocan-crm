// [W-04] [K-12] [P-07] [R-02] [T-01] Reiter Lead-Quellen & Verlust (Vertrag Block W, W6 und W7). Gemockte API, synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { euroText, istSoll, leadQuellen, verlustgruende } from './auswertungdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

function routen(protokoll: TestAnfrage[], antwort: (a: TestAnfrage) => [number, unknown] | undefined = () => undefined) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const sonder = antwort(a);
    if (sonder) return sonder;
    if (a.pfad === '/auswertungen/lead-quellen') return [200, leadQuellen()];
    if (a.pfad === '/auswertungen/verlustgruende') return [200, verlustgruende()];
    if (a.pfad === '/auswertungen/ist-soll') return [200, istSoll()];
    return undefined;
  };
}

const letzte = (p: TestAnfrage[], art: string) => p.filter((a) => a.pfad === `/auswertungen/${art}`).at(-1);

describe('w04: Lead-Quellen und Verlustgründe', () => {
  it('[W-04] [K-12] Lead-Quellen: Leads je Status, Projekte, Gewinnquote und beide Umsatzgrößen; inaktive Quelle markiert, Sonderzeile, Summe', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    appRendern('/auswertungen?reiter=leads');
    const zeilen = await screen.findAllByTestId('leadquelle-zeile');
    expect(zeilen).toHaveLength(3);
    const zellen = [...(zeilen[0]?.querySelectorAll('td') ?? [])].map((z) => (z.textContent ?? '').replace(/\s/g, ' '));
    expect(zellen).toEqual(['Messe', '12', '5', '3', '4', '4', '6', '2', '1', '3', '66,67 %', euroText(40000), euroText(25000)]);
    expect(zeilen[0]).not.toHaveTextContent(de.auswertung.leads.inaktiv);
    expect(zeilen[1]).toHaveTextContent(de.auswertung.leads.inaktiv);
    // Gewinnquote null (nichts entschieden) ist nicht 0 %
    expect(zeilen[1]?.querySelectorAll('td')[10]).toHaveTextContent('–');
    expect(zeilen[2]).toHaveTextContent(de.auswertung.sonderzeile.ohne_quelle);
    expect(screen.getByTestId('leadquelle-zeile-summe')).toHaveTextContent('24');
  });

  it('[W-04] [P-07] Verlustgründe: je Grund mit Anteil und Vergabepreisen, je Mitbewerber, Sonderzeilen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    appRendern('/auswertungen?reiter=leads');
    const gruende = await screen.findAllByTestId('verlustgrund-zeile');
    expect(gruende[0]).toHaveTextContent('Preis zu hoch');
    expect(gruende[0]).toHaveTextContent('44,44 %');
    expect(gruende[0]).toHaveTextContent(euroText(90000));
    expect(gruende[1]).toHaveTextContent(de.auswertung.sonderzeile.ohne_grund);
    expect(screen.getByTestId('verlustgrund-zeile-summe')).toHaveTextContent(euroText(410000));
    const mitbewerber = screen.getAllByTestId('mitbewerber-zeile');
    expect(mitbewerber[0]).toHaveTextContent('Licht Beispiel AG');
    expect(mitbewerber[1]).toHaveTextContent(de.auswertung.sonderzeile.unbekannt);
  });

  it('[W-04] Geschäftsjahr gilt für beide, Verantwortlicher nur für Verlustgründe', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=leads');
    await screen.findAllByTestId('verlustgrund-zeile');
    const gjFeld = screen.getByLabelText<HTMLSelectElement>(de.auswertung.geschaeftsjahr);
    const vorjahr = String(Number(gjFeld.value) - 1);
    await user.selectOptions(gjFeld, vorjahr);
    await waitFor(() => expect(letzte(protokoll, 'lead-quellen')?.parameter.get('gj')).toBe(vorjahr));
    expect(letzte(protokoll, 'verlustgruende')?.parameter.get('gj')).toBe(vorjahr);
    const person = screen.getByLabelText(de.auswertung.verlust.verantwortlich);
    await within(person).findByRole('option', { name: 'Anna Beispiel (AB)' });
    await user.selectOptions(person, '2');
    await waitFor(() => expect(letzte(protokoll, 'verlustgruende')?.parameter.get('benutzer_id')).toBe('2'));
    expect(letzte(protokoll, 'lead-quellen')?.parameter.has('benutzer_id')).toBe(false);
  });

  it('[W-04] keine Verluste im Zeitraum: Text statt leerer Tabellen', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen([], (a) =>
        a.pfad === '/auswertungen/verlustgruende'
          ? [200, verlustgruende({ summe: { anzahl: 0, budget: 0, vergabepreis_summe: 0, anzahl_mit_vergabepreis: 0 }, je_grund: [], je_mitbewerber: [] })]
          : undefined,
      ),
    });
    appRendern('/auswertungen?reiter=leads');
    expect(await screen.findByText(de.auswertung.verlust.leer)).toBeInTheDocument();
  });

  it('[W-04] [R-02] nur auswertung.eigene: kein Reiter; Direktlink zeigt den neutralen Hinweis und fragt nichts ab', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const { unmount } = appRendern('/auswertungen?reiter=istSoll');
    await screen.findAllByTestId('istsoll-monat');
    expect(screen.getByRole('tab', { name: de.auswertung.reiter.pipeline })).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: de.auswertung.reiter.leads })).not.toBeInTheDocument();
    unmount();
    appRendern('/auswertungen?reiter=leads');
    expect(await screen.findByTestId('hinweis-kein-zugriff')).toHaveTextContent('auswertung.alle');
    expect(letzte(protokoll, 'lead-quellen')).toBeUndefined();
    expect(letzte(protokoll, 'verlustgruende')).toBeUndefined();
  });

  it('[W-04] [T-01] am Handy: Karten statt Tabellen', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    appRendern('/auswertungen?reiter=leads');
    expect((await screen.findAllByTestId('leadquelle-zeile'))[0]?.tagName).not.toBe('TR');
    expect((await screen.findAllByTestId('verlustgrund-zeile'))[0]?.tagName).not.toBe('TR');
    expect(screen.queryByTestId('auswertung-tabelle')).not.toBeInTheDocument();
  });
});

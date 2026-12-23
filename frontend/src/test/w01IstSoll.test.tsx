// [W-01] [R-02] [T-01] Auswertungen: Übersicht-Kacheln und Reiter Ist-Soll (Vertrag Block W, W3; §15.4, §15.10).
// Gemockte API, synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { geschaeftsjahrVon } from '../werkzeuge/geschaeftsjahr';
import { euroText, istSoll } from './auswertungdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const euro = euroText;
const AMPEL = {
  schwelle_rot: 2,
  verkaeufer: [
    { benutzer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' }, anzahl_pipeline: 1, volumen_pipeline: 1000, volumen_pipeline_gewichtet: 500, anzahl_offen: 1, volumen: 1000, volumen_gewichtet: 500, anzahl_ueberfaellig: 3, rot: true },
    { benutzer: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' }, anzahl_pipeline: 0, volumen_pipeline: 0, volumen_pipeline_gewichtet: 0, anzahl_offen: 0, volumen: 0, volumen_gewichtet: 0, anzahl_ueberfaellig: 0, rot: false },
  ],
};

function routen(protokoll: TestAnfrage[], antwort: (a: TestAnfrage) => [number, unknown] | undefined = () => undefined) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const sonder = antwort(a);
    if (sonder) return sonder;
    if (a.pfad === '/auswertungen/ist-soll') return [200, istSoll()];
    if (a.pfad === '/auswertungen/pipeline-ampel') return [200, AMPEL];
    if (a.pfad === '/teams') return [200, [{ id: 5, name: 'Team Süd', mitglieder: [] }]];
    return undefined;
  };
}

const istSollAnfragen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/auswertungen/ist-soll');

describe('w01: Übersicht und Ist-Soll', () => {
  it('[W-01] [P-09] Übersicht: Kacheln Ist/Soll GJ bis heute mit Erreichung, Ist laufender Monat, Vorjahr, rote Ampeln; Ist-Basis beschriftet', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    appRendern('/auswertungen');
    const gj = await screen.findByTestId('kachel-gj-bis-heute');
    expect(within(gj).getByTestId('kachel-gj-bis-heute-wert')).toHaveTextContent('94,05 %');
    expect(gj).toHaveTextContent(euro(135000));
    expect(gj).toHaveTextContent(euro(143548.39));
    // laufender Monat = erster nicht abgeschlossener (Dezember 2026)
    expect(screen.getByTestId('kachel-monat')).toHaveTextContent('Dezember 2026');
    expect(screen.getByTestId('kachel-monat-wert')).toHaveTextContent(euro(25000));
    expect(screen.getByTestId('kachel-vorjahr-wert')).toHaveTextContent('25 %');
    expect(await screen.findByTestId('kachel-rote-ampeln-wert')).toHaveTextContent('1');
    expect(screen.getAllByTestId('ist-basis')[0]).toHaveTextContent('Ist-Basis: Auftragseingang');
    // Ampelkarten bleiben auf der Übersicht, nur eine Anfrage
    expect(await screen.findAllByTestId('ampel')).toHaveLength(2);
    expect(protokoll.filter((a) => a.pfad === '/auswertungen/pipeline-ampel')).toHaveLength(1);
    expect(istSollAnfragen(protokoll)[0]?.parameter.get('gj')).toBe(String(geschaeftsjahrVon(new Date())));
  });

  it('[W-01] Ist-Soll: zwölf Monate Juli bis Juni, Balken und Tabelle; Anzeige standardmäßig nach Ist-Basis „rechnung“, umschaltbar auf Auftragseingang', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen(protokoll, (a) => (a.pfad === '/auswertungen/ist-soll' ? [200, istSoll({ ist_basis: 'rechnung' })] : undefined)),
    });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=istSoll');
    const monate = await screen.findAllByTestId('istsoll-monat');
    expect(monate).toHaveLength(12);
    expect(monate[0]).toHaveTextContent('Juli 2026');
    expect(monate[11]).toHaveTextContent('Juni 2027');
    // Ist-Basis Rechnung: Umsatz laut Rechnungen ist die angezeigte Größe (Juli: 11.000 €)
    expect(monate[0]).toHaveTextContent(euro(11000));
    expect(screen.getByTestId('kachel-ist')).toHaveTextContent(de.auswertung.groesse.umsatz_rechnung);
    expect(screen.getByTestId('kachel-ist-wert')).toHaveTextContent(euro(67500));
    expect(screen.getByTestId('istsoll-balken')).toBeInTheDocument();
    await user.click(screen.getByRole('radio', { name: de.auswertung.groesse.auftragseingang }));
    expect(screen.getAllByTestId('istsoll-monat')[0]).toHaveTextContent(euro(20000));
    expect(screen.getByTestId('kachel-ist-wert')).toHaveTextContent(euro(135000));
    expect(screen.getByTestId('hinweis-andere-groesse')).toBeInTheDocument();
    // Umschalten der Anzeige lädt nichts neu (beide Größen stehen in der Antwort)
    expect(istSollAnfragen(protokoll)).toHaveLength(1);
  });

  it('[W-01] Ist-Soll: Vergleich „ganzes Jahr“ und Geschäftsjahr gehen als Parameter an den Server', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=istSoll');
    await screen.findAllByTestId('istsoll-monat');
    expect(istSollAnfragen(protokoll)[0]?.parameter.get('ebene')).toBe('gesamt');
    await user.click(screen.getByRole('radio', { name: de.bestellungen.vergleich.ganzesJahr }));
    await waitFor(() => expect(istSollAnfragen(protokoll).at(-1)?.parameter.get('vergleich')).toBe('ganzes_jahr'));
    const gjFeld = screen.getByLabelText(de.auswertung.geschaeftsjahr);
    const vorjahr = String(Number((gjFeld as HTMLSelectElement).value) - 1);
    await user.selectOptions(gjFeld, vorjahr);
    await waitFor(() => expect(istSollAnfragen(protokoll).at(-1)?.parameter.get('gj')).toBe(vorjahr));
  });

  it('[W-01] Ebene Verkäufer ohne Auswahl: Vergleichstabelle je Verkäufer; mit Auswahl benutzer_id statt ebene', async () => {
    const protokoll: TestAnfrage[] = [];
    const zeilen = [
      { benutzer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' }, summe: { ...istSoll().summe, ist: 70000, auftragseingang: 70000 } },
      { benutzer: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' }, summe: { ...istSoll().summe, ist: 65000, auftragseingang: 65000 } },
    ];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen(protokoll, (a) => {
        if (a.pfad !== '/auswertungen/ist-soll') return undefined;
        if (a.parameter.get('ebene') === 'verkaeufer') return [200, istSoll({ ebene: 'verkaeufer', monate: null, zeilen })];
        if (a.parameter.get('benutzer_id') === '2') return [200, istSoll({ ebene: 'verkaeufer', benutzer: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' } })];
        return undefined;
      }),
    });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=istSoll');
    await screen.findAllByTestId('istsoll-monat');
    await user.click(screen.getByRole('radio', { name: de.auswertung.ebene.verkaeufer }));
    const einheiten = await screen.findAllByTestId('istsoll-einheit');
    expect(einheiten).toHaveLength(2);
    expect(einheiten[0]).toHaveTextContent('Test Verkauf (TV)');
    expect(einheiten[0]).toHaveTextContent(euro(70000));
    expect(screen.queryByTestId('istsoll-monat')).not.toBeInTheDocument();
    const auswahl = screen.getByRole('combobox', { name: de.auswertung.ebene.verkaeufer });
    await waitFor(() => expect(within(auswahl).getByRole('option', { name: 'Anna Beispiel (AB)' })).toBeInTheDocument());
    await user.selectOptions(auswahl, '2');
    expect(await screen.findByText('Für: Anna Beispiel (AB)')).toBeInTheDocument();
    const letzte = istSollAnfragen(protokoll).at(-1);
    expect(letzte?.parameter.get('benutzer_id')).toBe('2');
    expect(letzte?.parameter.has('ebene')).toBe(false);
  });

  it('[W-01] Ebene Team: Auswahl aus GET /teams, team_id geht an den Server', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/auswertungen?reiter=istSoll');
    await screen.findAllByTestId('istsoll-monat');
    await user.click(screen.getByRole('radio', { name: de.auswertung.ebene.team }));
    const auswahl = screen.getByRole('combobox', { name: de.auswertung.ebene.team });
    await waitFor(() => expect(within(auswahl).getByRole('option', { name: 'Team Süd' })).toBeInTheDocument());
    await waitFor(() => expect(istSollAnfragen(protokoll).at(-1)?.parameter.get('ebene')).toBe('team'));
    await user.selectOptions(auswahl, '5');
    await waitFor(() => expect(istSollAnfragen(protokoll).at(-1)?.parameter.get('team_id')).toBe('5'));
  });

  it('[W-01] [R-02] nur auswertung.eigene: keine Ebenen-Wahl, Anfrage ohne ebene/team_id/benutzer_id, Hinweis „nur eigene Zahlen“', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, (a) =>
        a.pfad === '/auswertungen/ist-soll' ? [200, istSoll({ nur_eigene: true, nur_sichtbare_firmen: true, ebene: 'verkaeufer', benutzer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' } })] : undefined,
      ),
    });
    appRendern('/auswertungen?reiter=istSoll');
    await screen.findAllByTestId('istsoll-monat');
    expect(screen.queryByRole('radio', { name: de.auswertung.ebene.gesamt })).not.toBeInTheDocument();
    expect(screen.queryByRole('radio', { name: de.auswertung.ebene.team })).not.toBeInTheDocument();
    for (const a of istSollAnfragen(protokoll)) {
      expect(a.parameter.has('ebene')).toBe(false);
      expect(a.parameter.has('team_id')).toBe(false);
      expect(a.parameter.has('benutzer_id')).toBe(false);
    }
    expect(screen.getByTestId('hinweis-nur-eigene')).toHaveTextContent(de.auswertung.nurEigene);
    expect(screen.getByTestId('hinweis-nur-sichtbare')).toHaveTextContent(de.auswertung.nurSichtbareFirmen);
  });

  it('[W-01] [R-02] 403 keine_berechtigung erscheint als neutraler Hinweis mit dem fehlenden Recht, nicht als Fehler', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], (a) =>
        a.pfad === '/auswertungen/ist-soll' ? [403, { code: 'keine_berechtigung', meldung: 'x', details: { recht: 'auswertung.alle' } }] : undefined,
      ),
    });
    appRendern('/auswertungen?reiter=istSoll');
    const hinweis = await screen.findByTestId('hinweis-kein-zugriff');
    expect(hinweis).toHaveTextContent('auswertung.alle');
    expect(within(screen.getByTestId('reiter-ist-soll')).queryByRole('alert')).not.toBeInTheDocument();
  });

  it('[W-01] [T-01] am Handy: Monate als Karten statt Tabelle', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    appRendern('/auswertungen?reiter=istSoll');
    const karten = await screen.findAllByTestId('istsoll-monat');
    expect(karten).toHaveLength(12);
    expect(screen.getByTestId('auswertung-karten')).toBeInTheDocument();
    expect(screen.queryByTestId('auswertung-tabelle')).not.toBeInTheDocument();
    expect(karten[0]?.tagName).not.toBe('TR');
  });
});

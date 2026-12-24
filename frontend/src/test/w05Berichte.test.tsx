// [W-05] [R-02] [T-01] [T-03] Monatsberichte: Liste, Erstellen, Detail mit KI-Hinweisen, Versand (Vertrag Block W, W8; §15.8).
// Gemockte API, synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Bericht } from '../api/auswertungen';
import { abgeschlosseneMonate } from '../seiten/berichte/Berichte';
import { bericht, berichtKurz, euroText } from './auswertungdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, testBenutzer, type TestAnfrage } from './hilfen';

const fehler = (status: number, code: string): [number, unknown] => [status, { code, meldung: 'x', details: null }];

function adapter(testmodus: boolean) {
  return {
    adapter: ['ki', 'mailversand'].map((dienst) => ({ dienst, bezeichnung: dienst, adapter: testmodus ? 'test' : 'echt', testmodus, bereit: true, kennungen: 'W-05' })),
  };
}

function routen(protokoll: TestAnfrage[], antwort: (a: TestAnfrage) => [number, unknown] | undefined = () => undefined, testmodus = true) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const sonder = antwort(a);
    if (sonder) return sonder;
    if (a.pfad === '/system/adapter') return [200, adapter(testmodus)];
    if (a.pfad === '/berichte' && a.methode === 'GET')
      return [200, { eintraege: [berichtKurz(), berichtKurz({ id: 3, monat: '2026-10', versendet_am: null, ki_status: 'fehler', erstellt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' } })], gesamt: 2, seite: 1, pro_seite: 24 }];
    if (a.pfad === '/berichte/4' && a.methode === 'GET') return [200, bericht()];
    return undefined;
  };
}

const posts = (p: TestAnfrage[]) => p.filter((a) => a.methode === 'POST');
const berichtAnfragen = (p: TestAnfrage[]) => p.filter((a) => a.pfad.startsWith('/berichte'));

function detail(b: Bericht, protokoll: TestAnfrage[] = [], testmodus = true) {
  apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll, (a) => (a.pfad === '/berichte/4' && a.methode === 'GET' ? [200, b] : undefined), testmodus) });
  appRendern('/berichte/4');
}

describe('w05: Liste und Erstellen', () => {
  it('[W-05] Liste: Monat mit Link, automatisch oder von Person erstellt, Versandstand, KI-Status', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    appRendern('/berichte');
    const zeilen = await screen.findAllByTestId('bericht-zeile');
    expect(zeilen).toHaveLength(2);
    expect(screen.getByRole('link', { name: 'November 2026' })).toHaveAttribute('href', '/berichte/4');
    expect(zeilen[0]).toHaveTextContent(de.berichte.automatisch);
    expect(zeilen[0]).toHaveTextContent('2 versendet · 2 ausgelassen · 1 Fehler');
    expect(zeilen[1]).toHaveTextContent('Test Verkauf');
    expect(zeilen[1]).toHaveTextContent(de.berichte.nichtVersendet);
    expect(zeilen[1]).toHaveTextContent(de.berichte.ki.fehler);
  });

  it.each([
    ['auswertung.alle', RECHTE_GF.filter((r) => r !== 'auswertung.alle')],
    ['firma.lesen_alle', RECHTE_GF.filter((r) => r !== 'firma.lesen_alle')],
  ])('[W-05] [R-02] bericht.empfangen ohne %s: Hinweis statt Liste und Bericht, keine Anfrage, kein Erstellen', async (recht, rechte) => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(rechte), routen: routen(protokoll) });
    const { unmount } = appRendern('/berichte');
    expect(await screen.findByTestId('hinweis-kein-zugriff')).toHaveTextContent(recht);
    expect(screen.queryByRole('button', { name: de.berichte.erstellen.knopf })).not.toBeInTheDocument();
    unmount();
    appRendern('/berichte/4');
    expect(await screen.findByTestId('hinweis-kein-zugriff')).toHaveTextContent(recht);
    expect(screen.queryByRole('button', { name: de.berichte.versenden.knopf })).not.toBeInTheDocument();
    expect(berichtAnfragen(protokoll)).toHaveLength(0);
  });

  it('[W-05] [R-01] ohne bericht.empfangen: weder Navigation noch Seite, auch mit auswertung.alle und firma.lesen_alle', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF.filter((r) => r !== 'bericht.empfangen')), routen: routen(protokoll) });
    appRendern('/berichte/4');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
    expect(within(screen.getByTestId('seitenleiste')).queryByRole('link', { name: de.ansichten.berichte.titel })).not.toBeInTheDocument();
    expect(berichtAnfragen(protokoll)).toHaveLength(0);
  });

  it('[W-05] [R-02] 403 vom Server (Recht inzwischen entzogen) erscheint als neutraler Hinweis', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen([], (a) => (a.pfad === '/berichte' ? [403, { code: 'keine_berechtigung', meldung: 'x', details: { recht: 'firma.lesen_alle' } }] : undefined)),
    });
    appRendern('/berichte');
    expect(await screen.findByTestId('hinweis-kein-zugriff')).toHaveTextContent('firma.lesen_alle');
  });

  it('[W-05] abgeschlossene Monate: Vormonat zuerst, auch am Monatsletzten und über den Jahreswechsel', () => {
    expect(abgeschlosseneMonate(new Date(2027, 2, 31), 4)).toEqual(['2027-02', '2027-01', '2026-12', '2026-11']);
  });

  it('[W-05] Erstellen: Vormonat vorbelegt, Versand nur nach bewusster Wahl; danach öffnet sich der Bericht', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll, (a) => (a.pfad === '/berichte/monatsbericht' ? [201, bericht()] : undefined)) });
    const user = userEvent.setup();
    appRendern('/berichte');
    await user.click(await screen.findByRole('button', { name: de.berichte.erstellen.knopf }));
    const dialog = within(await screen.findByTestId('bericht-erstellen'));
    const vormonat = abgeschlosseneMonate(new Date())[0];
    expect(dialog.getByLabelText(de.berichte.erstellen.monat)).toHaveValue(vormonat);
    expect(dialog.getByRole('checkbox')).not.toBeChecked();
    await user.click(dialog.getByRole('button', { name: de.berichte.erstellen.nur }));
    expect(await screen.findByRole('heading', { level: 1, name: 'Monatsbericht November 2026' })).toBeInTheDocument();
    expect(posts(protokoll).map((a) => a.body)).toEqual([{ monat: vormonat, neu_berechnen: false, versenden: false }]);
  });

  it('[W-05] [T-03] 409 bericht_vorhanden bietet „Neu berechnen“ an; bericht_versendet erklärt, warum es nicht geht; Testmodus des Versands ist gekennzeichnet', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen(protokoll, (a) =>
        a.pfad === '/berichte/monatsbericht' ? fehler(409, (a.body as { neu_berechnen: boolean }).neu_berechnen ? 'bericht_versendet' : 'bericht_vorhanden') : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/berichte');
    await user.click(await screen.findByRole('button', { name: de.berichte.erstellen.knopf }));
    const dialog = within(await screen.findByTestId('bericht-erstellen'));
    expect(dialog.queryByTestId('mail-testmodus')).not.toBeInTheDocument();
    await user.click(dialog.getByRole('checkbox'));
    expect(await dialog.findByTestId('mail-testmodus')).toBeInTheDocument();
    await user.click(dialog.getByRole('button', { name: de.berichte.erstellen.mitVersand }));
    expect(await dialog.findByText(de.fehler.api.bericht_vorhanden)).toBeInTheDocument();
    // Der Haken gilt weiter, also muss der Knopf den Versand nennen; ohne Haken nicht.
    await user.click(dialog.getByRole('checkbox'));
    expect(dialog.getByRole('button', { name: de.berichte.erstellen.neuBerechnen })).toBeInTheDocument();
    await user.click(dialog.getByRole('checkbox'));
    await user.click(dialog.getByRole('button', { name: de.berichte.erstellen.neuBerechnenMitVersand }));
    expect(await dialog.findByText(de.fehler.api.bericht_versendet)).toBeInTheDocument();
    expect(dialog.queryByRole('button', { name: /^Neu berechnen/ })).not.toBeInTheDocument();
    const monat = abgeschlosseneMonate(new Date())[0];
    expect(posts(protokoll).map((a) => a.body)).toEqual([
      { monat, neu_berechnen: false, versenden: true },
      { monat, neu_berechnen: true, versenden: true },
    ]);
  });
});

describe('w05: Bericht', () => {
  it('[W-05] zeigt Kennzahlen, Kunden, Konzerne, Forecast, Ampel, Lead-Quellen und Verlust', async () => {
    detail(bericht());
    expect(await screen.findByRole('heading', { level: 1, name: 'Monatsbericht November 2026' })).toBeInTheDocument();
    expect(screen.getByTestId('bericht-monat-wert')).toHaveTextContent(euroText(24000));
    expect(screen.getByTestId('bericht-monat')).toHaveTextContent('96 %');
    expect(screen.getByTestId('bericht-gj-wert')).toHaveTextContent(euroText(135000));
    const umsatz = within(screen.getByTestId('bericht-umsatz'));
    expect(umsatz.getByRole('link', { name: 'Muster Licht GmbH' })).toHaveAttribute('href', '/firmen/7');
    expect(umsatz.getByRole('link', { name: 'Muster Holding' })).toHaveAttribute('href', '/konzerne/3');
    expect(umsatz.getAllByText(de.auswertung.spalten.margeBestellung).length).toBeGreaterThan(0);
    expect(screen.getAllByTestId('forecast-zeile')).toHaveLength(3);
    expect(screen.getByTestId('ampel')).toHaveAttribute('data-rot', 'true');
    expect(screen.getAllByTestId('leadquelle-zeile')).toHaveLength(3);
    expect(screen.getAllByTestId('verlustgrund-zeile')).toHaveLength(2);
    expect(screen.getByTestId('bericht-kopf')).toHaveTextContent('Automatisch erstellt');
  });

  it('[W-05] Ist-Basis kommt aus dem Bericht (Rechnung): Umsatz laut Rechnungen ist hervorgehoben', async () => {
    const b = bericht({ ist_basis: 'rechnung' });
    b.inhalt.ist_basis = 'rechnung';
    detail(b);
    expect(await screen.findByTestId('ist-basis')).toHaveTextContent('Ist-Basis: Umsatz laut Rechnungen');
    const kopf = screen.getByTestId('bericht-umsatz').querySelector('th[data-spalte="umsatz_rechnung"]');
    expect(kopf).toHaveTextContent(de.auswertung.istBasisKurz);
    expect(screen.getAllByTestId('istsoll-einheit')[0]).toHaveTextContent(euroText(67500));
  });

  it('[W-05] [R-02] ohne EK-Schlüssel: keine EK- und Margenspalten, kein Fehler; Planmargen im Forecast bleiben', async () => {
    detail(bericht({}, false));
    const umsatz = within(await screen.findByTestId('bericht-umsatz'));
    for (const text of [de.auswertung.spalten.ekBestellung, de.auswertung.spalten.margeBestellung, de.auswertung.spalten.margeRechnung, de.auswertung.spalten.ohneEk]) {
      expect(umsatz.queryByText(text)).not.toBeInTheDocument();
    }
    expect(within(screen.getByTestId('bericht-pipeline')).getAllByText(de.auswertung.spalten.erwarteteMarge).length).toBeGreaterThan(0);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('[W-05] fehlende Teile des Inhalts werden ausgelassen, die Seite bleibt lesbar', async () => {
    const b = bericht({ empfaenger: [] });
    detail({ ...b, inhalt: { version: 1, monat: '2026-11', gj: 2026, stichtag: '2026-11-30', ist_basis: 'auftragseingang' } });
    expect(await screen.findByText(de.berichte.empfaenger.leer)).toBeInTheDocument();
    for (const id of ['bericht-ist-soll', 'bericht-umsatz', 'bericht-pipeline', 'bericht-leads', 'bericht-verlust']) {
      expect(screen.queryByTestId(id)).not.toBeInTheDocument();
    }
  });

  it('[W-05] [T-03] im Testmodus erstellt: Kennzeichnung bleibt, auch wenn der KI-Dienst heute echt läuft', async () => {
    const protokoll: TestAnfrage[] = [];
    detail(bericht({ ki_adapter: 'test' }), protokoll, false);
    expect(await screen.findAllByTestId('ki-hinweis')).toHaveLength(2);
    expect(screen.getByTestId('ki-testmodus')).toHaveTextContent('wurde im Testmodus erstellt');
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/system/adapter')).toBe(true));
    expect(screen.getByTestId('ki-testmodus')).toBeInTheDocument();
  });

  it.each([
    ['ollama', 'ollama'],
    ['null', null],
    ['fehlend', undefined as unknown as null],
  ])('[W-05] [T-03] ki_adapter %s: keine Kennzeichnung und kein Fehler, auch wenn der KI-Dienst heute im Testmodus läuft', async (_name, ki_adapter) => {
    detail(bericht({ ki_adapter }), [], true);
    expect(await screen.findAllByTestId('ki-hinweis')).toHaveLength(2);
    // Der heutige Adapter-Status ist da, sobald das Band oben den Testmodus meldet.
    expect(await screen.findByTestId('testmodus-band')).toBeInTheDocument();
    expect(screen.queryByTestId('ki-testmodus')).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('[W-05] [T-03] Liste: Spalte KI nennt „Testmodus“ nur bei ki_adapter test, auch neben „nicht verfügbar“', async () => {
    const eintraege = [
      berichtKurz({ ki_adapter: 'test' }),
      berichtKurz({ id: 3, monat: '2026-10', ki_adapter: 'test', ki_status: 'fehler' }),
      berichtKurz({ id: 2, monat: '2026-09', ki_adapter: 'ollama' }),
      berichtKurz({ id: 1, monat: '2026-08', ki_adapter: null, ki_status: 'aus' }),
      berichtKurz({ id: 5, monat: '2026-07', ki_adapter: undefined as unknown as null }),
    ];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([], (a) => (a.pfad === '/berichte' ? [200, { eintraege, gesamt: 5, seite: 1, pro_seite: 24 }] : undefined)) });
    appRendern('/berichte');
    const zeilen = await screen.findAllByTestId('bericht-zeile');
    expect(zeilen.map((z) => within(z).queryByTestId('ki-testmodus-kurz')?.textContent ?? null)).toEqual([de.testmodus.kurz, de.testmodus.kurz, null, null, null]);
    expect(zeilen[1]).toHaveTextContent(de.berichte.ki.fehler);
  });

  it.each([
    ['ok', de.berichte.ki.keine],
    ['fehler', de.berichte.ki.fehlerText],
    ['aus', de.berichte.ki.ausText],
  ] as const)('[W-05] KI-Status %s ohne Hinweise: eigener Text, Zahlen bleiben sichtbar', async (ki_status, text) => {
    detail(bericht({ ki_status, ki_hinweise: [] }));
    expect(await screen.findByText(text)).toBeInTheDocument();
    expect(screen.queryByTestId('ki-hinweis')).not.toBeInTheDocument();
    expect(screen.getByTestId('bericht-monat-wert')).toHaveTextContent(euroText(24000));
  });

  it('[W-05] [R-02] Empfänger mit Status und verständlichem Grund (fehlendes Recht, keine E-Mail, Fehlertext)', async () => {
    detail(bericht());
    const zeilen = await screen.findAllByTestId('empfaenger-zeile');
    expect(zeilen[0]).toHaveTextContent(de.berichte.empfaenger.versendet);
    expect(zeilen[1]).toHaveTextContent('Recht „firma.lesen_alle“ fehlt');
    expect(zeilen[2]).toHaveTextContent(de.berichte.empfaenger.keineEmail);
    expect(zeilen[3]).toHaveTextContent('Postfach nicht erreichbar');
  });

  it('[W-05] Versenden erst nach Rückfrage; danach Ergebnis und neu geladener Bericht', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen(protokoll, (a) => (a.pfad === '/berichte/4/versenden' ? [200, bericht({ anzahl_versendet: 3, anzahl_fehler: 0 })] : undefined)),
    });
    const user = userEvent.setup();
    appRendern('/berichte/4');
    await user.click(await screen.findByRole('button', { name: de.berichte.versenden.knopf }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(posts(protokoll)).toHaveLength(0);
    expect(dialog.getByText(/November 2026/)).toBeInTheDocument();
    expect(dialog.getByText(/Testmodus/)).toBeInTheDocument();
    const vorher = berichtAnfragen(protokoll).filter((a) => a.methode === 'GET').length;
    await user.click(dialog.getByRole('button', { name: de.berichte.versenden.knopf }));
    expect(await screen.findByTestId('versand-ergebnis')).toHaveTextContent('Stand insgesamt: 3 versendet, 2 ausgelassen, 0 Fehler');
    expect(posts(protokoll).map((a) => a.pfad)).toEqual(['/berichte/4/versenden']);
    await waitFor(() => expect(berichtAnfragen(protokoll).filter((a) => a.methode === 'GET').length).toBe(vorher + 1));
  });

  it('[W-05] „Neu berechnen“ nur, solange niemand den Bericht bekommen hat; ohne Versand', async () => {
    const protokoll: TestAnfrage[] = [];
    const offen = bericht({ versendet_am: null, anzahl_versendet: 0, empfaenger: [] });
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen(protokoll, (a) => (a.pfad === '/berichte/4' || a.pfad === '/berichte/monatsbericht' ? [200, offen] : undefined)),
    });
    const user = userEvent.setup();
    const { unmount } = appRendern('/berichte/4');
    await user.click(await screen.findByRole('button', { name: de.berichte.erstellen.neuBerechnen }));
    await waitFor(() => expect(posts(protokoll).map((a) => a.body)).toEqual([{ monat: '2026-11', neu_berechnen: true, versenden: false }]));
    unmount();
    detail(bericht());
    await screen.findByRole('button', { name: de.berichte.versenden.knopf });
    expect(screen.queryByRole('button', { name: de.berichte.erstellen.neuBerechnen })).not.toBeInTheDocument();
  });

  it('[W-05] unbekannter Bericht: verständliche Meldung', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([], (a) => (a.pfad === '/berichte/4' ? fehler(404, 'nicht_gefunden') : undefined)) });
    appRendern('/berichte/4');
    expect(await screen.findByRole('alert')).toHaveTextContent(de.fehler.api.nicht_gefunden);
  });

  it('[W-05] [T-01] am Handy: Liste und Bericht als Karten statt Tabellen', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    const { unmount } = appRendern('/berichte');
    expect((await screen.findAllByTestId('bericht-zeile'))[0]?.tagName).not.toBe('TR');
    unmount();
    appRendern('/berichte/4');
    expect((await screen.findAllByTestId('empfaenger-zeile'))[0]?.tagName).not.toBe('TR');
    expect(screen.queryByTestId('auswertung-tabelle')).not.toBeInTheDocument();
  });
});

// [P-09] Pipeline-Ampel je Verkäufer und [P-08] [P-09] Einstellungen (gegen API-Vertrag Block P, Scheibe B, gemockt).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Einstellung, PipelineAmpel } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const AMPEL: PipelineAmpel = {
  schwelle_rot: 3,
  verkaeufer: [
    { benutzer: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' }, anzahl_pipeline: 4, volumen_pipeline: 380000, volumen_pipeline_gewichtet: 152000, anzahl_offen: 6, volumen: 520000, volumen_gewichtet: 292000, anzahl_ueberfaellig: 3, rot: true },
    { benutzer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' }, anzahl_pipeline: 2, volumen_pipeline: 50000, volumen_pipeline_gewichtet: 20000, anzahl_offen: 2, volumen: 50000, volumen_gewichtet: 20000, anzahl_ueberfaellig: 1, rot: false },
  ],
};

function einstellung(schluessel: string, wert: unknown, extra: Partial<Einstellung> = {}): Einstellung {
  return { schluessel, wert, beschreibung: null, kennungen: 'P-09', geaendert_am: '2026-12-01T09:00:00Z', geaendert_von: null, startwert_unbestaetigt: false, typ: 'ganzzahl', min: 0, max: null, ...extra };
}

const EINSTELLUNGEN = [
  einstellung('ampel_rot_ab_ueberfaellig', 3, { startwert_unbestaetigt: true, min: 1 }),
  einstellung('wiedervorlage_warnung_tage', 3, { kennungen: 'P-08', geaendert_von: { id: 9, kuerzel: 'GF', name: 'Gerda Führung' } }),
  einstellung('ki_bewertung_nachts', true, { kennungen: 'P-19', startwert_unbestaetigt: true, typ: 'bool', min: null }),
  einstellung('co2_faktor_g_kwh_standard', null, { kennungen: 'P-16', typ: 'dezimal' }),
];

function routen(protokoll: TestAnfrage[], o: { patch?: [number, unknown]; liste?: Einstellung[] } = {}) {
  const liste = o.liste ?? EINSTELLUNGEN;
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/auswertungen/pipeline-ampel') return [200, AMPEL];
    if (a.pfad === '/einstellungen' && a.methode === 'GET') return [200, liste];
    if (a.pfad.startsWith('/einstellungen/') && a.methode === 'PATCH') {
      if (o.patch) return o.patch;
      const schluessel = a.pfad.split('/')[2] ?? '';
      const wert = (a.body as { wert: unknown }).wert;
      const alt = liste.find((e) => e.schluessel === schluessel);
      return [200, einstellung(schluessel, wert, { typ: alt?.typ, min: alt?.min ?? null, max: alt?.max ?? null, geaendert_am: '2026-12-22T10:00:00Z', geaendert_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' } })];
    }
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);
const euro = (n: number) => new Intl.NumberFormat('de', { style: 'currency', currency: 'EUR', maximumFractionDigits: 2 }).format(n).replace(/\s/g, ' ');

describe('p09: Pipeline-Ampel', () => {
  it('p09: je Verkäufer Anzahl, Volumen und gewichtetes Volumen der Pipeline, Auftrag/Lieferung darunter, überfällige, rot ab Schwelle', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen([]) });
    appRendern('/auswertungen');
    const karten = await screen.findAllByTestId('ampel');
    expect(karten).toHaveLength(2);
    expect(karten[0]).toHaveAttribute('data-rot', 'true');
    expect(karten[1]).toHaveAttribute('data-rot', 'false');
    const erste = within(karten[0] as HTMLElement);
    const pipeline = within(erste.getByTestId('ampel-pipeline'));
    expect(pipeline.getByText('4')).toBeInTheDocument();
    expect(pipeline.getByText(euro(380000))).toBeInTheDocument();
    expect(pipeline.getByText(euro(152000))).toBeInTheDocument();
    const auftrag = within(erste.getByTestId('ampel-auftrag'));
    expect(auftrag.getByText('2')).toBeInTheDocument();
    expect(auftrag.getAllByText(euro(140000))).toHaveLength(2);
    expect(erste.getByTestId('ampel-ueberfaellig')).toHaveTextContent('3');
    expect(screen.getByText('Rot ab 3 überfälligen Wiedervorlagen.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: de.ampel.schwelleAendern })).toHaveAttribute('href', '/verwaltung/einstellungen');
  });

  it('p09: mit auswertung.eigene wird die Ampel geladen (Server liefert nur die eigene Zeile), ohne Link zu den Einstellungen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/auswertungen');
    await screen.findAllByTestId('ampel');
    expect(anfragen(protokoll, 'GET', '/auswertungen/pipeline-ampel')).toHaveLength(1);
    expect(screen.queryByRole('link', { name: de.ampel.schwelleAendern })).not.toBeInTheDocument();
  });

  it('p09 r01: ohne auswertung.* ist „Auswertungen“ gesperrt (Block R, R4): kein Abruf, Hinweis „Keine Berechtigung“, kein Menüpunkt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: routen(protokoll) });
    appRendern('/auswertungen');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
    expect(anfragen(protokoll, 'GET', '/auswertungen/pipeline-ampel')).toHaveLength(0);
    const leiste = within(screen.getByTestId('seitenleiste'));
    expect(leiste.queryByRole('link', { name: de.ansichten.auswertungen.titel })).not.toBeInTheDocument();
    expect(leiste.getByRole('link', { name: de.ansichten.referenzliste.titel })).toBeInTheDocument();
  });
});

describe('p08 p09: Einstellungen', () => {
  it('p08 p09: unbestätigte Startwerte sind markiert; Bestätigen speichert den unveränderten Wert', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/einstellungen');
    const zeilen = await screen.findAllByTestId('einstellung');
    expect(zeilen).toHaveLength(4);
    expect(within(zeilen[0] as HTMLElement).getByText(de.einstellungen.startwertUnbestaetigt)).toBeInTheDocument();
    expect(within(zeilen[1] as HTMLElement).queryByText(de.einstellungen.startwertUnbestaetigt)).not.toBeInTheDocument();
    expect(screen.getByText('2 Startwerte sind noch nicht bestätigt.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: `Startwert von ${de.einstellungen.namen.ampel_rot_ab_ueberfaellig} bestätigen` }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/einstellungen/ampel_rot_ab_ueberfaellig')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/einstellungen/ampel_rot_ab_ueberfaellig')[0]?.body).toEqual({ wert: 3 });
    await waitFor(() => expect(screen.getByText('1 Startwerte sind noch nicht bestätigt.')).toBeInTheDocument());
  });

  it('p09: Ampelgrenze ändern; ungültige Eingabe wird vor dem Senden gemeldet; leer = nicht festgelegt (null)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/einstellungen');
    const zeile = within((await screen.findAllByTestId('einstellung'))[0] as HTMLElement);
    const feld = zeile.getByLabelText(de.einstellungen.wert);
    await user.clear(feld);
    await user.type(feld, '0');
    await user.click(zeile.getByRole('button', { name: `${de.einstellungen.namen.ampel_rot_ab_ueberfaellig} speichern` }));
    expect(await zeile.findByText(de.einstellungen.ungueltig.bereich)).toBeInTheDocument();
    await user.clear(feld);
    await user.type(feld, '2,5');
    await user.click(zeile.getByRole('button', { name: `${de.einstellungen.namen.ampel_rot_ab_ueberfaellig} speichern` }));
    expect(await zeile.findByText(de.einstellungen.ungueltig.ganz)).toBeInTheDocument();
    expect(anfragen(protokoll, 'PATCH', '/einstellungen/ampel_rot_ab_ueberfaellig')).toHaveLength(0);
    await user.clear(feld);
    await user.type(feld, '4');
    await user.click(zeile.getByRole('button', { name: `${de.einstellungen.namen.ampel_rot_ab_ueberfaellig} speichern` }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/einstellungen/ampel_rot_ab_ueberfaellig')[0]?.body).toEqual({ wert: 4 }));

    const co2 = within((await screen.findAllByTestId('einstellung'))[3] as HTMLElement);
    await user.click(co2.getByRole('button', { name: `${de.einstellungen.namen.co2_faktor_g_kwh_standard} speichern` }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/einstellungen/co2_faktor_g_kwh_standard')[0]?.body).toEqual({ wert: null }));
  });

  it('p08 p09: Eingabeart und Grenzen kommen aus typ/min/max von GET /einstellungen (auch für neue Schlüssel)', async () => {
    const protokoll: TestAnfrage[] = [];
    const liste = [
      einstellung('beispiel_quote', 5, { typ: 'dezimal', min: 0, max: 10, kennungen: null }),
      einstellung('beispiel_text', 'alt', { typ: 'text', min: null, max: null, kennungen: null }),
      einstellung('beispiel_schalter', false, { typ: 'bool', min: null, max: null, kennungen: null }),
    ];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll, { liste }) });
    const user = userEvent.setup();
    appRendern('/verwaltung/einstellungen');
    const zeilen = await screen.findAllByTestId('einstellung');
    const quote = within(zeilen[0] as HTMLElement);
    expect(quote.getByText(de.einstellungen.bereichVonBis.replace('{{min}}', '0').replace('{{max}}', '10'))).toBeInTheDocument();
    const feld = quote.getByLabelText(de.einstellungen.wert);
    await user.clear(feld);
    await user.type(feld, '10,5');
    await user.click(quote.getByRole('button', { name: 'beispiel_quote speichern' }));
    expect(await quote.findByText(de.einstellungen.ungueltig.bereich)).toBeInTheDocument();
    await user.clear(feld);
    await user.type(feld, '2,5');
    await user.click(quote.getByRole('button', { name: 'beispiel_quote speichern' }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/einstellungen/beispiel_quote')[0]?.body).toEqual({ wert: 2.5 }));

    const text = within(zeilen[1] as HTMLElement);
    const textfeld = text.getByLabelText(de.einstellungen.wert);
    await user.clear(textfeld);
    await user.type(textfeld, 'neu');
    await user.click(text.getByRole('button', { name: 'beispiel_text speichern' }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/einstellungen/beispiel_text')[0]?.body).toEqual({ wert: 'neu' }));

    const schalter = within(zeilen[2] as HTMLElement);
    await user.selectOptions(schalter.getByLabelText(de.einstellungen.wert), 'true');
    await user.click(schalter.getByRole('button', { name: 'beispiel_schalter speichern' }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/einstellungen/beispiel_schalter')[0]?.body).toEqual({ wert: true }));
  });

  it('p17 p18: Liste ganzer Zahlen (foerderung_erinnerung_tage) anzeigen und bearbeiten; garantie_erinnerung_tage als ganze Zahl', async () => {
    const protokoll: TestAnfrage[] = [];
    const liste = [
      einstellung('foerderung_erinnerung_tage', [7, 2], { typ: 'liste_ganzzahl', min: 0, max: 365, kennungen: 'P-17' }),
      einstellung('garantie_erinnerung_tage', 30, { typ: 'ganzzahl', min: 0, max: null, kennungen: 'P-18' }),
    ];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll, { liste }) });
    const user = userEvent.setup();
    appRendern('/verwaltung/einstellungen');
    const zeilen = await screen.findAllByTestId('einstellung');
    const foerder = within(zeilen[0] as HTMLElement);
    expect(foerder.getByText(de.einstellungen.namen.foerderung_erinnerung_tage)).toBeInTheDocument();
    const feld = foerder.getByLabelText(de.einstellungen.wert);
    expect(feld).toHaveValue('7, 2');
    const speichern = foerder.getByRole('button', { name: `${de.einstellungen.namen.foerderung_erinnerung_tage} speichern` });
    await user.clear(feld);
    await user.click(speichern);
    expect(await foerder.findByText(de.einstellungen.ungueltig.listeLeer)).toBeInTheDocument();
    await user.type(feld, '7, 7');
    await user.click(speichern);
    expect(await foerder.findByText(de.einstellungen.ungueltig.listeDoppelt)).toBeInTheDocument();
    await user.clear(feld);
    await user.type(feld, '3, 400');
    await user.click(speichern);
    expect(await foerder.findByText(de.einstellungen.ungueltig.bereich)).toBeInTheDocument();
    await user.clear(feld);
    await user.type(feld, '3, x');
    await user.click(speichern);
    expect(await foerder.findByText(de.einstellungen.ungueltig.liste)).toBeInTheDocument();
    expect(anfragen(protokoll, 'PATCH', '/einstellungen/foerderung_erinnerung_tage')).toHaveLength(0);
    await user.clear(feld);
    await user.type(feld, '3, 14');
    await user.click(speichern);
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/einstellungen/foerderung_erinnerung_tage')[0]?.body).toEqual({ wert: [14, 3] }));
    await waitFor(() => expect(within(screen.getAllByTestId('einstellung')[0] as HTMLElement).getByLabelText(de.einstellungen.wert)).toHaveValue('14, 3'));

    const garantie = within(zeilen[1] as HTMLElement);
    expect(garantie.getByText(de.einstellungen.namen.garantie_erinnerung_tage)).toBeInTheDocument();
    expect(garantie.getByLabelText(de.einstellungen.wert)).toHaveValue('30');
  });

  it('p09: 422 validierung vom Server erscheint am Feld', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen([], { patch: [422, { code: 'validierung', meldung: 'x', details: { feld: 'wert', schluessel: 'wiedervorlage_warnung_tage' } }] }),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/einstellungen');
    const zeile = within((await screen.findAllByTestId('einstellung'))[1] as HTMLElement);
    await user.click(zeile.getByRole('button', { name: `${de.einstellungen.namen.wiedervorlage_warnung_tage} speichern` }));
    expect(await zeile.findByText(de.einstellungen.ungueltig.bereich)).toBeInTheDocument();
  });

  it('p08 p09 r01: ohne einstellungen.verwalten kein Zugang und kein Menüpunkt', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/verwaltung/einstellungen');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
    expect(within(screen.getByTestId('seitenleiste')).queryByRole('link', { name: de.ansichten.einstellungen.titel })).not.toBeInTheDocument();
  });

  it('p08 p09 r01: mit einstellungen.verwalten erscheint „Verwaltung“ mit der Kachel Einstellungen (§14.5)', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['einstellungen.verwalten']), routen: routen([]) });
    appRendern('/');
    const leiste = within(await screen.findByTestId('seitenleiste'));
    expect(leiste.getByRole('link', { name: de.ansichten.verwaltung.titel })).toHaveAttribute('href', '/verwaltung');
    expect(leiste.queryByRole('link', { name: de.ansichten.einstellungen.titel })).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(leiste.getByRole('link', { name: de.ansichten.verwaltung.titel }));
    expect(await screen.findByTestId('kachel-einstellungen')).toHaveAttribute('href', '/verwaltung/einstellungen');
  });
});

describe('a08: Öffnungsverfolgung schaltbar', () => {
  it('[A-08] angebot_oeffnung_verfolgen mit Datenschutzhinweis; „Nein“ speichert false', async () => {
    const protokoll: TestAnfrage[] = [];
    const liste = [einstellung('angebot_oeffnung_verfolgen', true, { kennungen: 'A-08', typ: 'bool', min: null })];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll, { liste }) });
    const user = userEvent.setup();
    appRendern('/verwaltung/einstellungen');
    const zeile = within((await screen.findAllByTestId('einstellung'))[0] as HTMLElement);
    expect(zeile.getByText(de.einstellungen.namen.angebot_oeffnung_verfolgen)).toBeInTheDocument();
    expect(zeile.getByTestId('einstellung-hinweis')).toHaveTextContent(/Datenschutz/);
    expect(zeile.getByTestId('einstellung-hinweis')).toHaveTextContent(/keine IP-Adresse/);
    await user.selectOptions(zeile.getByLabelText(de.einstellungen.wert), 'false');
    await user.click(zeile.getByRole('button', { name: `${de.einstellungen.namen.angebot_oeffnung_verfolgen} speichern` }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/einstellungen/angebot_oeffnung_verfolgen')[0]?.body).toEqual({ wert: false }));
  });
});

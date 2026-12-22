// [B-01] [B-02] [R-02] Bestellung anlegen, bearbeiten, stornieren, Status; Hinweise der API (API-Vertrag Block B, gemockt).
// Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Bestellung } from '../api/typenBestellung';
import { KUNDE, ohneEk, PROJEKT_KURZ, testBestellung, testLieferung, testVergleich } from './bestelldaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite, testProjekt } from './projektdaten';
import { testFirma } from './testdaten';

const RECHTE_OHNE_EK = RECHTE_VERKAUF.filter((r) => r !== 'preise.ek_sehen');
const AUFTRAGGEBER = { id: 3, firma: KUNDE, rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' }, ansprechpartner: null, ist_rechnungsempfaenger: true, notiz: null };
const PROJEKT = testProjekt(7, PROJEKT_KURZ.name, { verantwortlich: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' }, beteiligte: [AUFTRAGGEBER] });
const PROJEKT_OHNE_KUNDE = testProjekt(8, 'Parkhaus Süd', { beteiligte: [] });

function routen(protokoll: TestAnfrage[], optionen: { bestellung?: Bestellung; mitEk?: boolean; antworten?: Record<string, [number, unknown]> } = {}) {
  const mitEk = optionen.mitEk ?? true;
  const aus = <T,>(w: T): T => (mitEk ? w : ohneEk(w));
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const schluessel = `${a.methode} ${a.pfad}`;
    if (optionen.antworten?.[schluessel]) return optionen.antworten[schluessel];
    if (a.pfad === '/bestellungen' && a.methode === 'GET') return [200, seite([])];
    if (a.pfad === '/bestellungen/vergleich') return [200, aus(testVergleich())];
    if (a.pfad === '/bestellungen' && a.methode === 'POST') return [201, aus(testBestellung(3, { hinweise: ['typ_kunde_ergaenzt', 'projekt_phase_pruefen'] }))];
    if (a.pfad === '/bestellungen/3' && a.methode === 'GET') return [200, aus(optionen.bestellung ?? testBestellung(3))];
    if (a.pfad === '/bestellungen/3' && a.methode === 'PATCH') return [200, aus({ ...(optionen.bestellung ?? testBestellung(3)), ...(a.body as object), geaendert_am: '2026-12-22T10:00:00Z' })];
    if (a.pfad === '/bestellungen/3/stornieren') return [200, aus(testBestellung(3, { status: 'storniert', lieferstatus: 'storniert', storno_grund: 'Fehleingabe', geaendert_am: '2026-12-22T10:00:00Z' }))];
    if (a.pfad === '/firmen' && a.methode === 'GET') return [200, seite([testFirma(5, KUNDE.name)])];
    if (a.pfad === '/lieferanten') return [200, [{ id: 9, name: 'Leuchten Beispiel AG', ort: 'Graz' }]];
    if (a.pfad === '/projekte' && a.methode === 'GET') return [200, seite([PROJEKT, PROJEKT_OHNE_KUNDE])];
    if (a.pfad === '/projekte/7') return [200, PROJEKT];
    if (a.pfad === '/projekte/8') return [200, PROJEKT_OHNE_KUNDE];
    if (a.pfad === '/dokumente') return [200, seite([])];
    if (a.pfad === '/einstellungen/garantie_monate_standard') return [200, { schluessel: 'garantie_monate_standard', wert: 24 }];
    return undefined;
  };
}

const posts = (p: TestAnfrage[], pfad: string, methode = 'POST') => p.filter((a) => a.methode === methode && a.pfad === pfad);
const waehlen = (name: string) => de.bestellungen.wahl.waehlen.replace('{{name}}', name);

async function dialogOeffnen(user: ReturnType<typeof userEvent.setup>) {
  appRendern('/bestellungen');
  await user.click(await screen.findByRole('button', { name: de.bestellungen.anlegen }));
  return within(await screen.findByRole('dialog'));
}

describe('b01: Bestellung anlegen', () => {
  it('b01 b02: Kunde, Lieferant (GET /lieferanten), Projekt mit Verkäufer-Vorschlag, VK und EK; ohne Nummer und Status; danach das Detail mit Hinweisen', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    const dialog = await dialogOeffnen(user);
    expect(dialog.queryByLabelText(/Nummer/)).not.toBeInTheDocument();
    await user.click(dialog.getByRole('button', { name: de.bestellungen.anlegen }));
    expect(await dialog.findByText(de.bestellungen.pflicht.kunde)).toBeInTheDocument();
    expect(dialog.getByText(de.bestellungen.pflicht.lieferant)).toBeInTheDocument();
    expect(dialog.getByText(de.bestellungen.pflicht.vk)).toBeInTheDocument();
    expect(posts(protokoll, '/bestellungen')).toHaveLength(0);

    await user.type(dialog.getByLabelText(de.bestellungen.felder.projekt, { exact: false }), 'Halle');
    await user.click(await dialog.findByRole('listitem', { name: waehlen(`${PROJEKT_KURZ.nummer} ${PROJEKT_KURZ.name}`) }));
    // Vorschlag aus dem Projekt: Kunde = Auftraggeber, Verkäufer = Verantwortlicher
    expect(await dialog.findByTestId('sprachnotiz-firma')).toHaveTextContent(KUNDE.name);
    await waitFor(() => expect(dialog.getByLabelText(de.bestellungen.felder.verkaeufer, { exact: false })).toHaveValue('2'));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.lieferant, { exact: false }), 'Leu');
    await user.click(await dialog.findByRole('listitem', { name: waehlen('Leuchten Beispiel AG') }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.konditionen), '30 Tage netto');
    await user.type(dialog.getByLabelText(de.bestellungen.felder.vk, { exact: false }), '18.450,00');
    await user.type(dialog.getByLabelText(de.bestellungen.felder.ek, { exact: false }), '12900');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.anlegen }));

    await waitFor(() => expect(posts(protokoll, '/bestellungen')).toHaveLength(1));
    const body = posts(protokoll, '/bestellungen')[0]?.body as Record<string, unknown>;
    expect(body).toMatchObject({ kunde_firma_id: 5, lieferant_firma_id: 9, projekt_id: 7, verkaeufer_id: 2, konditionen: '30 Tage netto', vk_netto: 18450, ek_netto: 12900 });
    expect(body).not.toHaveProperty('nummer');
    expect(body).not.toHaveProperty('status');
    expect(body).not.toHaveProperty('kunde_beteiligen');
    expect(await screen.findByText(de.bestellungen.angelegt.replace('{{nummer}}', 'B-2627-003'))).toBeInTheDocument();
    expect(screen.getByTestId('hinweis-typ_kunde_ergaenzt')).toHaveTextContent(KUNDE.name);
    expect(within(screen.getByTestId('hinweis-projekt_phase_pruefen')).getByRole('button', { name: de.bestellungen.hinweise.aufAuftrag })).toBeInTheDocument();
  });

  it('b02: ohne Projekt (Nachbestellung) – projekt_id null, Verkäufer automatisch (null)', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    const dialog = await dialogOeffnen(user);
    await user.type(dialog.getByLabelText(de.bestellungen.felder.kunde), 'Test');
    await user.click(await dialog.findByRole('listitem', { name: de.sprachnotiz.firmaWaehlen.replace('{{name}}', KUNDE.name) }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.lieferant, { exact: false }), 'Leu');
    await user.click(await dialog.findByRole('listitem', { name: waehlen('Leuchten Beispiel AG') }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.vk, { exact: false }), '900');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.anlegen }));
    await waitFor(() => expect(posts(protokoll, '/bestellungen')).toHaveLength(1));
    expect(posts(protokoll, '/bestellungen')[0]?.body).toMatchObject({ projekt_id: null, verkaeufer_id: null, vk_netto: 900, ek_netto: null });
  });

  it('b02: Kunde nicht am Projekt beteiligt – Hinweis „beteiligen als …“, Rolle Pflicht, kunde_beteiligen im Body', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    const dialog = await dialogOeffnen(user);
    await user.type(dialog.getByLabelText(de.bestellungen.felder.kunde), 'Test');
    await user.click(await dialog.findByRole('listitem', { name: de.sprachnotiz.firmaWaehlen.replace('{{name}}', KUNDE.name) }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.projekt, { exact: false }), 'Park');
    await user.click(await dialog.findByRole('listitem', { name: waehlen('P-2627-008 Parkhaus Süd') }));
    const hinweis = await dialog.findByTestId('kunde-nicht-beteiligt');
    expect(hinweis).toHaveTextContent(de.bestellungen.formular.nichtBeteiligt.replace('{{kunde}}', KUNDE.name));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.lieferant, { exact: false }), 'Leu');
    await user.click(await dialog.findByRole('listitem', { name: waehlen('Leuchten Beispiel AG') }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.vk, { exact: false }), '900');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.anlegen }));
    expect(await dialog.findByText(de.bestellungen.pflicht.rolle)).toBeInTheDocument();
    await user.selectOptions(within(hinweis).getByLabelText(de.bestellungen.formular.beteiligenAls), 'elektriker');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.anlegen }));
    await waitFor(() => expect(posts(protokoll, '/bestellungen')).toHaveLength(1));
    expect(posts(protokoll, '/bestellungen')[0]?.body).toMatchObject({ projekt_id: 8, kunde_beteiligen: { rolle: 'elektriker' } });
  });

  it('b01: 422 verkaeufer_fehlt erscheint verständlich im Dialog', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, { antworten: { 'POST /bestellungen': [422, { code: 'verkaeufer_fehlt', meldung: 'x', details: null }] } }),
    });
    const user = userEvent.setup();
    const dialog = await dialogOeffnen(user);
    await user.type(dialog.getByLabelText(de.bestellungen.felder.kunde), 'Test');
    await user.click(await dialog.findByRole('listitem', { name: de.sprachnotiz.firmaWaehlen.replace('{{name}}', KUNDE.name) }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.lieferant, { exact: false }), 'Leu');
    await user.click(await dialog.findByRole('listitem', { name: waehlen('Leuchten Beispiel AG') }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.vk, { exact: false }), '900');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.anlegen }));
    expect(await dialog.findByText(de.fehler.api.verkaeufer_fehlt)).toBeInTheDocument();
  });

  it('r02 b01: ohne preise.ek_sehen kein EK-Feld und kein Schlüssel ek_netto im Body', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_OHNE_EK), routen: routen(protokoll, { mitEk: false }) });
    const user = userEvent.setup();
    const dialog = await dialogOeffnen(user);
    expect(dialog.queryByLabelText(de.bestellungen.felder.ek, { exact: false })).not.toBeInTheDocument();
    await user.type(dialog.getByLabelText(de.bestellungen.felder.kunde), 'Test');
    await user.click(await dialog.findByRole('listitem', { name: de.sprachnotiz.firmaWaehlen.replace('{{name}}', KUNDE.name) }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.lieferant, { exact: false }), 'Leu');
    await user.click(await dialog.findByRole('listitem', { name: waehlen('Leuchten Beispiel AG') }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.vk, { exact: false }), '900');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.anlegen }));
    await waitFor(() => expect(posts(protokoll, '/bestellungen')).toHaveLength(1));
    expect(posts(protokoll, '/bestellungen')[0]?.body).not.toHaveProperty('ek_netto');
    // Detail ohne EK und Marge
    await screen.findByTestId('bestellnummer');
    expect(screen.queryByText(de.bestellungen.felder.ek)).not.toBeInTheDocument();
    expect(screen.queryByText(de.bestellungen.felder.marge)).not.toBeInTheDocument();
  });

  it('r01 b01: ohne bestellung.bearbeiten kein Knopf „Bestellung anlegen“', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: routen([], { mitEk: false }) });
    appRendern('/bestellungen');
    await screen.findByText(de.bestellungen.leer);
    expect(screen.queryByRole('button', { name: de.bestellungen.anlegen })).not.toBeInTheDocument();
  });

  it('b01: Bestelldatum außerhalb 2000/01–2098/99 wird abgefangen; Feld hat min/max', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    const dialog = await dialogOeffnen(user);
    const datum = dialog.getByLabelText(de.bestellungen.felder.bestelldatum, { exact: false });
    expect(datum).toHaveAttribute('min', '2000-07-01');
    expect(datum).toHaveAttribute('max', '2099-06-30');
    await user.clear(datum);
    await user.type(datum, '2099-07-01');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.anlegen }));
    expect(await dialog.findByText(de.fehler.grenzen.bestelldatum)).toBeInTheDocument();
    expect(posts(protokoll, '/bestellungen')).toHaveLength(0);
  });

  it('b01: 422 validierung am Bestelldatum vom Server zeigt am Feld die Grenzen statt „Der Wert ist zu groß.“', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, {
        antworten: { 'POST /bestellungen': [422, { code: 'validierung', meldung: 'x', details: [{ feld: 'bestelldatum', fehler: 'less_than_equal', hinweis: 'Der Wert ist zu groß.' }] }] },
      }),
    });
    const user = userEvent.setup();
    const dialog = await dialogOeffnen(user);
    await user.type(dialog.getByLabelText(de.bestellungen.felder.kunde), 'Test');
    await user.click(await dialog.findByRole('listitem', { name: de.sprachnotiz.firmaWaehlen.replace('{{name}}', KUNDE.name) }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.lieferant, { exact: false }), 'Leu');
    await user.click(await dialog.findByRole('listitem', { name: waehlen('Leuchten Beispiel AG') }));
    await user.type(dialog.getByLabelText(de.bestellungen.felder.vk, { exact: false }), '900');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.anlegen }));
    const datum = dialog.getByLabelText(de.bestellungen.felder.bestelldatum, { exact: false });
    await waitFor(() => expect(datum).toHaveAccessibleDescription(expect.stringContaining(de.fehler.grenzen.bestelldatum)));
    expect(dialog.queryByText('Der Wert ist zu groß.')).not.toBeInTheDocument();
    expect(posts(protokoll, '/bestellungen')).toHaveLength(1);
  });
});

describe('b01: Bestellung-Detail', () => {
  it('b01 b02: Kopf mit Kunde, Lieferant, Projekt, Herkunft aus Angebot, Verkäufer, Konditionen, VK, EK, Marge, Wert je Projekt, Rechnungen', async () => {
    bildschirmSetzen('pc');
    const b = testBestellung(3, {
      angebot: { id: 5, nummer: 'A-2627-005', lexware_nummer: null },
      projektwerte: [
        { projekt: PROJEKT_KURZ, vk_netto: 9450, herkunft: 'rest', ek_netto: 6600 },
        { projekt: { id: 8, nummer: 'P-2627-008', name: 'Parkhaus Süd' }, vk_netto: 9000, herkunft: 'anteil', ek_netto: 6300 },
      ],
      rechnungen: [{ id: 1, art: 'ausgang', nummer: 'R-100', rechnungsdatum: '2027-01-20', betrag_netto: 9000 }],
    });
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], { bestellung: b }) });
    appRendern('/bestellungen/3');
    expect(await screen.findByTestId('bestellnummer')).toHaveTextContent('B-2627-003');
    expect(screen.getByRole('link', { name: 'A-2627-005' })).toHaveAttribute('href', '/angebote/5');
    expect(screen.getByRole('link', { name: KUNDE.name })).toHaveAttribute('href', '/firmen/5');
    expect(screen.getByRole('link', { name: 'Leuchten Beispiel AG' })).toHaveAttribute('href', '/firmen/9');
    expect(screen.getByText('30 Tage netto')).toBeInTheDocument();
    expect(screen.getByText(/5\.550,00.*30,1 %/)).toBeInTheDocument();
    const werte = screen.getAllByTestId('projektwert');
    expect(werte).toHaveLength(2);
    expect(werte[1]).toHaveTextContent('Parkhaus Süd');
    expect(werte[1]).toHaveTextContent(/9\.000,00/);
    expect(werte[1]).toHaveTextContent(de.bestellungen.projektwerte.anteil);
    expect(screen.getByTestId('bestellung-rechnungen')).toHaveTextContent('R-100');
    expect(screen.queryByLabelText(/Nummer/)).not.toBeInTheDocument();
  });

  it('b01: Bearbeiten sendet nur geänderte Felder (PATCH)', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.allgemein.bearbeiten }));
    const dialog = within(await screen.findByRole('dialog'));
    const konditionen = dialog.getByLabelText(de.bestellungen.felder.konditionen);
    await user.clear(konditionen);
    await user.type(konditionen, '14 Tage 2 % Skonto');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.formular.speichern }));
    await waitFor(() => expect(posts(protokoll, '/bestellungen/3', 'PATCH')).toHaveLength(1));
    expect(posts(protokoll, '/bestellungen/3', 'PATCH')[0]?.body).toEqual({ konditionen: '14 Tage 2 % Skonto' });
  });

  it('b01: nach der ersten Lieferung sind Kunde und Lieferant fest; Stornieren gesperrt mit Hinweis', async () => {
    bildschirmSetzen('pc');
    const b = testBestellung(3, { anzahl_lieferungen: 1, lieferstatus: 'teilgeliefert', lieferungen: [testLieferung(21)] });
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], { bestellung: b }) });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    expect(await screen.findByRole('button', { name: de.bestellungen.storno.knopf })).toBeDisabled();
    expect(screen.getByText(de.bestellungen.storno.nurOhneLieferungen)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: de.allgemein.bearbeiten }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByText(de.bestellungen.formular.firmenFest)).toBeInTheDocument();
    expect(dialog.getByRole('button', { name: de.sprachnotiz.andereFirma })).toBeDisabled();
    expect(dialog.queryByRole('button', { name: de.bestellungen.wahl.aendernFuer.replace('{{feld}}', de.bestellungen.felder.lieferant) })).not.toBeInTheDocument();
  });

  it('b01: Stornieren nur mit Grund; danach Hinweis mit Grund und nur noch die Notiz änderbar', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.bestellungen.storno.knopf }));
    const dialog = within(await screen.findByTestId('storno-dialog'));
    await user.click(dialog.getByRole('button', { name: de.bestellungen.storno.bestaetigen }));
    expect(await dialog.findByText(de.bestellungen.storno.grundPflicht)).toBeInTheDocument();
    expect(posts(protokoll, '/bestellungen/3/stornieren')).toHaveLength(0);
    await user.type(dialog.getByLabelText(de.bestellungen.storno.grund, { exact: false }), 'Fehleingabe');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.storno.bestaetigen }));
    await waitFor(() => expect(posts(protokoll, '/bestellungen/3/stornieren')).toHaveLength(1));
    expect(posts(protokoll, '/bestellungen/3/stornieren')[0]?.body).toEqual({ grund: 'Fehleingabe' });
    expect(await screen.findByTestId('storniert')).toHaveTextContent('Fehleingabe');
    expect(screen.queryByRole('button', { name: de.bestellungen.storno.knopf })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.lieferungen.anlegen })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: de.bestellungen.notizBearbeiten }));
    const formular = within(await screen.findByTestId('bestellung-formular'));
    expect(formular.getByText(de.bestellungen.formular.nurNotiz)).toBeInTheDocument();
    expect(formular.getByLabelText(de.bestellungen.felder.konditionen)).toBeDisabled();
    expect(formular.getByLabelText(de.bestellungen.felder.vk, { exact: false })).toBeDisabled();
    expect(formular.getByLabelText(de.bestellungen.felder.notiz)).toBeEnabled();
  });

  it('b01 b02: Status „vollständig geliefert“ (PATCH status geliefert) und zurück auf „offen“', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const b = testBestellung(3, { anzahl_lieferungen: 1, lieferstatus: 'teilgeliefert', lieferungen: [testLieferung(21)] });
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, { bestellung: b }) });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.bestellungen.status.alsGeliefert }));
    await waitFor(() => expect(posts(protokoll, '/bestellungen/3', 'PATCH')[0]?.body).toEqual({ status: 'geliefert' }));
    await user.click(await screen.findByRole('button', { name: de.bestellungen.status.wiederOffen }));
    await waitFor(() => expect(posts(protokoll, '/bestellungen/3', 'PATCH')[1]?.body).toEqual({ status: 'offen' }));
  });

  it('b01: Bestellnummer unbekannt oder nicht sichtbar – Hinweis und Weg zur Liste', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/bestellungen/99');
    expect(await screen.findByRole('link', { name: de.bestellungen.zurListe })).toHaveAttribute('href', '/bestellungen');
  });
});

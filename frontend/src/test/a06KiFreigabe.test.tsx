// [A-06] Freigaben: Typ ki_angebot mit Vorschau der ausgelesenen Positionen (Text roh und geglättet, EK, Faktor, VK),
// Korrektur, Weglassen, Entscheiden; danach Positionen im Angebot. Gegen API-Vertrag Block A („KI aus Lieferanten-PDF“).
// [R-02] ohne preise.ek_sehen weder EK/Faktor noch Entscheiden. [T-01] Handy.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { FreigabeAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { kiOhneEk, testKiFreigabe } from './kidaten';
import { seite } from './projektdaten';
import { testFirma } from './testdaten';

const OHNE_EK = RECHTE_VERKAUF.filter((r) => r !== 'preise.ek_sehen');

function routen(protokoll: TestAnfrage[], liste: FreigabeAusgabe[], entscheiden?: (x: TestAnfrage) => [number, unknown]) {
  return (x: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(x);
    if (x.pfad === '/freigaben' && x.methode === 'GET') return [200, seite(x.parameter.get('typ') === 'ki_angebot' && x.parameter.get('status') === 'offen' ? liste : [])];
    if (x.pfad.match(/^\/freigaben\/\d+\/entscheiden$/) && x.methode === 'POST') {
      if (entscheiden) return entscheiden(x);
      const body = x.body as { entscheidung: string };
      return [200, { ...liste[0], status: body.entscheidung === 'freigeben' ? 'freigegeben' : 'abgelehnt', ergebnis_tabelle: 'angebot', ergebnis_id: 5 }];
    }
    return undefined;
  };
}

const entscheidungen = (p: TestAnfrage[]) => p.filter((x) => x.pfad.endsWith('/entscheiden'));
const freigebenKnopf = (anzahl: number) => (anzahl === 1 ? de.freigaben.ki.freigeben_one : de.freigaben.ki.freigeben_other.replace('{{count}}', String(anzahl)));

async function karte() {
  return within(await screen.findByTestId('freigabe'));
}

describe('a06: KI-Freigabe aus Lieferanten-PDF', () => {
  it('[A-06] direkter Link /freigaben?typ=ki_angebot&id=90 zeigt nur diese Freigabe (GET /freigaben/90), „Alle anzeigen“ führt zur Liste', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const basis = routen(protokoll, [testKiFreigabe(90), testKiFreigabe(91)]);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (x) => (x.pfad === '/freigaben/90' && x.methode === 'GET' ? (protokoll.push(x), [200, testKiFreigabe(90)]) : basis(x)),
    });
    const user = userEvent.setup();
    appRendern('/freigaben?typ=ki_angebot&id=90');
    expect(await screen.findByTestId('freigabe-einzeln')).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByTestId('freigabe')).toHaveLength(1));
    expect(screen.getByTestId('freigabe')).toHaveAttribute('data-freigabe-id', '90');
    expect(protokoll.some((x) => x.pfad === '/freigaben' && x.methode === 'GET')).toBe(false);
    await user.click(screen.getByRole('button', { name: de.freigaben.alleZeigen }));
    await waitFor(() => expect(screen.getAllByTestId('freigabe')).toHaveLength(2));
  });

  it('[A-06] Verkauf (angebot.bearbeiten + preise.ek_sehen) kommt in die Freigaben, Typ KI vorgewählt, Vorschau roh und geglättet mit EK, Faktor, VK', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], [testKiFreigabe(90)]) });
    appRendern('/freigaben');
    const k = await karte();
    expect(k.getByText('Angebot A-2627-005')).toBeInTheDocument();
    expect(k.getByText(de.freigaben.ki.menschPrueft)).toBeInTheDocument();
    const zeilen = k.getAllByTestId('ki-position');
    expect(zeilen).toHaveLength(2);
    const z1 = within(zeilen[0] as HTMLElement);
    expect(z1.getByText('Original im PDF: LED-PL. 60X60 4000K')).toBeInTheDocument();
    expect(z1.getByLabelText(de.freigaben.ki.textGeglaettet)).toHaveValue('LED-Panel 60×60, 4000 K');
    expect(z1.getByText(/84,50/)).toBeInTheDocument();
    expect(z1.getByLabelText(de.freigaben.ki.faktor)).toHaveValue('1,45');
    expect(z1.getByLabelText(de.freigaben.ki.vk)).toHaveValue('122,53');
    const z2 = within(zeilen[1] as HTMLElement);
    expect(z2.getByText(de.angebote.ki.hinweise.faktor_fehlt)).toBeInTheDocument();
    expect(z2.getAllByText(/Montagebügel Universal/).length).toBeGreaterThan(0);
    expect(k.getByTestId('ki-lieferant')).toHaveTextContent('Leuchten Muster GmbH');
    expect(k.getByText('Seite 3 nicht lesbar')).toBeInTheDocument();
  });

  it('[A-06] Zeile ohne VK (faktor_fehlt) blockiert die Freigabe, bis sie weggelassen wird; danach Body mit korrigierter Liste', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testKiFreigabe(90)]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    expect(k.getByRole('button', { name: freigebenKnopf(2) })).toBeDisabled();
    expect(k.getByText(de.freigaben.ki.pruef.zeilen)).toBeInTheDocument();
    await user.click(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '2')));
    await user.click(k.getByRole('button', { name: freigebenKnopf(1) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    const body = entscheidungen(protokoll)[0]?.body as { entscheidung: string; positionen: { zeile: number; weglassen: boolean; artikel_preis_aktualisieren: boolean }[]; aehnliche_bestaetigt: boolean; lieferant_firma_id: number | null };
    expect(body.entscheidung).toBe('freigeben');
    expect(body.positionen.map((p) => [p.zeile, p.weglassen, p.artikel_preis_aktualisieren])).toEqual([[1, false, false], [2, true, false]]);
    expect(body.aehnliche_bestaetigt).toBe(false);
    expect(body.lieferant_firma_id).toBe(20);
    expect(await screen.findByText(de.freigaben.ki.freigegebenMeldung.replace('{{nummer}}', 'A-2627-005'))).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: de.freigaben.ki.zumAngebot })[0]).toHaveAttribute('href', '/angebote/5');
  });

  it('[A-06] Faktor für die fehlende Zeile eintragen: VK = EK × Faktor, Text korrigieren, alles im Body', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testKiFreigabe(90)]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    const z2 = within(k.getAllByTestId('ki-position')[1] as HTMLElement);
    await user.type(z2.getByLabelText(de.freigaben.ki.faktor), '1,5');
    expect(z2.getByLabelText(de.freigaben.ki.vk)).toHaveValue('10,8');
    const text = z2.getByLabelText(de.freigaben.ki.textGeglaettet);
    await user.clear(text);
    await user.type(text, 'Montagebügel, universal');
    await user.click(k.getByRole('button', { name: freigebenKnopf(2) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    const zeile2 = (entscheidungen(protokoll)[0]?.body as { positionen: Record<string, unknown>[] }).positionen[1];
    expect(zeile2).toMatchObject({ zeile: 2, text: 'Montagebügel, universal', faktor: 1.5, vk_einzel: 10.8, weglassen: false, text_original: 'MONTAGEBUEGEL UNIV.' });
  });

  it('[A-06] Preisregel: VK direkt geändert sendet den neuen VK und den vorgeschlagenen Faktor (nicht null), Hinweis „VK direkt“', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testKiFreigabe(90)]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    const z1 = within(k.getAllByTestId('ki-position')[0] as HTMLElement);
    const vk = z1.getByLabelText(de.freigaben.ki.vk);
    await user.clear(vk);
    await user.type(vk, '130');
    expect(z1.getByText(de.freigaben.ki.vkDirekt)).toBeInTheDocument();
    await user.click(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '2')));
    await user.click(k.getByRole('button', { name: freigebenKnopf(1) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    const zeile1 = (entscheidungen(protokoll)[0]?.body as { positionen: Record<string, unknown>[] }).positionen[0];
    expect(zeile1).toMatchObject({ zeile: 1, vk_einzel: 130, faktor: 1.45 });
  });

  it('[A-06] Preisregel: geänderter Faktor ist manuell, VK nur Vorschau; Body mit neuem Faktor', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testKiFreigabe(90)]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    const z1 = within(k.getAllByTestId('ki-position')[0] as HTMLElement);
    const faktor = z1.getByLabelText(de.freigaben.ki.faktor);
    await user.clear(faktor);
    await user.type(faktor, '2');
    expect(z1.getByLabelText(de.freigaben.ki.vk)).toHaveValue('169');
    expect(z1.getByText(de.freigaben.ki.vkVorschau)).toBeInTheDocument();
    expect(z1.getByText(de.freigaben.ki.faktorQuelle.manuell)).toBeInTheDocument();
    await user.click(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '2')));
    await user.click(k.getByRole('button', { name: freigebenKnopf(1) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    const zeile1 = (entscheidungen(protokoll)[0]?.body as { positionen: Record<string, unknown>[] }).positionen[0];
    expect(zeile1).toMatchObject({ zeile: 1, faktor: 2 });
  });

  it('[A-06] nur Text geändert: Preis bleibt wie vorgeschlagen (Faktor und VK aus dem Vorschlag)', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testKiFreigabe(90)]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    const z1 = within(k.getAllByTestId('ki-position')[0] as HTMLElement);
    await user.type(z1.getByLabelText(de.freigaben.ki.textGeglaettet), ' matt');
    await user.click(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '2')));
    await user.click(k.getByRole('button', { name: freigebenKnopf(1) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    const zeile1 = (entscheidungen(protokoll)[0]?.body as { positionen: Record<string, unknown>[] }).positionen[0];
    expect(zeile1).toMatchObject({ zeile: 1, text: 'LED-Panel 60×60, 4000 K matt', faktor: 1.45, vk_einzel: 122.53 });
  });

  it('[A-06] 422 preis_fehlt: verständlicher Hinweis, betroffene Zeile (details.pos_nr) markiert, Freigabe bleibt offen', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, [testKiFreigabe(90)], () => [422, { code: 'preis_fehlt', meldung: 'x', details: { pos_nr: 2 } }]),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    await user.type(within(k.getAllByTestId('ki-position')[1] as HTMLElement).getByLabelText(de.freigaben.ki.faktor), '1,5');
    await user.click(k.getByRole('button', { name: freigebenKnopf(2) }));
    expect(await k.findByText(/Position 2 hat keinen Preis\./)).toBeInTheDocument();
    expect(k.getByText('Betroffen: Zeile 2')).toBeInTheDocument();
    const zeilen = k.getAllByTestId('ki-position');
    expect(zeilen[1]).toHaveAttribute('data-fehler', 'true');
    expect(zeilen[0]).not.toHaveAttribute('data-fehler');
    expect(within(zeilen[1] as HTMLElement).getByText(de.freigaben.ki.zeileFehler)).toBeInTheDocument();
    expect(k.getByRole('button', { name: freigebenKnopf(2) })).toBeEnabled();
  });

  it('[A-06] kein Lieferant erkannt: sichtbare Firma suchen und wählen, lieferant_firma_id im Body', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const f = testKiFreigabe(90);
    const ohne = { ...f, daten: { ...f.daten, lieferant: { firma_id: null, name: null, zuordnung: null, name_erkannt: 'Leuchtenwerk Beispiel', uid_erkannt: null } } } as FreigabeAusgabe;
    const basis = routen(protokoll, [ohne]);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (x) => (x.pfad === '/firmen' && x.methode === 'GET' ? [200, seite([testFirma(33, 'Leuchtenwerk Beispiel KG')])] : basis(x)),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    expect(k.getByText(de.freigaben.ki.lieferantUnbekannt)).toBeInTheDocument();
    const wahl = within(k.getByTestId('ki-lieferant-wahl'));
    await user.type(wahl.getByLabelText(de.freigaben.ki.lieferantWaehlen), 'Leuchten');
    await user.click(await wahl.findByText('Leuchtenwerk Beispiel KG'));
    await user.click(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '2')));
    await user.click(k.getByRole('button', { name: freigebenKnopf(1) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    expect(entscheidungen(protokoll)[0]?.body).toMatchObject({ lieferant_firma_id: 33 });
  });

  it('[A-06] erkannter Lieferant mit Name und Zuordnung; nicht übernommen und andere Firma gewählt: deren id im Body', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const f = testKiFreigabe(90);
    const mitName = { ...f, daten: { ...f.daten, lieferant: { ...(f.daten.lieferant as object), name: 'Leuchten Muster GmbH', zuordnung: 'uid' } } } as FreigabeAusgabe;
    const basis = routen(protokoll, [mitName]);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (x) => (x.pfad === '/firmen' && x.methode === 'GET' ? [200, seite([testFirma(34, 'Licht Großhandel Test')])] : basis(x)),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    expect(k.getByTestId('ki-lieferant')).toHaveTextContent(de.freigaben.ki.zuordnung.uid);
    expect(k.queryByTestId('ki-lieferant-wahl')).not.toBeInTheDocument();
    await user.click(k.getByLabelText(de.freigaben.ki.lieferantBestaetigen));
    const wahl = within(await k.findByTestId('ki-lieferant-wahl'));
    await user.type(wahl.getByLabelText(de.freigaben.ki.lieferantWaehlen), 'Licht');
    await user.click(await wahl.findByText('Licht Großhandel Test'));
    await user.click(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '2')));
    await user.click(k.getByRole('button', { name: freigebenKnopf(1) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    expect(entscheidungen(protokoll)[0]?.body).toMatchObject({ lieferant_firma_id: 34 });
  });

  it('[A-06] gewählter Lieferant nicht sichtbar: 404 verständlich, Freigabe bleibt offen', async () => {
    bildschirmSetzen('pc');
    const f = testKiFreigabe(90);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], [f], () => [404, { code: 'nicht_gefunden', meldung: 'x', details: null }]),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    await user.click(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '2')));
    await user.click(k.getByRole('button', { name: freigebenKnopf(1) }));
    expect(await k.findByText(de.fehler.api.nicht_gefunden)).toBeInTheDocument();
    expect(k.getByRole('button', { name: freigebenKnopf(1) })).toBeEnabled();
  });

  it('[A-06] ohne Änderung: kein `positionen` im Body (Server übernimmt den Vorschlag)', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const f = testKiFreigabe(90);
    const d = f.daten as unknown as { positionen: unknown[] };
    const nurErste = { ...f, daten: { ...f.daten, positionen: d.positionen.slice(0, 1) } } as FreigabeAusgabe;
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [nurErste]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    await user.click(k.getByRole('button', { name: freigebenKnopf(1) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    expect(entscheidungen(protokoll)[0]?.body).not.toHaveProperty('positionen');
  });

  it('[A-06] 409 aehnliche_artikel: Treffer zeigen, ausdrücklich bestätigen, erneut senden mit aehnliche_bestaetigt', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    let n = 0;
    const f = testKiFreigabe(90);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, [f], () => {
        n += 1;
        return n === 1
          ? [409, { code: 'aehnliche_artikel', meldung: 'x', details: { zeile: 2, treffer: [{ id: 11, artikelnummer: null, bezeichnung: 'Montagebügel Universal', aehnlichkeit: 0.71 }] } }]
          : [200, { ...f, status: 'freigegeben', ergebnis_tabelle: 'angebot', ergebnis_id: 5 }];
      }),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    await user.type(within(k.getAllByTestId('ki-position')[1] as HTMLElement).getByLabelText(de.freigaben.ki.faktor), '1,5');
    await user.click(k.getByRole('button', { name: freigebenKnopf(2) }));
    expect(await k.findByTestId('ki-aehnliche-artikel')).toBeInTheDocument();
    expect(k.getByText('Betroffen: Zeile 2')).toBeInTheDocument();
    expect(k.getByRole('button', { name: freigebenKnopf(2) })).toBeDisabled();
    await user.click(k.getByLabelText(de.freigaben.ki.aehnlicheBestaetigen));
    await user.click(k.getByRole('button', { name: freigebenKnopf(2) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(2));
    expect(entscheidungen(protokoll)[1]?.body).toMatchObject({ aehnliche_bestaetigt: true });
  });

  it('[A-04] [A-06] Artikel-Aktion je Zeile: ähnlichen Kandidaten verknüpfen statt neu anlegen (keine Doppeleinträge)', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testKiFreigabe(90)]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    const z2 = within(k.getAllByTestId('ki-position')[1] as HTMLElement);
    expect(z2.getByLabelText(de.freigaben.ki.artikel.wahl)).toHaveValue('neu');
    await user.selectOptions(z2.getByLabelText(de.freigaben.ki.artikel.wahl), 'v:11');
    await user.type(z2.getByLabelText(de.freigaben.ki.faktor), '1,5');
    await user.click(k.getByRole('button', { name: freigebenKnopf(2) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    const zeilen = (entscheidungen(protokoll)[0]?.body as { positionen: Record<string, unknown>[] }).positionen;
    expect(zeilen[1]).toMatchObject({ zeile: 2, artikel_aktion: 'verknuepfen', artikel_id: 11, artikel_preis_aktualisieren: false });
    expect(zeilen[0]).toMatchObject({ zeile: 1, artikel_aktion: 'verknuepfen', artikel_id: 9 });
  });

  it('[A-04] [A-06] 409 artikel_doppelt: vorhandenen Artikel der Zeile anbieten, verknüpfen, zweiter Versuch gelingt', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    let n = 0;
    const f = testKiFreigabe(90);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, [f], () => {
        n += 1;
        return n === 1
          ? [409, { code: 'artikel_doppelt', meldung: 'x', details: { zeile: 2, artikel_id: 44 } }]
          : [200, { ...f, status: 'freigegeben', ergebnis_tabelle: 'angebot', ergebnis_id: 5 }];
      }),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    const z2 = within(k.getAllByTestId('ki-position')[1] as HTMLElement);
    await user.type(z2.getByLabelText(de.freigaben.ki.faktor), '1,5');
    await user.click(k.getByRole('button', { name: freigebenKnopf(2) }));
    expect(await k.findByText(de.fehler.api.artikel_doppelt)).toBeInTheDocument();
    await user.selectOptions(z2.getByLabelText(de.freigaben.ki.artikel.wahl), 'v:44');
    await user.click(k.getByRole('button', { name: freigebenKnopf(2) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(2));
    expect((entscheidungen(protokoll)[1]?.body as { positionen: Record<string, unknown>[] }).positionen[1]).toMatchObject({ artikel_aktion: 'verknuepfen', artikel_id: 44 });
    expect(await screen.findByText(de.freigaben.ki.freigegebenMeldung.replace('{{nummer}}', 'A-2627-005'))).toBeInTheDocument();
  });

  it('[A-06] Listen-EK aktualisieren nur beim Verknüpfen wählbar und im Body', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testKiFreigabe(90)]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    const z1 = within(k.getAllByTestId('ki-position')[0] as HTMLElement);
    await user.click(z1.getByLabelText(de.freigaben.ki.preisAktualisieren));
    await user.click(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '2')));
    await user.click(k.getByRole('button', { name: freigebenKnopf(1) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    expect((entscheidungen(protokoll)[0]?.body as { positionen: Record<string, unknown>[] }).positionen[0]).toMatchObject({ artikel_preis_aktualisieren: true });
    const z2 = within(k.getAllByTestId('ki-position')[1] as HTMLElement);
    expect(z2.queryByLabelText(de.freigaben.ki.preisAktualisieren)).not.toBeInTheDocument();
  });

  it('[A-06] 409 angebot_gesperrt verständlich, Freigabe bleibt offen', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], [testKiFreigabe(90)], () => [409, { code: 'angebot_gesperrt', meldung: 'x', details: null }]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    await user.click(k.getByRole('button', { name: de.freigaben.ablehnen }));
    expect(await k.findByText(de.fehler.api.angebot_gesperrt)).toBeInTheDocument();
  });

  it('[A-06] Ablehnen ohne Positionen im Body', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [testKiFreigabe(90)]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const k = await karte();
    await user.type(k.getByLabelText(de.freigaben.kommentar), 'falsches PDF');
    await user.click(k.getByRole('button', { name: de.freigaben.ablehnen }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    expect(entscheidungen(protokoll)[0]?.body).toEqual({ entscheidung: 'ablehnen', kommentar: 'falsches PDF' });
  });

  it('[A-06] [R-02] ohne preise.ek_sehen: Vorschau ohne EK und Faktor, kein Entscheiden', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(OHNE_EK), routen: routen([], [kiOhneEk(testKiFreigabe(90))]) });
    appRendern('/freigaben');
    const k = await karte();
    expect(k.getAllByTestId('ki-position')).toHaveLength(2);
    expect(k.getByText(de.freigaben.ki.nurMitEk)).toBeInTheDocument();
    expect(k.queryByText(de.freigaben.ki.ek + ':')).not.toBeInTheDocument();
    expect(k.queryByText(de.freigaben.ki.faktor + ':')).not.toBeInTheDocument();
    expect(k.queryByRole('button', { name: de.freigaben.ablehnen })).not.toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/84,50/);
  });

  it('[A-06] [T-01] am Handy: Zeilen als Karten, Weglassen und Entscheiden bedienbar', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], [testKiFreigabe(90)]) });
    appRendern('/freigaben');
    const k = await karte();
    expect(k.getAllByTestId('ki-position')).toHaveLength(2);
    expect(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '2'))).toBeInTheDocument();
    expect(k.getByRole('button', { name: de.freigaben.ablehnen })).toBeInTheDocument();
  });
});

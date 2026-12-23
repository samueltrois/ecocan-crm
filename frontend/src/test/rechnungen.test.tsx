// [P-10] [P-11] Rechnungen und Nachkalkulation im Projekt (gegen API-Vertrag Block P, Scheibe B, gemockt).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Nachkalkulation } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';
import { seite, testProjekt, testRechnung } from './projektdaten';

const PROJEKT = testProjekt(7, 'Hallenbeleuchtung Nord', { rechnungsempfaenger: { id: 5, name: 'Testbau Nord GmbH' } });
const MIT_RECHNUNG = [...RECHTE_VERKAUF, 'rechnung.bearbeiten'];
const OHNE_EK = MIT_RECHNUNG.filter((r) => r !== 'preise.ek_sehen');

const NK_EK: Nachkalkulation = {
  projekt_id: 7,
  nummer: 'P-2627-007',
  kundenrechnungen: 20000,
  lieferantenrechnungen: 14000,
  materialmarge: 6000,
  ek_sichtbar: true,
  aufteilung: [
    { benutzer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' }, partner_firma: null, anteil_pct: 60, materialmarge_anteil: 3600, zuordnung: 'provision' },
    { benutzer: null, partner_firma: { id: 9, name: 'Elektro Beispiel GmbH' }, anteil_pct: 40, materialmarge_anteil: 2400, zuordnung: 'provision' },
  ],
  rechnungen: [testRechnung(1, 'ausgang', 22000), testRechnung(2, 'ausgang', -2000), testRechnung(3, 'eingang', 14000)],
};

// [R-02] E1 (§14.13): ohne preise.ek_sehen fehlen lieferantenrechnungen, materialmarge und materialmarge_anteil ganz
const NK_OHNE_EK: Nachkalkulation = {
  projekt_id: NK_EK.projekt_id,
  nummer: NK_EK.nummer,
  kundenrechnungen: NK_EK.kundenrechnungen,
  ek_sichtbar: false,
  aufteilung: [{ benutzer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' }, partner_firma: null, anteil_pct: 100, zuordnung: 'verantwortlich' }],
  rechnungen: [testRechnung(1, 'ausgang', 22000)],
};

function routen(protokoll: TestAnfrage[], nk: Nachkalkulation, o: { post?: [number, unknown] } = {}) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, PROJEKT];
    if (a.pfad === '/projekte/7/nachkalkulation') return [200, nk];
    if (a.pfad === '/rechnungen' && a.methode === 'POST') return o.post ?? [201, testRechnung(4, 'ausgang', 1)];
    if (/^\/rechnungen\/\d+$/.test(a.pfad) && a.methode === 'PATCH') return [200, testRechnung(1, 'ausgang', 1)];
    if (/^\/rechnungen\/\d+$/.test(a.pfad) && a.methode === 'DELETE') return [204, null];
    if (a.pfad === '/firmen' && a.methode === 'GET') return [200, seite([testFirma(20, 'Leuchten Beispiel KG')])];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);
const euro = (n: number) => new Intl.NumberFormat('de', { style: 'currency', currency: 'EUR', maximumFractionDigits: 2 }).format(n).replace(/\s/g, ' ');

describe('p10 p11: Rechnungen und Nachkalkulation', () => {
  it('p10 p11: Nachkalkulation zeigt Kunden- und Lieferantenrechnungen, Materialmarge und die Aufteilung je Verkäufer/Partner', async () => {
    apiAttrappe({ angemeldet: testBenutzer(MIT_RECHNUNG), routen: routen([], NK_EK) });
    appRendern('/projekte/7?abschnitt=rechnungen');
    expect(await screen.findByTestId('summe-kunden')).toHaveTextContent(euro(20000));
    expect(screen.getByTestId('summe-lieferanten')).toHaveTextContent(euro(14000));
    expect(screen.getByTestId('materialmarge')).toHaveTextContent(euro(6000));
    const aufteilung = within(screen.getByTestId('aufteilung'));
    expect(aufteilung.getByText('Elektro Beispiel GmbH')).toBeInTheDocument();
    expect(aufteilung.getByText(euro(3600))).toBeInTheDocument();
    expect(screen.getAllByTestId('rechnung-ausgang')).toHaveLength(2);
    expect(screen.getAllByTestId('rechnung-eingang')).toHaveLength(1);
    expect(within(screen.getAllByTestId('rechnung-ausgang')[1] as HTMLElement).getByText(de.rechnungen.gutschrift)).toBeInTheDocument();
    expect(screen.queryByText(de.rechnungen.ohneProvision)).not.toBeInTheDocument();
  });

  it('p10 r02: ohne preise.ek_sehen keine Lieferantenrechnungen und keine Margenwerte, sondern ein Hinweis; ohne Provision 100 % beim Verantwortlichen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(OHNE_EK), routen: routen([], NK_OHNE_EK) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=rechnungen');
    expect(await screen.findByText(de.rechnungen.ohneEk)).toBeInTheDocument();
    expect(screen.queryByTestId('materialmarge')).not.toBeInTheDocument();
    expect(screen.queryByTestId('summe-lieferanten')).not.toBeInTheDocument();
    expect(screen.queryByText(de.rechnungen.lieferantenrechnungen)).not.toBeInTheDocument();
    expect(screen.queryByText(de.rechnungen.margenanteil)).not.toBeInTheDocument();
    expect(screen.getByText(de.rechnungen.ohneProvision)).toBeInTheDocument();
    // Lieferantenrechnung ist als Art nicht wählbar
    await user.click(screen.getByRole('button', { name: de.rechnungen.erfassen }));
    const art = within(await screen.findByRole('dialog')).getByLabelText(de.rechnungen.art);
    expect(within(art).queryByText(de.rechnungen.eingang)).not.toBeInTheDocument();
  });

  it('p10: ohne Provision und ohne Verantwortlichen: Marge „nicht zugeordnet“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(MIT_RECHNUNG), routen: routen([], { ...NK_EK, aufteilung: [] }) });
    appRendern('/projekte/7?abschnitt=rechnungen');
    expect(await screen.findByText(de.rechnungen.nichtZugeordnet)).toBeInTheDocument();
  });

  it('p10 r01: ohne rechnung.bearbeiten kein Erfassen, Bearbeiten oder Löschen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], NK_EK) });
    appRendern('/projekte/7?abschnitt=rechnungen');
    await screen.findByTestId('nachkalkulation');
    expect(screen.queryByRole('button', { name: de.rechnungen.erfassen })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /bearbeiten$/ })).not.toBeInTheDocument();
  });

  it('p10: Gutschrift als negative Kundenrechnung erfassen; Rechnungsempfänger ist vorgewählt; 0 wird abgelehnt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_RECHNUNG), routen: routen(protokoll, NK_EK) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=rechnungen');
    await user.click(await screen.findByRole('button', { name: de.rechnungen.erfassen }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByText('Testbau Nord GmbH')).toBeInTheDocument();
    await user.type(dialog.getByLabelText(new RegExp(de.rechnungen.nummer)), 'GS-2026-0003');
    await user.type(dialog.getByLabelText(new RegExp(de.rechnungen.betrag.replace(/[()€]/g, '.'))), '0');
    await user.click(dialog.getByRole('button', { name: de.rechnungen.speichern }));
    expect(await dialog.findByText(de.rechnungen.pflicht.betragNull)).toBeInTheDocument();
    const betrag = dialog.getByLabelText(new RegExp(de.rechnungen.betrag.replace(/[()€]/g, '.')));
    await user.clear(betrag);
    await user.type(betrag, '-1.250,50');
    expect(dialog.getByText(de.rechnungen.gutschriftHinweis)).toBeInTheDocument();
    await user.click(dialog.getByRole('button', { name: de.rechnungen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/rechnungen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/rechnungen')[0]?.body).toEqual({
      art: 'ausgang',
      nummer: 'GS-2026-0003',
      firma_id: 5,
      projekt_id: 7,
      rechnungsdatum: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/) as unknown,
      betrag_netto: -1250.5,
    });
  });

  it('p10: Lieferantenrechnung mit EK-Recht; doppelte Nummer (409 rechnung_doppelt) wird verständlich gemeldet', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(MIT_RECHNUNG),
      routen: routen(protokoll, NK_EK, { post: [409, { code: 'rechnung_doppelt', meldung: 'x', details: { rechnung_id: 3 } }] }),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=rechnungen');
    await user.click(await screen.findByRole('button', { name: de.rechnungen.erfassen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.selectOptions(dialog.getByLabelText(de.rechnungen.art), 'eingang');
    await user.type(dialog.getByLabelText(de.rechnungen.lieferant), 'Leuchten');
    await user.click(await dialog.findByRole('listitem', { name: /Leuchten Beispiel KG/ }));
    await user.type(dialog.getByLabelText(new RegExp(de.rechnungen.nummer)), 'RE-2026-0003');
    await user.type(dialog.getByLabelText(new RegExp(de.rechnungen.betrag.replace(/[()€]/g, '.'))), '14000');
    await user.click(dialog.getByRole('button', { name: de.rechnungen.speichern }));
    expect(await dialog.findByText(de.fehler.api.rechnung_doppelt)).toBeInTheDocument();
    expect(dialog.getByText(de.rechnungen.doppeltHinweis)).toBeInTheDocument();
    expect(anfragen(protokoll, 'POST', '/rechnungen')[0]?.body).toMatchObject({ art: 'eingang', firma_id: 20, betrag_netto: 14000 });
  });

  it('p10: Bearbeiten sendet nur Geändertes ohne art; Löschen nach Rückfrage', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_RECHNUNG), routen: routen(protokoll, NK_EK) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=rechnungen');
    await user.click(await screen.findByRole('button', { name: de.rechnungen.bearbeitenFuer.replace('{{nummer}}', 'RE-2026-0001') }));
    const dialog = within(await screen.findByRole('dialog'));
    const betrag = dialog.getByLabelText(new RegExp(de.rechnungen.betrag.replace(/[()€]/g, '.')));
    await user.clear(betrag);
    await user.type(betrag, '21500');
    await user.click(dialog.getByRole('button', { name: de.rechnungen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/rechnungen/1')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/rechnungen/1')[0]?.body).toEqual({ betrag_netto: 21500 });

    await user.click(screen.getByRole('button', { name: de.rechnungen.loeschenFuer.replace('{{nummer}}', 'RE-2026-0002') }));
    const frage = within(await screen.findByRole('dialog', { name: de.rechnungen.loeschenTitel }));
    await user.click(frage.getByRole('button', { name: de.rechnungen.loeschen }));
    await waitFor(() => expect(anfragen(protokoll, 'DELETE', '/rechnungen/2')).toHaveLength(1));
  });

  it('p10: rechnung_doppelt mit einer Rechnung außerhalb dieses Projekts nennt das statt „in der Liste bearbeiten“', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(MIT_RECHNUNG),
      routen: routen([], NK_EK, { post: [409, { code: 'rechnung_doppelt', meldung: 'x', details: { rechnung_id: 99 } }] }),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=rechnungen');
    await user.click(await screen.findByRole('button', { name: de.rechnungen.erfassen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(new RegExp(de.rechnungen.nummer)), 'RE-2026-0099');
    await user.type(dialog.getByLabelText(new RegExp(de.rechnungen.betrag.replace(/[()€]/g, '.'))), '500');
    await user.click(dialog.getByRole('button', { name: de.rechnungen.speichern }));
    expect(await dialog.findByText(de.rechnungen.doppeltAnderswo)).toBeInTheDocument();
    expect(dialog.queryByText(de.rechnungen.doppeltHinweis)).not.toBeInTheDocument();
  });
});

// [P-10] [B-01] Block B: Rechnung mit Bestellung (bestellung_id) im Projekt – Auswahl aus den Bestellungen des Projekts,
// Firma passend zur Art vorgeschlagen (Kunde bzw. Lieferant), 422 bestellung_passt_nicht verständlich. Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Nachkalkulation } from '../api/typen';
import { KUNDE, testBestellungKurz } from './bestelldaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite, testProjekt, testRechnung } from './projektdaten';

const PROJEKT = testProjekt(7, 'Hallenbeleuchtung Nord', { rechnungsempfaenger: { id: 20, name: 'Andere Kundin GmbH' } });
const MIT_RECHNUNG = [...RECHTE_VERKAUF, 'rechnung.bearbeiten'];
const NK: Nachkalkulation = {
  projekt_id: 7,
  nummer: 'P-2627-007',
  kundenrechnungen: 0,
  lieferantenrechnungen: 0,
  materialmarge: 0,
  ek_sichtbar: true,
  aufteilung: [],
  rechnungen: [{ ...testRechnung(1, 'ausgang', 9000), bestellung: { id: 3, nummer: 'B-2627-003' } }],
};

function routen(protokoll: TestAnfrage[], post?: [number, unknown]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, PROJEKT];
    if (a.pfad === '/projekte/7/nachkalkulation') return [200, NK];
    if (a.pfad === '/bestellungen' && a.methode === 'GET') return [200, seite([testBestellungKurz(3), testBestellungKurz(4, { lieferstatus: 'storniert' })])];
    if (a.pfad === '/rechnungen' && a.methode === 'POST') return post ?? [201, testRechnung(4, 'eingang', 1)];
    if (/^\/rechnungen\/\d+$/.test(a.pfad) && a.methode === 'PATCH') return [200, testRechnung(1, 'ausgang', 1)];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

describe('p10 b01: Rechnung mit Bestellung', () => {
  it('p10: Lieferantenrechnung zur Bestellung – Lieferant der Bestellung wird vorgeschlagen, bestellung_id im Body; stornierte nicht wählbar', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_RECHNUNG), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=rechnungen');
    await user.click(await screen.findByRole('button', { name: de.rechnungen.erfassen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.selectOptions(dialog.getByLabelText(de.rechnungen.art), 'eingang');
    const auswahl = await dialog.findByLabelText(de.rechnungen.bestellung);
    expect(anfragen(protokoll, 'GET', '/bestellungen').at(-1)?.parameter.get('projekt_id')).toBe('7');
    expect(within(auswahl).queryByRole('option', { name: /B-2627-004/ })).not.toBeInTheDocument();
    await user.selectOptions(auswahl, '3');
    expect(dialog.getByText('Leuchten Beispiel AG')).toBeInTheDocument();
    await user.type(dialog.getByLabelText(new RegExp(de.rechnungen.nummer)), 'ER-77');
    await user.type(dialog.getByLabelText(new RegExp(de.rechnungen.betrag.replace(/[()€]/g, '.'))), '6300');
    await user.click(dialog.getByRole('button', { name: de.rechnungen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/rechnungen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/rechnungen')[0]?.body).toMatchObject({ art: 'eingang', firma_id: 9, bestellung_id: 3, projekt_id: 7 });
  });

  it('p10: Kundenrechnung – Kunde der Bestellung ersetzt den Rechnungsempfänger als Vorschlag; 422 bestellung_passt_nicht verständlich', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_RECHNUNG), routen: routen(protokoll, [422, { code: 'bestellung_passt_nicht', meldung: 'x', details: null }]) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=rechnungen');
    await user.click(await screen.findByRole('button', { name: de.rechnungen.erfassen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.selectOptions(await dialog.findByLabelText(de.rechnungen.bestellung), '3');
    expect(dialog.getByText(KUNDE.name)).toBeInTheDocument();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.andereFirma }));
    expect(dialog.queryByTestId('bestellung-firma-hinweis')).not.toBeInTheDocument();
    await user.type(dialog.getByLabelText(new RegExp(de.rechnungen.nummer)), 'AR-1');
    await user.type(dialog.getByLabelText(new RegExp(de.rechnungen.betrag.replace(/[()€]/g, '.'))), '100');
    await user.selectOptions(dialog.getByLabelText(de.rechnungen.bestellung), '');
    await user.selectOptions(dialog.getByLabelText(de.rechnungen.bestellung), '3');
    await user.click(dialog.getByRole('button', { name: de.rechnungen.speichern }));
    expect(await dialog.findByText(de.fehler.api.bestellung_passt_nicht)).toBeInTheDocument();
  });

  it('p10 b01: Liste zeigt die Bestellung zur Rechnung mit Link; Bestellung entfernen sendet bestellung_id null', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_RECHNUNG), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=rechnungen');
    expect(await screen.findByTestId('rechnung-bestellung')).toHaveAttribute('href', '/bestellungen/3');
    await user.click(screen.getByRole('button', { name: de.rechnungen.bearbeitenFuer.replace('{{nummer}}', testRechnung(1, 'ausgang', 9000).nummer) }));
    const dialog = within(await screen.findByRole('dialog'));
    const auswahl = await dialog.findByLabelText(de.rechnungen.bestellung);
    await waitFor(() => expect(auswahl).toHaveValue('3'));
    await user.selectOptions(auswahl, '');
    await user.click(dialog.getByRole('button', { name: de.rechnungen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/rechnungen/1')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/rechnungen/1')[0]?.body).toEqual({ bestellung_id: null });
  });
});

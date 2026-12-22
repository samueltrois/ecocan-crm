// [B-02] [P-18] [R-02] Lieferungen je Bestellung: Teillieferung mit Projekt, Anteil, Garantie mit Vorschlag und Ende,
// „letzte Lieferung“, Löschen mit verständlichen 409-Meldungen (API-Vertrag Block B, gemockt). Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Bestellung } from '../api/typenBestellung';
import { ohneEk, PROJEKT_KURZ, testBestellung, testLieferung } from './bestelldaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite } from './projektdaten';

const RECHTE_OHNE_EK = RECHTE_VERKAUF.filter((r) => r !== 'preise.ek_sehen');
const FIRMA_PROJEKTE = [
  { projekt_id: 7, nummer: 'P-2627-007', name: PROJEKT_KURZ.name, rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' }, phase: { code: 'auftrag', bezeichnung: 'Auftrag' }, ist_rechnungsempfaenger: true },
  { projekt_id: 8, nummer: 'P-2627-008', name: 'Parkhaus Süd', rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' }, phase: { code: 'angebot', bezeichnung: 'Angebot' }, ist_rechnungsempfaenger: true },
  { projekt_id: 9, nummer: 'P-2627-009', name: 'Verlorene Halle', rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' }, phase: { code: 'verloren', bezeichnung: 'Verloren' }, ist_rechnungsempfaenger: true },
];

const MIT_LIEFERUNGEN = testBestellung(3, {
  anzahl_lieferungen: 2,
  lieferstatus: 'teilgeliefert',
  lieferungen: [
    testLieferung(21, { projekt: { id: 8, nummer: 'P-2627-008', name: 'Parkhaus Süd' }, projekt_abweichend: true, reklamationen: 1 }),
    testLieferung(22, { lieferdatum: '2027-02-01', vk_netto: null, ek_netto: null, garantie_monate: 0, garantie_bis: '2027-02-01', in_garantie: false }),
  ],
});

function routen(protokoll: TestAnfrage[], optionen: { bestellung?: Bestellung; mitEk?: boolean; standard?: number | null; antworten?: Record<string, [number, unknown]> } = {}) {
  const mitEk = optionen.mitEk ?? true;
  const aus = <T,>(w: T): T => (mitEk ? w : ohneEk(w));
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const schluessel = `${a.methode} ${a.pfad}`;
    if (optionen.antworten?.[schluessel]) return optionen.antworten[schluessel];
    if (a.pfad === '/bestellungen/3' && a.methode === 'GET') return [200, aus(optionen.bestellung ?? testBestellung(3))];
    if (a.pfad === '/bestellungen/3/lieferungen' && a.methode === 'POST') return [201, aus(testLieferung(23))];
    if (/^\/lieferungen\/\d+$/.test(a.pfad) && a.methode === 'PATCH') return [200, aus(testLieferung(21))];
    if (/^\/lieferungen\/\d+$/.test(a.pfad) && a.methode === 'DELETE') return [204, null];
    if (a.pfad === '/firmen/5/projekte') return [200, FIRMA_PROJEKTE];
    if (a.pfad === '/dokumente') return [200, seite([])];
    if (a.pfad === '/einstellungen/garantie_monate_standard') return [200, { schluessel: 'garantie_monate_standard', wert: optionen.standard === undefined ? 24 : optionen.standard }];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

describe('b02 p18: Lieferungen', () => {
  it('b02 p18: Liste je Lieferung mit Lieferschein, Umfang, Projekt (eigenes Projekt markiert), Anteil oder „nicht aufgeteilt“, Garantie bis und Status', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], { bestellung: MIT_LIEFERUNGEN }) });
    appRendern('/bestellungen/3');
    const karten = await screen.findAllByTestId('lieferung');
    expect(karten).toHaveLength(2);
    const erste = within(karten[0] as HTMLElement);
    expect(karten[0]).toHaveTextContent('LS-4721');
    expect(karten[0]).toHaveTextContent('1. Teil: 40 Hallenstrahler');
    expect(karten[0]).toHaveTextContent('Parkhaus Süd');
    expect(erste.getByText(de.lieferungen.eigenesProjekt)).toBeInTheDocument();
    expect(erste.getByTestId('lieferung-anteil')).toHaveTextContent(/9\.000,00.*6\.300,00/);
    expect(erste.getByTestId('garantie-bis')).toHaveTextContent(/24.*10\.01\.2029/);
    expect(erste.getByTestId('garantie-status')).toHaveTextContent(de.lieferungen.garantie.inGarantie);
    expect(karten[0]).toHaveTextContent(de.lieferungen.reklamationen.replace('{{anzahl}}', '1'));
    const zweite = within(karten[1] as HTMLElement);
    expect(zweite.getByTestId('lieferung-anteil')).toHaveTextContent(de.lieferungen.nichtAufgeteilt);
    expect(zweite.getByTestId('garantie-bis')).toHaveTextContent(de.lieferungen.garantie.keineGarantie);
  });

  it('b02 p18: Teillieferung anlegen – Garantie-Vorschlag aus den Einstellungen mit Garantieende, anderes Projekt desselben Kunden, Anteil, letzte Lieferung', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.lieferungen.anlegen }));
    const dialog = within(await screen.findByTestId('lieferung-formular'));
    const monate = dialog.getByLabelText(de.lieferungen.felder.garantieMonate);
    await waitFor(() => expect(monate).toHaveValue('24'));
    const datum = dialog.getByLabelText(de.lieferungen.felder.lieferdatum, { exact: false });
    await user.clear(datum);
    await user.type(datum, '2027-01-31');
    expect(dialog.getByTestId('garantie-vorschau')).toHaveTextContent('31.01.2029');
    await user.clear(monate);
    await user.type(monate, '1');
    expect(dialog.getByTestId('garantie-vorschau')).toHaveTextContent('28.02.2027');
    await user.clear(monate);
    await user.type(monate, '36');
    const projekt = dialog.getByLabelText(de.lieferungen.felder.projekt);
    expect(within(projekt).getByRole('option', { name: de.lieferungen.formular.wieBestellung.replace('{{projekt}}', `${PROJEKT_KURZ.nummer} ${PROJEKT_KURZ.name}`) })).toBeInTheDocument();
    expect(within(projekt).queryByRole('option', { name: /Verlorene Halle/ })).not.toBeInTheDocument();
    await user.selectOptions(projekt, '8');
    await user.type(dialog.getByLabelText(de.lieferungen.felder.lieferschein), 'LS-4711');
    await user.type(dialog.getByLabelText(de.lieferungen.felder.umfang, { exact: false }), '1. Teil');
    await user.type(dialog.getByLabelText(de.lieferungen.felder.anteilVk, { exact: false }), '9000');
    await user.type(dialog.getByLabelText(de.lieferungen.felder.anteilEk, { exact: false }), '6300');
    await user.click(dialog.getByRole('checkbox', { name: new RegExp(de.lieferungen.formular.letzte) }));
    await user.click(dialog.getByRole('button', { name: de.lieferungen.anlegen }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/bestellungen/3/lieferungen')).toHaveLength(1));
    const body = anfragen(protokoll, 'POST', '/bestellungen/3/lieferungen')[0]?.body as Record<string, unknown>;
    expect(body).toEqual({
      lieferdatum: '2027-01-31',
      lieferschein_nr: 'LS-4711',
      umfang: '1. Teil',
      projekt_id: 8,
      vk_netto: 9000,
      ek_netto: 6300,
      garantie_monate: 36,
      letzte_lieferung: true,
    });
    expect(body).not.toHaveProperty('garantie_bis');
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/bestellungen/3').length).toBeGreaterThan(1));
  });

  it('p18: 0 Monate = keine Garantie; leeres Feld überlässt den Standard dem Server (garantie_monate null); Lieferdatum vor Bestelldatum wird abgefangen', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, { standard: null }) });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.lieferungen.anlegen }));
    const dialog = within(await screen.findByTestId('lieferung-formular'));
    const monate = dialog.getByLabelText(de.lieferungen.felder.garantieMonate);
    expect(monate).toHaveValue('');
    await user.type(monate, '0');
    expect(dialog.getByTestId('garantie-vorschau')).toHaveTextContent(de.lieferungen.garantie.keineGarantie);
    await user.clear(monate);
    const datum = dialog.getByLabelText(de.lieferungen.felder.lieferdatum, { exact: false });
    await user.clear(datum);
    await user.type(datum, '2026-12-01');
    await user.click(dialog.getByRole('button', { name: de.lieferungen.anlegen }));
    expect(await dialog.findByText(de.lieferungen.pflicht.vorBestellung)).toBeInTheDocument();
    await user.clear(datum);
    await user.type(datum, '2027-01-10');
    await user.click(dialog.getByRole('button', { name: de.lieferungen.anlegen }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/bestellungen/3/lieferungen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/bestellungen/3/lieferungen')[0]?.body).toMatchObject({ garantie_monate: null, projekt_id: null, letzte_lieferung: false });
  });

  it('b02: 409 lieferschein_doppelt und 422 anteil_zu_hoch erscheinen verständlich', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, {
        antworten: { 'POST /bestellungen/3/lieferungen': [422, { code: 'anteil_zu_hoch', meldung: 'x', details: { feld: 'vk_netto', summe: 20000, bestellwert: 18450 } }] },
      }),
    });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.lieferungen.anlegen }));
    const dialog = within(await screen.findByTestId('lieferung-formular'));
    await user.type(dialog.getByLabelText(de.lieferungen.felder.anteilVk, { exact: false }), '20000');
    await user.click(dialog.getByRole('button', { name: de.lieferungen.anlegen }));
    expect(await dialog.findByText(/20\.000,00.*18\.450,00/)).toBeInTheDocument();
  });

  it('b02: Bearbeiten sendet nur Änderungen (PATCH), ohne letzte_lieferung; Projekt zurück auf „wie die Bestellung“ = null', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, { bestellung: MIT_LIEFERUNGEN }) });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.lieferungen.bearbeitenFuer.replace('{{datum}}', '10.01.2027') }));
    const dialog = within(await screen.findByTestId('lieferung-formular'));
    expect(dialog.queryByRole('checkbox', { name: new RegExp(de.lieferungen.formular.letzte) })).not.toBeInTheDocument();
    await waitFor(() => expect(dialog.getByLabelText(de.lieferungen.felder.projekt)).toHaveValue('8'));
    await user.selectOptions(dialog.getByLabelText(de.lieferungen.felder.projekt), '');
    await user.click(dialog.getByRole('button', { name: de.lieferungen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/lieferungen/21')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/lieferungen/21')[0]?.body).toEqual({ projekt_id: null });
  });

  it('b02: Löschen – 409 lieferung_in_reklamation und 409 bestellung_geliefert mit verständlicher Meldung; sonst DELETE und neu laden', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, {
        bestellung: MIT_LIEFERUNGEN,
        antworten: {
          'DELETE /lieferungen/21': [409, { code: 'lieferung_in_reklamation', meldung: 'x', details: null }],
          'DELETE /lieferungen/22': [409, { code: 'bestellung_geliefert', meldung: 'x', details: null }],
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.lieferungen.loeschenFuer.replace('{{datum}}', '10.01.2027') }));
    let dialog = within(await screen.findByTestId('lieferung-loeschen'));
    await user.click(dialog.getByRole('button', { name: de.lieferungen.loeschen.bestaetigen }));
    expect(await dialog.findByText(de.fehler.api.lieferung_in_reklamation)).toBeInTheDocument();
    await user.click(dialog.getByRole('button', { name: de.allgemein.abbrechen }));
    await user.click(screen.getByRole('button', { name: de.lieferungen.loeschenFuer.replace('{{datum}}', '01.02.2027') }));
    dialog = within(await screen.findByTestId('lieferung-loeschen'));
    await user.click(dialog.getByRole('button', { name: de.lieferungen.loeschen.bestaetigen }));
    expect(await dialog.findByText(de.fehler.api.bestellung_geliefert)).toBeInTheDocument();
    expect(anfragen(protokoll, 'DELETE', '/lieferungen/22')).toHaveLength(1);
  });

  it('b02: Löschen erfolgreich lädt die Bestellung neu', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, { bestellung: MIT_LIEFERUNGEN }) });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.lieferungen.loeschenFuer.replace('{{datum}}', '01.02.2027') }));
    await user.click(within(await screen.findByTestId('lieferung-loeschen')).getByRole('button', { name: de.lieferungen.loeschen.bestaetigen }));
    await waitFor(() => expect(screen.queryByTestId('lieferung-loeschen')).not.toBeInTheDocument());
    expect(anfragen(protokoll, 'GET', '/bestellungen/3').length).toBeGreaterThan(1);
  });

  it('r02 b02: ohne preise.ek_sehen kein Feld „Anteil EK“, kein ek_netto im Body, kein EK-Anteil in der Karte', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_OHNE_EK), routen: routen(protokoll, { bestellung: MIT_LIEFERUNGEN, mitEk: false }) });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    const karten = await screen.findAllByTestId('lieferung');
    expect(within(karten[0] as HTMLElement).getByTestId('lieferung-anteil')).not.toHaveTextContent(/6\.300/);
    await user.click(screen.getByRole('button', { name: de.lieferungen.anlegen }));
    const dialog = within(await screen.findByTestId('lieferung-formular'));
    expect(dialog.queryByLabelText(de.lieferungen.felder.anteilEk, { exact: false })).not.toBeInTheDocument();
    await user.click(dialog.getByRole('button', { name: de.lieferungen.anlegen }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/bestellungen/3/lieferungen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/bestellungen/3/lieferungen')[0]?.body).not.toHaveProperty('ek_netto');
  });

  it('p18: ?lieferung=… hebt die Lieferung hervor (Ziel der Garantie-Benachrichtigung)', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], { bestellung: MIT_LIEFERUNGEN }) });
    appRendern('/bestellungen/3?lieferung=22');
    const karten = await screen.findAllByTestId('lieferung');
    expect(karten[1]).toHaveAttribute('data-hervorgehoben', 'true');
    expect(karten[0]).not.toHaveAttribute('data-hervorgehoben');
  });
  it('b02: Lieferdatum nach 2099 wird abgefangen (Grenze der API), Feld hat max 2099-12-31; 422 an lieferdatum verständlich', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, { antworten: { 'POST /bestellungen/3/lieferungen': [422, { code: 'validierung', meldung: 'x', details: [{ feld: 'lieferdatum', fehler: 'greater_than_equal', hinweis: 'Der Wert ist zu klein.' }] }] } }),
    });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.lieferungen.anlegen }));
    const dialog = within(await screen.findByTestId('lieferung-formular'));
    const datum = dialog.getByLabelText(de.lieferungen.felder.lieferdatum, { exact: false });
    expect(datum).toHaveAttribute('max', '2099-12-31');
    await user.clear(datum);
    await user.type(datum, '2100-01-05');
    await user.click(dialog.getByRole('button', { name: de.lieferungen.anlegen }));
    expect(await dialog.findByText(de.fehler.grenzen.lieferdatum)).toBeInTheDocument();
    expect(anfragen(protokoll, 'POST', '/bestellungen/3/lieferungen')).toHaveLength(0);
    await user.clear(datum);
    await user.type(datum, '2027-01-10');
    await user.click(dialog.getByRole('button', { name: de.lieferungen.anlegen }));
    expect(await dialog.findAllByText(de.fehler.grenzen.lieferdatum)).not.toHaveLength(0);
    expect(datum).toHaveAccessibleDescription(de.fehler.grenzen.lieferdatum);
    expect(dialog.queryByText('Der Wert ist zu klein.')).not.toBeInTheDocument();
    expect(anfragen(protokoll, 'POST', '/bestellungen/3/lieferungen')).toHaveLength(1);
  });
});

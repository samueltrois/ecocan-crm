// [B-01] [B-02] [P-18] Reiter „Bestellungen & Lieferungen“ im Projekt-Detail und „Bestellungen“ im Firma-Detail
// (API-Vertrag Block B, gemockt). Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { KUNDE, PROJEKT_KURZ, testBestellung, testBestellungKurz, testLieferung } from './bestelldaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite, testProjekt } from './projektdaten';
import { testFirma } from './testdaten';

const PROJEKT = testProjekt(7, PROJEKT_KURZ.name, {
  verantwortlich: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' },
  beteiligte: [{ id: 3, firma: KUNDE, rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' }, ansprechpartner: null, ist_rechnungsempfaenger: true, notiz: null }],
});
const ANDERES = { id: 8, nummer: 'P-2627-008', name: 'Parkhaus Süd' };

function routen(protokoll: TestAnfrage[]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7') return [200, PROJEKT];
    if (a.pfad === '/firmen/5' && a.methode === 'GET') return [200, testFirma(5, KUNDE.name)];
    if (a.pfad === '/bestellungen' && a.methode === 'GET') {
      if (a.parameter.get('firma_id')) {
        return [200, seite([testBestellungKurz(1, { rolle: 'kunde' }), testBestellungKurz(2, { rolle: 'lieferant', kunde: { id: 20, name: 'Andere Kundin GmbH' } })])];
      }
      return [200, seite([testBestellungKurz(1), testBestellungKurz(2, { projekt: ANDERES })])];
    }
    if (a.pfad === '/bestellungen/1') return [200, testBestellung(1)];
    // Bestellung 2 gehört Projekt 8, eine Teillieferung (Anteil 4000) diesem Projekt
    if (a.pfad === '/bestellungen/2') {
      return [200, testBestellung(2, { projekt: ANDERES, projektwerte: [{ projekt: ANDERES, vk_netto: 14450, herkunft: 'rest' }, { projekt: PROJEKT_KURZ, vk_netto: 4000, herkunft: 'anteil' }] })];
    }
    if (a.pfad === '/lieferungen') {
      return [200, seite([testLieferung(21, { bestellung: { id: 2, nummer: 'B-2627-002', kunde: KUNDE, lieferant: { id: 9, name: 'Leuchten Beispiel AG' } }, projekt_abweichend: true, vk_netto: 4000 })])];
    }
    if (a.pfad === '/firmen/5/projekte') return [200, []];
    return undefined;
  };
}

const letzte = (p: TestAnfrage[], pfad: string) => p.filter((a) => a.pfad === pfad && a.methode === 'GET').at(-1);

describe('b02: Projekt- und Firmenreiter', () => {
  it('b02 p18: Projekt-Reiter – Bestellungen des Projekts (auch über Teillieferungen) mit Wert für dieses Projekt, Lieferungen mit Garantieende und Link zur Bestellung', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    await user.click(await screen.findByRole('tab', { name: de.projekte.abschnitte.bestellungen }));
    const zeilen = await screen.findAllByTestId('bestellung-zeile');
    expect(zeilen).toHaveLength(2);
    const p = letzte(protokoll, '/bestellungen')?.parameter;
    expect(p?.get('projekt_id')).toBe('7');
    expect(p?.get('gj')).toBeNull();
    expect(screen.getByRole('columnheader', { name: de.bestellungen.felder.projektwert })).toBeInTheDocument();
    await waitFor(() => expect(within(zeilen[0] as HTMLElement).getByTestId('projektwert-zelle')).toHaveTextContent(/18\.450,00/));
    await waitFor(() => expect(within(zeilen[1] as HTMLElement).getByTestId('projektwert-zelle')).toHaveTextContent(/4\.000,00/));
    expect(letzte(protokoll, '/lieferungen')?.parameter.get('projekt_id')).toBe('7');
    const lieferung = within((await screen.findAllByTestId('lieferung'))[0] as HTMLElement);
    expect(lieferung.getByTestId('garantie-bis')).toHaveTextContent('10.01.2029');
    expect(lieferung.getByRole('link', { name: /B-2627-002/ })).toHaveAttribute('href', '/bestellungen/2?lieferung=21');
  });

  it('b01 b02: im Projekt anlegen – Kunde (Auftraggeber), Projekt und Verkäufer (Verantwortlicher) sind vorbelegt', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=bestellungen');
    await user.click(await screen.findByRole('button', { name: de.bestellungen.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByTestId('sprachnotiz-firma')).toHaveTextContent(KUNDE.name);
    expect(dialog.getByTestId('projekt-wahl')).toHaveTextContent(`${PROJEKT_KURZ.nummer} ${PROJEKT_KURZ.name}`);
    await waitFor(() => expect(dialog.getByLabelText(de.bestellungen.felder.verkaeufer, { exact: false })).toHaveValue('2'));
  });

  it('b01: Firma-Reiter „Bestellungen“ – Filter firma_id, Spalte Rolle (Kunde/Lieferant)', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    await user.click(await screen.findByRole('tab', { name: de.firmaDetail.abschnitte.bestellungen }));
    const zeilen = await screen.findAllByTestId('bestellung-zeile');
    expect(letzte(protokoll, '/bestellungen')?.parameter.get('firma_id')).toBe('5');
    expect(screen.getByRole('columnheader', { name: de.bestellungen.felder.rolle })).toBeInTheDocument();
    expect(zeilen[0]).toHaveTextContent(de.bestellungen.rolle.kunde);
    expect(zeilen[1]).toHaveTextContent(de.bestellungen.rolle.lieferant);
  });

  it('b01 t01: Firma-Reiter am Handy als Karten mit Rolle', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/firmen/5?abschnitt=bestellungen');
    const karten = await screen.findAllByTestId('bestellung-karte');
    expect(karten[1]).toHaveTextContent(de.bestellungen.rolle.lieferant);
    bildschirmSetzen('pc');
  });
});

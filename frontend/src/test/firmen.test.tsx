import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, auswahlBereit, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';

const FIRMEN = [
  testFirma(1, 'Muster Licht GmbH', {
    typen: [
      { code: 'kunde', bezeichnung: 'Kunde' },
      { code: 'lieferant', bezeichnung: 'Lieferant' },
    ],
    klassifizierung: { code: 'a', bezeichnung: 'A' },
    konzern: { id: 3, name: 'Muster Holding' },
    telefon: '+43123',
  }),
  testFirma(2, 'Beispiel Bau AG', { status: { code: 'angebot', bezeichnung: 'Angebot' } }),
];

function routen(protokoll: TestAnfrage[]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    if (a.pfad === '/firmen' && a.methode === 'GET') {
      protokoll.push(a);
      return [200, { eintraege: FIRMEN, gesamt: 120, seite: Number(a.parameter.get('seite') ?? 1), pro_seite: 50 }];
    }
    if (a.pfad === '/konzerne') {
      return [200, { eintraege: [{ id: 3, name: 'Muster Holding', notiz: null, anzahl_firmen: 1 }], gesamt: 1, seite: 1, pro_seite: 200 }];
    }
    return undefined;
  };
}

const letzte = (p: TestAnfrage[]) => p[p.length - 1]?.parameter;

describe('k01 k08 k11 k12: Firmenliste mit Suche und Filtern', () => {
  it('k01 k08 k11: zeigt Typen (mehrere), Status, A/B/C, Konzern und Telefon', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/firmen');
    expect(await screen.findByRole('heading', { level: 1, name: de.ansichten.firmen.titel })).toBeInTheDocument();
    const zeilen = await screen.findAllByTestId('firma-zeile');
    const erste = within(zeilen[0] as HTMLElement);
    expect(erste.getByRole('link', { name: 'Muster Licht GmbH' })).toHaveAttribute('href', '/firmen/1');
    expect(erste.getByText('Kunde')).toBeInTheDocument();
    expect(erste.getByText('Lieferant')).toBeInTheDocument();
    expect(erste.getByText('Interesse')).toBeInTheDocument();
    expect(erste.getByText('A')).toBeInTheDocument();
    expect(erste.getByRole('link', { name: 'Muster Holding' })).toHaveAttribute('href', '/konzerne/3');
    expect(erste.getByRole('link', { name: '+43123' })).toHaveAttribute('href', 'tel:+43123');
    expect(screen.getByText('120 Einträge')).toBeInTheDocument();
  });

  it('k01 k08 k11 k12 k06: Filter werden als Codes an GET /firmen übergeben', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen');
    await screen.findAllByTestId('firma-zeile');

    await user.selectOptions(await auswahlBereit(screen.getByLabelText(de.firmen.filter.typ)), 'lieferant');
    await user.selectOptions(await auswahlBereit(screen.getByLabelText(de.firmen.filter.status)), 'angebot');
    await user.selectOptions(await auswahlBereit(screen.getByLabelText(de.firmen.filter.klassifizierung)), 'b');
    await user.selectOptions(await auswahlBereit(screen.getByLabelText(de.firmen.filter.leadQuelle)), 'messe');
    await waitFor(() => expect(screen.getByLabelText(de.firmen.filter.konzern)).toHaveTextContent('Muster Holding'));
    await user.selectOptions(screen.getByLabelText(de.firmen.filter.konzern), '3');

    await waitFor(() => {
      const p = letzte(protokoll);
      expect(p?.get('typ')).toBe('lieferant');
      expect(p?.get('status')).toBe('angebot');
      expect(p?.get('klassifizierung')).toBe('b');
      expect(p?.get('lead_quelle')).toBe('messe');
      expect(p?.get('konzern_id')).toBe('3');
    });
  });

  it('k01: Suche wird entprellt gesendet; Betreuer „ich“ setzt die eigene betreuer_id', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen');
    await screen.findAllByTestId('firma-zeile');

    await user.type(screen.getByLabelText(de.firmen.suche, { exact: false }), 'muster');
    await waitFor(() => expect(letzte(protokoll)?.get('suche')).toBe('muster'));
    expect(protokoll.some((a) => a.parameter.get('suche') === 'm')).toBe(false);

    await user.selectOptions(screen.getByLabelText(de.firmen.filter.betreuer), 'ich');
    await waitFor(() => expect(letzte(protokoll)?.get('betreuer_id')).toBe('1'));
  });

  it('k09 r02: Betreuer-Filter nach einer anderen Person (GET /benutzer/auswahl)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen');
    await screen.findAllByTestId('firma-zeile');
    const feld = screen.getByLabelText(de.firmen.filter.betreuer);
    await waitFor(() => expect(feld).toHaveTextContent('Anna Beispiel (AB)'));
    await user.selectOptions(feld, '2');
    await waitFor(() => expect(letzte(protokoll)?.get('betreuer_id')).toBe('2'));
  });

  it('k01: Seitenblättern fragt die nächste Seite an', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen');
    await screen.findAllByTestId('firma-zeile');
    await user.click(screen.getByRole('button', { name: de.liste.weiter }));
    await waitFor(() => expect(letzte(protokoll)?.get('seite')).toBe('2'));
  });

  it('k04: Verkauf ohne firma.anlegen sieht „Firma vorschlagen“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/firmen');
    const hauptbereich = within(await screen.findByRole('main'));
    expect(await hauptbereich.findByRole('link', { name: de.firmaAnlegen.aktionVorschlagen })).toHaveAttribute('href', '/firmen/neu');
  });

  it('k01 t01: am Handy erscheinen Karten statt Tabelle', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/firmen');
    await screen.findAllByTestId('firma-zeile');
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });
});

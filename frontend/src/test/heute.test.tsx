import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { lokalesDatum } from '../werkzeuge/datum';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

// Synthetische Testdaten. Server-Reihenfolge absichtlich NICHT alphabetisch.
const EINTRAEGE = [
  { firma_id: 11, name: 'Zeta Licht GmbH', naechster_kontakt: '2026-12-01', ueberfaellig_tage: 20, status: { code: 'angebot', bezeichnung: 'Angebot' }, status_sortierung: 10, klassifizierung: { code: 'a', bezeichnung: 'A' }, klassifizierung_code: 'a', telefon: '+43111222333', betreuer_id: 1 },
  { firma_id: 12, name: 'Alpha Bau AG', naechster_kontakt: '2026-12-21', ueberfaellig_tage: 0, status: { code: 'chance', bezeichnung: 'Chance' }, status_sortierung: 20, klassifizierung: null, klassifizierung_code: null, telefon: null, betreuer_id: 2 },
  { firma_id: 13, name: 'Beta Gemeinde', naechster_kontakt: '2026-11-01', ueberfaellig_tage: 50, status: { code: 'kontakt_halten', bezeichnung: 'Kontakt halten' }, status_sortierung: 40, klassifizierung: { code: 'c', bezeichnung: 'C-Kunde' }, klassifizierung_code: 'c', telefon: '+43999', betreuer_id: 1 },
];

function routen(protokoll: TestAnfrage[]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/heute-anrufen') {
      return [200, { eintraege: EINTRAEGE, gesamt: 3, seite: 1, pro_seite: 100 }];
    }
    if (a.pfad.startsWith('/firmen/') && a.methode === 'PATCH') {
      return [200, { id: 11 }];
    }
    return undefined;
  };
}

describe('k09: Heute anrufen [K-09] [K-08]', () => {
  it('k09: zeigt fällige Firmen in der Reihenfolge des Servers mit Status, Datum und Telefon-Link', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/');

    expect(await screen.findByRole('heading', { level: 1, name: de.ansichten.heute.titel })).toBeInTheDocument();
    const karten = await screen.findAllByTestId('heute-eintrag');
    expect(karten.map((k) => k.getAttribute('data-firma-id'))).toEqual(['11', '12', '13']);

    const erste = within(karten[0] as HTMLElement);
    expect(erste.getByRole('link', { name: 'Zeta Licht GmbH' })).toHaveAttribute('href', '/firmen/11');
    expect(erste.getByText('Angebot')).toBeInTheDocument();
    expect(erste.getByText('A')).toBeInTheDocument(); // Klassifizierung als Bezeichnung
    expect(erste.getByText(/01\.12\.2026/)).toBeInTheDocument();
    expect(erste.getByText(/20 Tage überfällig/)).toBeInTheDocument();
    const tel = erste.getByRole('link', { name: /\+43111222333/ });
    expect(tel).toHaveAttribute('href', 'tel:+43111222333');
    expect(within(karten[1] as HTMLElement).getByText(de.heute.keinTelefon)).toBeInTheDocument();
    // [K-11] Bezeichnung kommt vom Server ({code, bezeichnung}), nicht aus der Auswahlliste
    expect(within(karten[2] as HTMLElement).getByText('C-Kunde')).toBeInTheDocument();
  });

  it('k09: „Nur meine“ fragt mit der eigenen Benutzer-ID an', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/');
    await screen.findAllByTestId('heute-eintrag');
    expect(protokoll.find((a) => a.pfad === '/heute-anrufen')?.parameter.get('benutzer')).toBeNull();

    await user.click(screen.getByText(de.heute.nurMeine));
    await waitFor(() =>
      expect(protokoll.some((a) => a.pfad === '/heute-anrufen' && a.parameter.get('benutzer') === '1')).toBe(true),
    );
  });

  it('k09 k08: „nächster Kontakt“ verschieben sendet PATCH mit lokalem Datum und blendet den Eintrag aus', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/');
    await screen.findAllByTestId('heute-eintrag');

    await user.click(screen.getByRole('button', { name: 'Nächsten Kontakt für Zeta Licht GmbH verschieben' }));
    await user.click(await screen.findByRole('button', { name: de.heute.inEinerWoche }));

    await waitFor(() => expect(protokoll.some((a) => a.methode === 'PATCH')).toBe(true));
    const patch = protokoll.find((a) => a.methode === 'PATCH');
    expect(patch?.pfad).toBe('/firmen/11');
    expect(patch?.body).toEqual({ naechster_kontakt: lokalesDatum(7) });
    await waitFor(() => expect(screen.getAllByTestId('heute-eintrag')).toHaveLength(2));
    expect(screen.getByRole('status')).toHaveTextContent('Zeta Licht GmbH');
  });

  it('k09: ohne Recht firma.bearbeiten gibt es keinen Verschieben-Knopf', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.vorschlagen']), routen: routen([]) });
    appRendern('/');
    await screen.findAllByTestId('heute-eintrag');
    expect(screen.queryByRole('button', { name: /verschieben/ })).not.toBeInTheDocument();
  });

  it('k09: leere Liste zeigt einen Hinweis', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => (a.pfad === '/heute-anrufen' ? [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 100 }] : undefined),
    });
    appRendern('/');
    expect(await screen.findByText(de.heute.leer)).toBeInTheDocument();
  });

  it('k09 t01: am Handy (375 px) sind Telefon-Link und Sprachnotiz-Knopf da', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/');
    const karten = await screen.findAllByTestId('heute-eintrag');
    expect(within(karten[0] as HTMLElement).getByRole('link', { name: /\+43111222333/ })).toHaveAttribute('href', 'tel:+43111222333');
    expect(screen.getByRole('button', { name: de.sprachnotiz.knopf })).toBeInTheDocument();
  });
});

describe('k09: lokales Datum', () => {
  it('k09: lokalesDatum nutzt den lokalen Kalendertag, nicht UTC', () => {
    const kurzVorMitternacht = new Date(2026, 11, 31, 23, 59);
    expect(lokalesDatum(0, 0, kurzVorMitternacht)).toBe('2026-12-31');
    expect(lokalesDatum(1, 0, kurzVorMitternacht)).toBe('2027-01-01');
    expect(lokalesDatum(0, 1, new Date(2027, 0, 15))).toBe('2027-02-15');
  });
});

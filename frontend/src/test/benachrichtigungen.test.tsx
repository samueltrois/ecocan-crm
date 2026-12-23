import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Benachrichtigung, FreigabeAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

// Synthetische Testdaten
function nachricht(id: number, extra: Partial<Benachrichtigung> = {}): Benachrichtigung {
  return {
    id,
    art: 'website_anfrage',
    titel: `Neue Website-Anfrage ${id}`,
    text: 'Beispiel Leuchten GmbH',
    bezug_tabelle: 'lead',
    bezug_id: 40 + id,
    projekt_id: null,
    erstellt_am: '2026-12-21T09:00:00Z',
    gelesen_am: null,
    ...extra,
  };
}

function routen(protokoll: TestAnfrage[], start = 2, gelesen404 = false) {
  let ungelesen = start;
  const liste = [nachricht(1), nachricht(2, { art: 'freigabe_entschieden', bezug_tabelle: 'freigabe', bezug_id: 9, titel: 'Vorschlag freigegeben' })];
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/benachrichtigungen/anzahl') return [200, { ungelesen }];
    if (a.pfad === '/benachrichtigungen') return [200, { eintraege: liste, gesamt: liste.length, seite: 1, pro_seite: 20 }];
    const gelesen = /^\/benachrichtigungen\/(\d+)\/gelesen$/.exec(a.pfad);
    if (gelesen && a.methode === 'POST') {
      if (gelesen404) return [404, { code: 'nicht_gefunden', meldung: 'x', details: null }];
      ungelesen = Math.max(0, ungelesen - 1);
      return [200, { ...nachricht(Number(gelesen[1])), gelesen_am: '2026-12-21T10:00:00Z' }];
    }
    if (a.pfad === '/benachrichtigungen/alle-gelesen') {
      ungelesen = 0;
      return [200, { markiert: 2 }];
    }
    if (a.pfad === '/leads') return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 20 }];
    return undefined;
  };
}

describe('k04 k20: Benachrichtigungen (Glocke)', () => {
  it('k04 k20: Glocke zeigt die Anzahl ungelesener, Klick öffnet die Liste', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const glocke = await screen.findByRole('button', { name: 'Benachrichtigungen, 2 ungelesen' });
    await user.click(glocke);
    const liste = within(await screen.findByTestId('benachrichtigungen-liste'));
    expect(await liste.findByText('Neue Website-Anfrage 1')).toBeInTheDocument();
    expect(protokoll.find((a) => a.pfad === '/benachrichtigungen')?.parameter.get('filter')).toBe('ungelesen');
  });

  it('k20: Klick auf eine Website-Anfrage markiert sie gelesen und öffnet den Lead', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await user.click(await screen.findByRole('button', { name: 'Benachrichtigungen, 2 ungelesen' }));
    await user.click(await screen.findByRole('button', { name: 'Neue Website-Anfrage 1 öffnen' }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/benachrichtigungen/1/gelesen' && a.methode === 'POST')).toBe(true));
    expect(await screen.findByRole('heading', { level: 1, name: de.ansichten.leads.titel })).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Benachrichtigungen, 1 ungelesen' })).toBeInTheDocument();
  });

  it('[R-02] 404 auf …/gelesen (Bezug nicht mehr sichtbar, ausgeblendet): kein Fehler, kein Sprung, Liste lädt neu', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, 2, true) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await user.click(await screen.findByRole('button', { name: 'Benachrichtigungen, 2 ungelesen' }));
    const vorher = protokoll.filter((a) => a.pfad === '/benachrichtigungen').length;
    await user.click(await screen.findByRole('button', { name: 'Neue Website-Anfrage 1 öffnen' }));
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/benachrichtigungen').length).toBeGreaterThan(vorher));
    expect(screen.queryByRole('heading', { level: 1, name: de.ansichten.leads.titel })).not.toBeInTheDocument();
    expect(within(screen.getByTestId('benachrichtigungen-liste')).queryByRole('alert')).not.toBeInTheDocument();
    // „als gelesen“ umschalten mit 404: ebenfalls still
    await user.click(within(screen.getAllByTestId('benachrichtigung')[0] as HTMLElement).getByRole('button', { name: de.benachrichtigungen.alsGelesen }));
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/benachrichtigungen').length).toBeGreaterThan(vorher + 1));
    expect(within(screen.getByTestId('benachrichtigungen-liste')).queryByRole('alert')).not.toBeInTheDocument();
  });

  it('k04: „Alle als gelesen markieren“ setzt die Anzahl auf 0', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await user.click(await screen.findByRole('button', { name: 'Benachrichtigungen, 2 ungelesen' }));
    await user.click(await screen.findByRole('button', { name: de.benachrichtigungen.alleGelesen }));
    expect(await screen.findByRole('button', { name: 'Benachrichtigungen, 0 ungelesen' })).toBeInTheDocument();
  });

  it('k04 t01: am Handy ist die Glocke in der Kopfzeile, Fehler der API bleiben still', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: () => [500, { code: 'serverfehler', meldung: 'x', details: null }] });
    appRendern('/freigaben/meine');
    expect(await screen.findByTestId('glocke')).toBeInTheDocument();
    // nur der Fehler der Seite, nicht der Glocke
    await waitFor(() => expect(screen.getAllByRole('alert')).toHaveLength(1));
  });
});

function freigabe(id: number, extra: Partial<FreigabeAusgabe>): FreigabeAusgabe {
  return {
    id,
    typ: 'firma_anlage',
    status: 'offen',
    erforderliches_recht: 'firma.anlegen',
    daten: { name: 'Vorschlag GmbH' },
    bezug_tabelle: null,
    bezug_id: null,
    ergebnis_tabelle: null,
    ergebnis_id: null,
    beantragt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    beantragt_am: '2026-12-20T09:00:00Z',
    entschieden_von: null,
    entschieden_am: null,
    kommentar: null,
    ...extra,
  };
}

describe('k04: Meine Vorschläge', () => {
  it('k04: Verkauf sieht eigene Vorschläge mit Status, Entscheidung, Kommentar (GET /freigaben?meine=true)', async () => {
    const protokoll: TestAnfrage[] = [];
    const liste = [
      freigabe(1, {}),
      freigabe(2, {
        status: 'abgelehnt',
        daten: { name: 'Doppelt GmbH' },
        entschieden_von: { id: 3, kuerzel: 'ID', name: 'Ina Dienst' },
        entschieden_am: '2026-12-21T08:00:00Z',
        kommentar: 'gibt es schon',
      }),
      freigabe(3, { status: 'freigegeben', ergebnis_tabelle: 'firma', ergebnis_id: 55, daten: { name: 'Neu AG' } }),
    ];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => {
        protokoll.push(a);
        if (a.pfad === '/freigaben') return [200, { eintraege: liste, gesamt: 3, seite: 1, pro_seite: 20 }];
        return undefined;
      },
    });
    const user = userEvent.setup();
    appRendern('/');
    await user.click(await within(await screen.findByTestId('seitenleiste')).findByRole('link', { name: de.ansichten.meineVorschlaege.titel }));
    const karten = await screen.findAllByTestId('mein-vorschlag');
    expect(karten).toHaveLength(3);
    expect(protokoll.find((a) => a.pfad === '/freigaben')?.parameter.get('meine')).toBe('true');
    const abgelehnt = within(karten[1] as HTMLElement);
    expect(abgelehnt.getByText(de.freigaben.status.abgelehnt)).toBeInTheDocument();
    expect(abgelehnt.getByText(/Ina Dienst/)).toBeInTheDocument();
    expect(abgelehnt.getByTestId('vorschlag-kommentar')).toHaveTextContent('gibt es schon');
    expect(within(karten[2] as HTMLElement).getByRole('link', { name: de.meineVorschlaege.oeffnen })).toHaveAttribute('href', '/firmen/55');

    await user.selectOptions(screen.getByLabelText(de.freigaben.filter), 'offen');
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/freigaben').at(-1)?.parameter.get('status')).toBe('offen'));
  });
});

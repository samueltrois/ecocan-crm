import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';
import type { KarteAntwort, KartenFirma, TourAusgabe, TourVorschlag } from '../api/typen';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

// [K-18] Leaflet braucht echtes Layout; in jsdom wird react-leaflet durch einfache Elemente ersetzt.
vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: { children: ReactNode }) => <div data-testid="leaflet-karte">{children}</div>,
  TileLayer: ({ url }: { url: string }) => <div data-testid="leaflet-kacheln" data-url={url} />,
  CircleMarker: ({ children, center, pathOptions }: { children: ReactNode; center: [number, number]; pathOptions: { fillColor: string } }) => (
    <div data-testid="leaflet-faehnchen" data-position={center.join(',')} data-farbe={pathOptions.fillColor}>
      {children}
    </div>
  ),
  Popup: ({ children }: { children: ReactNode }) => <div data-testid="leaflet-popup">{children}</div>,
  Polyline: ({ positions }: { positions: [number, number][] }) => <div data-testid="leaflet-linie" data-positionen={JSON.stringify(positions)} />,
  useMap: () => ({ fitBounds: () => {}, setView: () => {} }),
}));

// Synthetische Testdaten
function firma(id: number, name: string, fahne: KartenFirma['fahne'], breite: number, laenge: number): KartenFirma {
  return {
    id,
    name,
    strasse: null,
    plz: '1010',
    ort: 'Wien',
    breite,
    laenge,
    fahne,
    status: { code: 'interesse', bezeichnung: 'Interesse' },
    klassifizierung: null,
    letzter_besuch: fahne === 'faellig' ? '2026-10-01' : null,
    besuch_faellig_ab: fahne === 'faellig' ? '2026-11-01' : null,
    besuchsintervall_tage: 30,
    naechster_kontakt: '2027-01-15',
    betreuer_id: 1,
    telefon: null,
  };
}

const KARTE: KarteAntwort = {
  heute: '2026-12-21',
  zaehler: { aktiv: 1, faellig: 1, inaktiv: 1 },
  firmen: [firma(3, 'Alpha Licht GmbH', 'aktiv', 48.2, 16.37), firma(8, 'Beta Bau AG', 'faellig', 47.07, 15.44), firma(5, 'Gamma KG', 'inaktiv', 48.3, 14.29)],
  ohne_koordinaten: [{ id: 9, name: 'Delta ohne Ort', plz: null, ort: null, fahne: 'aktiv' }],
};

const VORSCHLAG: TourVorschlag = {
  adapter: 'test',
  gesamt_km: 412.3,
  dauer_minuten: 412.3,
  rueckweg_km: null,
  stopps: [
    { reihenfolge: 2, firma: { id: 8, name: 'Beta Bau AG' }, breite: 47.07, laenge: 15.44, km_vom_vorherigen: 200.1, minuten_vom_vorherigen: 200 },
    { reihenfolge: 1, firma: { id: 3, name: 'Alpha Licht GmbH' }, breite: 48.2, laenge: 16.37, km_vom_vorherigen: null, minuten_vom_vorherigen: null },
  ],
  ohne_koordinaten: [],
};

const TOUR: TourAusgabe = {
  id: 21,
  benutzer_id: 1,
  datum: '2027-01-10',
  start_adresse: 'Büro',
  route: { ...VORSCHLAG, start: null, rueckkehr: false },
  stopps: [
    { id: 3, name: 'Alpha Licht GmbH' },
    { id: 8, name: 'Beta Bau AG' },
  ],
  erstellt_am: '2026-12-21T09:00:00Z',
};

function routen(protokoll: TestAnfrage[], o: { geo?: () => [number, unknown]; touren?: TourAusgabe[] } = {}) {
  let touren: TourAusgabe[] = o.touren ?? [TOUR];
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/karte/einstellungen') return [200, { kachel_url: 'https://kacheln.example/{z}/{x}/{y}.png', geo_adapter: 'test', routing_adapter: 'test' }];
    if (a.pfad === '/karte/firmen') return [200, KARTE];
    if (a.pfad === '/touren/vorschlag') return [200, VORSCHLAG];
    if (a.pfad === '/touren' && a.methode === 'GET') return [200, touren];
    if (a.pfad === '/touren' && a.methode === 'POST') return [201, { ...TOUR, id: 22 }];
    if (a.pfad === '/touren/21' && a.methode === 'DELETE') {
      touren = [];
      return [204, null];
    }
    if (a.pfad === '/karte/geokodieren') return o.geo?.() ?? [200, { ergaenzt: 1, nicht_gefunden: [] }];
    return undefined;
  };
}

describe('k18: Karte und Touren', () => {
  it('k18: Fähnchen je Firma mit Farbe nach aktiv / Besuch fällig / inaktiv, Legende mit Anzahl, Kacheln aus den Einstellungen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/karte');
    const faehnchen = await screen.findAllByTestId('leaflet-faehnchen');
    expect(faehnchen).toHaveLength(3);
    const farben = faehnchen.map((f) => f.getAttribute('data-farbe'));
    expect(new Set(farben).size).toBe(3);
    expect(screen.getByTestId('leaflet-kacheln')).toHaveAttribute('data-url', 'https://kacheln.example/{z}/{x}/{y}.png');
    const legende = within(screen.getByTestId('karte-legende'));
    expect(legende.getByText(/Besuch fällig \(1\)/)).toBeInTheDocument();
    expect(legende.getByText(/Inaktiv \(1\)/)).toBeInTheDocument();
    // Popup mit Daten zum Besuch
    expect(within(faehnchen[1] as HTMLElement).getByText('Besuch fällig ab 01.11.2026')).toBeInTheDocument();
  });

  it('k18: Legende filtert Fähnchen (fahne wiederholt an die API)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/karte');
    await screen.findAllByTestId('leaflet-faehnchen');
    await user.click(screen.getByRole('checkbox', { name: /Inaktiv/ }));
    await waitFor(() => expect(screen.getAllByTestId('leaflet-faehnchen')).toHaveLength(2));
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/karte/firmen').at(-1)?.parameter.getAll('fahne')).toEqual(['aktiv', 'faellig']));
  });

  it('k18: Firmen ohne Koordinaten werden gelistet und können ergänzt werden', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/karte');
    const bereich = within(await screen.findByTestId('ohne-koordinaten'));
    expect(await bereich.findByRole('link', { name: 'Delta ohne Ort' })).toHaveAttribute('href', '/firmen/9');
    await user.click(bereich.getByRole('button', { name: de.karte.ohne.ergaenzen }));
    await waitFor(() => expect(protokoll.find((a) => a.pfad === '/karte/geokodieren')?.body).toEqual({ firma_ids: [9] }));
  });

  it('k18: Firmen wählen -> Routenvorschlag mit Reihenfolge und Linie; Tour speichern', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/karte');
    await screen.findAllByTestId('karte-firma');
    await user.click(screen.getByRole('checkbox', { name: 'Alpha Licht GmbH für die Tour wählen' }));
    await user.click(screen.getByRole('checkbox', { name: 'Beta Bau AG für die Tour wählen' }));
    await user.click(screen.getByRole('button', { name: de.karte.tour.vorschlagen }));
    await waitFor(() => expect(protokoll.find((a) => a.pfad === '/touren/vorschlag')?.body).toEqual({ firma_ids: [3, 8], start: null, rueckkehr: true }));

    const vorschlag = within(await screen.findByTestId('tour-vorschlag'));
    expect(vorschlag.getAllByTestId('tour-stopp').map((s) => s.textContent?.split(' (')[0])).toEqual(['Alpha Licht GmbH', 'Beta Bau AG']);
    expect(vorschlag.getByTestId('testmodus-hinweis')).toBeInTheDocument();
    expect(JSON.parse(screen.getByTestId('leaflet-linie').getAttribute('data-positionen') ?? '[]')).toEqual([
      [48.2, 16.37],
      [47.07, 15.44],
    ]);

    await user.type(vorschlag.getByLabelText(de.karte.tour.startAdresse), 'Büro');
    await user.click(vorschlag.getByRole('button', { name: de.karte.tour.speichern }));
    await waitFor(() =>
      expect(protokoll.find((a) => a.pfad === '/touren' && a.methode === 'POST')?.body).toMatchObject({
        firma_ids: [3, 8],
        start_adresse: 'Büro',
        start: null,
        rueckkehr: true,
        optimieren: false,
      }),
    );
    expect(await screen.findByText(/ist gespeichert/)).toBeInTheDocument();
  });

  it('k18: gespeicherte Tour laden zeigt die Route, löschen entfernt sie', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/karte');
    const tour = within(await screen.findByTestId('tour'));
    expect(tour.getByText('Alpha Licht GmbH → Beta Bau AG')).toBeInTheDocument();
    await user.click(tour.getByRole('button', { name: de.karte.touren.laden }));
    expect(await screen.findByTestId('tour-vorschlag')).toBeInTheDocument();
    expect(screen.getByTestId('leaflet-linie')).toBeInTheDocument();
    await user.click(tour.getByRole('button', { name: 'Tour vom 10.01.2027 löschen' }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/touren/21' && a.methode === 'DELETE')).toBe(true));
    expect(await screen.findByText(de.karte.touren.leer)).toBeInTheDocument();
  });

  it('[R-02] [K-18] Tour mit ausgeblendeten Stopps: statt der Gesamtstrecke ein Hinweis, kein Abschnitt nach dem ausgeblendeten Stopp', async () => {
    // E4 (§14.13): gesamt_km und dauer_minuten null, km/minuten_vom_vorherigen null nach dem ausgeblendeten Stopp
    const ausgeblendet: TourAusgabe = {
      ...TOUR,
      route: {
        ...TOUR.route,
        gesamt_km: null,
        dauer_minuten: null,
        rueckweg_km: null,
        stopps_ausgeblendet: true,
        stopps: [
          { reihenfolge: 1, firma: { id: 3, name: 'Alpha Licht GmbH' }, breite: 48.2, laenge: 16.37, km_vom_vorherigen: null, minuten_vom_vorherigen: null },
          { reihenfolge: 3, firma: { id: 8, name: 'Beta Bau AG' }, breite: 47.07, laenge: 15.44, km_vom_vorherigen: null, minuten_vom_vorherigen: null },
        ],
      },
    };
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], { touren: [ausgeblendet] }) });
    const user = userEvent.setup();
    appRendern('/karte');
    const tour = within(await screen.findByTestId('tour'));
    await user.click(tour.getByRole('button', { name: de.karte.touren.laden }));
    const vorschlag = within(await screen.findByTestId('tour-vorschlag'));
    expect(vorschlag.getByTestId('tour-ohne-summe')).toHaveTextContent(de.karte.tour.ohneSumme);
    expect(vorschlag.queryByText(/^Gesamt /)).not.toBeInTheDocument();
    expect(vorschlag.getAllByTestId('tour-stopp').map((s) => s.textContent)).toEqual(['Alpha Licht GmbH', 'Beta Bau AG']);
  });

  it('k18: 503 geo_nicht_konfiguriert beim Ergänzen wird verständlich gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { geo: () => [503, { code: 'geo_nicht_konfiguriert', meldung: 'x', details: { adapter: 'nominatim' } }] }),
    });
    const user = userEvent.setup();
    appRendern('/karte');
    const bereich = within(await screen.findByTestId('ohne-koordinaten'));
    await user.click(await bereich.findByRole('button', { name: de.karte.ohne.ergaenzen }));
    expect(await screen.findByText(de.fehler.api.geo_nicht_konfiguriert)).toBeInTheDocument();
  });

  it('k18 t01: am Handy (375 px) Karte und Tour-Auswahl bedienbar', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/karte');
    expect(await screen.findByTestId('leaflet-karte')).toBeInTheDocument();
    await user.click(await screen.findByRole('checkbox', { name: 'Alpha Licht GmbH für die Tour wählen' }));
    expect(within(screen.getByTestId('tour-auswahl')).getByText('Alpha Licht GmbH')).toBeInTheDocument();
  });
});

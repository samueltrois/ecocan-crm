// Testhilfen: fetch-Attrappe für den API-Vertrag, Bildschirmgröße, App-Rendering.
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { vi } from 'vitest';
import type { BenutzerIch } from '../api/auth';
import { App } from '../App';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { Wurzel } from '../Wurzel';
import de from '../i18n/de.json';

export { de };

/** [T-01] matchMedia so setzen, dass nur die Handy-Abfrage passt (oder keine). */
export function bildschirmSetzen(art: 'handy' | 'pc'): void {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    configurable: true,
    value: (query: string): MediaQueryList => ({
      matches: art === 'handy' && query === HANDY_MEDIA_QUERY,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  });
}

export const RECHTE_VERKAUF = [
  'firma.lesen_alle',
  'firma.vorschlagen',
  'firma.bearbeiten',
  'projekt.bearbeiten',
  'preise.ek_sehen',
  'angebot.bearbeiten',
  'bestellung.bearbeiten',
  'auswertung.eigene',
];

export const RECHTE_GF = [
  ...RECHTE_VERKAUF,
  'person.freigeben',
  'angebot.marge_freigeben',
  'auswertung.alle',
  'bericht.empfangen',
  'mailing.versenden',
  'benutzer.verwalten',
  'einstellungen.verwalten',
  'dsgvo.ausfuehren',
  'protokoll.lesen',
];

export function testBenutzer(rechte: string[], vorlage = { code: 'verkauf', bezeichnung: 'Verkauf' }): BenutzerIch {
  return {
    id: 1,
    name: 'Test Verkauf',
    kuerzel: 'TV',
    email: 'test@example.invalid',
    rollenvorlage: vorlage,
    rechte,
  };
}

export function json(status: number, daten: unknown): Response {
  return new Response(JSON.stringify(daten), { status, headers: { 'Content-Type': 'application/json' } });
}

const NICHT_ANGEMELDET = { code: 'nicht_angemeldet', meldung: 'Nicht angemeldet', details: null };

/**
 * fetch-Attrappe nach API-Vertrag:
 * - GET /api/v1/auth/ich -> 200 BenutzerIch oder 401
 * - POST /api/v1/auth/anmelden -> 200 {benutzer} oder 401 (Passwort muss `richtig` sein)
 * - POST /api/v1/auth/abmelden -> 204
 */
export interface TestAnfrage {
  methode: string;
  /** Pfad ohne /api/v1 und ohne Abfrage, z. B. /firmen/7 */
  pfad: string;
  parameter: URLSearchParams;
  /** JSON-Body (geparst) oder FormData */
  body: unknown;
}

/** Antwort einer Test-Route: Response oder [Status, Daten]; undefined = nicht zuständig. */
export type TestRoute = (anfrage: TestAnfrage) => Response | [number, unknown] | undefined;

/** Synthetische Auswahllisten nach API-Vertrag (nur Testdaten). */
export const AUSWAHLLISTEN = [
  ['firmentyp', [['kunde', 'Kunde'], ['interessent', 'Interessent'], ['lieferant', 'Lieferant'], ['partner_planer', 'Partner Planer']]],
  ['kundenstatus', [['angebot', 'Angebot'], ['chance', 'Chance'], ['interesse', 'Interesse'], ['kontakt_halten', 'Kontakt halten'], ['derzeit_kein_bedarf', 'Derzeit kein Bedarf']]],
  ['klassifizierung', [['a', 'A'], ['b', 'B'], ['c', 'C']]],
  ['lead_quelle', [['messe', 'Messe'], ['website', 'Website'], ['planer', 'Planer'], ['telefonakquise', 'Telefonakquise'], ['partner', 'Partner'], ['kundentipp', 'Kundentipp']]],
  ['verlaufsart', [['notiz', 'Notiz'], ['telefon', 'Telefonat'], ['besuch', 'Besuch'], ['sprachnotiz', 'Sprachnotiz']]],
  ['dokumentkategorie', [['plan', 'Plan'], ['datenblatt', 'Datenblatt'], ['sonstiges', 'Sonstiges']]],
].map(([code, werte], i) => ({
  code,
  bezeichnung: code,
  erweiterbar: true,
  system: true,
  werte: (werte as string[][]).map(([c, b], j) => ({
    id: i * 100 + j,
    code: c,
    bezeichnung: b,
    uebersetzungen: null,
    sortierung: (j + 1) * 10,
    aktiv: true,
    system: true,
    merkmale: null,
  })),
}));

/** Synthetische Personen für Betreuer-Auswahl [K-09] [R-02]. */
export const BENUTZER_AUSWAHL = [
  { id: 1, kuerzel: 'TV', name: 'Test Verkauf', ist_verkaeufer: true, aktiv: true },
  { id: 2, kuerzel: 'AB', name: 'Anna Beispiel', ist_verkaeufer: true, aktiv: true },
];

export function apiAttrappe(optionen: {
  angemeldet: BenutzerIch | null;
  nachAnmeldung?: BenutzerIch;
  routen?: TestRoute;
}) {
  let aktuell = optionen.angemeldet;
  const fetchAttrappe = vi.fn(async (eingabe: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = typeof eingabe === 'string' ? eingabe : eingabe instanceof URL ? eingabe.href : eingabe.url;
    const methode = init?.method ?? 'GET';
    if (url === '/api/v1/auth/ich' && methode === 'GET') {
      return aktuell ? json(200, aktuell) : json(401, NICHT_ANGEMELDET);
    }
    if (url === '/api/v1/auth/anmelden' && methode === 'POST') {
      const body = JSON.parse(String(init?.body)) as { login: string; passwort: string };
      if (body.passwort === 'richtig' && optionen.nachAnmeldung) {
        aktuell = optionen.nachAnmeldung;
        return json(200, { benutzer: aktuell });
      }
      return json(401, { code: 'anmeldung_fehlgeschlagen', meldung: 'falsch', details: null });
    }
    if (url === '/api/v1/auth/abmelden' && methode === 'POST') {
      aktuell = null;
      return new Response(null, { status: 204 });
    }
    const adresse = new URL(url, 'http://test.invalid');
    const pfad = adresse.pathname.replace(/^\/api\/v1/, '');
    let body: unknown = init?.body;
    if (typeof body === 'string') {
      body = JSON.parse(body);
    }
    const antwort = optionen.routen?.({ methode, pfad, parameter: adresse.searchParams, body });
    if (antwort instanceof Response) {
      return antwort;
    }
    if (antwort) {
      return antwort[0] === 204 ? new Response(null, { status: 204 }) : json(antwort[0], antwort[1]);
    }
    if (pfad === '/auswahllisten' && methode === 'GET') {
      return json(200, AUSWAHLLISTEN);
    }
    if (pfad === '/benutzer/auswahl' && methode === 'GET') {
      return json(200, BENUTZER_AUSWAHL);
    }
    return json(404, { code: 'nicht_gefunden', meldung: url, details: null });
  });
  vi.stubGlobal('fetch', fetchAttrappe);
  return fetchAttrappe;
}

export function appRendern(pfad = '/') {
  return render(
    <MemoryRouter initialEntries={[pfad]}>
      <Wurzel>
        <App />
      </Wurzel>
    </MemoryRouter>,
  );
}

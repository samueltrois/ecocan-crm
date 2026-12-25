// Testhilfen: fetch-Attrappe für den API-Vertrag, Bildschirmgröße, App-Rendering.
import { render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { expect, vi } from 'vitest';
import type { BenutzerIch } from '../api/auth';
import { App } from '../App';
import { Wurzel } from '../Wurzel';
import de from '../i18n/de.json';

export { de };

export { bildschirmSetzen } from './bildschirm';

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
  'textvorlagen.verwalten',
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

/** [P-03] Merkmale der Projektphasen laut Vertrag: offen = Anfrage bis Lieferung, Pipeline = Anfrage bis Verhandlung. */
const PHASEN_MERKMALE: Record<string, { offen: boolean; pipeline: boolean }> = {
  anfrage: { offen: true, pipeline: true },
  lichtplanung: { offen: true, pipeline: true },
  angebot: { offen: true, pipeline: true },
  verhandlung: { offen: true, pipeline: true },
  auftrag: { offen: true, pipeline: false },
  lieferung: { offen: true, pipeline: false },
  abgeschlossen: { offen: false, pipeline: false },
  verloren: { offen: false, pipeline: false },
};

/** Synthetische Auswahllisten nach API-Vertrag (nur Testdaten). */
export const AUSWAHLLISTEN = [
  ['firmentyp', [['kunde', 'Kunde'], ['interessent', 'Interessent'], ['lieferant', 'Lieferant'], ['partner_planer', 'Partner Planer']]],
  ['kundenstatus', [['angebot', 'Angebot'], ['chance', 'Chance'], ['interesse', 'Interesse'], ['kontakt_halten', 'Kontakt halten'], ['derzeit_kein_bedarf', 'Derzeit kein Bedarf']]],
  ['klassifizierung', [['a', 'A'], ['b', 'B'], ['c', 'C']]],
  ['lead_quelle', [['messe', 'Messe'], ['website', 'Website'], ['planer', 'Planer'], ['telefonakquise', 'Telefonakquise'], ['partner', 'Partner'], ['kundentipp', 'Kundentipp']]],
  ['verlaufsart', [['notiz', 'Notiz'], ['telefon', 'Telefonat'], ['besuch', 'Besuch'], ['sprachnotiz', 'Sprachnotiz']]],
  ['dokumentkategorie', [['plan', 'Plan'], ['lichtberechnung', 'Lichtberechnung'], ['foto', 'Foto'], ['datenblatt', 'Datenblatt'], ['sonstiges', 'Sonstiges']]],
  // Block P, Scheibe A [P-03] [P-01] [P-04] [P-07]
  ['projektphase', [['anfrage', 'Anfrage'], ['lichtplanung', 'Lichtplanung'], ['angebot', 'Angebot'], ['verhandlung', 'Verhandlung'], ['auftrag', 'Auftrag'], ['lieferung', 'Lieferung'], ['abgeschlossen', 'Abgeschlossen'], ['verloren', 'Verloren']]],
  ['projektrolle', [['auftraggeber', 'Auftraggeber'], ['architekt', 'Architekt'], ['planer', 'Planer'], ['elektriker', 'Elektriker'], ['lieferant', 'Lieferant']]],
  ['vertriebsweg', [['direkt', 'direkt fakturiert'], ['elektriker', 'über Elektriker']]],
  ['verlustgrund', [['preis', 'Preis zu hoch'], ['technik', 'Technik/Produkt passt nicht'], ['termin', 'Liefer- oder Umsetzungstermin'], ['kein_bedarf', 'Projekt gestoppt / kein Bedarf'], ['beziehung_mitbewerber', 'Beziehung zum Mitbewerber'], ['sonstiges', 'Sonstiges']]],
  ['mitbewerber', [['licht_beispiel', 'Licht Beispiel AG']]],
  // Block P, Scheibe C [P-17] (angehängt, damit die IDs der übrigen Listen gleich bleiben)
  ['foerderprogramm', [['sonstiges', 'Sonstiges'], ['beispielprogramm', 'Beispielprogramm Licht']]],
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
    merkmale: code === 'projektphase' ? PHASEN_MERKMALE[c ?? ''] : null,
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
  /** feste Antwort auf POST /auth/anmelden, z. B. 429 */
  anmeldung?: [number, unknown];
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
      if (optionen.anmeldung) return json(...optionen.anmeldung);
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
    // [R-03] Ohne eigene Felder (Standard): GET /felddefinitionen liefert eine leere Liste
    if (pfad === '/felddefinitionen' && methode === 'GET') {
      return json(200, []);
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

/** Auswahlfeld, dessen Optionen vom Server kommen: wartet, bis sie geladen sind (bis dahin ist das Feld gesperrt). */
export async function auswahlBereit(feld: HTMLElement): Promise<HTMLElement> {
  await waitFor(() => expect(feld).toBeEnabled());
  return feld;
}

/** Hält Anfragen an `pfad` zurück, bis die gelieferte Funktion gerufen wird; mit `kaputt` scheitern sie danach. */
export function zurueckgehalten(pfad: string, rechte: string[], routen: TestRoute, kaputt = false): () => void {
  const attrappe = apiAttrappe({
    angemeldet: testBenutzer(rechte),
    routen: (a) => (kaputt && a.pfad === pfad ? [500, { code: 'intern', meldung: 'x', details: null }] : routen(a)),
  });
  let freigeben: () => void = () => undefined;
  const tor = new Promise<void>((r) => {
    freigeben = r;
  });
  vi.stubGlobal('fetch', async (eingabe: RequestInfo | URL, init?: RequestInit) => {
    if (new URL(String(eingabe), 'http://test').pathname.endsWith(pfad)) await tor;
    return attrappe(eingabe, init);
  });
  return () => freigeben();
}

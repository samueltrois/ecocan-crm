// [T-06] [R-01] Auskunft und Anonymisieren an der Personenseite (architektur.md §14.11, Vertrag R6).
// Gemockte API, ausgedachte Testdaten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Auskunft, AnonymisierungVorschau } from '../api/dsgvo';
import type { PersonAusgabe } from '../api/typen';
import { trefferZusammenfassen } from '../komponenten/Dsgvo';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { eintrag } from './protokolldaten';

vi.mock('../werkzeuge/herunterladen', () => ({ dateiSpeichern: vi.fn() }));
import { dateiSpeichern } from '../werkzeuge/herunterladen';

const DSGVO = [...RECHTE_VERKAUF, 'dsgvo.ausfuehren'];

function person(extra: Partial<PersonAusgabe> = {}): PersonAusgabe {
  return {
    id: 41,
    anrede: 'Herr',
    titel: null,
    vorname: 'Bruno',
    nachname: 'Probelauf',
    name: 'Bruno Probelauf',
    mobil: '+436601112223',
    notiz: null,
    anonymisiert_am: null,
    beschaeftigungen: [],
    ...extra,
  };
}

const AUSKUNFT: Auskunft = {
  erstellt_am: '2026-12-23T10:00:00Z',
  person: { id: 41, vorname: 'Bruno', nachname: 'Probelauf', mobil: '+436601112223', zusatzfelder: {} },
  beschaeftigungen: [{ id: 7, firma: 'Testlicht KG', email: 'bruno@example.invalid' }],
  verlauf: [{ id: 55, text: 'Mit Herrn Probelauf telefoniert' }],
  aufgaben: [],
  anrufe: [{ id: 3, rufnummer: '+436601112223' }],
  dsgvo_vorgaenge: [],
  protokoll: [eintrag({ id: 901, tabelle: 'person', datensatz_id: '41', aktion: 'INSERT', neu: { id: 41, nachname: 'Probelauf' } })],
  hinweis_backups: 'Sicherungskopien enthalten diese Daten bis zu 30 Tage (backup_aufbewahrung_tage).',
};

const VORSCHAU: AnonymisierungVorschau = {
  aenderungen: { person: 1, beschaeftigungen: 2, anrufe: 4, protokolleintraege: 37 },
  freitext_treffer: [
    { tabelle: 'verlaufseintrag', id: 55, feld: 'text', ausschnitt: '… mit Herrn [Probelauf] telefoniert …', treffer: 'nachname' },
    { tabelle: 'verlaufseintrag', id: 55, feld: 'text', ausschnitt: '… an [bruno@example.invalid] geschickt …', treffer: 'email' },
    { tabelle: 'lead', id: 9, feld: 'rohangaben', ausschnitt: '… Tipp von [Probelauf] …', treffer: 'nachname' },
  ],
  bleibt_unveraendert: ['angebote', 'bestellungen', 'rechnungen', 'email_inhalte'],
};

interface Optionen {
  p?: PersonAusgabe;
  vorschau?: [number, unknown];
  post?: [number, unknown];
}

function routen(protokoll: TestAnfrage[], o: Optionen = {}) {
  let aktuell = o.p ?? person();
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/personen/41' && a.methode === 'GET') return [200, aktuell];
    if (a.pfad === '/personen/41/auskunft') return [200, AUSKUNFT];
    if (a.pfad === '/personen/41/anonymisieren/vorschau') return o.vorschau ?? [200, VORSCHAU];
    if (a.pfad === '/personen/41/anonymisieren' && a.methode === 'POST') {
      if (o.post) return o.post;
      aktuell = person({ vorname: 'Gelöschte', nachname: 'Person', name: 'Gelöschte Person', mobil: null, anrede: null, anonymisiert_am: '2026-12-23T11:00:00Z' });
      return [200, { id: 9, person_id: 41, art: 'loeschung', angefordert_am: '2026-12-23T11:00:00Z', erledigt_am: '2026-12-23T11:00:00Z', erledigt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' }, ergebnis: 'anonymisiert: 1 Person, 2 Beschäftigungen, 4 Anrufe, 37 Protokolleinträge geschwärzt', notiz: null }];
    }
    return undefined;
  };
}

const zu = (p: TestAnfrage[], pfad: string) => p.filter((a) => a.pfad === pfad);

beforeEach(() => {
  vi.mocked(dateiSpeichern).mockClear();
});
afterEach(() => {
  vi.restoreAllMocks();
});

describe('t06: Auskunft an der Personenseite', () => {
  it('[T-06] lädt die Auskunft erst auf Klick und genau einmal; Bereiche, Protokoll und Backup-Hinweis werden angezeigt', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(DSGVO), routen: routen(p) });
    const user = userEvent.setup();
    appRendern('/personen/41');
    await screen.findByRole('heading', { name: 'Bruno Probelauf' });
    expect(zu(p, '/personen/41/auskunft')).toHaveLength(0);
    await user.click(screen.getByRole('button', { name: de.dsgvo.auskunft.knopf }));
    const ansicht = await screen.findByTestId('auskunft');
    expect(zu(p, '/personen/41/auskunft')).toHaveLength(1);
    expect(within(ansicht).getAllByText(/Probelauf/).length).toBeGreaterThan(0);
    expect(within(screen.getByTestId('auskunft-bereich-beschaeftigungen')).getByText(/bruno@example\.invalid/)).toBeInTheDocument();
    expect(within(screen.getByTestId('auskunft-bereich-verlauf')).getByText(/Mit Herrn Probelauf telefoniert/)).toBeInTheDocument();
    expect(within(screen.getByTestId('auskunft-bereich-aufgaben')).getByText(de.dsgvo.auskunft.keineEintraege)).toBeInTheDocument();
    expect(within(screen.getByTestId('auskunft-bereich-protokoll')).getAllByTestId('protokoll-eintrag')).toHaveLength(1);
    expect(screen.getByTestId('auskunft-backups')).toHaveTextContent('30 Tage');
  });

  it('[T-06] „Herunterladen (JSON)“ und „Drucken“ nutzen dieselbe Auskunft, ohne neuen Aufruf (ein Vorgang je Auskunft)', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(DSGVO), routen: routen(p) });
    const drucken = vi.spyOn(window, 'print').mockImplementation(() => undefined);
    const user = userEvent.setup();
    appRendern('/personen/41');
    await user.click(await screen.findByRole('button', { name: de.dsgvo.auskunft.knopf }));
    await screen.findByTestId('auskunft');
    await user.click(screen.getByRole('button', { name: de.dsgvo.auskunft.herunterladen }));
    expect(dateiSpeichern).toHaveBeenCalledTimes(1);
    const [blob, name] = vi.mocked(dateiSpeichern).mock.calls[0] as [Blob, string];
    expect(name).toBe('auskunft-person-41-2026-12-23.json');
    expect(JSON.parse(await blob.text())).toEqual(AUSKUNFT);
    await user.click(screen.getByRole('button', { name: de.dsgvo.auskunft.drucken }));
    expect(drucken).toHaveBeenCalledTimes(1);
    expect(zu(p, '/personen/41/auskunft')).toHaveLength(1);
  });
});

describe('t06: Anonymisieren mit Vorschau', () => {
  it('[T-06] Vorschau zeigt betroffene Daten, was unverändert bleibt, Fundstellen je Feld (ohne Doppel) und die Warnung', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(DSGVO), routen: routen(p) });
    const user = userEvent.setup();
    appRendern('/personen/41');
    await user.click(await screen.findByRole('button', { name: de.dsgvo.anonymisieren.knopf }));
    await screen.findByTestId('anonymisieren-vorschau');
    expect(screen.getByTestId('anonymisieren-warnung')).toHaveTextContent(de.dsgvo.anonymisieren.warnungTitel);
    const aenderungen = screen.getByTestId('anonymisieren-aenderungen');
    expect(within(aenderungen).getByText(`${de.dsgvo.anonymisieren.bereiche.anrufe}: 4`)).toBeInTheDocument();
    expect(within(aenderungen).getByText(`${de.dsgvo.anonymisieren.bereiche.protokolleintraege}: 37`)).toBeInTheDocument();
    expect(within(screen.getByTestId('anonymisieren-bleibt')).getByText(de.dsgvo.anonymisieren.bleibtBereiche.rechnungen)).toBeInTheDocument();
    // zwei Treffer im selben Feld erscheinen als eine Fundstelle mit beiden Ausschnitten
    const treffer = screen.getAllByTestId('freitext-treffer');
    expect(treffer).toHaveLength(2);
    expect(within(treffer[0] as HTMLElement).getByText('… an [bruno@example.invalid] geschickt …')).toBeInTheDocument();
    // Knopf erst mit dem richtigen Nachnamen
    const knopf = screen.getByRole('button', { name: de.dsgvo.anonymisieren.ausfuehren });
    expect(knopf).toBeDisabled();
    await user.type(screen.getByLabelText(de.dsgvo.anonymisieren.bestaetigung.replace('{{nachname}}', 'Probelauf')), 'Probelau');
    expect(knopf).toBeDisabled();
    expect(zu(p, '/personen/41/anonymisieren')).toHaveLength(0);
  });

  it('[T-06] sendet Nachname, nur die ausgewählten Freitexte und die Notiz; danach Ergebnis, Person neu geladen, Knopf weg', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(DSGVO), routen: routen(p) });
    const user = userEvent.setup();
    appRendern('/personen/41');
    await user.click(await screen.findByRole('button', { name: de.dsgvo.anonymisieren.knopf }));
    await screen.findByTestId('anonymisieren-vorschau');
    const treffer = screen.getAllByTestId('freitext-treffer');
    await user.click(within(treffer[1] as HTMLElement).getByRole('checkbox'));
    await user.type(screen.getByLabelText(de.dsgvo.anonymisieren.notiz), 'Anfrage per Mail vom 20.12.');
    await user.type(screen.getByLabelText(de.dsgvo.anonymisieren.bestaetigung.replace('{{nachname}}', 'Probelauf')), 'Probelauf');
    await user.click(screen.getByRole('button', { name: de.dsgvo.anonymisieren.ausfuehren }));
    expect(await screen.findByTestId('anonymisieren-ergebnis')).toHaveTextContent('37 Protokolleinträge geschwärzt');
    const post = zu(p, '/personen/41/anonymisieren');
    expect(post).toHaveLength(1);
    expect(post[0]?.body).toEqual({
      bestaetigung: 'Probelauf',
      freitext_schwaerzen: [{ tabelle: 'verlaufseintrag', id: 55, feld: 'text' }],
      notiz: 'Anfrage per Mail vom 20.12.',
    });
    expect(await screen.findByRole('heading', { name: 'Gelöschte Person' })).toBeInTheDocument();
    expect(screen.getByTestId('person-anonymisiert')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.dsgvo.anonymisieren.knopf })).not.toBeInTheDocument();
  });

  it('[T-06] 422 bestaetigung_falsch erscheint am Eingabefeld', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(DSGVO), routen: routen(p, { post: [422, { code: 'bestaetigung_falsch', meldung: 'x', details: null }] }) });
    const user = userEvent.setup();
    appRendern('/personen/41');
    await user.click(await screen.findByRole('button', { name: de.dsgvo.anonymisieren.knopf }));
    await screen.findByTestId('anonymisieren-vorschau');
    await user.type(screen.getByLabelText(de.dsgvo.anonymisieren.bestaetigung.replace('{{nachname}}', 'Probelauf')), 'Probelauf');
    await user.click(screen.getByRole('button', { name: de.dsgvo.anonymisieren.ausfuehren }));
    expect(await screen.findByText(de.fehler.api.bestaetigung_falsch)).toBeInTheDocument();
  });

  it('[T-06] 409 bereits_anonymisiert bei Vorschau oder Ausführen wird verständlich gemeldet', async () => {
    const fehler409: [number, unknown] = [409, { code: 'bereits_anonymisiert', meldung: 'x', details: null }];
    apiAttrappe({ angemeldet: testBenutzer(DSGVO), routen: routen([], { vorschau: fehler409 }) });
    const user = userEvent.setup();
    const { unmount } = appRendern('/personen/41');
    await user.click(await screen.findByRole('button', { name: de.dsgvo.anonymisieren.knopf }));
    expect(await screen.findByTestId('dsgvo-bereits-anonymisiert')).toHaveTextContent(de.dsgvo.anonymisieren.bereits);
    expect(screen.queryByRole('button', { name: de.dsgvo.anonymisieren.ausfuehren })).not.toBeInTheDocument();
    unmount();

    apiAttrappe({ angemeldet: testBenutzer(DSGVO), routen: routen([], { post: fehler409 }) });
    appRendern('/personen/41');
    await user.click(await screen.findByRole('button', { name: de.dsgvo.anonymisieren.knopf }));
    await screen.findByTestId('anonymisieren-vorschau');
    await user.type(screen.getByLabelText(de.dsgvo.anonymisieren.bestaetigung.replace('{{nachname}}', 'Probelauf')), 'Probelauf');
    await user.click(screen.getByRole('button', { name: de.dsgvo.anonymisieren.ausfuehren }));
    expect(await screen.findByTestId('dsgvo-bereits-anonymisiert')).toBeInTheDocument();
  });

  it('[T-06] bereits anonymisierte Person: Hinweis mit Datum, kein Knopf „Anonymisieren“, Auskunft bleibt möglich', async () => {
    apiAttrappe({ angemeldet: testBenutzer(DSGVO), routen: routen([], { p: person({ name: 'Gelöschte Person', vorname: 'Gelöschte', nachname: 'Person', anonymisiert_am: '2026-12-20T08:00:00Z' }) }) });
    appRendern('/personen/41');
    expect(await screen.findByTestId('person-anonymisiert')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.dsgvo.anonymisieren.knopf })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: de.dsgvo.auskunft.knopf })).toBeInTheDocument();
  });

  it('[T-06] Fundstellen werden je Tabelle, Datensatz und Feld zusammengefasst', () => {
    const felder = trefferZusammenfassen(VORSCHAU.freitext_treffer);
    expect(felder.map((f) => [f.tabelle, f.id, f.feld, f.treffer])).toEqual([
      ['verlaufseintrag', 55, 'text', ['nachname', 'email']],
      ['lead', 9, 'rohangaben', ['nachname']],
    ]);
  });

  it('[T-06] [T-01] am Handy öffnet das Anonymisieren bildschirmfüllend und bleibt bedienbar', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(DSGVO), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/personen/41');
    await user.click(await screen.findByRole('button', { name: de.dsgvo.anonymisieren.knopf }));
    const vorschau = await screen.findByTestId('anonymisieren-vorschau');
    expect(vorschau.closest('.mantine-Modal-content')).toHaveAttribute('data-full-screen', 'true');
    expect(screen.getByRole('button', { name: de.dsgvo.anonymisieren.ausfuehren })).toBeInTheDocument();
  });
});

describe('r01: nur mit dsgvo.ausfuehren', () => {
  it('[R-01] [T-06] ohne dsgvo.ausfuehren: kein Abschnitt Datenschutz und keine DSGVO-Anfrage', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(p) });
    appRendern('/personen/41');
    await screen.findByRole('heading', { name: 'Bruno Probelauf' });
    expect(screen.queryByTestId('dsgvo-abschnitt')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.dsgvo.auskunft.knopf })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.dsgvo.anonymisieren.knopf })).not.toBeInTheDocument();
    await waitFor(() => expect(p.some((a) => a.pfad.includes('auskunft') || a.pfad.includes('anonymisieren'))).toBe(false));
  });
});

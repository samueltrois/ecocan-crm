// [T-06] [R-01] [R-02] Reiter „Änderungen“ in Firma-, Person-, Projekt-, Angebot-, Bestellung- und Lead-Detail
// (architektur.md §14.6, Vertrag R5: GET /protokoll?objekt=&objekt_id=). Gemockte API, synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { LeadAusgabe, PersonAusgabe } from '../api/typen';
import { angebotRouten, testAngebot } from './angebotdaten';
import { testBestellung } from './bestelldaten';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testProjekt } from './projektdaten';
import { BESTELLUNG_NUR_EK, eintrag, FIRMA_UPDATE, LIEFERUNG_DELETE, seite } from './protokolldaten';
import { testFirma } from './testdaten';

const MIT_PROTOKOLL = [...RECHTE_VERKAUF, 'protokoll.lesen'];

const PERSON: PersonAusgabe = {
  id: 1,
  anrede: 'Frau',
  titel: null,
  vorname: 'Erika',
  nachname: 'Beispiel',
  name: 'Erika Beispiel',
  mobil: null,
  notiz: null,
  beschaeftigungen: [],
};

const LEAD: LeadAusgabe = {
  id: 4,
  eingang_am: '2026-12-20T09:00:00Z',
  kanal: 'formular',
  quelle: { code: 'website', bezeichnung: 'Website' },
  tippgeber_firma: null,
  tippgeber_person: null,
  firmenname: 'Musterhallen GmbH',
  kontaktname: null,
  email: null,
  telefon: null,
  nachricht: null,
  firma: null,
  projekt_id: null,
  zugewiesen_an: null,
  status: 'neu',
  erstellt_von: null,
  erstellt_am: '2026-12-20T09:00:00Z',
  geaendert_am: '2026-12-20T09:00:00Z',
} as LeadAusgabe;

const ANGEBOT = testAngebot(5);
const BESTELLUNG = testBestellung(3);

const POSITION_UPDATE = eintrag({
  id: 950,
  tabelle: 'angebot_position',
  datensatz_id: '41',
  geaenderte_felder: ['menge'],
  alt: { id: 41, angebot_id: 5, menge: 10 },
  neu: { id: 41, angebot_id: 5, menge: 12 },
});

type Antwort = [number, unknown];

/** Detailseiten aller sechs Objekte plus GET /protokoll (Antwort einstellbar). */
function routen(protokoll: TestAnfrage[], antwort: Antwort = [200, seite([FIRMA_UPDATE])]) {
  const angebote = angebotRouten([], [ANGEBOT]);
  return (a: TestAnfrage): Antwort | undefined => {
    if (a.pfad === '/protokoll') {
      protokoll.push(a);
      return antwort;
    }
    if (a.methode !== 'GET') return undefined;
    if (a.pfad === '/firmen/5') return [200, testFirma(5, 'Muster Licht GmbH')];
    if (a.pfad === '/personen/1') return [200, PERSON];
    if (a.pfad === '/projekte/7') return [200, testProjekt(7, 'Hallenbeleuchtung Nord')];
    if (a.pfad === '/bestellungen/3') return [200, BESTELLUNG];
    if (a.pfad === '/leads/4') return [200, LEAD];
    if (a.pfad === '/leads') return [200, seite([LEAD])];
    return angebote(a);
  };
}

const parameter = (p: TestAnfrage[]) => p.map((a) => [a.parameter.get('objekt'), a.parameter.get('objekt_id')]);

describe('t06: Reiter „Änderungen“ in Firma und Projekt', () => {
  it('[T-06] Firma: Reiter erscheint mit protokoll.lesen, lädt erst beim Öffnen GET /protokoll?objekt=firma&objekt_id=5', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_PROTOKOLL), routen: routen(p) });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    const reiter = await screen.findByRole('tab', { name: de.protokoll.reiter });
    expect(p).toHaveLength(0);
    await user.click(reiter);
    const bereich = await screen.findByTestId('aenderungen');
    expect(await within(bereich).findAllByTestId('protokoll-aenderung')).toHaveLength(3);
    expect(parameter(p)).toEqual([['firma', '5']]);
    expect(p[0]?.parameter.get('tabelle')).toBeNull();
    expect(Number(p[0]?.parameter.get('pro_seite'))).toBeLessThanOrEqual(200);
  });

  it('[T-06] Projekt: ?abschnitt=aenderungen öffnet den Reiter mit objekt=projekt', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_PROTOKOLL), routen: routen(p, [200, seite([])]) });
    appRendern('/projekte/7?abschnitt=aenderungen');
    expect(await screen.findByText(de.protokoll.reiterLeer)).toBeInTheDocument();
    expect(parameter(p)).toEqual([['projekt', '7']]);
  });

  it('[R-01] ohne protokoll.lesen: kein Reiter, ?abschnitt=aenderungen fällt auf die Stammdaten zurück, keine Abfrage', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(p) });
    appRendern('/firmen/5?abschnitt=aenderungen');
    expect(await screen.findByRole('tab', { name: de.firmaDetail.abschnitte.stammdaten, selected: true })).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: de.protokoll.reiter })).not.toBeInTheDocument();
    appRendern('/projekte/7?abschnitt=aenderungen');
    await screen.findAllByRole('tab', { name: de.projekte.abschnitte.uebersicht });
    expect(screen.queryByRole('tab', { name: de.protokoll.reiter })).not.toBeInTheDocument();
    expect(p).toHaveLength(0);
  });
});

describe('t06: Abschnitt „Änderungen“ in Person, Angebot, Bestellung und Lead', () => {
  it('[T-06] Person: aufklappen lädt objekt=person', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_PROTOKOLL), routen: routen(p) });
    const user = userEvent.setup();
    appRendern('/personen/1');
    const knopf = await screen.findByRole('button', { name: de.protokoll.abschnittOeffnen });
    expect(p).toHaveLength(0);
    await user.click(knopf);
    await screen.findAllByTestId('protokoll-eintrag');
    expect(parameter(p)).toEqual([['person', '1']]);
    expect(screen.getByRole('button', { name: de.protokoll.abschnittSchliessen })).toHaveAttribute('aria-expanded', 'true');
  });

  it('[T-06] Angebot: objekt=angebot zeigt auch Einträge der Positionen', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_PROTOKOLL), routen: routen(p, [200, seite([POSITION_UPDATE])]) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.protokoll.abschnittOeffnen }));
    const z = within((await screen.findAllByTestId('protokoll-eintrag'))[0] as HTMLElement);
    expect(z.getByText(de.protokoll.tabellen.angebot_position)).toBeInTheDocument();
    expect(z.getByTestId('protokoll-aenderung')).toHaveTextContent(`${de.protokoll.spalten.allgemein.menge}: 10 → 12`);
    expect(parameter(p)).toEqual([['angebot', '5']]);
  });

  it('[T-06] [R-02] Bestellung: objekt=bestellung zeigt Lieferungen; fehlendes ek_netto ist kein Fehler', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_PROTOKOLL.filter((r) => r !== 'preise.ek_sehen')), routen: routen(p, [200, seite([BESTELLUNG_NUR_EK, LIEFERUNG_DELETE])]) });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.protokoll.abschnittOeffnen }));
    const zeilen = await screen.findAllByTestId('protokoll-eintrag');
    expect(within(zeilen[0] as HTMLElement).getByTestId('protokoll-keine-sichtbaren')).toBeInTheDocument();
    expect(within(zeilen[1] as HTMLElement).getByText(de.protokoll.tabellen.lieferung)).toBeInTheDocument();
    expect(within(screen.getByTestId('aenderungen')).queryByText(/EK netto/)).not.toBeInTheDocument();
    expect(parameter(p)).toEqual([['bestellung', '3']]);
  });

  it('[T-06] Lead: Abschnitt in der Seitenleiste, objekt=lead, Einträge als Karten', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_PROTOKOLL), routen: routen(p) });
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    const detail = within(await screen.findByTestId('lead-detail'));
    await user.click(detail.getByRole('button', { name: de.protokoll.abschnittOeffnen }));
    expect(await detail.findByTestId('protokoll-karten')).toBeInTheDocument();
    expect(parameter(p)).toEqual([['lead', '4']]);
  });

  it('[R-01] ohne protokoll.lesen erscheint der Abschnitt in Person, Angebot, Bestellung und Lead nicht', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(p) });
    for (const [pfad, merkmal] of [
      ['/personen/1', 'Erika Beispiel'],
      ['/angebote/5', ANGEBOT.nummer],
      ['/bestellungen/3', BESTELLUNG.nummer],
    ] as const) {
      const { unmount } = appRendern(pfad);
      await screen.findAllByText(new RegExp(merkmal));
      expect(screen.queryByTestId('aenderungen-abschnitt')).not.toBeInTheDocument();
      unmount();
    }
    appRendern('/leads?lead=4');
    await screen.findByTestId('lead-detail');
    expect(screen.queryByTestId('aenderungen-abschnitt')).not.toBeInTheDocument();
    expect(p).toHaveLength(0);
  });
});

describe('t06: 403 und 404 im Reiter', () => {
  it('[R-02] 404 (Datensatz nicht sichtbar): ruhiger Hinweis statt Fehlermeldung', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_PROTOKOLL), routen: routen(p, [404, { code: 'nicht_gefunden', meldung: 'x', details: null }]) });
    appRendern('/firmen/5?abschnitt=aenderungen');
    expect(await screen.findByTestId('aenderungen-nicht-gefunden')).toHaveTextContent(de.protokoll.reiterNichtGefunden);
    expect(screen.queryByText(de.fehler.api.nicht_gefunden)).not.toBeInTheDocument();
  });

  it('[R-01] 403 (Recht inzwischen entzogen): Hinweis auf das Recht „Änderungsprotokoll lesen“', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(MIT_PROTOKOLL),
      routen: routen(p, [403, { code: 'keine_berechtigung', meldung: 'x', details: { recht: 'protokoll.lesen' } }]),
    });
    appRendern('/projekte/7?abschnitt=aenderungen');
    expect(await screen.findByTestId('aenderungen-kein-recht')).toHaveTextContent(de.protokoll.reiterKeinRecht);
  });

  it('[T-06] Seitenblättern im Reiter ab mehr als 20 Einträgen', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(MIT_PROTOKOLL), routen: routen(p, [200, seite([FIRMA_UPDATE], 45, 1, 20)]) });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=aenderungen');
    await screen.findAllByTestId('protokoll-eintrag');
    await user.click(screen.getByRole('button', { name: de.liste.weiter }));
    await waitFor(() => expect(p.at(-1)?.parameter.get('seite')).toBe('2'));
    expect(p.at(-1)?.parameter.get('objekt')).toBe('firma');
  });
});

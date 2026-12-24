// [R-03] Zusatzfelder an Projekt, Angebot, Bestellung und Lead (Block R, §14.8): Anzeige mit inaktiven Werten und
// fehlenden Pflichtangaben, Bearbeiten sendet nur geänderte Schlüssel (PATCH), Pflicht im Formular, 422 am Feld.
// Gemockte API, synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { LeadAusgabe } from '../api/typen';
import type { FeldDefinition } from '../api/verwaltung';
import { angebotRouten, testAngebot } from './angebotdaten';
import { testBestellung } from './bestelldaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testProjekt } from './projektdaten';
import { testFirma } from './testdaten';

const def = (id: number, objekt: FeldDefinition['objekt'], code: string, bezeichnung: string, datentyp: FeldDefinition['datentyp'], extra: Partial<FeldDefinition> = {}): FeldDefinition => ({
  id,
  objekt,
  code,
  bezeichnung,
  uebersetzungen: {},
  datentyp,
  auswahlliste: null,
  pflicht: false,
  aktiv: true,
  sortierung: id * 10,
  ...extra,
});

/** Je Objekt: ein Textfeld, ein Zahlfeld (Pflicht) und ein deaktiviertes Feld. */
function defs(objekt: FeldDefinition['objekt']): FeldDefinition[] {
  return [
    def(1, objekt, 'foerdernummer', 'Fördernummer', 'text'),
    def(2, objekt, 'hallen', 'Anzahl Hallen', 'zahl', { pflicht: true }),
    def(3, objekt, 'alte_kennung', 'Alte Kennung', 'text', { aktiv: false }),
  ];
}

function felddefinitionen(a: TestAnfrage): [number, unknown] | undefined {
  if (a.pfad !== '/felddefinitionen' || a.methode !== 'GET') return undefined;
  const objekt = a.parameter.get('objekt') as FeldDefinition['objekt'] | null;
  return [200, objekt ? defs(objekt) : []];
}

const ZUSATZ = {
  zusatzfelder: { foerdernummer: 'F-100' },
  zusatzfelder_inaktiv: { alte_kennung: 'K-7' },
  zusatzfelder_fehlend: ['hallen'],
};

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

function anzeigePruefen() {
  const anzeige = within(screen.getByTestId('zusatzfelder-anzeige'));
  expect(anzeige.getByTestId('zusatzwert-foerdernummer')).toHaveTextContent('F-100');
  expect(anzeige.getByTestId('zusatzwert-inaktiv-alte_kennung')).toHaveTextContent('K-7');
  expect(anzeige.getByTestId('zusatzfelder-fehlend')).toHaveTextContent('Anzahl Hallen');
}

describe('r03: Zusatzfelder an Projekt, Angebot, Bestellung und Lead', () => {
  it('[R-03] Projekt: Anzeige in der Übersicht; Bearbeiten sendet nur den geänderten Schlüssel, Pflicht vor dem Senden', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const projekt = testProjekt(7, 'Halle Nord', ZUSATZ);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => {
        protokoll.push(a);
        if (a.pfad === '/projekte/7') return [200, projekt];
        return felddefinitionen(a);
      },
    });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    await screen.findByTestId('zusatzwert-foerdernummer');
    anzeigePruefen();
    await user.click(screen.getByRole('button', { name: de.projekte.bearbeiten }));
    const formular = within(screen.getByTestId('projekt-bearbeiten'));
    // Änderung, aber Pflichtfeld leer: kein PATCH, Fehler am Feld
    await user.type(await formular.findByLabelText('Fördernummer', { exact: false }), '-B');
    await user.click(formular.getByRole('button', { name: de.projekte.speichern }));
    expect(await formular.findByText(de.fehler.api.zusatzfeld_pflicht)).toBeInTheDocument();
    expect(anfragen(protokoll, 'PATCH', '/projekte/7')).toHaveLength(0);
    // das inaktive Feld ist nicht bearbeitbar
    expect(formular.queryByLabelText('Alte Kennung', { exact: false })).not.toBeInTheDocument();
    await user.type(formular.getByLabelText('Anzahl Hallen', { exact: false }), '3');
    await user.click(formular.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/projekte/7')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/projekte/7')[0]?.body).toEqual({ zusatzfelder: { foerdernummer: 'F-100-B', hallen: 3 } });
  });

  it('[R-03] Angebot: Anzeige im Kopf; Kopfdaten ändern sendet nur geänderte Zusatzfelder (null entfernt)', async () => {
    const protokoll: TestAnfrage[] = [];
    const angebot = testAngebot(5, { zusatzfelder: { foerdernummer: 'F-100', hallen: 2 }, zusatzfelder_inaktiv: { alte_kennung: 'K-7' }, zusatzfelder_fehlend: [] });
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [angebot], { eigene: (a) => (a.pfad === '/firmen/12/ansprechpartner' ? [200, []] : felddefinitionen(a)) }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    expect(await screen.findByTestId('zusatzwert-foerdernummer')).toHaveTextContent('F-100');
    expect(screen.getByTestId('zusatzwert-inaktiv-alte_kennung')).toHaveTextContent('K-7');
    await user.click(screen.getByRole('button', { name: de.angebote.kopf.bearbeiten }));
    const kopf = within(screen.getByTestId('kopf-formular'));
    await user.clear(await kopf.findByLabelText('Fördernummer', { exact: false }));
    await user.click(kopf.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/angebote/5')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/angebote/5')[0]?.body).toEqual({ zusatzfelder: { foerdernummer: null } });
  });

  it('[R-03] Angebot anlegen: 422 zusatzfeld_typ wird am Feld angezeigt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [], {
        eigene: (a) => {
          if (a.pfad === '/firmen/12' && a.methode === 'GET') return [200, testFirma(12, 'Muster Licht GmbH')];
          if (a.pfad === '/firmen/12/ansprechpartner' || a.pfad === '/firmen/12/projekte') return [200, []];
          if (a.pfad === '/angebote' && a.methode === 'POST') {
            return [422, { code: 'zusatzfeld_typ', meldung: 'x', details: { feld: 'zusatzfelder.hallen', erwartet: 'zahl' } }];
          }
          return felddefinitionen(a);
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/firmen/12?abschnitt=angebote');
    await user.click(await screen.findByRole('link', { name: de.angebote.anlegen }));
    await waitFor(() => expect(screen.getByLabelText(de.angebote.felder.vertriebsweg, { exact: false })).toHaveTextContent('über Elektriker'));
    await user.selectOptions(screen.getByLabelText(de.angebote.felder.vertriebsweg, { exact: false }), 'elektriker');
    await user.type(await screen.findByLabelText('Anzahl Hallen', { exact: false }), '4');
    await user.click(screen.getByRole('button', { name: de.angebote.anlegen }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/angebote')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/angebote')[0]?.body).toMatchObject({ zusatzfelder: { hallen: 4 } });
    // Fehler am Feld (zusätzlich zur allgemeinen Meldung)
    const feld = screen.getByTestId('zusatzfeld-hallen');
    await waitFor(() => expect(feld).toHaveAttribute('aria-invalid', 'true'));
    expect(document.getElementById(`${feld.id}-error`)).toHaveTextContent(de.fehler.api.zusatzfeld_typ);
  });

  it('[R-03] Bestellung: Anzeige im Detail; Bearbeiten sendet nur geänderte Zusatzfelder', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const bestellung = testBestellung(3, ZUSATZ);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => {
        protokoll.push(a);
        if (a.pfad === '/bestellungen/3' && a.methode === 'GET') return [200, bestellung];
        if (a.pfad === '/bestellungen/3' && a.methode === 'PATCH') return [200, { ...bestellung, geaendert_am: '2026-12-22T10:00:00Z' }];
        if (a.pfad === '/dokumente') return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 20 }];
        if (a.pfad === '/einstellungen/garantie_monate_standard') return [200, { schluessel: 'garantie_monate_standard', wert: 24 }];
        if (a.pfad === '/lieferanten') return [200, []];
        return felddefinitionen(a);
      },
    });
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await screen.findByTestId('zusatzwert-foerdernummer');
    anzeigePruefen();
    await user.click(screen.getByRole('button', { name: de.allgemein.bearbeiten }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(await dialog.findByLabelText('Anzahl Hallen', { exact: false }), '12,5');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.formular.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/bestellungen/3')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/bestellungen/3')[0]?.body).toEqual({ zusatzfelder: { hallen: 12.5 } });
  });

  it('[R-03] Lead: Anzeige im Detail; Bearbeiten mit firma.bearbeiten sendet PATCH /leads/{id} nur mit geänderten Schlüsseln', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const lead: LeadAusgabe = {
      id: 4,
      eingang_am: '2026-12-20T09:00:00Z',
      kanal: 'website',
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
      ...ZUSATZ,
    };
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => {
        protokoll.push(a);
        if (a.pfad === '/leads' && a.methode === 'GET') return [200, { eintraege: [lead], gesamt: 1, seite: 1, pro_seite: 20 }];
        if (a.pfad === '/leads/4' && a.methode === 'GET') return [200, lead];
        if (a.pfad === '/leads/4' && a.methode === 'PATCH') return [200, lead];
        return felddefinitionen(a);
      },
    });
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    const detail = within(await screen.findByTestId('lead-detail'));
    await detail.findByTestId('zusatzwert-foerdernummer');
    anzeigePruefen();
    await user.click(detail.getByRole('button', { name: de.zusatzfelder.bearbeiten }));
    const formular = within(detail.getByTestId('lead-zusatz-bearbeiten'));
    await user.type(formular.getByLabelText('Anzahl Hallen', { exact: false }), '2');
    await user.click(formular.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/leads/4')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/leads/4')[0]?.body).toEqual({ zusatzfelder: { hallen: 2 } });
  });

  it('[R-03] Lead umgewandelt: eigene Felder nur lesend (PATCH ergäbe 409 lead_umgewandelt)', async () => {
    bildschirmSetzen('pc');
    const lead = { id: 4, eingang_am: '2026-12-20T09:00:00Z', kanal: 'website', quelle: { code: 'website', bezeichnung: 'Website' }, tippgeber_firma: null, tippgeber_person: null, firmenname: 'Musterhallen GmbH', kontaktname: null, email: null, telefon: null, nachricht: null, firma: { id: 5, name: 'Musterhallen GmbH' }, projekt_id: null, zugewiesen_an: null, status: 'umgewandelt', erstellt_von: null, erstellt_am: '2026-12-20T09:00:00Z', geaendert_am: '2026-12-20T09:00:00Z', ...ZUSATZ } as LeadAusgabe;
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => {
        if (a.pfad === '/leads' && a.methode === 'GET') return [200, { eintraege: [lead], gesamt: 1, seite: 1, pro_seite: 20 }];
        if (a.pfad === '/leads/4' && a.methode === 'GET') return [200, lead];
        return felddefinitionen(a);
      },
    });
    appRendern('/leads?lead=4&status=alle');
    const detail = within(await screen.findByTestId('lead-detail'));
    await detail.findByTestId('zusatzwert-foerdernummer');
    expect(detail.queryByRole('button', { name: de.zusatzfelder.bearbeiten })).not.toBeInTheDocument();
  });
});

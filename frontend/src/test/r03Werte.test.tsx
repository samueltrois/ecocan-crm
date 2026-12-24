// [R-03] Neue Auswahlwerte direkt in der Oberfläche: mit felder.verwalten anlegen (POST /auswahllisten/{liste}/werte),
// sonst vorschlagen (POST /auswahllisten/{liste}/vorschlaege) – API-Vertrag Block P, Scheibe C, gemockt. Synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { FreigabeAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, AUSWAHLLISTEN, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testProjekt } from './projektdaten';

const PROJEKT = testProjekt(7, 'Hallenbeleuchtung Nord', {
  beteiligte: [
    { id: 3, firma: { id: 5, name: 'Testbau Nord GmbH' }, rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' }, ansprechpartner: null, ist_rechnungsempfaenger: true, notiz: null },
  ],
});
const VERLOREN = testProjekt(8, 'Lager West', {
  phase: { code: 'verloren', bezeichnung: 'Verloren' },
  ist_offen: false,
  ist_pipeline: false,
  verlustgrund: { code: 'preis', bezeichnung: 'Preis zu hoch' },
});

type Antwort = [number, unknown] | undefined;

/** Auswahllisten mit neuen Werten (nach dem Anlegen lädt die Oberfläche GET /auswahllisten neu). */
function mitWert(liste: string, code: string, bezeichnung: string) {
  return AUSWAHLLISTEN.map((l) =>
    l.code === liste
      ? { ...l, werte: [...l.werte, { id: 9000, code, bezeichnung, uebersetzungen: null, sortierung: 999, aktiv: true, system: false, merkmale: null }] }
      : l,
  );
}

function routen(protokoll: TestAnfrage[], extra: (a: TestAnfrage) => Antwort) {
  let listen = AUSWAHLLISTEN as unknown[];
  return (a: TestAnfrage): Antwort => {
    protokoll.push(a);
    const sonder = extra(a);
    if (sonder) {
      if (sonder[0] === 201 && a.pfad === '/auswahllisten/projektrolle/werte') listen = mitWert('projektrolle', 'lichtplaner', 'Lichtplaner');
      return sonder;
    }
    if (a.pfad === '/auswahllisten') return [200, listen];
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, PROJEKT];
    if (a.pfad === '/projekte/8' && a.methode === 'GET') return [200, VERLOREN];
    if (a.pfad === '/projekte/7/beteiligte' && a.methode === 'PUT') return [200, PROJEKT];
    if (/^\/firmen\/\d+\/ansprechpartner$/.test(a.pfad)) return [200, []];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

async function rolleOeffnen(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('button', { name: de.projekte.beteiligte.bearbeiten }));
  const reihe = within((await screen.findAllByTestId('beteiligung-bearbeiten'))[0] as HTMLElement);
  // Der Knopf erscheint erst mit den geladenen Auswahllisten (erweiterbar).
  await user.click(await reihe.findByRole('button', { name: de.auswahlwerte.neu }));
  return reihe;
}

describe('r03: neue Auswahlwerte bei Projektrolle und Verlustgrund', () => {
  it('r03 p01: mit felder.verwalten legt „Neuer Wert“ die Rolle direkt an (POST …/werte) und wählt sie aus', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer([...RECHTE_VERKAUF, 'felder.verwalten']),
      routen: routen(protokoll, (a) =>
        a.pfad === '/auswahllisten/projektrolle/werte' && a.methode === 'POST'
          ? [201, { id: 9000, code: 'lichtplaner', bezeichnung: 'Lichtplaner', uebersetzungen: null, sortierung: 999, aktiv: true, system: false, merkmale: null }]
          : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=beteiligte');
    const reihe = await rolleOeffnen(user);
    await user.type(reihe.getByLabelText(de.auswahlwerte.bezeichnung), 'Lichtplaner');
    await user.click(reihe.getByRole('button', { name: de.auswahlwerte.anlegen }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/auswahllisten/projektrolle/werte')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/auswahllisten/projektrolle/werte')[0]?.body).toEqual({ bezeichnung: 'Lichtplaner' });
    expect(anfragen(protokoll, 'POST', '/auswahllisten/projektrolle/vorschlaege')).toHaveLength(0);
    await waitFor(() => expect(reihe.getByLabelText(de.projekte.beteiligte.rolle)).toHaveValue('lichtplaner'));
    expect(await reihe.findByRole('option', { name: 'Lichtplaner' })).toBeInTheDocument();
    expect(anfragen(protokoll, 'GET', '/auswahllisten').length).toBeGreaterThan(1);
    await user.click(screen.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PUT', '/projekte/7/beteiligte')).toHaveLength(1));
    expect((anfragen(protokoll, 'PUT', '/projekte/7/beteiligte')[0]?.body as { beteiligte: { rolle: string }[] }).beteiligte[0]?.rolle).toBe('lichtplaner');
  });

  it('r03: 409 auswahlwert_doppelt wählt den vorhandenen Wert und sagt es', async () => {
    apiAttrappe({
      angemeldet: testBenutzer([...RECHTE_VERKAUF, 'felder.verwalten']),
      routen: routen([], (a) =>
        a.pfad === '/auswahllisten/projektrolle/werte'
          ? [409, { code: 'auswahlwert_doppelt', meldung: 'x', details: { auswahlwert_id: 101, code: 'architekt' } }]
          : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=beteiligte');
    const reihe = await rolleOeffnen(user);
    await user.type(reihe.getByLabelText(de.auswahlwerte.bezeichnung), 'ARCHITEKT ');
    await user.click(reihe.getByRole('button', { name: de.auswahlwerte.anlegen }));
    expect(await reihe.findByText(de.auswahlwerte.vorhanden)).toBeInTheDocument();
    expect(reihe.getByLabelText(de.projekte.beteiligte.rolle)).toHaveValue('architekt');
  });

  it('r03: ohne felder.verwalten wird vorgeschlagen (POST …/vorschlaege); Freigabe nötig -> Hinweis mit Weg zu „Meine Vorschläge“', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, (a) =>
        a.pfad === '/auswahllisten/projektrolle/vorschlaege' ? [200, { ergebnis: 'freigabe', wert: null, freigabe_id: 12 }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=beteiligte');
    const reihe = await rolleOeffnen(user);
    expect(reihe.queryByRole('button', { name: de.auswahlwerte.anlegen })).not.toBeInTheDocument();
    await user.type(reihe.getByLabelText(de.auswahlwerte.bezeichnung), 'Lichtplaner');
    await user.click(reihe.getByRole('button', { name: de.auswahlwerte.vorschlagen }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/auswahllisten/projektrolle/vorschlaege')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/auswahllisten/projektrolle/vorschlaege')[0]?.body).toEqual({ bezeichnung: 'Lichtplaner' });
    expect(await reihe.findByText(de.auswahlwerte.zurFreigabe.replace('{{name}}', 'Lichtplaner'))).toBeInTheDocument();
    expect(reihe.getByRole('link', { name: de.auswahlwerte.meineVorschlaege })).toHaveAttribute('href', '/freigaben/meine');
    // Rolle bleibt unverändert, bis der Wert freigegeben ist
    expect(reihe.getByLabelText(de.projekte.beteiligte.rolle)).toHaveValue('auftraggeber');
  });

  it('r03 p07: Verlustgrund vorschlagen – gleicher Name vorhanden -> wird ausgewählt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, (a) =>
        a.pfad === '/auswahllisten/verlustgrund/vorschlaege' ? [200, { ergebnis: 'vorhanden', wert: { id: 902, code: 'termin', bezeichnung: 'Liefer- oder Umsetzungstermin' }, freigabe_id: null }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/projekte/8');
    const verlust = within(await screen.findByTestId('projekt-verlust'));
    await user.click(verlust.getByRole('button', { name: de.projekte.verlust.bearbeiten }));
    const felder = within(verlust.getByTestId('verlust-felder'));
    await user.click(await felder.findByRole('button', { name: de.auswahlwerte.neu }));
    await user.type(felder.getByLabelText(de.auswahlwerte.bezeichnung), 'Umsetzungstermin');
    await user.click(felder.getByRole('button', { name: de.auswahlwerte.vorschlagen }));
    await waitFor(() => expect(felder.getByLabelText(new RegExp(de.projekte.verlust.grund))).toHaveValue('termin'));
    expect(felder.getByText(de.auswahlwerte.vorhanden)).toBeInTheDocument();
  });

  it('r03: bei einer Liste ohne erweiterbar gibt es keinen „Neuer Wert“', async () => {
    apiAttrappe({
      angemeldet: testBenutzer([...RECHTE_VERKAUF, 'felder.verwalten']),
      routen: routen([], (a) =>
        a.pfad === '/auswahllisten' ? [200, AUSWAHLLISTEN.map((l) => (l.code === 'projektrolle' ? { ...l, erweiterbar: false } : l))] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=beteiligte');
    await user.click(await screen.findByRole('button', { name: de.projekte.beteiligte.bearbeiten }));
    const reihe = within((await screen.findAllByTestId('beteiligung-bearbeiten'))[0] as HTMLElement);
    // Erst mit geladenen Listen ist der fehlende Knopf ein Beweis.
    expect(await reihe.findByRole('option', { name: 'Architekt' })).toBeInTheDocument();
    expect(reihe.getByLabelText(de.projekte.beteiligte.rolle)).toBeInTheDocument();
    expect(reihe.queryByRole('button', { name: de.auswahlwerte.neu })).not.toBeInTheDocument();
  });

  it('r03: Liste nicht erweiterbar (422) wird verständlich gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], (a) =>
        a.pfad === '/auswahllisten/projektrolle/vorschlaege' ? [422, { code: 'liste_nicht_erweiterbar', meldung: 'x', details: null }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=beteiligte');
    const reihe = await rolleOeffnen(user);
    await user.type(reihe.getByLabelText(de.auswahlwerte.bezeichnung), 'Lichtplaner');
    await user.click(reihe.getByRole('button', { name: de.auswahlwerte.vorschlagen }));
    expect(await reihe.findByText(de.fehler.api.liste_nicht_erweiterbar)).toBeInTheDocument();
  });
});

// Allgemeiner Vorschlag ohne Projektbezug (Freigabe typ auswahlwert_anlage)
const OHNE_BEZUG: FreigabeAusgabe = {
  id: 12,
  typ: 'auswahlwert_anlage',
  status: 'offen',
  erforderliches_recht: 'felder.verwalten',
  daten: { liste: 'projektrolle', bezeichnung: 'Lichtplaner' },
  bezug_tabelle: null,
  bezug_id: null,
  ergebnis_tabelle: null,
  ergebnis_id: null,
  beantragt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
  beantragt_am: '2026-12-22T08:00:00Z',
  entschieden_von: null,
  entschieden_am: null,
  kommentar: null,
};

describe('r03: Vorschläge ohne Bezug in „Meine Vorschläge“ und in den Freigaben', () => {
  it('r03: „Meine Vorschläge“ zeigt den Vorschlag mit Liste, ohne Projektlink', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => (a.pfad === '/freigaben' ? [200, { eintraege: [OHNE_BEZUG], gesamt: 1, seite: 1, pro_seite: 20 }] : undefined),
    });
    appRendern('/freigaben/meine');
    const karte = within(await screen.findByTestId('mein-vorschlag'));
    expect(karte.getByText('Lichtplaner')).toBeInTheDocument();
    expect(karte.getByText(new RegExp(de.freigaben.auswahlwert.listen.projektrolle))).toBeInTheDocument();
    expect(karte.queryByRole('link')).not.toBeInTheDocument();
  });

  it('r03: Freigaben-Ansicht zeigt den Vorschlag ohne Projekte und lässt neu anlegen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(['felder.verwalten']),
      routen: (a) => {
        protokoll.push(a);
        if (a.pfad === '/freigaben' && a.methode === 'GET') return [200, { eintraege: [OHNE_BEZUG], gesamt: 1, seite: 1, pro_seite: 20 }];
        if (a.pfad === '/auswahllisten/projektrolle/aehnliche') return [200, []];
        if (a.pfad === '/freigaben/12/entscheiden') return [200, { ...OHNE_BEZUG, status: 'freigegeben', ergebnis_tabelle: 'auswahlwert', ergebnis_id: 9000 }];
        return undefined;
      },
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const karte = within(await screen.findByTestId('freigabe'));
    expect(karte.getByText('Lichtplaner')).toBeInTheDocument();
    expect(karte.getByText(de.freigaben.auswahlwert.listen.projektrolle)).toBeInTheDocument();
    expect(karte.queryByText(/Betroffene Projekte/)).not.toBeInTheDocument();
    expect(karte.getByText(de.freigaben.auswahlwert.ohneBezug)).toBeInTheDocument();
    await user.click(await karte.findByRole('button', { name: de.freigaben.freigeben }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/freigaben/12/entscheiden')).toBe(true));
  });
});

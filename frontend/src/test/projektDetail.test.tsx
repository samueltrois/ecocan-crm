import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { ProjektAusgabe } from '../api/typen';
import { apiAttrappe, auswahlBereit, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';
import { seite, testProjekt } from './projektdaten';

function routen(protokoll: TestAnfrage[], projekt: ProjektAusgabe | null, o: { post?: (a: TestAnfrage) => [number, unknown] } = {}) {
  let aktuell = projekt;
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte' && a.methode === 'POST') {
      if (o.post) return o.post(a);
      const body = a.body as { name: string; phase: string };
      aktuell = testProjekt(7, body.name, { nummer: 'P-2627-001', phase: { code: body.phase, bezeichnung: body.phase } });
      return [201, aktuell];
    }
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return aktuell ? [200, aktuell] : [404, { code: 'nicht_gefunden', meldung: 'x', details: null }];
    if (a.pfad === '/projekte/7' && a.methode === 'PATCH' && aktuell) {
      aktuell = { ...aktuell, ...(a.body as Partial<ProjektAusgabe>), geaendert_am: '2026-12-22T10:00:00Z' } as ProjektAusgabe;
      return [200, aktuell];
    }
    if (a.pfad === '/projekte/7/verlauf') {
      return [200, { eintraege: [{ id: 30, firma: null, projekt_id: 7, person: null, art: { code: 'notiz', bezeichnung: 'Notiz' }, zeitpunkt: '2026-12-20T10:00:00Z', betreff: 'Projekt verloren', text: 'Mitbewerber war günstiger', quelle: 'manuell', erfasst_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' } }], gesamt: 1, seite: 1, pro_seite: 20 }];
    }
    if (a.pfad === '/firmen' && a.methode === 'GET') return [200, seite([testFirma(5, 'Testbau Nord GmbH')])];
    if (a.pfad === '/firmen/5/ansprechpartner') return [200, []];
    return undefined;
  };
}

const posts = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/projekte' && a.methode === 'POST');

describe('p03 z01: Projekt anlegen', () => {
  it('z01 p03: kein Feld für die Nummer; Pflicht Name, Verantwortlicher und Wiedervorlage bei offener Phase', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, null) });
    const user = userEvent.setup();
    appRendern('/projekte/neu');
    expect(await screen.findByRole('heading', { name: de.ansichten.projektAnlegen.titel })).toBeInTheDocument();
    expect(screen.getByText(de.projekte.felder.nummerAutomatisch)).toBeInTheDocument();
    expect(screen.queryByLabelText(de.projekte.felder.nummer)).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: de.projekte.anlegen }));
    expect(screen.getByText(de.projekte.pflicht.name)).toBeInTheDocument();
    expect(screen.getByText(de.projekte.pflicht.wiedervorlage)).toBeInTheDocument();
    expect(posts(protokoll)).toHaveLength(0);
  });

  it('z01 p03 p05 p01: sendet ohne nummer, Vergabemonat als 1. des Monats, Firma mit Rolle; danach das Detail mit Systemnummer', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, null) });
    const user = userEvent.setup();
    appRendern('/projekte/neu');
    await user.type(await screen.findByLabelText(de.projekte.felder.name, { exact: false }), 'Hallenbeleuchtung Nord');
    await waitFor(() => expect(screen.getByLabelText(de.projekte.felder.phase, { exact: false })).toHaveTextContent('Angebot'));
    await user.selectOptions(screen.getByLabelText(de.projekte.felder.phase, { exact: false }), 'angebot');
    fireEvent.change(screen.getByLabelText(de.projekte.felder.wiedervorlageAm, { exact: false }), { target: { value: '2027-01-15' } });
    await user.selectOptions(screen.getByLabelText(de.projekte.felder.vertriebsweg), 'elektriker');
    await user.type(screen.getByLabelText(de.projekte.felder.budgetpreis), '125000');
    await user.type(screen.getByLabelText(de.projekte.felder.wahrscheinlichkeit), '40');
    await user.type(screen.getByLabelText(de.projekte.felder.marge), '22,5');
    await user.selectOptions(screen.getByLabelText('Geplanter Vergabemonat: Monat'), '03');
    await user.selectOptions(screen.getByLabelText('Geplanter Vergabemonat: Jahr'), '2027');
    await user.type(screen.getByLabelText(de.projekte.felder.firma), 'Testbau');
    await user.click(await screen.findByRole('listitem', { name: /Testbau Nord GmbH/ }));
    await user.selectOptions(screen.getByLabelText(de.projekte.felder.firmaRolle), 'elektriker');
    await user.click(screen.getByRole('button', { name: de.projekte.anlegen }));
    await waitFor(() => expect(posts(protokoll)).toHaveLength(1));
    const body = posts(protokoll)[0]?.body as Record<string, unknown>;
    expect(body).not.toHaveProperty('nummer');
    expect(body).toMatchObject({
      name: 'Hallenbeleuchtung Nord',
      phase: 'angebot',
      verantwortlich_id: 1,
      wiedervorlage_am: '2027-01-15',
      vertriebsweg: 'elektriker',
      budgetpreis: 125000,
      wahrscheinlichkeit_pct: 40,
      marge_pct: 22.5,
      vergabemonat: '2027-03-01',
      firma_id: 5,
      firma_rolle: 'elektriker',
    });
    expect(await screen.findByTestId('projekt-nummer')).toHaveTextContent('P-2627-001');
    expect(screen.getByText('Projekt P-2627-001 ist angelegt.')).toBeInTheDocument();
  });

  it('p08: Server-Pflichtfehler verantwortlich_fehlt wird verständlich angezeigt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, null, {
        post: () => [422, { code: 'verantwortlich_fehlt', meldung: 'x', details: { feld: 'verantwortlich_id', phase: 'anfrage' } }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/projekte/neu');
    await user.type(await screen.findByLabelText(de.projekte.felder.name, { exact: false }), 'Lager West');
    fireEvent.change(screen.getByLabelText(de.projekte.felder.wiedervorlageAm, { exact: false }), { target: { value: '2027-01-15' } });
    await user.click(screen.getByRole('button', { name: de.projekte.anlegen }));
    expect((await screen.findAllByText(de.fehler.api.verantwortlich_fehlt)).length).toBeGreaterThan(0);
    // ohne Firma weder firma_id noch firma_rolle (firma_rolle ist ein Code, nie null)
    expect(posts(protokoll)[0]?.body).not.toHaveProperty('firma_id');
    expect(posts(protokoll)[0]?.body).not.toHaveProperty('firma_rolle');
  });

  it('r01: ohne projekt.bearbeiten ist „Projekt anlegen“ gesperrt', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF.filter((r) => r !== 'projekt.bearbeiten')) });
    appRendern('/projekte/neu');
    expect(await screen.findByText(de.fehler.keineBerechtigung.titel)).toBeInTheDocument();
  });
});

describe('p06: Projekt-Detail', () => {
  const projekt = testProjekt(7, 'Hallenbeleuchtung Nord', {
    phase: { code: 'angebot', bezeichnung: 'Angebot' },
    vertriebsweg: { code: 'elektriker', bezeichnung: 'über Elektriker' },
    rechnungsempfaenger: { id: 9, name: 'Elektro Beispiel GmbH' },
    lead_quelle: { code: 'kundentipp', bezeichnung: 'Kundentipp' },
    tippgeber_firma: { id: 5, name: 'Testbau Nord GmbH' },
    tippgeber_person: { id: 8, name: 'Herr Tippmann' },
    budgetpreis: 125000,
    wahrscheinlichkeit_pct: 40,
    marge_pct: 22.5,
    vergabemonat: '2027-03-01',
    gewichteter_umsatz: 50000,
    erwartete_marge: 28125,
    erwartete_marge_gewichtet: 11250,
    ki_wahrscheinlichkeit_pct: 35,
    ki_begruendung: 'Ähnliche Projekte',
  });

  it('p06 p19: gewichteter Umsatz, erwartete Marge und erwartete Marge gewichtet getrennt beschriftet; KI-Schätzung gekennzeichnet', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], projekt) });
    appRendern('/projekte/7');
    const umsatz = await screen.findByTestId('forecast-gewichteter-umsatz');
    expect(umsatz).toHaveTextContent(de.projekte.forecast.gewichteterUmsatz);
    expect(umsatz).toHaveTextContent(/50\.000,00\s€/);
    const marge = screen.getByTestId('forecast-erwartete-marge');
    expect(marge).toHaveTextContent(de.projekte.forecast.erwarteteMarge);
    expect(marge).toHaveTextContent(/28\.125,00\s€/);
    const gewichtet = screen.getByTestId('forecast-erwartete-marge-gewichtet');
    expect(gewichtet).toHaveTextContent(de.projekte.forecast.erwarteteMargeGewichtet);
    expect(gewichtet).toHaveTextContent(/11\.250,00\s€/);
    const ki = screen.getByTestId('forecast-ki');
    expect(ki).toHaveTextContent(de.projekte.forecast.kiTitel);
    expect(ki).toHaveTextContent('35 %');
    expect(ki).toHaveTextContent(de.projekte.forecast.kiHinweis);
  });

  it('p06: ohne Budget zeigt der Forecast „noch nicht berechenbar“ statt 0', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], testProjekt(7, 'Lager West')) });
    appRendern('/projekte/7');
    expect(await screen.findByTestId('forecast-gewichteter-umsatz')).toHaveTextContent(de.projekte.forecast.fehlt);
  });

  it('p04 p05 k12 k21: Vertriebsweg, Rechnungsempfänger, Lead-Quelle, Tippgeber und Vergabemonat', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], projekt) });
    appRendern('/projekte/7');
    const daten = within(await screen.findByTestId('projekt-stammdaten'));
    expect(daten.getByText('über Elektriker')).toBeInTheDocument();
    expect(daten.getByRole('link', { name: 'Elektro Beispiel GmbH' })).toHaveAttribute('href', '/firmen/9');
    expect(daten.getByText('Kundentipp')).toBeInTheDocument();
    expect(daten.getByRole('link', { name: 'Testbau Nord GmbH' })).toHaveAttribute('href', '/firmen/5');
    expect(daten.getByRole('link', { name: 'Herr Tippmann' })).toHaveAttribute('href', '/personen/8');
    expect(daten.getByText('März 2027')).toBeInTheDocument();
  });

  it('p05: Bearbeiten sendet nur geänderte Felder (nie nummer)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, projekt) });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    await user.click(await screen.findByRole('button', { name: de.projekte.bearbeiten }));
    const formular = within(screen.getByTestId('projekt-bearbeiten'));
    const wk = formular.getByLabelText(de.projekte.felder.wahrscheinlichkeit);
    await user.clear(wk);
    await user.type(wk, '60');
    // nur das Jahr gewählt -> Hinweis, nichts gesendet (kein stilles Löschen des Monats)
    await user.selectOptions(formular.getByLabelText('Geplanter Vergabemonat: Monat'), '');
    await user.click(formular.getByRole('button', { name: de.projekte.speichern }));
    expect(formular.getByText(de.projekte.pflicht.monat)).toBeInTheDocument();
    expect(protokoll.filter((a) => a.methode === 'PATCH')).toHaveLength(0);
    await user.selectOptions(formular.getByLabelText('Geplanter Vergabemonat: Monat'), '05');
    await user.click(formular.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'PATCH')).toHaveLength(1));
    expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ wahrscheinlichkeit_pct: 60, vergabemonat: '2027-05-01' });
  });

  it('p07: verlorenes Projekt zeigt Grund, offenen Mitbewerber-Vorschlag und Vergabepreis; Bemerkung im Verlauf', async () => {
    const verloren = testProjekt(7, 'Hallenbeleuchtung Nord', {
      phase: { code: 'verloren', bezeichnung: 'Verloren' },
      ist_offen: false,
      verlustgrund: { code: 'preis', bezeichnung: 'Preis zu hoch' },
      mitbewerber_vorschlag: { freigabe_id: 4, bezeichnung: 'Neonwerk Muster' },
      vergabepreis: 98000,
    });
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], verloren) });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    const verlust = within(await screen.findByTestId('projekt-verlust'));
    expect(verlust.getByText('Preis zu hoch')).toBeInTheDocument();
    expect(verlust.getByTestId('mitbewerber-vorschlag')).toHaveTextContent('Mitbewerber vorgeschlagen: Neonwerk Muster (Freigabe offen)');
    expect(verlust.getByText(/98\.000,00\s€/)).toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: de.projekte.abschnitte.verlauf }));
    expect(await within(await screen.findByTestId('projekt-verlauf')).findByText('Mitbewerber war günstiger')).toBeInTheDocument();
  });

  it('p07: Vergabepreis nachträglich erfassen (PATCH ohne Phase und ohne Bemerkung, offener Mitbewerber-Vorschlag bleibt)', async () => {
    const protokoll: TestAnfrage[] = [];
    const verloren = testProjekt(7, 'Hallenbeleuchtung Nord', {
      phase: { code: 'verloren', bezeichnung: 'Verloren' },
      ist_offen: false,
      verlustgrund: { code: 'preis', bezeichnung: 'Preis zu hoch' },
      mitbewerber_vorschlag: { freigabe_id: 4, bezeichnung: 'Neonwerk Muster' },
    });
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, verloren) });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    const verlust = within(await screen.findByTestId('projekt-verlust'));
    await user.click(verlust.getByRole('button', { name: de.projekte.verlust.bearbeiten }));
    const formular = within(verlust.getByTestId('verlust-bearbeiten'));
    expect(formular.queryByLabelText(de.projekte.verlust.bemerkung)).not.toBeInTheDocument();
    expect(await auswahlBereit(formular.getByLabelText(de.projekte.verlust.grund, { exact: false }))).toHaveValue('preis');
    await user.type(formular.getByLabelText(de.projekte.verlust.vergabepreis), '105000');
    await user.click(formular.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'PATCH')).toHaveLength(1));
    expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ verlustgrund: 'preis', vergabepreis: 105000 });
  });

  it('r02: nicht sichtbares Projekt (404) zeigt „nicht gefunden“ und den Weg zur Liste', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], null) });
    appRendern('/projekte/7');
    expect(await screen.findByText(de.fehler.api.nicht_gefunden)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: de.projekte.zurListe })).toHaveAttribute('href', '/projekte');
  });
});

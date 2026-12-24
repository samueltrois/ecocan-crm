import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { MailingAusgabe, MailingVorschau, PersonAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

// Synthetische Testdaten
function mailing(extra: Partial<MailingAusgabe> = {}): MailingAusgabe {
  return {
    id: 3,
    name: 'Frühjahr 2027',
    textvorlage_id: null,
    betreff: 'Neuheiten für {{firma.name}}',
    inhalt: '{{briefanrede}},\nunsere Neuheiten …',
    zielgruppe: { firmentypen: ['kunde'], nur_aktive_firmen: true },
    status: 'entwurf',
    geplant_fuer: null,
    versendet_am: null,
    erstellt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    erstellt_am: '2026-12-20T09:00:00Z',
    geaendert_am: '2026-12-20T09:00:00Z',
    zaehler: { offen: 0, gesendet: 0, fehler: 0, ausgeschlossen: 0 },
    ...extra,
  };
}

const VORSCHAU: MailingVorschau = {
  gesamt: 3,
  anzahl_empfaenger: 1,
  anzahl_ausgeschlossen: 2,
  empfaenger: [
    { person: { id: 1, name: 'Dr. Anna Beispiel' }, firma: { id: 5, name: 'Muster Licht GmbH' }, email: 'anna@muster.example', status: 'offen', grund: null },
    { person: { id: 2, name: 'Bernd Probe' }, firma: { id: 5, name: 'Muster Licht GmbH' }, email: 'bernd@muster.example', status: 'ausgeschlossen', grund: 'kein_einverstaendnis' },
    { person: { id: 3, name: 'Clara Test' }, firma: { id: 6, name: 'Testbau Nord GmbH' }, email: 'clara@testbau.example', status: 'ausgeschlossen', grund: 'widerspruch' },
  ],
  beispiel: { an: 'anna@muster.example', betreff: 'Neuheiten für Muster Licht GmbH', text: 'Sehr geehrte Frau Dr. Beispiel,\nunsere Neuheiten …' },
};

const VORLAGEN = [{ id: 7, art: 'email', name: 'Neuheiten', betreff: 'Neu bei EcoCan', inhalt: '{{briefanrede}},\nNeues aus der Lichtwelt', sprache: 'de', aktiv: true }];

function routen(protokoll: TestAnfrage[], o: { post?: () => [number, unknown]; senden?: () => [number, unknown] } = {}) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/mailings' && a.methode === 'GET') return [200, { eintraege: [mailing()], gesamt: 1, seite: 1, pro_seite: 20 }];
    if (a.pfad === '/mailings' && a.methode === 'POST') return o.post?.() ?? [201, mailing({ id: 3, ...(a.body as object) })];
    if (a.pfad === '/mailings/platzhalter') return [200, { briefanrede: 'Sehr geehrte …', 'firma.name': 'Firmenname' }];
    if (a.pfad === '/mailings/3' && a.methode === 'GET') return [200, mailing()];
    if (a.pfad === '/mailings/3/empfaenger-vorschau') return [200, VORSCHAU];
    if (a.pfad === '/mailings/3/senden') return o.senden?.() ?? [200, mailing({ status: 'versendet', versendet_am: '2026-12-21T10:00:00Z', zaehler: { offen: 0, gesendet: 1, fehler: 0, ausgeschlossen: 2 } })];
    if (a.pfad === '/textvorlagen' && a.methode === 'GET') return [200, a.parameter.get('aktiv') === 'false' ? [] : VORLAGEN];
    if (a.pfad === '/textvorlagen' && a.methode === 'POST') return [201, { id: 8, aktiv: true, ...(a.body as object) }];
    return undefined;
  };
}

describe('k19: Mailings', () => {
  it('k19 r01: Mailings nur mit mailing.versenden', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/mailings');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
  });

  it('k19: Mailing anlegen mit Textvorlage und Zielgruppenfilter (POST /mailings)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/mailings');
    await user.click(await screen.findByRole('button', { name: de.mailings.neu }));
    const formular = within(await screen.findByTestId('mailing-formular'));
    await user.type(formular.getByLabelText(de.mailings.felder.name, { exact: false }), 'Frühjahr 2027');
    await waitFor(() => expect(formular.getByLabelText(de.mailings.felder.vorlage)).toHaveTextContent('Neuheiten'));
    await user.selectOptions(formular.getByLabelText(de.mailings.felder.vorlage), '7');
    expect(formular.getByLabelText(de.mailings.felder.betreff, { exact: false })).toHaveValue('Neu bei EcoCan');
    await user.click(await formular.findByRole('checkbox', { name: 'Kunde' }));
    await user.click(formular.getByRole('checkbox', { name: 'A' }));
    await user.type(formular.getByLabelText(de.mailings.zielgruppe.plz), '1, 80');
    await user.click(await formular.findByRole('checkbox', { name: 'Anna Beispiel (AB)' }));
    await user.click(formular.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/mailings' && a.methode === 'POST')).toBe(true));
    expect(protokoll.find((a) => a.pfad === '/mailings' && a.methode === 'POST')?.body).toEqual({
      name: 'Frühjahr 2027',
      textvorlage_id: 7,
      betreff: 'Neu bei EcoCan',
      inhalt: '{{briefanrede}},\nNeues aus der Lichtwelt',
      geplant_fuer: null,
      zielgruppe: {
        firmentypen: ['kunde'],
        klassifizierung: ['a'],
        plz_beginnt_mit: ['1', '80'],
        betreuer_ids: [2],
        nur_hauptkontakt: false,
        nur_aktive_firmen: true,
      },
    });
    expect(await screen.findByTestId('mailing-detail')).toBeInTheDocument();
  });

  it('k19: 422 platzhalter_unbekannt nennt die unbekannten Platzhalter; zielgruppe geht immer mit (Pflichtfeld)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen(protokoll, { post: () => [422, { code: 'platzhalter_unbekannt', meldung: 'x', details: { platzhalter: ['kunde.vorname'], erlaubt: ['briefanrede', 'firma.name'] } }] }),
    });
    const user = userEvent.setup();
    appRendern('/mailings?neu=1');
    const formular = within(await screen.findByTestId('mailing-formular'));
    await user.type(formular.getByLabelText(de.mailings.felder.name, { exact: false }), 'Test');
    await user.type(formular.getByLabelText(de.mailings.felder.betreff, { exact: false }), 'Hallo');
    await user.type(formular.getByLabelText(/^Text\s*\*?$/), 'Text');
    await user.click(formular.getByRole('button', { name: de.allgemein.speichern }));
    expect(await formular.findByTestId('platzhalter-unbekannt')).toHaveTextContent('{{kunde.vorname}}');
    expect(formular.getByTestId('platzhalter-liste')).toHaveTextContent('{{firma.name}}');
    // ohne gewählte Filter: zielgruppe trotzdem gesendet (nur Standardschalter = keine Einschränkung)
    expect(protokoll.find((a) => a.pfad === '/mailings' && a.methode === 'POST')?.body).toMatchObject({
      zielgruppe: { nur_hauptkontakt: false, nur_aktive_firmen: true },
    });
  });

  it('k19: Empfänger-Vorschau mit Ausschlussgrund und Beispiel-Mail; Senden erst nach Bestätigung', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/mailings');
    await user.click(await screen.findByRole('button', { name: 'Mailing Frühjahr 2027 öffnen' }));
    const detail = within(await screen.findByTestId('mailing-detail'));
    await user.click(detail.getByRole('button', { name: de.mailings.vorschauLaden }));
    const vorschau = within(await detail.findByTestId('mailing-vorschau'));
    expect(vorschau.getByText('1 Empfänger, 2 ausgeschlossen (von 3)')).toBeInTheDocument();
    const zeilen = vorschau.getAllByTestId('mailing-empfaenger');
    expect(zeilen[1]).toHaveTextContent(de.mailings.grund.kein_einverstaendnis);
    expect(zeilen[2]).toHaveTextContent(de.mailings.grund.widerspruch);
    expect(vorschau.getByTestId('mailing-beispiel')).toHaveTextContent('Sehr geehrte Frau Dr. Beispiel');

    await user.click(detail.getByRole('button', { name: de.mailings.senden }));
    expect(protokoll.some((a) => a.pfad === '/mailings/3/senden')).toBe(false);
    await user.click(await screen.findByRole('button', { name: de.mailings.jetztSenden }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/mailings/3/senden' && a.methode === 'POST')).toBe(true));
    expect(await detail.findByText(de.mailings.status.versendet)).toBeInTheDocument();
    expect(detail.getByTestId('mailing-zaehler')).toHaveTextContent('1 gesendet');
  });

  it('k19: 503 mailversand_nicht_konfiguriert wird gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: routen([], { senden: () => [503, { code: 'mailversand_nicht_konfiguriert', meldung: 'x', details: { adapter: 'smtp' } }] }),
    });
    const user = userEvent.setup();
    appRendern('/mailings?mailing=3');
    const detail = within(await screen.findByTestId('mailing-detail'));
    await user.click(detail.getByRole('button', { name: de.mailings.senden }));
    await user.click(await screen.findByRole('button', { name: de.mailings.jetztSenden }));
    expect(await detail.findByRole('alert')).toHaveTextContent(de.fehler.api.mailversand_nicht_konfiguriert);
  });

  it('k19: Textvorlage anlegen (POST /textvorlagen)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/mailings?reiter=vorlagen');
    expect(await screen.findByTestId('textvorlage')).toHaveTextContent('Neuheiten');
    await user.type(screen.getByLabelText(de.mailings.vorlagen.name), 'Herbst');
    await user.type(screen.getByLabelText(/^Text\s*\*?$/), 'Hallo');
    await user.click(screen.getByRole('button', { name: de.mailings.vorlagen.anlegen }));
    await waitFor(() =>
      expect(protokoll.find((a) => a.pfad === '/textvorlagen' && a.methode === 'POST')?.body).toEqual({
        art: 'email',
        name: 'Herbst',
        betreff: null,
        inhalt: 'Hallo',
        sprache: 'de',
        ist_standard: false,
      }),
    );
  });
});

function person(extra: Partial<PersonAusgabe> = {}): PersonAusgabe {
  return {
    id: 1,
    anrede: 'Frau',
    titel: 'Dr.',
    vorname: 'Anna',
    nachname: 'Beispiel',
    name: 'Frau Dr. Anna Beispiel',
    mobil: null,
    notiz: null,
    werbung_erlaubt: false,
    werbung_einwilligung_am: null,
    werbung_widerspruch_am: null,
    anonymisiert_am: null,
    beschaeftigungen: [],
    ...extra,
  };
}

describe('k19: Werbeeinwilligung auf der Personenseite', () => {
  it('k19: Einwilligung eintragen sendet PATCH werbung_erlaubt=true', async () => {
    const protokoll: TestAnfrage[] = [];
    let aktuell = person();
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => {
        protokoll.push(a);
        if (a.pfad === '/personen/1' && a.methode === 'PATCH') {
          aktuell = person({ werbung_erlaubt: true, werbung_einwilligung_am: '2026-12-21T09:00:00Z' });
          return [200, aktuell];
        }
        if (a.pfad === '/personen/1') return [200, aktuell];
        return undefined;
      },
    });
    const user = userEvent.setup();
    appRendern('/personen/1');
    const karte = within(await screen.findByTestId('werbeeinwilligung'));
    expect(karte.getByText(de.werbung.keine)).toBeInTheDocument();
    await user.click(karte.getByRole('button', { name: de.werbung.erlaubtSetzen }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ werbung_erlaubt: true }));
    expect(await karte.findByText(de.werbung.erlaubt)).toBeInTheDocument();
    expect(karte.getByRole('button', { name: de.werbung.widerspruchSetzen })).toBeInTheDocument();
  });

  it('k19: Widerspruch wird angezeigt; ohne firma.bearbeiten kein Ändern', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(['firma.lesen_alle']),
      routen: (a) => (a.pfad === '/personen/1' ? [200, person({ werbung_widerspruch_am: '2026-12-01T09:00:00Z' })] : undefined),
    });
    appRendern('/personen/1');
    const karte = within(await screen.findByTestId('werbeeinwilligung'));
    expect(karte.getByText(de.werbung.widerspruch)).toBeInTheDocument();
    expect(karte.queryByRole('button')).not.toBeInTheDocument();
  });
});

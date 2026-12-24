import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { EntwurfAusgabe } from '../api/typen';
import { testFirma } from './testdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

// ---------------------------------------------------------------------------
// Synthetische Testdaten

function entwurf(extra: Partial<EntwurfAusgabe> = {}): EntwurfAusgabe {
  return {
    id: 1,
    status: 'entwurf',
    kanal: 'app_sprachnotiz',
    werkzeug: 'sprachnotiz',
    eingabe_text: 'War gerade bei Firma Testbau Nord, Tipp: Nachbarfirma Musterhallen baut neue Halle',
    erkannte_firma: { id: 5, name: 'Testbau Nord GmbH' },
    zusammenfassung: 'Firma: Testbau Nord GmbH.\nIch speichere nach Ihrer Bestätigung:\n1. Notiz …\nSoll ich das so speichern?',
    aktionen: [
      { typ: 'notiz', firma_id: null, person_id: null, art: 'besuch', betreff: null, text: 'Kein Projekt', beschreibung: 'Notiz im Verlauf: Kein Projekt' },
      { typ: 'naechster_kontakt', firma_id: null, datum: '2027-03-01', beschreibung: 'Nächster Kontakt am 01.03.2027' },
      {
        typ: 'person_vorschlag',
        firma_id: null,
        anrede: 'Herr',
        titel: null,
        vorname: null,
        nachname: 'Zettler',
        funktion: 'Einkaufsleiter',
        abteilung: null,
        telefon: null,
        mobil: null,
        email: null,
        notiz: null,
        beschreibung: 'Neuer Ansprechpartner Herr Zettler (Einkaufsleiter)',
      },
      {
        typ: 'lead',
        quelle: 'kundentipp',
        firmenname: 'Musterhallen GmbH',
        firma_id: null,
        kontaktname: null,
        telefon: null,
        email: null,
        nachricht: 'baut neue Halle',
        tippgeber_firma_id: null,
        tippgeber_person_id: null,
        beschreibung: 'Neuer Lead (Kundentipp von Testbau Nord GmbH): Musterhallen GmbH – baut neue Halle',
      },
    ],
    entfernt: [{ kategorie: 'gesundheit', hinweis: 'Angabe zur Gesundheit', anzahl: 1 }],
    hinweise: [],
    erstellt_am: '2026-12-21T10:00:00Z',
    ablauf_am: '2026-12-21T10:30:00Z',
    bestaetigt_am: null,
    ausgefuehrt_am: null,
    ergebnis: null,
    ...extra,
  };
}

const AUSGEFUEHRT = entwurf({
  status: 'ausgefuehrt',
  ergebnis: [
    { typ: 'notiz', tabelle: 'verlaufseintrag', id: 12 },
    { typ: 'naechster_kontakt', tabelle: 'firma', id: 5, datum: '2027-03-01' },
    { typ: 'person_vorschlag', tabelle: 'freigabe', id: 3 },
    { typ: 'lead', tabelle: 'lead', id: 4, bereits_offen: true },
  ],
});

type Antwort = [number, unknown];

function routen(
  protokoll: TestAnfrage[],
  o: {
    sprachnotiz?: () => Antwort;
    patch?: (a: TestAnfrage) => Antwort;
    bestaetigen?: () => Antwort;
    verwerfen?: () => Antwort;
    laden?: () => Antwort;
  } = {},
) {
  return (a: TestAnfrage): Antwort | undefined => {
    protokoll.push(a);
    if (a.pfad === '/entwuerfe/1' && a.methode === 'GET') return o.laden ? o.laden() : [200, entwurf()];
    if (a.pfad === '/sprachnotizen' && a.methode === 'POST') return o.sprachnotiz ? o.sprachnotiz() : [201, entwurf()];
    if (a.pfad === '/entwuerfe/1' && a.methode === 'PATCH') {
      if (o.patch) return o.patch(a);
      const body = a.body as { aktionen?: EntwurfAusgabe['aktionen']; firma_id?: number };
      return [
        200,
        entwurf({
          ...(body.aktionen ? { aktionen: body.aktionen.map((x) => ({ ...x, beschreibung: `neu: ${x.typ}` })) } : {}),
          ...(body.firma_id ? { erkannte_firma: { id: body.firma_id, name: 'Gewählt GmbH' }, hinweise: [] } : {}),
        }),
      ];
    }
    if (a.pfad === '/entwuerfe/1/bestaetigen') return o.bestaetigen ? o.bestaetigen() : [200, AUSGEFUEHRT];
    if (a.pfad === '/entwuerfe/1/verwerfen') return o.verwerfen ? o.verwerfen() : [200, entwurf({ status: 'verworfen' })];
    if (a.pfad === '/firmen/5' && a.methode === 'GET') return [200, testFirma(5, 'Testbau Nord GmbH')];
    if (a.pfad === '/firmen/5/ansprechpartner') return [200, []];
    if (a.pfad === '/firmen' && a.methode === 'GET') {
      return [200, { eintraege: [testFirma(9, 'Gewählt GmbH')], gesamt: 1, seite: 1, pro_seite: 8 }];
    }
    return undefined;
  };
}

const schreibend = (p: TestAnfrage[]) => p.filter((a) => a.methode !== 'GET');
const formular = (p: TestAnfrage[]) => p.find((a) => a.pfad === '/sprachnotizen')?.body as FormData;

// ---------------------------------------------------------------------------
// MediaRecorder- und Mikrofon-Attrappe (kein echtes Audio)

const spurStop = vi.fn();

class MediaRecorderAttrappe {
  static isTypeSupported = (mime: string) => mime.startsWith('audio/webm');
  state: 'inactive' | 'recording' = 'inactive';
  mimeType: string;
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  constructor(_stream: unknown, optionen?: { mimeType?: string }) {
    this.mimeType = optionen?.mimeType ?? 'audio/webm';
  }
  start() {
    this.state = 'recording';
  }
  stop() {
    this.state = 'inactive';
    this.ondataavailable?.({ data: new Blob(['synthetisches Audio'], { type: this.mimeType }) });
    this.onstop?.();
  }
}

function mikrofonSetzen(getUserMedia: () => Promise<unknown>) {
  vi.stubGlobal('MediaRecorder', MediaRecorderAttrappe);
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn(getUserMedia) } });
}

const mitStream = () => Promise.resolve({ getTracks: () => [{ stop: spurStop }] });

afterEach(() => {
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: undefined });
  spurStop.mockReset();
});

async function dialogOeffnen(pfad = '/') {
  const user = userEvent.setup();
  appRendern(pfad);
  await user.click(await screen.findByRole('button', { name: de.sprachnotiz.knopf }));
  const dialog = within(await screen.findByRole('dialog'));
  return { user, dialog };
}

async function textAuswerten(pfad = '/') {
  const { user, dialog } = await dialogOeffnen(pfad);
  await user.type(dialog.getByLabelText(de.sprachnotiz.textEingeben), 'War gerade bei Firma Testbau Nord');
  await user.click(dialog.getByRole('button', { name: de.sprachnotiz.auswerten }));
  await dialog.findByTestId('sprachnotiz-entwurf');
  return { user, dialog };
}

// ---------------------------------------------------------------------------

describe('k21: Sprachnotiz – Eingabe und Entwurf', () => {
  it('k21: Text eintippen erzeugt einen Entwurf; vor dem Bestätigen wird nichts gespeichert', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const { dialog } = await textAuswerten();

    const daten = formular(protokoll);
    expect(daten).toBeInstanceOf(FormData);
    expect(daten.get('text')).toBe('War gerade bei Firma Testbau Nord');
    expect(daten.get('audio')).toBeNull();
    expect(daten.get('firma_id')).toBeNull();

    expect(dialog.getByTestId('sprachnotiz-zusammenfassung')).toHaveTextContent('Soll ich das so speichern?');
    expect(dialog.getByTestId('sprachnotiz-firma')).toHaveTextContent('Testbau Nord GmbH');
    const aktionen = dialog.getAllByTestId('sprachnotiz-aktion');
    expect(aktionen.map((a) => a.getAttribute('data-typ'))).toEqual(['notiz', 'naechster_kontakt', 'person_vorschlag', 'lead']);
    // neuer Ansprechpartner geht zur Freigabe (K-04), Tipp wird Lead „Kundentipp“ (K-12)
    expect(within(aktionen[2] as HTMLElement).getByText(de.sprachnotiz.zurFreigabe)).toBeInTheDocument();
    expect(await within(aktionen[3] as HTMLElement).findByText('Neuer Lead (Kundentipp)')).toBeInTheDocument();
    // nur Kategorie der entfernten Angabe
    expect(dialog.getByTestId('sprachnotiz-entfernt')).toHaveTextContent(de.sprachnotiz.kategorie.gesundheit);
    // nichts gespeichert außer dem Entwurf
    expect(schreibend(protokoll).map((a) => a.pfad)).toEqual(['/sprachnotizen']);
  });

  it('k21: „Bestätigen und speichern“ führt aus und zeigt das Ergebnis mit Verweisen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen }));

    const ergebnis = within(await dialog.findByTestId('sprachnotiz-ergebnis'));
    expect(protokoll.filter((a) => a.pfad === '/entwuerfe/1/bestaetigen')).toHaveLength(1);
    expect(ergebnis.getByRole('link', { name: 'Verlauf von Testbau Nord GmbH öffnen' })).toHaveAttribute(
      'href',
      '/firmen/5?abschnitt=verlauf',
    );
    expect(ergebnis.getByText(de.sprachnotiz.ergebnis.freigabe)).toBeInTheDocument();
    expect(ergebnis.getByRole('link', { name: de.sprachnotiz.ergebnis.leadBereitsOffen })).toHaveAttribute('href', '/leads?lead=4');
    expect(ergebnis.getByRole('link', { name: 'Nächster Kontakt am 01.03.2027' })).toHaveAttribute('href', '/firmen/5');
  });

  it('k21: Aktion abwählen und wieder aufnehmen sendet jeweils PATCH mit den Aktionen (ohne Beschreibung)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const { user, dialog } = await textAuswerten();

    await user.click(await dialog.findByRole('checkbox', { name: 'Neuer Lead (Kundentipp) übernehmen' }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'PATCH')).toHaveLength(1));
    const erste = protokoll.find((a) => a.methode === 'PATCH')?.body as { aktionen: Record<string, unknown>[] };
    expect(erste.aktionen.map((a) => a.typ)).toEqual(['notiz', 'naechster_kontakt', 'person_vorschlag']);
    expect(erste.aktionen.every((a) => !('beschreibung' in a))).toBe(true);
    await waitFor(() => expect(dialog.getAllByTestId('sprachnotiz-aktion').at(-1)).toHaveAttribute('data-aktiv', 'false'));

    await user.click(await dialog.findByRole('checkbox', { name: 'Neuer Lead (Kundentipp) übernehmen' }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'PATCH')).toHaveLength(2));
    const zweite = protokoll.filter((a) => a.methode === 'PATCH')[1]?.body as { aktionen: Record<string, unknown>[] };
    expect(zweite.aktionen.map((a) => a.typ)).toEqual(['notiz', 'naechster_kontakt', 'person_vorschlag', 'lead']);
    expect(zweite.aktionen[3]).toMatchObject({ quelle: 'kundentipp', firmenname: 'Musterhallen GmbH' });
  });

  it('k21: alles abgewählt -> Bestätigen gesperrt, Hinweis auf Verwerfen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, { patch: () => [200, entwurf({ aktionen: [] })] }),
    });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('checkbox', { name: 'Notiz im Verlauf übernehmen' }));
    expect(await dialog.findByText(de.sprachnotiz.nichtsAusgewaehlt)).toBeInTheDocument();
    expect(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen })).toBeDisabled();
  });

  it('k21: nächsten Kontakt korrigieren sendet das neue Datum', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('button', { name: 'Nächster Kontakt korrigieren' }));
    const datum = dialog.getByDisplayValue('2027-03-01');
    await user.clear(datum);
    await user.type(datum, '2027-04-15');
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.korrekturUebernehmen }));
    await waitFor(() => expect(protokoll.some((a) => a.methode === 'PATCH')).toBe(true));
    const body = protokoll.find((a) => a.methode === 'PATCH')?.body as { aktionen: Record<string, unknown>[] };
    expect(body.aktionen[1]).toEqual({ typ: 'naechster_kontakt', firma_id: null, datum: '2027-04-15' });
    expect(body.aktionen).toHaveLength(4);
    expect(await dialog.findByText('neu: naechster_kontakt')).toBeInTheDocument();
  });

  it('k21 k04: neuen Ansprechpartner korrigieren; Telefonfehler des Servers erscheint am Feld', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, {
        patch: () => [422, { code: 'validierung', meldung: 'x', details: [{ feld: 'body.aktionen.2.person_vorschlag.telefon', hinweis: 'Format +43…' }] }],
      }),
    });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('button', { name: 'Neuer Ansprechpartner korrigieren' }));
    await user.type(dialog.getByLabelText(de.ansprechpartner.felder.vorname), 'Zeno');
    await user.type(dialog.getByLabelText(de.ansprechpartner.felder.telefon), '0664');
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.korrekturUebernehmen }));
    expect(await dialog.findByText('Format +43…')).toBeInTheDocument();
    const body = protokoll.find((a) => a.methode === 'PATCH')?.body as { aktionen: Record<string, unknown>[] };
    expect(body.aktionen[2]).toMatchObject({ typ: 'person_vorschlag', vorname: 'Zeno', nachname: 'Zettler', telefon: '0664', titel: null });
  });

  it('k21: Verwerfen speichert nichts und meldet das', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.verwerfen }));
    expect(await dialog.findByText(de.sprachnotiz.verworfenMeldung)).toBeInTheDocument();
    expect(schreibend(protokoll).map((a) => a.pfad)).toEqual(['/sprachnotizen', '/entwuerfe/1/verwerfen']);
    expect(dialog.getByTestId('sprachnotiz-eingabe')).toBeInTheDocument();
  });

  it('[R-02] [K-21] ausgeblendeter Entwurf (B-R1): nur Hinweis und „Verwerfen“, kein Bestätigen, keine leeren Abschnitte', async () => {
    const protokoll: TestAnfrage[] = [];
    const ausgeblendet = entwurf({
      ausgeblendet: true,
      erkannte_firma: null,
      eingabe_text: null,
      aktionen: [],
      entfernt: [],
      hinweise: [],
      ergebnis: null,
      zusammenfassung: 'Dieser Entwurf enthält Daten, die Sie nicht (mehr) sehen dürfen.',
    });
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, { sprachnotiz: () => [201, ausgeblendet] }) });
    const { user, dialog } = await dialogOeffnen();
    await user.type(dialog.getByLabelText(de.sprachnotiz.textEingeben), 'War gerade bei Firma Testbau Nord');
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.auswerten }));
    const bereich = within(await dialog.findByTestId('sprachnotiz-ausgeblendet'));
    expect(bereich.getByText(de.sprachnotiz.ausgeblendet)).toBeInTheDocument();
    expect(dialog.queryByTestId('sprachnotiz-entwurf')).not.toBeInTheDocument();
    expect(dialog.queryByRole('button', { name: de.sprachnotiz.bestaetigen })).not.toBeInTheDocument();
    expect(dialog.queryByText(de.sprachnotiz.keineFirma)).not.toBeInTheDocument();
    expect(dialog.queryByText(de.sprachnotiz.keineAktionen)).not.toBeInTheDocument();
    expect(dialog.queryByText(de.sprachnotiz.aktionen)).not.toBeInTheDocument();
    await user.click(bereich.getByRole('button', { name: de.sprachnotiz.verwerfen }));
    expect(await dialog.findByText(de.sprachnotiz.verworfenMeldung)).toBeInTheDocument();
    expect(schreibend(protokoll).map((a) => a.pfad)).toEqual(['/sprachnotizen', '/entwuerfe/1/verwerfen']);
  });
});

describe('k21: Sprachnotiz – Firma', () => {
  it('k21: auf der Firmenseite ist die Firma vorgewählt und geht als firma_id mit', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const { user, dialog } = await dialogOeffnen('/firmen/5');
    expect(await dialog.findByTestId('sprachnotiz-firma')).toHaveTextContent('Testbau Nord GmbH');
    await user.type(dialog.getByLabelText(de.sprachnotiz.textEingeben), 'Kein Projekt');
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.auswerten }));
    await dialog.findByTestId('sprachnotiz-entwurf');
    expect(formular(protokoll).get('firma_id')).toBe('5');
  });

  it('k21: keine Firma erkannt -> Hinweis, Firma wählen sendet PATCH firma_id', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, {
        sprachnotiz: () => [201, entwurf({ erkannte_firma: null, hinweise: ['Es wurde keine Firma erkannt. Bitte die Firma auswählen.'] })],
      }),
    });
    const { user, dialog } = await textAuswerten();
    expect(dialog.getByTestId('sprachnotiz-hinweise')).toHaveTextContent('Es wurde keine Firma erkannt.');
    await user.type(dialog.getByLabelText(de.sprachnotiz.firmaSuchen), 'Gew');
    await user.click(await dialog.findByRole('listitem', { name: 'Gewählt GmbH wählen' }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ firma_id: 9 }));
    expect(await dialog.findByTestId('sprachnotiz-firma')).toHaveTextContent('Gewählt GmbH');
  });

  it('k21: 422 firma_fehlt beim Bestätigen öffnet die Firmensuche', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { bestaetigen: () => [422, { code: 'firma_fehlt', meldung: 'x', details: null }] }),
    });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen }));
    expect(await dialog.findByRole('alert')).toHaveTextContent(de.fehler.api.firma_fehlt);
    expect(dialog.getByLabelText(de.sprachnotiz.firmaSuchen)).toBeInTheDocument();
  });
});

describe('k21: Sprachnotiz – Fehler', () => {
  it('k21: 409 entwurf_abgelaufen -> Meldung und „Neu beginnen“ mit dem bisherigen Text', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { bestaetigen: () => [409, { code: 'entwurf_abgelaufen', meldung: 'x', details: null }] }),
    });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen }));
    expect(await dialog.findByRole('alert')).toHaveTextContent(de.fehler.api.entwurf_abgelaufen);
    expect(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen })).toBeDisabled();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.neuBeginnen }));
    expect(dialog.getByLabelText(de.sprachnotiz.textEingeben)).toHaveValue(entwurf().eingabe_text);
  });

  it('k21: 503 ki_nicht_konfiguriert wird verständlich gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { sprachnotiz: () => [503, { code: 'ki_nicht_konfiguriert', meldung: 'x', details: null }] }),
    });
    const { user, dialog } = await dialogOeffnen();
    await user.type(dialog.getByLabelText(de.sprachnotiz.textEingeben), 'Test');
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.auswerten }));
    expect(await dialog.findByRole('alert')).toHaveTextContent(de.fehler.api.ki_nicht_konfiguriert);
  });

  it('k21: 403 beim Bestätigen nennt das fehlende Recht, der Entwurf bleibt offen', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(['firma.vorschlagen']),
      routen: routen([], {
        bestaetigen: () => [403, { code: 'keine_berechtigung', meldung: 'x', details: { recht: 'firma.bearbeiten', rechte: ['firma.bearbeiten'] } }],
      }),
    });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen }));
    const meldung = await dialog.findByRole('alert');
    expect(meldung).toHaveTextContent(de.fehler.api.keine_berechtigung);
    expect(meldung).toHaveTextContent('Fehlendes Recht: firma.bearbeiten');
    expect(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen })).toBeEnabled();
  });
});

describe('k21: Sprachnotiz – keine Doppeleinträge', () => {
  it('k21: 409 entwurf_nicht_offen nach verlorener Antwort zeigt das Ergebnis statt „Neu beginnen“', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, {
        bestaetigen: () => [409, { code: 'entwurf_nicht_offen', meldung: 'x', details: null }],
        laden: () => [200, AUSGEFUEHRT],
      }),
    });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen }));
    expect(await dialog.findByTestId('sprachnotiz-ergebnis')).toBeInTheDocument();
    expect(dialog.queryByRole('button', { name: de.sprachnotiz.neuBeginnen })).not.toBeInTheDocument();
  });

  it('k21: Netzfehler beim Bestätigen -> Stand wird geladen; noch offen = erneut bestätigen möglich', async () => {
    const protokoll: TestAnfrage[] = [];
    let versuch = 0;
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, {
        bestaetigen: () => {
          versuch += 1;
          // wie fetch bei abgerissener Verbindung
          if (versuch === 1) throw new TypeError('Failed to fetch');
          return [200, AUSGEFUEHRT];
        },
      }),
    });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen }));
    expect(await dialog.findByRole('alert')).toHaveTextContent(de.fehler.api.allgemein);
    expect(protokoll.some((a) => a.pfad === '/entwuerfe/1' && a.methode === 'GET')).toBe(true);
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen }));
    expect(await dialog.findByTestId('sprachnotiz-ergebnis')).toBeInTheDocument();
  });

  it('k21: nach dem Setzen der Firma gibt es keine veralteten abgewählten Aktionen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, {
        patch: (a) => {
          const body = a.body as { aktionen?: EntwurfAusgabe['aktionen']; firma_id?: number };
          // Firma gesetzt: Server wertet neu aus und liefert alle Aktionen
          return [200, body.firma_id ? entwurf({ erkannte_firma: { id: 9, name: 'Gewählt GmbH' } }) : entwurf({ aktionen: body.aktionen ?? [] })];
        },
      }),
    });
    const { user, dialog } = await textAuswerten();
    await user.click(await dialog.findByRole('checkbox', { name: 'Neuer Lead (Kundentipp) übernehmen' }));
    await waitFor(() => expect(dialog.getAllByTestId('sprachnotiz-aktion').at(-1)).toHaveAttribute('data-aktiv', 'false'));
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.andereFirma }));
    await user.type(dialog.getByLabelText(de.sprachnotiz.firmaSuchen), 'Gew');
    await user.click(await dialog.findByRole('listitem', { name: 'Gewählt GmbH wählen' }));
    expect(await dialog.findByTestId('sprachnotiz-firma')).toHaveTextContent('Gewählt GmbH');
    const karten = dialog.getAllByTestId('sprachnotiz-aktion');
    expect(karten).toHaveLength(4);
    expect(karten.every((k) => k.getAttribute('data-aktiv') === 'true')).toBe(true);
  });
});

describe('k21: Sprachnotiz – Aufnahme (MediaRecorder, keine Web Speech API)', () => {
  it('k21: Aufnahme geht als Audio-Datei an /sprachnotizen, Mikrofon wird danach freigegeben', async () => {
    mikrofonSetzen(mitStream);
    const erkennung = vi.fn();
    vi.stubGlobal('SpeechRecognition', erkennung);
    vi.stubGlobal('webkitSpeechRecognition', erkennung);
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const { user, dialog } = await dialogOeffnen();

    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.aufnahmeStarten }));
    await user.click(await dialog.findByRole('button', { name: /Aufnahme beenden/ }));
    expect(await dialog.findByTestId('sprachnotiz-aufnahme')).toHaveTextContent('Aufnahme bereit');
    expect(spurStop).toHaveBeenCalled();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.auswerten }));
    await dialog.findByTestId('sprachnotiz-entwurf');

    const audio = formular(protokoll).get('audio');
    expect(audio).toBeInstanceOf(Blob);
    expect((audio as File).name).toBe('sprachnotiz.webm');
    expect((audio as Blob).type).toContain('audio/webm');
    expect(formular(protokoll).get('text')).toBeNull();
    // DSGVO: die Spracherkennung des Browsers (schickt Audio an Dritte) wird nie benutzt
    expect(erkennung).not.toHaveBeenCalled();
  });

  it('k21: Mikrofon verweigert -> Hinweis und Texteingabe', async () => {
    mikrofonSetzen(() => Promise.reject(new DOMException('nein', 'NotAllowedError')));
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const { user, dialog } = await dialogOeffnen();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.aufnahmeStarten }));
    expect(await dialog.findByTestId('sprachnotiz-mikrofon')).toHaveTextContent(de.sprachnotiz.mikrofon.verweigert);
    await user.type(dialog.getByLabelText(de.sprachnotiz.textEingeben), 'Kein Projekt');
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.auswerten }));
    await dialog.findByTestId('sprachnotiz-entwurf');
    expect(formular(protokoll).get('text')).toBe('Kein Projekt');
  });

  it('k21: ohne Aufnahmemöglichkeit (z. B. unsichere Verbindung) nur Texteingabe', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const { dialog } = await dialogOeffnen();
    expect(dialog.queryByRole('button', { name: de.sprachnotiz.aufnahmeStarten })).not.toBeInTheDocument();
    expect(dialog.getByTestId('sprachnotiz-mikrofon')).toHaveTextContent(de.sprachnotiz.mikrofon.nicht_verfuegbar);
    expect(dialog.getByLabelText(de.sprachnotiz.textEingeben)).toBeEnabled();
  });

  it('k21: 503 transkription_nicht_konfiguriert verwirft die Aufnahme und bietet Text an', async () => {
    mikrofonSetzen(mitStream);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { sprachnotiz: () => [503, { code: 'transkription_nicht_konfiguriert', meldung: 'x', details: null }] }),
    });
    const { user, dialog } = await dialogOeffnen();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.aufnahmeStarten }));
    await user.click(await dialog.findByRole('button', { name: /Aufnahme beenden/ }));
    await user.click(await dialog.findByRole('button', { name: de.sprachnotiz.auswerten }));
    expect(await dialog.findByRole('alert')).toHaveTextContent(de.fehler.api.transkription_nicht_konfiguriert);
    expect(dialog.queryByTestId('sprachnotiz-aufnahme')).not.toBeInTheDocument();
    expect(dialog.getByLabelText(de.sprachnotiz.textOder)).toBeEnabled();
  });

  it.each([
    [415, { code: 'audio_format_unbekannt', meldung: 'x', details: { mime_typ: 'audio/x-test', erlaubt: ['audio/webm'] } }, de.fehler.api.audio_format_unbekannt],
    [413, { code: 'audio_zu_gross', meldung: 'x', details: { max_bytes: 26214400 } }, 'höchstens 25 MB'],
  ] as const)('k21: %s verwirft die Aufnahme, nennt den Grund und bietet Text an', async (status, antwort, text) => {
    mikrofonSetzen(mitStream);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { sprachnotiz: () => [status, antwort] }),
    });
    const { user, dialog } = await dialogOeffnen();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.aufnahmeStarten }));
    await user.click(await dialog.findByRole('button', { name: /Aufnahme beenden/ }));
    await user.click(await dialog.findByRole('button', { name: de.sprachnotiz.auswerten }));
    expect(await dialog.findByRole('alert')).toHaveTextContent(text);
    expect(dialog.queryByTestId('sprachnotiz-aufnahme')).not.toBeInTheDocument();
    expect(dialog.getByLabelText(de.sprachnotiz.textOder)).toBeEnabled();
  });

  it('k21: kein Quelltext verwendet die Spracherkennung des Browsers (SpeechRecognition)', () => {
    const src = resolve(process.cwd(), 'src');
    const dateien = (ordner: string): string[] =>
      readdirSync(ordner).flatMap((n) => {
        const p = join(ordner, n);
        return statSync(p).isDirectory() ? dateien(p) : [p];
      });
    const treffer = dateien(src)
      .filter((p) => /\.(ts|tsx)$/.test(p) && !relative(src, p).startsWith('test'))
      .filter((p) => /SpeechRecognition/.test(readFileSync(p, 'utf8')));
    expect(treffer).toEqual([]);
  });
});

describe('k21: Sprachnotiz – Vorlesen', () => {
  function syntheseSetzen(lokal: boolean) {
    const speak = vi.fn();
    vi.stubGlobal('speechSynthesis', {
      getVoices: () => [{ lang: 'de-AT', localService: lokal, name: 'Test' }],
      speak,
      cancel: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    });
    vi.stubGlobal(
      'SpeechSynthesisUtterance',
      class {
        text: string;
        voice: unknown = null;
        lang = '';
        onend: (() => void) | null = null;
        onerror: (() => void) | null = null;
        constructor(text: string) {
          this.text = text;
        }
      },
    );
    return speak;
  }

  it('k21: mit lokaler Stimme wird die Zusammenfassung im Browser vorgelesen', async () => {
    const speak = syntheseSetzen(true);
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const { user, dialog } = await textAuswerten();
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.vorlesen }));
    expect(speak).toHaveBeenCalledTimes(1);
    expect((speak.mock.calls[0]?.[0] as { text: string }).text).toBe(entwurf().zusammenfassung);
  });

  it('k21: nur Online-Stimmen (Text ginge an Dritte) -> kein Vorlesen', async () => {
    syntheseSetzen(false);
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const { dialog } = await textAuswerten();
    expect(dialog.queryByRole('button', { name: de.sprachnotiz.vorlesen })).not.toBeInTheDocument();
  });
});

describe('k21 t01: Sprachnotiz am Handy', () => {
  it('k21 t01: am Handy (375 px) Vollbild-Dialog, Entwurf bestätigen', async () => {
    bildschirmSetzen('handy');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const { user, dialog } = await textAuswerten('/firmen');
    expect(document.querySelector('.mantine-Modal-content')?.getAttribute('data-full-screen')).toBe('true');
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.bestaetigen }));
    expect(await dialog.findByTestId('sprachnotiz-ergebnis')).toBeInTheDocument();
  });
});

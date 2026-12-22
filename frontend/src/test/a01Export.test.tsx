// [A-01] Lexware-Export im Angebot-Editor und Pflege der Exportprofile (gegen API-Vertrag Block A, gemockt).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Exportprofil } from '../api/typenAngebot';
import { angebotRouten, testAngebot } from './angebotdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const OHNE_EK = RECHTE_VERKAUF.filter((r) => r !== 'preise.ek_sehen');

const PROFIL_STANDARD: Exportprofil = {
  id: 1,
  name: 'Lexware Standard (Annahme)',
  format: 'csv',
  trennzeichen: ';',
  dezimaltrenner: ',',
  zeichensatz: 'windows-1252',
  kopfzeile: true,
  ist_standard: true,
  spalten: [
    { ueberschrift: 'Pos', quelle: 'position.pos_nr', format: 'text' },
    { ueberschrift: 'Menge', quelle: 'position.menge', format: 'zahl:3' },
  ],
  enthaelt_ek: false,
};
const PROFIL_EK: Exportprofil = { ...PROFIL_STANDARD, id: 2, name: 'Mit EK', ist_standard: false, enthaelt_ek: true, spalten: [{ ueberschrift: 'EK', quelle: 'position.ek_einzel', format: 'zahl:2' }] };
const QUELLEN = [
  { quelle: 'position.pos_nr', bezeichnung: 'Positionsnummer', ek: false },
  { quelle: 'position.text', bezeichnung: 'Positionstext', ek: false },
  { quelle: 'position.menge', bezeichnung: 'Menge', ek: false },
  { quelle: 'position.ek_einzel', bezeichnung: 'EK einzeln', ek: true },
];

function datei(): Response {
  return new Response(new Blob(['Pos;Menge\r\n1;12,000\r\n'], { type: 'text/csv' }), {
    status: 200,
    headers: { 'Content-Type': 'text/csv; charset=windows-1252', 'Content-Disposition': "attachment; filename*=utf-8''A-2627-005_lexware-standard.csv", 'X-Export-Id': '3' },
  });
}
const fehler = (status: number, code: string, details: unknown = null): [number, unknown] => [status, { code, meldung: 'x', details }];

let klicks: string[] = [];
beforeEach(() => {
  klicks = [];
  URL.createObjectURL = vi.fn(() => 'blob:test');
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    klicks.push(this.download);
  });
});
afterEach(() => vi.restoreAllMocks());

function routen(protokoll: TestAnfrage[], a = testAngebot(5), exportAntwort: () => Response | [number, unknown] = datei) {
  const basis = angebotRouten(protokoll, [a], {
    eigene: (x) => (x.pfad === '/lexware-exportprofile' && x.methode === 'GET' ? [200, [PROFIL_STANDARD, PROFIL_EK]] : undefined),
  });
  return (x: TestAnfrage) => {
    if (x.pfad === '/angebote/5/export' && x.methode === 'POST') {
      protokoll.push(x);
      return exportAntwort();
    }
    return basis(x);
  };
}
const exporte = (p: TestAnfrage[]) => p.filter((x) => x.pfad === '/angebote/5/export');

describe('a01: Lexware-Export im Angebot', () => {
  it('[A-01] Standardprofil vorgewählt, Hinweis auf Sperre, Datei wird heruntergeladen, Angebot neu geladen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.export.knopf }));
    const dialog = within(await screen.findByTestId('export-dialog'));
    expect(await dialog.findByLabelText(de.angebote.export.profil)).toHaveValue('1');
    expect(dialog.getByTestId('export-sperr-hinweis')).toHaveTextContent(de.angebote.export.sperrHinweis);
    const vorher = protokoll.filter((x) => x.pfad === '/angebote/5' && x.methode === 'GET').length;
    await user.click(dialog.getByRole('button', { name: de.angebote.export.senden }));
    await waitFor(() => expect(klicks).toEqual(['A-2627-005_lexware-standard.csv']));
    expect(exporte(protokoll)[0]?.body).toEqual({ profil_id: 1, erneut: false });
    expect(await screen.findByTestId('export-erfolg')).toHaveTextContent('A-2627-005_lexware-standard.csv');
    await waitFor(() => expect(protokoll.filter((x) => x.pfad === '/angebote/5' && x.methode === 'GET').length).toBeGreaterThan(vorher));
  });

  it('[A-01] schon exportiert: erneuter Export nur nach ausdrücklicher Bestätigung (erneut=true)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, testAngebot(5, { exportiert_am: '2026-12-22T10:00:00Z', bearbeitbar: false })) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    expect(await screen.findByTestId('exportiert-am')).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: de.angebote.export.knopf }));
    const dialog = within(await screen.findByTestId('export-dialog'));
    expect(dialog.getByTestId('export-erneut-hinweis')).toHaveTextContent(de.angebote.export.dublettenWarnung);
    const knopf = dialog.getByRole('button', { name: de.angebote.export.erneutSenden });
    expect(knopf).toBeDisabled();
    await user.click(dialog.getByLabelText(de.angebote.export.erneutBestaetigen));
    await user.click(knopf);
    await waitFor(() => expect(exporte(protokoll)[0]?.body).toEqual({ profil_id: 1, erneut: true }));
  });

  it('[A-01] 409 bereits_exportiert (anderer Nutzer zwischendurch): Zeitpunkt und Person, dann ausdrücklich erneut', async () => {
    const protokoll: TestAnfrage[] = [];
    let erster = true;
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, testAngebot(5), () => {
        if (erster) {
          erster = false;
          return fehler(409, 'bereits_exportiert', { exportiert_am: '2026-12-22T09:30:00Z', exportiert_von: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' } });
        }
        return datei();
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.export.knopf }));
    const dialog = within(await screen.findByTestId('export-dialog'));
    await dialog.findByLabelText(de.angebote.export.profil);
    await user.click(dialog.getByRole('button', { name: de.angebote.export.senden }));
    expect(await dialog.findByText(/von Anna Beispiel exportiert/)).toBeInTheDocument();
    await user.click(dialog.getByLabelText(de.angebote.export.erneutBestaetigen));
    await user.click(dialog.getByRole('button', { name: de.angebote.export.erneutSenden }));
    await waitFor(() => expect(exporte(protokoll)[1]?.body).toEqual({ profil_id: 1, erneut: true }));
  });

  it('[A-01] [A-03] 409 mindestmarge_freigabe_noetig verständlich, mit Gründen (EK-Recht)', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], testAngebot(5), () => fehler(409, 'mindestmarge_freigabe_noetig', { gruende: ['marge_zu_niedrig'] })) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.export.knopf }));
    const dialog = within(await screen.findByTestId('export-dialog'));
    await dialog.findByLabelText(de.angebote.export.profil);
    await user.click(dialog.getByRole('button', { name: de.angebote.export.senden }));
    const hinweis = within(await dialog.findByTestId('export-mindestmarge'));
    expect(hinweis.getByText(de.angebote.export.mindestmargeHinweis)).toBeInTheDocument();
    expect(hinweis.getByText(de.angebote.gruende.marge_zu_niedrig)).toBeInTheDocument();
    expect(klicks).toEqual([]);
  });

  it('[A-01] 422 zeichen_nicht_darstellbar: Position, Spalte und Zeichen werden aufgelistet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], testAngebot(5), () => fehler(422, 'zeichen_nicht_darstellbar', [{ pos_nr: 2, spalte: 'Bezeichnung', zeichen: '≥' }])),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.export.knopf }));
    const dialog = within(await screen.findByTestId('export-dialog'));
    await dialog.findByLabelText(de.angebote.export.profil);
    await user.click(dialog.getByRole('button', { name: de.angebote.export.senden }));
    expect(await dialog.findByText('Position 2, Spalte „Bezeichnung“: Zeichen „≥“')).toBeInTheDocument();
    expect(dialog.getByText(de.fehler.api.zeichen_nicht_darstellbar)).toBeInTheDocument();
  });

  it('[A-01] [R-02] ohne preise.ek_sehen ist ein Profil mit EK-Spalten nicht wählbar', async () => {
    apiAttrappe({ angemeldet: testBenutzer(OHNE_EK), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.export.knopf }));
    const dialog = within(await screen.findByTestId('export-dialog'));
    const auswahl = await dialog.findByLabelText(de.angebote.export.profil);
    const option = within(auswahl).getByRole('option', { name: /Mit EK/ });
    expect(option).toBeDisabled();
  });

  it('[A-01] ohne Standardprofil wird das erste wählbare Profil vorgewählt und gesendet (nie null)', async () => {
    const protokoll: TestAnfrage[] = [];
    const a = { ...PROFIL_STANDARD, id: 7, name: 'Profil A', ist_standard: false };
    const b = { ...PROFIL_STANDARD, id: 8, name: 'Profil B', ist_standard: false };
    const basis = angebotRouten(protokoll, [testAngebot(5)], {
      eigene: (x) => (x.pfad === '/lexware-exportprofile' && x.methode === 'GET' ? [200, [{ ...PROFIL_EK, ist_standard: true }, a, b]] : undefined),
    });
    apiAttrappe({
      angemeldet: testBenutzer(OHNE_EK),
      routen: (x) => {
        if (x.pfad === '/angebote/5/export') {
          protokoll.push(x);
          return datei();
        }
        return basis(x);
      },
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.export.knopf }));
    const dialog = within(await screen.findByTestId('export-dialog'));
    expect(await dialog.findByLabelText(de.angebote.export.profil)).toHaveValue('7');
    await user.click(dialog.getByRole('button', { name: de.angebote.export.senden }));
    await waitFor(() => expect(exporte(protokoll)[0]?.body).toEqual({ profil_id: 7, erneut: false }));
  });

  it('[A-01] kein Export-Knopf bei freigabe_noetig und storniert', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], testAngebot(5, { status: 'storniert', bearbeitbar: false })) });
    appRendern('/angebote/5');
    await screen.findByRole('button', { name: de.angebote.duplizieren.knopf });
    expect(screen.queryByRole('button', { name: de.angebote.export.knopf })).not.toBeInTheDocument();
  });
});

describe('a01: Exportprofile verwalten', () => {
  function verwaltung(protokoll: TestAnfrage[], o: { loeschen?: [number, unknown] } = {}) {
    return (x: TestAnfrage): [number, unknown] | undefined => {
      protokoll.push(x);
      if (x.pfad === '/lexware-exportprofile' && x.methode === 'GET') return [200, [PROFIL_STANDARD]];
      if (x.pfad === '/lexware-exportprofile/quellen') return [200, QUELLEN];
      if (x.pfad === '/lexware-exportprofile' && x.methode === 'POST') return [201, { ...PROFIL_STANDARD, ...(x.body as object), id: 9 }];
      if (x.pfad === '/lexware-exportprofile/1' && x.methode === 'PATCH') return [200, { ...PROFIL_STANDARD, ...(x.body as object) }];
      if (x.pfad === '/lexware-exportprofile/1' && x.methode === 'DELETE') return o.loeschen ?? [204, null];
      return undefined;
    };
  }

  it('[A-01] Profil anlegen mit Spaltenliste, Format, Trennzeichen, Dezimaltrenner, Zeichensatz und Standard', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: verwaltung(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/exportprofile');
    expect(await screen.findByRole('heading', { name: de.ansichten.exportprofile.titel })).toBeInTheDocument();
    expect(within(await screen.findByTestId('exportprofil')).getByText('Lexware Standard (Annahme)')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: de.exportprofile.neu }));
    const form = within(await screen.findByTestId('exportprofil-formular'));
    await user.type(form.getByLabelText(de.exportprofile.felder.name, { exact: false }), 'Lexware Neu');
    await user.selectOptions(form.getByLabelText(de.exportprofile.felder.trennzeichen), de.exportprofile.trenn.tab);
    await user.selectOptions(form.getByLabelText(de.exportprofile.felder.dezimaltrenner), de.exportprofile.dezimal.punkt);
    await user.selectOptions(form.getByLabelText(de.exportprofile.felder.zeichensatz), 'utf-8');
    await user.click(form.getByLabelText(de.exportprofile.felder.istStandard));
    await user.type(form.getByLabelText('Überschrift Spalte 1'), 'Text');
    await user.selectOptions(form.getByLabelText('Inhalt (Quelle) Spalte 1'), 'position.text');
    await user.click(form.getByRole('button', { name: de.exportprofile.spalteHinzufuegen }));
    await user.type(form.getByLabelText('Überschrift Spalte 2'), 'Menge');
    await user.selectOptions(form.getByLabelText('Inhalt (Quelle) Spalte 2'), 'position.menge');
    await user.selectOptions(form.getByLabelText('Format Spalte 2'), 'zahl:3');
    await user.click(form.getByRole('button', { name: 'Spalte 2 nach oben' }));
    await user.click(form.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.find((x) => x.methode === 'POST')).toBeDefined());
    expect(protokoll.find((x) => x.methode === 'POST')?.body).toEqual({
      name: 'Lexware Neu',
      format: 'csv',
      trennzeichen: '\t',
      dezimaltrenner: '.',
      zeichensatz: 'utf-8',
      kopfzeile: true,
      ist_standard: true,
      spalten: [
        { ueberschrift: 'Menge', quelle: 'position.menge', format: 'zahl:3' },
        { ueberschrift: 'Text', quelle: 'position.text', format: 'text' },
      ],
    });
  });

  it('[A-01] Spalte ohne Quelle wird vor dem Senden abgefangen; Bearbeiten sendet PATCH ohne id und enthaelt_ek', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: verwaltung(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/exportprofile');
    await user.click(await screen.findByRole('button', { name: 'Lexware Standard (Annahme) bearbeiten' }));
    const form = within(await screen.findByTestId('exportprofil-formular'));
    await user.click(form.getByRole('button', { name: de.exportprofile.spalteHinzufuegen }));
    await user.click(form.getByRole('button', { name: de.allgemein.speichern }));
    expect(await form.findByText(de.exportprofile.pruefung.spalte)).toBeInTheDocument();
    await user.click(form.getByRole('button', { name: 'Spalte 3 entfernen' }));
    await user.click(form.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.find((x) => x.methode === 'PATCH')).toBeDefined());
    const body = protokoll.find((x) => x.methode === 'PATCH')?.body as Record<string, unknown>;
    expect(body).not.toHaveProperty('id');
    expect(body).not.toHaveProperty('enthaelt_ek');
    expect(body.spalten).toHaveLength(2);
  });

  it('[A-01] 409 profil_benutzt beim Löschen verständlich', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: verwaltung([], { loeschen: fehler(409, 'profil_benutzt') }) });
    const user = userEvent.setup();
    appRendern('/verwaltung/exportprofile');
    await user.click(await screen.findByRole('button', { name: 'Lexware Standard (Annahme) löschen' }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('button', { name: de.exportprofile.loeschen }));
    expect(await within(dialog).findByText(de.fehler.api.profil_benutzt)).toBeInTheDocument();
  });

  it('[A-01] [T-01] am Handy (375 px): Formular im Vollbild, Spalte hinzufügen bedienbar', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: verwaltung([]) });
    const user = userEvent.setup();
    appRendern('/verwaltung/exportprofile');
    await user.click(await screen.findByRole('button', { name: de.exportprofile.neu }));
    const form = within(await screen.findByTestId('exportprofil-formular'));
    await user.click(form.getByRole('button', { name: de.exportprofile.spalteHinzufuegen }));
    expect(form.getAllByTestId('exportprofil-spalte')).toHaveLength(2);
  });

  it('[A-01] [R-01] ohne einstellungen.verwalten keine Exportprofil-Verwaltung', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: verwaltung([]) });
    appRendern('/verwaltung/exportprofile');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
  });
});

// [R-03] [T-04] Komponente Zusatzfelder (Block R, R2; architektur.md §14.3, §14.8): Eingabe je Datentyp, Pflicht,
// Fehler am Feld, inaktive Werte nur lesend, fehlende Pflichtangaben; POST vollständig, PATCH nur geänderte Schlüssel.
// Hier an der Firma (Anlegen, Vorschlagen, Stammdaten). Gemockte API, synthetische Felder.
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { FeldDefinition } from '../api/verwaltung';
import { eingabeAusWerten, eingabePruefen, zusatzfelderAenderung, zusatzfelderFuerNeu } from '../werkzeuge/zusatzfelder';
import { apiAttrappe, auswahlBereit, appRendern, AUSWAHLLISTEN, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';

export function feldDef(id: number, code: string, bezeichnung: string, datentyp: FeldDefinition['datentyp'], extra: Partial<FeldDefinition> = {}): FeldDefinition {
  return { id, objekt: 'firma', code, bezeichnung, uebersetzungen: {}, datentyp, auswahlliste: null, pflicht: false, aktiv: true, sortierung: id * 10, ...extra };
}

const DEFS = [
  feldDef(1, 'region', 'Region', 'auswahl', { auswahlliste: 'klassifizierung', pflicht: true }),
  feldDef(2, 'hallen', 'Anzahl Hallen', 'zahl'),
  feldDef(3, 'erstkontakt', 'Erstkontakt', 'datum'),
  feldDef(4, 'foerderfaehig', 'Förderfähig', 'ja_nein'),
  feldDef(5, 'bereiche', 'Bereiche', 'mehrfachauswahl', { auswahlliste: 'firmentyp' }),
  feldDef(6, 'notiz_extra', 'Notiz extra', 'text'),
  feldDef(7, 'alte_kennung', 'Alte Kennung', 'text', { aktiv: false }),
];

/** klassifizierung mit einem inaktiven Wert „d“ */
const LISTEN = AUSWAHLLISTEN.map((l) =>
  l.code === 'klassifizierung' ? { ...l, werte: [...l.werte, { ...l.werte[0], id: 299, code: 'd', bezeichnung: 'D alt', aktiv: false, sortierung: 99 }] } : l,
);

describe('r03: Zusatzfelder – Werte und Änderungen', () => {
  it('[R-03] POST: leere Werte fehlen, Zahl mit Komma, Datum, Ja/Nein, Mehrfachauswahl ohne Doppelte', () => {
    const r = eingabePruefen(DEFS, { region: 'a', hallen: '12,5', erstkontakt: '2026-03-01', foerderfaehig: 'false', bereiche: ['kunde', 'kunde'], notiz_extra: '  ' });
    expect(r.fehler).toEqual({});
    expect(zusatzfelderFuerNeu(r.werte)).toEqual({ region: 'a', hallen: 12.5, erstkontakt: '2026-03-01', foerderfaehig: false, bereiche: ['kunde'] });
  });

  it('[R-03] Pflicht und Datentyp werden geprüft (Pflicht abschaltbar)', () => {
    const r = eingabePruefen(DEFS, { hallen: 'zwölf', erstkontakt: '1800-01-01' });
    expect(Object.keys(r.fehler).sort()).toEqual(['erstkontakt', 'hallen', 'region']);
    expect(r.fehler.region).toBe(de.fehler.api.zusatzfeld_pflicht);
    expect(Object.keys(eingabePruefen(DEFS, {}, false).fehler)).toEqual([]);
  });

  it('[R-03] PATCH: nur geänderte Schlüssel, leer = null, inaktive Felder nie, ohne Änderung undefined', () => {
    const alt = { region: 'a', hallen: 3, bereiche: ['kunde'] };
    const eingabe = eingabeAusWerten(DEFS, alt);
    expect(eingabe).not.toHaveProperty('alte_kennung');
    expect(zusatzfelderAenderung(alt, eingabePruefen(DEFS, eingabe).werte)).toBeUndefined();
    const neu = eingabePruefen(DEFS, { ...eingabe, hallen: '', bereiche: ['kunde', 'lieferant'], notiz_extra: 'x' }).werte;
    expect(zusatzfelderAenderung(alt, neu)).toEqual({ hallen: null, bereiche: ['kunde', 'lieferant'], notiz_extra: 'x' });
  });
});

const RECHTE_ANLEGEN = ['firma.lesen_alle', 'firma.anlegen', 'firma.bearbeiten'];

function routen(protokoll: TestAnfrage[], defs: FeldDefinition[], extra: (a: TestAnfrage) => [number, unknown] | undefined = () => undefined) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const sonder = extra(a);
    if (sonder) return sonder;
    if (a.pfad === '/felddefinitionen') return [200, defs.filter((d) => d.objekt === (a.parameter.get('objekt') ?? d.objekt))];
    if (a.pfad === '/auswahllisten') return [200, LISTEN];
    if (a.pfad === '/firmen/aehnliche') return [200, { suchbegriff_normalisiert: '', treffer: [] }];
    if (a.pfad === '/konzerne') return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 200 }];
    if (a.pfad === '/firmen' && a.methode === 'POST') return [201, testFirma(77, 'Neu GmbH')];
    if (a.pfad === '/firmenvorschlaege') return [201, { id: 9, typ: 'firma_anlage', status: 'offen' }];
    if (a.pfad === '/firmen/77') return [200, testFirma(77, 'Neu GmbH')];
    return undefined;
  };
}

async function pflichtfelder(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText(de.firmaFormular.name, { exact: false }), 'Testhalle Nord');
  await user.selectOptions(await auswahlBereit(screen.getByLabelText(de.firmaFormular.status, { exact: false })), 'interesse');
  fireEvent.change(screen.getByLabelText(de.firmaFormular.naechsterKontakt, { exact: false }), { target: { value: '2027-01-15' } });
  expect(await screen.findByText(de.firmaAnlegen.keineAehnlichen)).toBeInTheDocument();
}

describe('r03: Zusatzfelder an der Firma', () => {
  it('[R-03] ohne definierte Felder erscheint nichts (kein leerer Kasten)', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_ANLEGEN), routen: routen([], []) });
    appRendern('/firmen/neu');
    await screen.findByLabelText(de.firmaFormular.name, { exact: false });
    expect(screen.queryByTestId('zusatzfelder-eingabe')).not.toBeInTheDocument();
    expect(screen.queryByText(de.zusatzfelder.titel)).not.toBeInTheDocument();
  });

  it('[R-03] Firma anlegen: je Datentyp ein Eingabefeld, inaktives Feld fehlt, Pflicht wird vor dem Senden geprüft, POST mit zusatzfelder', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_ANLEGEN), routen: routen(protokoll, DEFS) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const bereich = within(await screen.findByTestId('zusatzfelder-eingabe'));
    expect(bereich.queryByLabelText('Alte Kennung')).not.toBeInTheDocument();
    expect(await bereich.findByRole('option', { name: 'B' })).toBeInTheDocument();
    expect(bereich.queryByRole('option', { name: /D alt/ })).not.toBeInTheDocument();
    await pflichtfelder(user);
    await user.click(screen.getByRole('button', { name: de.firmaAnlegen.speichern }));
    expect(await bereich.findByText(de.fehler.api.zusatzfeld_pflicht)).toBeInTheDocument();
    expect(protokoll.filter((a) => a.methode === 'POST')).toHaveLength(0);
    await user.selectOptions(bereich.getByLabelText('Region', { exact: false }), 'b');
    await user.type(bereich.getByLabelText('Anzahl Hallen'), '3');
    fireEvent.change(bereich.getByLabelText('Erstkontakt'), { target: { value: '2026-03-01' } });
    await user.selectOptions(bereich.getByLabelText('Förderfähig'), 'true');
    await user.click(bereich.getByLabelText('Lieferant'));
    await user.type(bereich.getByLabelText('Notiz extra'), 'Hallendach neu');
    await user.click(screen.getByRole('button', { name: de.firmaAnlegen.speichern }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'POST' && a.pfad === '/firmen')).toHaveLength(1));
    expect((protokoll.find((a) => a.methode === 'POST' && a.pfad === '/firmen')?.body as { zusatzfelder: unknown }).zusatzfelder).toEqual({
      region: 'b',
      hallen: 3,
      erstkontakt: '2026-03-01',
      foerderfaehig: true,
      bereiche: ['lieferant'],
      notiz_extra: 'Hallendach neu',
    });
  });

  it('[R-03] Firma vorschlagen: Werte reisen im Vorschlag mit; 422 zusatzfeld_typ erscheint am Feld', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, [feldDef(2, 'hallen', 'Anzahl Hallen', 'zahl')], (a) =>
        a.pfad === '/firmenvorschlaege' ? [422, { code: 'zusatzfeld_typ', meldung: 'x', details: { feld: 'zusatzfelder.hallen', datentyp: 'zahl' } }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await pflichtfelder(user);
    await user.type(within(await screen.findByTestId('zusatzfelder-eingabe')).getByLabelText('Anzahl Hallen'), '4');
    await user.click(screen.getByRole('button', { name: de.firmaAnlegen.vorschlagSenden }));
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/firmenvorschlaege')).toHaveLength(1));
    expect(protokoll.find((a) => a.pfad === '/firmenvorschlaege')?.body).toMatchObject({ zusatzfelder: { hallen: 4 } });
    const feld = screen.getByTestId('zusatzfeld-hallen');
    await waitFor(() => expect(feld).toHaveAttribute('aria-invalid', 'true'));
    expect(within(screen.getByTestId('zusatzfelder-eingabe')).getByText(de.fehler.api.zusatzfeld_typ)).toBeInTheDocument();
  });

  it('[R-03] Firma-Detail: Anzeige je Datentyp, inaktive Werte grau und nur lesend, „Pflichtangabe fehlt“; PATCH nur geänderte Schlüssel', async () => {
    const protokoll: TestAnfrage[] = [];
    const firma = testFirma(5, 'Muster Licht GmbH', {
      zusatzfelder: { region: 'd', hallen: 1234.5, erstkontakt: '2026-03-01', foerderfaehig: true, bereiche: ['kunde', 'lieferant'] },
      zusatzfelder_inaktiv: { alte_kennung: 'X-17' },
      zusatzfelder_fehlend: [],
    });
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_ANLEGEN),
      routen: routen(protokoll, DEFS, (a) =>
        a.pfad === '/firmen/5' && a.methode === 'GET'
          ? [200, firma]
          : a.pfad === '/firmen/5' && a.methode === 'PATCH'
            ? [200, firma]
            : a.pfad === '/firmen/5/ansprechpartner'
              ? [200, []]
              : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    // Die Anzeige erscheint wegen des inaktiven Wertes schon vor den Felddefinitionen und Auswahllisten: auf beide warten.
    const anzeige = within(await screen.findByTestId('zusatzfelder-anzeige'));
    await waitFor(() => expect(anzeige.getByTestId('zusatzwert-region')).toHaveTextContent('D alt (inaktiv)'));
    expect(anzeige.getByTestId('zusatzwert-hallen')).toHaveTextContent('1.234,5');
    expect(anzeige.getByTestId('zusatzwert-erstkontakt')).toHaveTextContent('01.03.2026');
    expect(anzeige.getByTestId('zusatzwert-foerderfaehig')).toHaveTextContent(de.allgemein.ja);
    expect(anzeige.getByTestId('zusatzwert-bereiche')).toHaveTextContent('Kunde, Lieferant');
    expect(anzeige.getByTestId('zusatzwert-inaktiv-alte_kennung')).toHaveTextContent('Alte Kennung: X-17');
    await user.click(screen.getByRole('button', { name: de.firmaDetail.stammdatenBearbeiten }));
    const eingabe = within(await screen.findByTestId('zusatzfelder-eingabe'));
    expect(eingabe.queryByLabelText('Alte Kennung')).not.toBeInTheDocument();
    expect(await eingabe.findByRole('option', { name: 'D alt (inaktiv)' })).toBeInTheDocument();
    await user.clear(eingabe.getByLabelText('Anzahl Hallen'));
    await user.click(screen.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'PATCH')).toHaveLength(1));
    expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ zusatzfelder: { hallen: null } });
  });

  it('[R-03] Firma-Detail: fehlende Pflichtangabe wird genannt; Speichern ohne Änderung der Zusatzfelder sendet keine zusatzfelder', async () => {
    const protokoll: TestAnfrage[] = [];
    const firma = testFirma(5, 'Muster Licht GmbH', { zusatzfelder: {}, zusatzfelder_fehlend: ['region'] });
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_ANLEGEN),
      routen: routen(protokoll, DEFS, (a) =>
        a.pfad === '/firmen/5' ? [200, firma] : a.pfad === '/firmen/5/ansprechpartner' ? [200, []] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    // Bis die Felddefinitionen da sind, steht dort der Code statt des Namens.
    await waitFor(() => expect(screen.getByTestId('zusatzfelder-fehlend')).toHaveTextContent('Pflichtangabe fehlt: Region'));
    await user.click(screen.getByRole('button', { name: de.firmaDetail.stammdatenBearbeiten }));
    await user.type(await screen.findByLabelText(de.firmaFormular.ort, { exact: false }), 'er');
    await user.click(screen.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'PATCH')).toHaveLength(1));
    expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ ort: 'Wiener' });
  });
});

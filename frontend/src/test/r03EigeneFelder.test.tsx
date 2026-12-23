// [R-03] [R-02] Eigene Felder verwalten (Block R, R2; architektur.md §14.3, §14.8). Gemockte API, synthetische Felder.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { FeldDefinition } from '../api/verwaltung';
import { codeReserviert } from '../seiten/verwaltung/EigeneFelder';
import { apiAttrappe, appRendern, AUSWAHLLISTEN, de, testBenutzer, type TestAnfrage } from './hilfen';

function feld(id: number, code: string, bezeichnung: string, extra: Partial<FeldDefinition> = {}): FeldDefinition {
  return {
    id,
    objekt: 'firma',
    code,
    bezeichnung,
    uebersetzungen: {},
    datentyp: 'text',
    auswahlliste: null,
    pflicht: false,
    aktiv: true,
    sortierung: id * 10,
    anzahl_werte: 0,
    anzahl_ohne_wert: null,
    ...extra,
  };
}

const FELDER = [
  feld(1, 'region', 'Region', { datentyp: 'auswahl', auswahlliste: 'klassifizierung', anzahl_werte: 12 }),
  feld(2, 'notiz_intern', 'Interne Notiz'),
  feld(3, 'erstkontakt', 'Erstkontakt', { datentyp: 'datum', pflicht: true, anzahl_werte: 5, anzahl_ohne_wert: 3 }),
];

const RECHT = testBenutzer(['felder.verwalten']);
type Antwort = [number, unknown] | undefined;

function routen(protokoll: TestAnfrage[], extra: (a: TestAnfrage) => Antwort = () => undefined) {
  return (a: TestAnfrage): Antwort => {
    protokoll.push(a);
    const sonder = extra(a);
    if (sonder) return sonder;
    if (a.pfad === '/felddefinitionen' && a.methode === 'GET') return [200, a.parameter.get('objekt') === 'firma' ? FELDER : []];
    if (a.pfad === '/auswahllisten' && a.methode === 'GET') return [200, AUSWAHLLISTEN];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

describe('r03: eigene Felder', () => {
  it('[R-03] Liste je Objekt (nur_aktive=false) mit Code, Datentyp, Liste, Pflicht; Löschen nur ohne Werte', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: RECHT, routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/felder');
    const region = within(await screen.findByTestId('feld-region'));
    expect(region.getByText(/region · Auswahl · Liste: klassifizierung/)).toBeInTheDocument();
    expect(region.queryByRole('button', { name: '„Region“ löschen' })).not.toBeInTheDocument();
    expect(within(screen.getByTestId('feld-notiz_intern')).getByRole('button', { name: '„Interne Notiz“ löschen' })).toBeInTheDocument();
    const erst = within(screen.getByTestId('feld-erstkontakt'));
    expect(erst.getByText(de.verwaltung.felder.pflichtKurz)).toBeInTheDocument();
    expect(erst.getByText(/3 ohne Pflichtangabe/)).toBeInTheDocument();
    const get = anfragen(protokoll, 'GET', '/felddefinitionen')[0];
    expect(get?.parameter.get('objekt')).toBe('firma');
    expect(get?.parameter.get('nur_aktive')).toBe('false');
    await user.selectOptions(screen.getByLabelText(de.verwaltung.felder.objekt), 'beschaeftigung');
    expect(await screen.findByText(de.verwaltung.felder.leer)).toBeInTheDocument();
  });

  it('[R-03] Feld anlegen: Code aus der Bezeichnung, Datentyp Auswahl mit Liste; POST /felddefinitionen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: RECHT, routen: routen(protokoll, (a) => (a.methode === 'POST' ? [201, feld(9, 'groesse', 'Größe')] : undefined)) });
    const user = userEvent.setup();
    appRendern('/verwaltung/felder');
    await user.click(await screen.findByRole('button', { name: de.verwaltung.felder.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.verwaltung.felder.bezeichnung, { exact: false }), 'Größe');
    expect(dialog.getByLabelText(de.verwaltung.felder.code, { exact: false })).toHaveValue('groesse');
    await user.selectOptions(dialog.getByLabelText(de.verwaltung.felder.datentyp), 'auswahl');
    await waitFor(() => expect(dialog.getByRole('option', { name: 'klassifizierung' })).toBeInTheDocument());
    await user.selectOptions(dialog.getByLabelText(de.verwaltung.felder.auswahlliste, { exact: false }), 'klassifizierung');
    await user.click(dialog.getByLabelText(de.verwaltung.felder.pflicht));
    await user.click(dialog.getByRole('button', { name: de.verwaltung.felder.anlegen }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/felddefinitionen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/felddefinitionen')[0]?.body).toEqual({
      objekt: 'firma',
      code: 'groesse',
      bezeichnung: 'Größe',
      datentyp: 'auswahl',
      auswahlliste: 'klassifizierung',
      pflicht: true,
    });
  });

  it('[R-03] „neue Liste anlegen“ legt zuerst die Liste an (POST /auswahllisten), dann das Feld mit dieser Liste', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: RECHT,
      routen: routen(protokoll, (a) =>
        a.methode === 'POST' && a.pfad === '/auswahllisten'
          ? [201, { code: 'bauart', bezeichnung: 'Bauart', erweiterbar: true, system: false, werte: [] }]
          : a.methode === 'POST'
            ? [201, feld(9, 'bauart', 'Bauart')]
            : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/felder');
    await user.click(await screen.findByRole('button', { name: de.verwaltung.felder.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.verwaltung.felder.bezeichnung, { exact: false }), 'Bauart');
    await user.selectOptions(dialog.getByLabelText(de.verwaltung.felder.datentyp), 'mehrfachauswahl');
    await user.selectOptions(dialog.getByLabelText(de.verwaltung.felder.auswahlliste, { exact: false }), '__neu__');
    await user.type(dialog.getByLabelText(de.verwaltung.felder.neueListeName, { exact: false }), 'Bauart');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.felder.anlegen }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/felddefinitionen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/auswahllisten')[0]?.body).toEqual({ code: 'bauart', bezeichnung: 'Bauart' });
    expect(anfragen(protokoll, 'POST', '/felddefinitionen')[0]?.body).toMatchObject({ datentyp: 'mehrfachauswahl', auswahlliste: 'bauart' });
  });

  it('[R-02] reservierter Code (ek_…) wird schon im Formular abgelehnt; 422 feldcode_reserviert und 409 feld_vorhanden erscheinen am Code', async () => {
    const protokoll: TestAnfrage[] = [];
    let antwort: [number, unknown] = [422, { code: 'feldcode_reserviert', meldung: 'x', details: { feld: 'code' } }];
    apiAttrappe({ angemeldet: RECHT, routen: routen(protokoll, (a) => (a.methode === 'POST' ? antwort : undefined)) });
    const user = userEvent.setup();
    appRendern('/verwaltung/felder');
    await user.click(await screen.findByRole('button', { name: de.verwaltung.felder.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    const code = dialog.getByLabelText(de.verwaltung.felder.code, { exact: false });
    await user.type(dialog.getByLabelText(de.verwaltung.felder.bezeichnung, { exact: false }), 'EK Sonderpreis');
    expect(code).toHaveValue('ek_sonderpreis');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.felder.anlegen }));
    expect(await dialog.findByText(de.verwaltung.felder.codeReserviert)).toBeInTheDocument();
    expect(anfragen(protokoll, 'POST', '/felddefinitionen')).toHaveLength(0);
    await user.clear(code);
    await user.type(code, 'name');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.felder.anlegen }));
    expect(await dialog.findByText(de.fehler.api.feldcode_reserviert)).toBeInTheDocument();
    antwort = [409, { code: 'feld_vorhanden', meldung: 'x', details: null }];
    await user.click(dialog.getByRole('button', { name: de.verwaltung.felder.anlegen }));
    expect(await dialog.findByText(de.fehler.api.feld_vorhanden)).toBeInTheDocument();
  });

  it('[R-03] Bearbeiten: nur Bezeichnung, Übersetzung, Pflicht; Code/Typ/Liste gesperrt mit Begründung; Deaktivieren per Schalter; Reihenfolge per Pfeil', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: RECHT, routen: routen(protokoll, (a) => (a.methode === 'PATCH' ? [200, FELDER[0]] : undefined)) });
    const user = userEvent.setup();
    appRendern('/verwaltung/felder');
    const region = within(await screen.findByTestId('feld-region'));
    await user.click(region.getByRole('button', { name: '„Region“ bearbeiten' }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByLabelText(de.verwaltung.felder.code)).toBeDisabled();
    expect(dialog.getByLabelText(de.verwaltung.felder.datentyp)).toBeDisabled();
    expect(dialog.getByLabelText(de.verwaltung.felder.auswahlliste)).toBeDisabled();
    expect(dialog.getByTestId('sperre-hinweis')).toHaveTextContent(de.verwaltung.felder.gesperrtWarum);
    await user.type(dialog.getByLabelText(de.verwaltung.listen.uebersetzungIt), 'Regione');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/felddefinitionen/1')[0]?.body).toEqual({ uebersetzungen: { it: 'Regione' } }));
    await user.click(within(screen.getByTestId('feld-region')).getByRole('switch', { name: '„Region“ aktiv' }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/felddefinitionen/1')[1]?.body).toEqual({ aktiv: false }));
    await user.click(within(screen.getByTestId('feld-notiz_intern')).getByRole('button', { name: '„Interne Notiz“ nach unten' }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/felddefinitionen/3')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/felddefinitionen/3')[0]?.body).toEqual({ sortierung: 20 });
    expect(anfragen(protokoll, 'PATCH', '/felddefinitionen/2').at(-1)?.body).toEqual({ sortierung: 30 });
  });

  it('[R-03] Löschen: DELETE; 409 feld_in_verwendung nennt die Anzahl', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: RECHT,
      routen: routen(protokoll, (a) => (a.methode === 'DELETE' ? [409, { code: 'feld_in_verwendung', meldung: 'x', details: { anzahl: 2 } }] : undefined)),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/felder');
    await user.click(within(await screen.findByTestId('feld-notiz_intern')).getByRole('button', { name: '„Interne Notiz“ löschen' }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.click(dialog.getByRole('button', { name: de.verwaltung.felder.loeschen }));
    await waitFor(() => expect(anfragen(protokoll, 'DELETE', '/felddefinitionen/2')).toHaveLength(1));
    expect(await screen.findByText(/Werte in 2 Datensätzen/)).toBeInTheDocument();
  });

  it('[R-02] reservierte Vorsilben', () => {
    expect(codeReserviert('ek_test')).toBe(true);
    expect(codeReserviert('marge_x')).toBe(true);
    expect(codeReserviert('materialmarge')).toBe(true);
    expect(codeReserviert('faktor2')).toBe(true);
    expect(codeReserviert('region')).toBe(false);
  });
});

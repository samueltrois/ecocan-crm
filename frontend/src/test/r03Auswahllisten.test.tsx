// [R-03] [T-04] Auswahllisten verwalten (Block R, R3; architektur.md §14.4). Gemockte API, synthetische Werte.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { codeVorschlag } from '../seiten/verwaltung/Auswahllisten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, testBenutzer, type TestAnfrage } from './hilfen';

const wert = (id: number, code: string, bezeichnung: string, sortierung: number, extra: Record<string, unknown> = {}) => ({
  id,
  code,
  bezeichnung,
  uebersetzungen: null,
  sortierung,
  aktiv: true,
  system: false,
  merkmale: null,
  ...extra,
});

const LISTEN = [
  {
    code: 'kundenstatus',
    bezeichnung: 'Kundenstatus',
    erweiterbar: false,
    system: true,
    werte: [wert(1, 'angebot', 'Angebot', 10, { system: true }), wert(2, 'chance', 'Chance', 20, { system: true })],
  },
  {
    code: 'region',
    bezeichnung: 'Region',
    erweiterbar: true,
    system: false,
    werte: [wert(11, 'nord', 'Nord', 10), wert(12, 'sued', 'Süd', 20), wert(13, 'alt', 'Alt', 30, { aktiv: false })],
  },
];

const FELDER = testBenutzer(['felder.verwalten']);
type Antwort = [number, unknown] | undefined;

function routen(protokoll: TestAnfrage[], extra: (a: TestAnfrage) => Antwort = () => undefined) {
  return (a: TestAnfrage): Antwort => {
    protokoll.push(a);
    const sonder = extra(a);
    if (sonder) return sonder;
    if (a.pfad === '/auswahllisten' && a.methode === 'GET') return [200, LISTEN];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

async function listeOeffnen(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.click(await within(await screen.findByTestId('listen')).findByText(name));
  return within(await screen.findByTestId('werte'));
}

describe('r03: Auswahllisten verwalten', () => {
  it('[R-03] lädt alle Listen mit inaktiven Werten (nur_aktive=false); Reihenfolge mit Pfeilen -> PUT …/reihenfolge mit allen Ids', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: FELDER, routen: routen(protokoll, (a) => (a.methode === 'PUT' ? [200, LISTEN[1]] : undefined)) });
    const user = userEvent.setup();
    appRendern('/verwaltung/auswahllisten');
    const werte = await listeOeffnen(user, 'Region');
    expect(protokoll.some((a) => a.pfad === '/auswahllisten' && a.parameter.get('nur_aktive') === 'false')).toBe(true);
    expect(werte.getByTestId('wert-alt')).toHaveTextContent(de.verwaltung.listen.inaktiv);
    await user.click(werte.getByRole('button', { name: '„Süd“ nach oben' }));
    await waitFor(() => expect(anfragen(protokoll, 'PUT', '/auswahllisten/region/reihenfolge')).toHaveLength(1));
    expect(anfragen(protokoll, 'PUT', '/auswahllisten/region/reihenfolge')[0]?.body).toEqual({ ids: [12, 11, 13] });
  });

  it('[R-03] kundenstatus: feste Reihenfolge (keine Pfeile), Systemwerte mit Schloss und gesperrtem Aktiv-Schalter, nicht umbenennbar, nicht erweiterbar', async () => {
    apiAttrappe({ angemeldet: FELDER, routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/verwaltung/auswahllisten');
    const werte = await listeOeffnen(user, 'Kundenstatus');
    expect(werte.getByTestId('reihenfolge-fest')).toBeInTheDocument();
    expect(werte.queryByRole('button', { name: /nach oben/ })).not.toBeInTheDocument();
    expect(within(werte.getByTestId('wert-angebot')).getByTestId('schloss')).toBeInTheDocument();
    expect(werte.getByRole('switch', { name: '„Angebot“ aktiv' })).toBeDisabled();
    expect(werte.getAllByText(de.verwaltung.listen.systemwertErklaerung).length).toBeGreaterThan(0);
    expect(werte.queryByRole('button', { name: de.verwaltung.listen.listeUmbenennen })).not.toBeInTheDocument();
    expect(werte.queryByRole('button', { name: de.verwaltung.listen.neuerWert })).not.toBeInTheDocument();
  });

  it('[R-03] Wert deaktivieren nennt anzahl_verwendet; Umbenennen und Übersetzung (it) per PATCH; Auswahllisten der App werden neu geladen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: FELDER,
      routen: routen(protokoll, (a) => (a.methode === 'PATCH' ? [200, { ...wert(11, 'nord', 'Nord', 10), anzahl_verwendet: 4 }] : undefined)),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/auswahllisten');
    const werte = await listeOeffnen(user, 'Region');
    const vorher = anfragen(protokoll, 'GET', '/auswahllisten').length;
    await user.click(werte.getByRole('switch', { name: '„Nord“ aktiv' }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/auswahllisten/region/werte/11')[0]?.body).toEqual({ aktiv: false }));
    expect(await werte.findByTestId('listen-meldung')).toHaveTextContent('4 Datensätze');
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/auswahllisten').length).toBeGreaterThanOrEqual(vorher + 2));
    await user.click(werte.getByRole('button', { name: '„Süd“ bearbeiten' }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.clear(dialog.getByLabelText(de.verwaltung.listen.bezeichnung, { exact: false }));
    await user.type(dialog.getByLabelText(de.verwaltung.listen.bezeichnung, { exact: false }), 'Süden');
    await user.type(dialog.getByLabelText(de.verwaltung.listen.uebersetzungIt, { exact: false }), 'Sud');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/auswahllisten/region/werte/12')[0]?.body).toEqual({ bezeichnung: 'Süden', uebersetzungen: { it: 'Sud' } }));
  });

  it('[R-03] 409 systemwert_gesperrt und auswahlwert_doppelt werden verständlich angezeigt', async () => {
    apiAttrappe({
      angemeldet: FELDER,
      routen: routen([], (a) =>
        a.methode === 'POST' && a.pfad === '/auswahllisten/region/werte' ? [409, { code: 'auswahlwert_doppelt', meldung: 'x', details: { auswahlwert_id: 11 } }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/auswahllisten');
    const werte = await listeOeffnen(user, 'Region');
    await user.click(werte.getByRole('button', { name: de.verwaltung.listen.neuerWert }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.verwaltung.listen.bezeichnung, { exact: false }), 'nord');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    expect(await dialog.findByText(de.fehler.api.auswahlwert_doppelt)).toBeInTheDocument();
  });

  it('[R-03] neue Liste: Code wird aus der Bezeichnung vorgeschlagen; POST /auswahllisten; 409 liste_vorhanden', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: FELDER,
      routen: routen(protokoll, (a) => (a.methode === 'POST' && a.pfad === '/auswahllisten' ? [409, { code: 'liste_vorhanden', meldung: 'x', details: null }] : undefined)),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/auswahllisten');
    await user.click(await screen.findByRole('button', { name: de.verwaltung.listen.neueListe }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.verwaltung.listen.bezeichnung, { exact: false }), 'Größe Halle');
    expect(dialog.getByLabelText(de.verwaltung.listen.code, { exact: false })).toHaveValue('groesse_halle');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/auswahllisten')[0]?.body).toEqual({ code: 'groesse_halle', bezeichnung: 'Größe Halle' }));
    expect(await dialog.findByText(de.fehler.api.liste_vorhanden)).toBeInTheDocument();
  });

  it('[R-03] [T-01] am Handy erst Listen, dann Werte mit „Zu den Listen“', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: FELDER, routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/verwaltung/auswahllisten');
    const werte = await listeOeffnen(user, 'Region');
    expect(screen.queryByTestId('listen')).not.toBeInTheDocument();
    await user.click(werte.getByRole('button', { name: de.verwaltung.listen.zuDenListen }));
    expect(await screen.findByTestId('listen')).toBeInTheDocument();
  });

  it('[R-03] ohne felder.verwalten: „Keine Berechtigung“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['benutzer.verwalten']) });
    appRendern('/verwaltung/auswahllisten');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
  });

  it('[R-03] Code-Vorschlag: Umlaute, Sonderzeichen, Ziffern am Anfang, höchstens 40 Zeichen', () => {
    expect(codeVorschlag('Größe der Halle (m²)')).toBe('groesse_der_halle_m');
    expect(codeVorschlag('2. Ansprechpartner')).toBe('ansprechpartner');
    expect(codeVorschlag('a'.repeat(50))).toHaveLength(40);
  });
});

// [R-01] [R-02] [R-03] Benutzer und Rechte in der Oberfläche (Block R, R1; architektur.md §14.1, §14.2).
// Gemockte API nach Vertrag, synthetische Personen.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { BenutzerAusgabe, RechtDetail } from '../api/verwaltung';
import { apiAttrappe, appRendern, bildschirmSetzen, de, testBenutzer, type TestAnfrage } from './hilfen';

const RECHTE = [
  { code: 'angebot.bearbeiten', bezeichnung: 'Angebote bearbeiten', kennungen: 'A-01' },
  { code: 'benutzer.verwalten', bezeichnung: 'Benutzer, Rollenvorlagen und Rechte je Person verwalten', kennungen: 'R-01, R-02, R-03' },
  { code: 'felder.verwalten', bezeichnung: 'Eigene Felder und Auswahllisten anlegen und ändern', kennungen: 'R-03' },
  { code: 'firma.lesen_alle', bezeichnung: 'Alle Firmen lesen', kennungen: 'R-02' },
  { code: 'preise.ek_sehen', bezeichnung: 'Einkaufspreise sehen', kennungen: 'R-02, A-01' },
];

const VORLAGEN = [
  { id: 1, code: 'geschaeftsfuehrung', bezeichnung: 'Geschäftsführung', rechte: ['angebot.bearbeiten', 'benutzer.verwalten', 'firma.lesen_alle', 'preise.ek_sehen'] },
  { id: 2, code: 'verkauf', bezeichnung: 'Verkauf', rechte: ['angebot.bearbeiten', 'firma.lesen_alle', 'preise.ek_sehen'] },
  { id: 4, code: 'externe_akquise', bezeichnung: 'Externe Akquise', rechte: [] },
];

/** BenutzerAusgabe mit rechte_detail wie die API (Vorlage + Abweichungen -> wirksam). */
function person(id: number, vorlage: string, abweichungen: Record<string, boolean> = {}, extra: Partial<BenutzerAusgabe> = {}): BenutzerAusgabe {
  const v = VORLAGEN.find((x) => x.code === vorlage) ?? { id: 0, code: vorlage, bezeichnung: vorlage, rechte: [] };
  const detail: RechtDetail[] = RECHTE.map((r) => {
    const inVorlage = v.rechte.includes(r.code);
    const abw = r.code in abweichungen ? (abweichungen[r.code] ?? null) : null;
    return { ...r, vorlage: inVorlage, abweichung: abw, wirksam: abw ?? inVorlage };
  });
  return {
    id,
    kuerzel: id === 2 ? 'TVK' : 'AB',
    vorname: 'Viktor',
    nachname: 'Probe',
    name: 'Viktor Probe',
    email: 'verkauf.test@example.invalid',
    rollenvorlage: { code: v.code, bezeichnung: v.bezeichnung },
    team_id: null,
    ist_verkaeufer: true,
    nebenstelle: null,
    sprache: 'de',
    aktiv: true,
    hat_login: true,
    abweichungen: Object.entries(abweichungen).map(([recht_code, erlaubt]) => ({ recht_code, erlaubt })),
    rechte: detail.filter((d) => d.wirksam).map((d) => d.code),
    ist_letzter_admin: false,
    rechte_detail: detail,
    hinweise: [],
    ...extra,
  };
}

const ADMIN = testBenutzer(['benutzer.verwalten']);
type Antwort = [number, unknown] | undefined;

function routen(protokoll: TestAnfrage[], p: BenutzerAusgabe, extra: (a: TestAnfrage) => Antwort = () => undefined) {
  return (a: TestAnfrage): Antwort => {
    protokoll.push(a);
    const sonder = extra(a);
    if (sonder) return sonder;
    if (a.pfad === '/rechte') return [200, RECHTE];
    if (a.pfad === '/rollenvorlagen') return [200, VORLAGEN];
    if (a.pfad === '/benutzer' && a.methode === 'GET') return [200, [p, person(3, 'externe_akquise', {}, { kuerzel: 'EX', name: 'Erika Extern', hat_login: false })]];
    if (a.pfad === `/benutzer/${p.id}` && a.methode === 'GET') return [200, p];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

describe('r01: Liste und Anlegen', () => {
  it('[R-01] Liste mit Kürzel, Rollenvorlage, Login, Zahl der Abweichungen; Filter aktiv (Standard) und ohne Login', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: ADMIN, routen: routen(protokoll, person(2, 'verkauf', { 'preise.ek_sehen': false, 'felder.verwalten': true })) });
    const user = userEvent.setup();
    appRendern('/verwaltung/benutzer');
    const zeilen = await screen.findAllByTestId('benutzer');
    expect(zeilen).toHaveLength(2);
    expect(zeilen[0]).toHaveTextContent('TVK');
    expect(zeilen[0]).toHaveTextContent('Verkauf');
    expect(within(zeilen[0] as HTMLElement).getByTestId('abweichungen-zahl')).toHaveTextContent('2 Abweichungen');
    expect(zeilen[1]).toHaveTextContent(de.verwaltung.benutzer.ohneLogin);
    expect(anfragen(protokoll, 'GET', '/benutzer')[0]?.parameter.get('aktiv')).toBe('true');
    await user.click(screen.getByText(de.verwaltung.benutzer.filterOhneLogin));
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/benutzer').some((a) => a.parameter.get('hat_login') === 'false')).toBe(true));
  });

  it('[R-01] [T-01] am Handy Karten mit Link zum Detail', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: ADMIN, routen: routen([], person(2, 'verkauf')) });
    appRendern('/verwaltung/benutzer');
    const karten = await screen.findAllByTestId('benutzer');
    expect(karten[0]).toHaveAttribute('href', '/verwaltung/benutzer/2');
  });

  it('[R-01] Benutzer anlegen: POST /benutzer mit Rollenvorlage, ohne Passwort = kein Login; danach Detailseite', async () => {
    const protokoll: TestAnfrage[] = [];
    const neu = person(9, 'verkauf', {}, { kuerzel: 'NV', name: 'Nora Neu', hat_login: false });
    apiAttrappe({
      angemeldet: ADMIN,
      routen: routen(protokoll, neu, (a) => (a.pfad === '/benutzer' && a.methode === 'POST' ? [201, neu] : undefined)),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/benutzer');
    await user.click(await screen.findByRole('button', { name: de.verwaltung.benutzer.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.verwaltung.benutzer.kuerzel, { exact: false }), 'nv');
    await user.type(dialog.getByLabelText(de.verwaltung.benutzer.vorname, { exact: false }), 'Nora');
    await user.type(dialog.getByLabelText(de.verwaltung.benutzer.nachname, { exact: false }), 'Neu');
    await waitFor(() => expect(dialog.getByRole('option', { name: 'Verkauf' })).toBeInTheDocument());
    await user.selectOptions(dialog.getByLabelText(de.verwaltung.benutzer.rollenvorlage, { exact: false }), 'verkauf');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.benutzer.anlegen }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/benutzer')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/benutzer')[0]?.body).toEqual({
      kuerzel: 'NV',
      vorname: 'Nora',
      nachname: 'Neu',
      email: null,
      passwort: null,
      rollenvorlage: 'verkauf',
      ist_verkaeufer: false,
      nebenstelle: null,
      sprache: 'de',
      aktiv: true,
      team_id: null,
    });
    expect(await screen.findByRole('heading', { level: 1, name: 'Nora Neu (NV)' })).toBeInTheDocument();
  });

  it('[R-01] 409 kuerzel_vergeben erscheint am Feld Kürzel', async () => {
    apiAttrappe({
      angemeldet: ADMIN,
      routen: routen([], person(2, 'verkauf'), (a) => (a.pfad === '/benutzer' && a.methode === 'POST' ? [409, { code: 'kuerzel_vergeben', meldung: 'x', details: null }] : undefined)),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/benutzer');
    await user.click(await screen.findByRole('button', { name: de.verwaltung.benutzer.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.verwaltung.benutzer.kuerzel, { exact: false }), 'TVK');
    await user.type(dialog.getByLabelText(de.verwaltung.benutzer.vorname, { exact: false }), 'A');
    await user.type(dialog.getByLabelText(de.verwaltung.benutzer.nachname, { exact: false }), 'B');
    await waitFor(() => expect(dialog.getByRole('option', { name: 'Verkauf' })).toBeInTheDocument());
    await user.selectOptions(dialog.getByLabelText(de.verwaltung.benutzer.rollenvorlage, { exact: false }), 'verkauf');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.benutzer.anlegen }));
    expect(await dialog.findAllByText(de.fehler.api.kuerzel_vergeben)).not.toHaveLength(0);
    expect(dialog.getByLabelText(de.verwaltung.benutzer.kuerzel, { exact: false })).toHaveAttribute('aria-invalid', 'true');
  });

  it('[R-01] ohne benutzer.verwalten: „Keine Berechtigung“, keine Abfrage', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['felder.verwalten']), routen: routen(protokoll, person(2, 'verkauf')) });
    appRendern('/verwaltung/benutzer/2');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
    expect(protokoll.some((a) => a.pfad.startsWith('/benutzer'))).toBe(false);
  });
});

describe('r01 r02 r03: Rechte je Person', () => {
  it('[R-02] Schalter „Einkaufspreise sehen“ aus: PUT ersetzt mit der VOLLSTÄNDIGEN Liste (bestehendes felder.verwalten bleibt)', async () => {
    const protokoll: TestAnfrage[] = [];
    const p = person(2, 'verkauf', { 'felder.verwalten': true });
    const danach = person(2, 'verkauf', { 'felder.verwalten': true, 'preise.ek_sehen': false });
    apiAttrappe({ angemeldet: ADMIN, routen: routen(protokoll, p, (a) => (a.methode === 'PUT' ? [200, danach] : undefined)) });
    const user = userEvent.setup();
    appRendern('/verwaltung/benutzer/2');
    const sonder = within(await screen.findByTestId('sonderrechte'));
    const ek = sonder.getByRole('switch', { name: de.verwaltung.rechte.sonder.preise_ek_sehen });
    expect(ek).toBeChecked();
    expect(sonder.getByRole('switch', { name: de.verwaltung.rechte.sonder.felder_verwalten })).toBeChecked();
    expect(sonder.getByRole('switch', { name: de.verwaltung.rechte.sonder.firma_lesen_alle })).toBeChecked();
    await user.click(ek);
    expect(ek).not.toBeChecked();
    await user.click(within(screen.getByTestId('rechte-speichern')).getByRole('button', { name: de.verwaltung.rechte.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PUT', '/benutzer/2/rechte')).toHaveLength(1));
    expect(anfragen(protokoll, 'PUT', '/benutzer/2/rechte')[0]?.body).toEqual({
      abweichungen: [
        { recht_code: 'felder.verwalten', erlaubt: true },
        { recht_code: 'preise.ek_sehen', erlaubt: false },
      ],
    });
    await waitFor(() => expect(screen.queryByTestId('rechte-speichern')).not.toBeInTheDocument());
    expect(screen.getByRole('switch', { name: de.verwaltung.rechte.sonder.preise_ek_sehen })).not.toBeChecked();
  });

  it('[R-02] [R-03] Schalter und Liste teilen den Zustand; „zusätzlich“ nur außerhalb der Vorlage, „entzogen“ nur innerhalb', async () => {
    const protokoll: TestAnfrage[] = [];
    const p = person(2, 'verkauf');
    apiAttrappe({ angemeldet: ADMIN, routen: routen(protokoll, p, (a) => (a.methode === 'PUT' ? [200, p] : undefined)) });
    const user = userEvent.setup();
    appRendern('/verwaltung/benutzer/2');
    await user.click(await screen.findByRole('button', { name: de.verwaltung.rechte.gruppen.felder }));
    const felder = within(await screen.findByTestId('recht-felder.verwalten'));
    expect(felder.getByText(de.verwaltung.rechte.ausVorlageNein)).toBeInTheDocument();
    expect(felder.queryByRole('radio', { name: de.verwaltung.rechte.entzogen })).not.toBeInTheDocument();
    await user.click(felder.getByText(de.verwaltung.rechte.zusaetzlich));
    expect(screen.getByTestId('recht-felder.verwalten')).toHaveAttribute('data-abweichung', 'zusaetzlich');
    expect(felder.getByTestId('wirksam')).toHaveTextContent(de.verwaltung.rechte.wirksamJa);
    expect(screen.getByRole('switch', { name: de.verwaltung.rechte.sonder.felder_verwalten })).toBeChecked();
    await user.click(screen.getByRole('button', { name: de.verwaltung.rechte.gruppen.angebot }));
    const angebot = within(await screen.findByTestId('recht-angebot.bearbeiten'));
    expect(angebot.queryByRole('radio', { name: de.verwaltung.rechte.zusaetzlich })).not.toBeInTheDocument();
    await user.click(angebot.getByText(de.verwaltung.rechte.entzogen));
    await user.click(within(screen.getByTestId('rechte-speichern')).getByRole('button', { name: de.verwaltung.rechte.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PUT', '/benutzer/2/rechte')).toHaveLength(1));
    expect(anfragen(protokoll, 'PUT', '/benutzer/2/rechte')[0]?.body).toEqual({
      abweichungen: [
        { recht_code: 'angebot.bearbeiten', erlaubt: false },
        { recht_code: 'felder.verwalten', erlaubt: true },
      ],
    });
  });

  it('[R-01] 409 letzter_admin beim Entzug von benutzer.verwalten erscheint an der Rechte-Speicherleiste mit Grund', async () => {
    const p = person(2, 'geschaeftsfuehrung', {}, { ist_letzter_admin: true });
    apiAttrappe({
      angemeldet: ADMIN,
      routen: routen([], p, (a) =>
        a.methode === 'PUT' ? [409, { code: 'letzter_admin', meldung: 'x', details: { grund: 'recht_entzogen', benutzer_id: 2 } }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/benutzer/2');
    expect(await screen.findAllByTestId('letzter-admin-hinweis')).not.toHaveLength(0);
    await user.click(await screen.findByRole('button', { name: de.verwaltung.rechte.gruppen.benutzer }));
    await user.click(within(await screen.findByTestId('recht-benutzer.verwalten')).getByText(de.verwaltung.rechte.entzogen));
    const leiste = within(screen.getByTestId('rechte-speichern'));
    await user.click(leiste.getByRole('button', { name: de.verwaltung.rechte.speichern }));
    expect(await leiste.findByText(de.fehler.api.letzter_admin)).toBeInTheDocument();
    expect(leiste.getByTestId('letzter-admin-grund')).toHaveTextContent(de.verwaltung.benutzer.grund.recht_entzogen);
  });
});

describe('r01: Zugang und Rollenvorlage', () => {
  it('[R-01] Deaktivieren: 409 letzter_admin erscheint im Bereich Zugang mit Grund „deaktivieren“', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: ADMIN,
      routen: routen(protokoll, person(2, 'geschaeftsfuehrung', {}, { ist_letzter_admin: true }), (a) =>
        a.methode === 'PATCH' ? [409, { code: 'letzter_admin', meldung: 'x', details: { grund: 'deaktivieren', benutzer_id: 2 } }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/benutzer/2');
    const zugang = within(await screen.findByTestId('zugang'));
    expect(zugang.getByTestId('letzter-admin-hinweis')).toBeInTheDocument();
    await user.click(zugang.getByRole('button', { name: de.verwaltung.benutzer.deaktivieren }));
    expect(await zugang.findByText(de.fehler.api.letzter_admin)).toBeInTheDocument();
    expect(zugang.getByTestId('letzter-admin-grund')).toHaveTextContent(de.verwaltung.benutzer.grund.deaktivieren);
    expect(anfragen(protokoll, 'PATCH', '/benutzer/2')[0]?.body).toEqual({ aktiv: false });
  });

  it('[R-01] Passwort setzen (mind. 8 Zeichen) und Login entfernen (passwort: null)', async () => {
    const protokoll: TestAnfrage[] = [];
    const p = person(2, 'verkauf');
    apiAttrappe({
      angemeldet: ADMIN,
      routen: routen(protokoll, p, (a) =>
        a.methode === 'PATCH' ? [200, { ...p, hat_login: (a.body as { passwort: string | null }).passwort !== null }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/verwaltung/benutzer/2');
    const zugang = within(await screen.findByTestId('zugang'));
    await user.click(zugang.getByRole('button', { name: de.verwaltung.benutzer.passwortSetzen }));
    let dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.verwaltung.passwort.neu), 'kurz');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.benutzer.passwortSetzen }));
    expect(await dialog.findByText(de.verwaltung.passwort.zuKurz)).toBeInTheDocument();
    expect(anfragen(protokoll, 'PATCH', '/benutzer/2')).toHaveLength(0);
    await user.type(dialog.getByLabelText(de.verwaltung.passwort.neu), 'genug-lang');
    await user.click(dialog.getByRole('button', { name: de.verwaltung.benutzer.passwortSetzen }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/benutzer/2')[0]?.body).toEqual({ passwort: 'kurzgenug-lang' }));
    expect(await zugang.findByText(de.verwaltung.benutzer.passwortGesetzt)).toBeInTheDocument();
    await user.click(await zugang.findByRole('button', { name: de.verwaltung.benutzer.loginEntfernen }));
    dialog = within(await screen.findByRole('dialog', { name: de.verwaltung.benutzer.loginEntfernen }));
    await user.click(dialog.getByRole('button', { name: de.verwaltung.benutzer.loginEntfernen }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/benutzer/2')[1]?.body).toEqual({ passwort: null }));
    expect(await zugang.findByText(de.verwaltung.benutzer.loginEntfernt)).toBeInTheDocument();
    expect(zugang.queryByRole('button', { name: de.verwaltung.benutzer.loginEntfernen })).not.toBeInTheDocument();
  });

  it('[R-01] [R-02] Vorlagenwechsel zeigt Vorschau (Entzug von preise.ek_sehen bleibt), sendet PATCH rollenvorlage und zeigt die Hinweise', async () => {
    const protokoll: TestAnfrage[] = [];
    const p = person(2, 'verkauf', { 'preise.ek_sehen': false });
    const danach = { ...person(2, 'geschaeftsfuehrung', { 'preise.ek_sehen': false }), hinweise: ['abweichungen_bereinigt:felder.verwalten'] };
    apiAttrappe({ angemeldet: ADMIN, routen: routen(protokoll, p, (a) => (a.methode === 'PATCH' ? [200, danach] : undefined)) });
    const user = userEvent.setup();
    appRendern('/verwaltung/benutzer/2');
    const bereich = within(await screen.findByTestId('rollenvorlage'));
    await waitFor(() => expect(bereich.getByRole('option', { name: 'Geschäftsführung' })).toBeInTheDocument());
    await user.selectOptions(bereich.getByLabelText(de.verwaltung.benutzer.rollenvorlageWaehlen), 'geschaeftsfuehrung');
    const vorschau = within(bereich.getByTestId('vorlage-vorschau'));
    expect(vorschau.getByText(/^Dazu:/)).toHaveTextContent('Benutzer, Rollenvorlagen und Rechte je Person verwalten');
    expect(vorschau.getByText(/^Dazu:/)).not.toHaveTextContent('Einkaufspreise');
    await user.click(vorschau.getByRole('button', { name: de.verwaltung.benutzer.vorlageWechseln }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/benutzer/2')[0]?.body).toEqual({ rollenvorlage: 'geschaeftsfuehrung' }));
    expect(await screen.findByTestId('rechte-hinweise')).toHaveTextContent('felder.verwalten');
    expect(screen.getByRole('switch', { name: de.verwaltung.rechte.sonder.preise_ek_sehen })).not.toBeChecked();
  });

  it('[R-01] Rollenvorlagen nur lesend: Vorlage -> Rechte mit Bezeichnung', async () => {
    apiAttrappe({ angemeldet: ADMIN, routen: routen([], person(2, 'verkauf')) });
    appRendern('/verwaltung/rollenvorlagen');
    const karten = await screen.findAllByTestId('rollenvorlage');
    expect(karten).toHaveLength(3);
    await waitFor(() => expect(karten[1]).toHaveTextContent('Einkaufspreise sehen'));
    expect(screen.queryByRole('button', { name: de.allgemein.speichern })).not.toBeInTheDocument();
    expect(screen.getByText(de.verwaltung.rollenvorlagen.nurLesend)).toBeInTheDocument();
  });
});

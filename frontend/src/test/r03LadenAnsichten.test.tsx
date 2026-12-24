// [R-03] Langsame Verbindung in den übrigen Ansichten: Solange Auswahllisten oder Personen unterwegs sind, erscheint ein
// gespeicherter oder eingestellter Wert nie als leer, und Absenden verliert ihn nicht. Gemockte API, synthetische Daten.
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import type { Angebot } from '../api/typenAngebot';
import { angebotRouten, testAngebot } from './angebotdaten';
import { PROJEKT_KURZ, testBestellung } from './bestelldaten';
import { appRendern, auswahlBereit, bildschirmSetzen, de, RECHTE_GF, RECHTE_VERKAUF, type TestAnfrage, type TestRoute, zurueckgehalten } from './hilfen';
import { seite, testProjekt } from './projektdaten';
import { testFirma } from './testdaten';

const LADEN = de.allgemein.laden;
const LISTEN = '/auswahllisten';
const PERSONEN = '/benutzer/auswahl';

let protokoll: TestAnfrage[] = [];
beforeEach(() => {
  protokoll = [];
  bildschirmSetzen('pc');
});
const mit = (route: TestRoute): TestRoute => (a) => {
  protokoll.push(a);
  return route(a);
};
const gesendet = (methode: string, pfad: string) => protokoll.filter((a) => a.methode === methode && a.pfad === pfad).map((a) => a.body);

function laedt(feld: HTMLElement) {
  expect(feld).toBeDisabled();
  expect(feld).toHaveDisplayValue(LADEN);
}

const PROJEKT = testProjekt(7, 'Halle Nord', {
  verantwortlich: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' },
  vertriebsweg: { code: 'elektriker', bezeichnung: 'über Elektriker' },
  lead_quelle: { code: 'messe', bezeichnung: 'Messe' },
});
const projektRouten: TestRoute = (a) => {
  if (a.pfad === '/projekte/7') return [200, PROJEKT];
  if (a.pfad === '/projekte' && a.methode === 'POST') return [201, PROJEKT];
  if (a.pfad === '/projekte') return [200, seite([PROJEKT])];
  if (a.pfad === '/firmen/9') return [200, testFirma(9, 'Elektro Beispiel GmbH')];
  if (a.pfad === '/firmen/9/projekte' || a.pfad === '/firmen/9/ansprechpartner') return [200, []];
  return undefined;
};

describe('r03: Filter', () => {
  it('[K-12] Leads: eingestellte Quelle steht nicht als „Alle“ da', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, (a) => (a.pfad === '/leads' ? [200, seite([])] : undefined));
    appRendern('/leads?quelle=messe');
    const quelle = await screen.findByLabelText(de.leads.filter.quelle);
    laedt(quelle);
    freigeben();
    expect(await auswahlBereit(quelle)).toHaveDisplayValue('Messe');
  });

  it('[P-03] Projekte: Phase wartet auf die Liste, das Brett zeigt solange den Ladezustand', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, projektRouten);
    appRendern('/projekte?phase=anfrage');
    const phase = await screen.findByLabelText(de.projekte.filter.phase);
    laedt(phase);
    expect(await screen.findByTestId('kanban-laden')).toBeInTheDocument();
    freigeben();
    expect(await auswahlBereit(phase)).toHaveDisplayValue('Anfrage');
    expect(await screen.findByTestId('kanban')).toHaveTextContent('Halle Nord');
    expect(screen.queryByTestId('kanban-laden')).not.toBeInTheDocument();
  });

  it('[P-08] Projekte: bestimmte Person wartet auf ihren Namen, „ich“ bleibt wählbar', async () => {
    const freigeben = zurueckgehalten(PERSONEN, RECHTE_VERKAUF, projektRouten);
    const ansicht = appRendern('/projekte?verantwortlich=ich');
    const ich = await screen.findByLabelText(de.projekte.filter.verantwortlich);
    expect(ich).toBeEnabled();
    expect(ich).toHaveDisplayValue(de.projekte.filter.ich);
    ansicht.unmount();
    appRendern('/projekte?verantwortlich=2');
    const person = await screen.findByLabelText(de.projekte.filter.verantwortlich);
    laedt(person);
    freigeben();
    expect(await auswahlBereit(person)).toHaveDisplayValue('Anna Beispiel (AB)');
  });

  it('[R-03] nach einem Ladefehler bleibt der eingestellte Wert sichtbar statt „Alle“', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, projektRouten, true);
    appRendern('/projekte?phase=anfrage&ansicht=liste');
    const phase = await screen.findByLabelText(de.projekte.filter.phase);
    freigeben();
    expect(await auswahlBereit(phase)).toHaveValue('anfrage');
    expect(phase).not.toHaveDisplayValue(de.allgemein.alle);
  });
});

describe('r03: Projekt', () => {
  it('[P-05] [K-12] bearbeiten: gespeicherte Werte laden, Speichern vor dem Laden sendet nur die Änderung', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, mit(projektRouten));
    const user = userEvent.setup();
    appRendern('/projekte/7');
    await user.click(await screen.findByRole('button', { name: de.projekte.bearbeiten }));
    const formular = within(screen.getByTestId('projekt-bearbeiten'));
    const weg = formular.getByLabelText(de.projekte.felder.vertriebsweg);
    const quelle = formular.getByLabelText(de.projekte.felder.leadQuelle);
    laedt(weg);
    laedt(quelle);
    await user.type(formular.getByLabelText(de.projekte.felder.budgetpreis), '5000');
    await user.click(formular.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(gesendet('PATCH', '/projekte/7')).toEqual([{ budgetpreis: 5000 }]));
    freigeben();
  });

  it('[P-05] [K-12] bearbeiten: nach dem Laden stehen die gespeicherten Werte da', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, projektRouten);
    appRendern('/projekte/7');
    await userEvent.setup().click(await screen.findByRole('button', { name: de.projekte.bearbeiten }));
    const formular = within(screen.getByTestId('projekt-bearbeiten'));
    const weg = formular.getByLabelText(de.projekte.felder.vertriebsweg);
    freigeben();
    expect(await auswahlBereit(weg)).toHaveDisplayValue('über Elektriker');
    expect(formular.getByLabelText(de.projekte.felder.leadQuelle)).toHaveDisplayValue('Messe');
  });

  it('[P-08] bearbeiten: Verantwortlicher wartet auf den Namen statt eine Id zu zeigen', async () => {
    const freigeben = zurueckgehalten(PERSONEN, RECHTE_VERKAUF, projektRouten);
    appRendern('/projekte/7');
    await userEvent.setup().click(await screen.findByRole('button', { name: de.projekte.bearbeiten }));
    const person = within(screen.getByTestId('projekt-bearbeiten')).getByLabelText(de.projekte.felder.verantwortlich, { exact: false });
    laedt(person);
    freigeben();
    expect(await auswahlBereit(person)).toHaveDisplayValue('Anna Beispiel (AB)');
  });

  it('[P-01] [P-03] anlegen aus der Firma: Phase und Rolle laden, Absenden vor dem Laden behält beide', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, mit(projektRouten));
    const user = userEvent.setup();
    appRendern('/firmen/9?abschnitt=projekte');
    await user.click(await screen.findByRole('link', { name: de.projekte.anlegen }));
    const rolle = await screen.findByLabelText(de.projekte.felder.firmaRolle);
    laedt(rolle);
    laedt(screen.getByLabelText(de.projekte.felder.phase, { exact: false }));
    await user.type(screen.getByLabelText(de.projekte.felder.name, { exact: false }), 'Halle Nord');
    fireEvent.change(screen.getByLabelText(de.projekte.felder.wiedervorlageAm, { exact: false }), { target: { value: '2027-01-15' } });
    await user.click(screen.getByRole('button', { name: de.projekte.anlegen }));
    await waitFor(() => expect(gesendet('POST', '/projekte')).toHaveLength(1));
    expect(gesendet('POST', '/projekte')[0]).toMatchObject({ phase: 'anfrage', firma_id: 9, firma_rolle: 'auftraggeber', verantwortlich_id: 1 });
    freigeben();
  });
});

describe('r03: Projekt aus einem Lead', () => {
  const lead = {
    id: 4, eingang_am: '2026-12-21T09:00:00Z', kanal: 'website', quelle: { code: 'website', bezeichnung: 'Website' }, tippgeber_firma: null,
    tippgeber_person: null, firmenname: 'Musterhallen Bau GmbH', kontaktname: null, email: null, telefon: null, nachricht: null, firma: null,
    projekt_id: null, zugewiesen_an: null, status: 'neu', erstellt_von: null, erstellt_am: '2026-12-21T09:00:00Z', geaendert_am: '2026-12-21T09:00:00Z',
    dubletten_hinweis: [],
  };
  const routen: TestRoute = (a) =>
    a.pfad === '/leads' ? [200, seite([lead])] : a.pfad === '/leads/4' ? [200, lead] : a.pfad === '/konzerne' ? [200, seite([])] : undefined;

  async function oeffnen() {
    const user = userEvent.setup();
    appRendern('/leads?lead=4');
    await user.click(await screen.findByRole('button', { name: de.leads.umwandeln.knopf }));
    const bereich = within(await screen.findByTestId('lead-umwandeln'));
    await user.click(bereich.getByLabelText(de.projekte.lead.mitProjekt));
    return within(bereich.getByTestId('lead-projekt'));
  }

  it('[K-12] [P-03] Phase und Vertriebsweg laden, danach die Vorgabe', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, routen);
    const projekt = await oeffnen();
    const phase = projekt.getByLabelText(de.projekte.felder.phase, { exact: false });
    laedt(phase);
    laedt(projekt.getByLabelText(de.projekte.felder.vertriebsweg));
    freigeben();
    expect(await auswahlBereit(phase)).toHaveDisplayValue('Anfrage');
  });

  it('[P-08] vorbelegter Verantwortlicher steht nicht als „Bitte wählen“ da', async () => {
    const freigeben = zurueckgehalten(PERSONEN, RECHTE_VERKAUF, routen);
    const person = (await oeffnen()).getByLabelText(de.projekte.felder.verantwortlich, { exact: false });
    laedt(person);
    freigeben();
    expect(await auswahlBereit(person)).toHaveValue('1');
    expect(person).not.toHaveDisplayValue(LADEN);
  });
});

describe('r03: Mailing', () => {
  const mailing = {
    id: 3, name: 'Frühjahr', textvorlage_id: null, betreff: 'Neuheiten', inhalt: 'Text',
    zielgruppe: { firmentypen: ['kunde'], status: ['interesse'], betreuer_ids: [2], nur_aktive_firmen: true, nur_hauptkontakt: false },
    status: 'entwurf', geplant_fuer: null, versendet_am: null, erstellt_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    erstellt_am: '2026-12-20T09:00:00Z', geaendert_am: '2026-12-20T09:00:00Z', zaehler: { offen: 0, gesendet: 0, fehler: 0, ausgeschlossen: 0 },
  };
  const routen: TestRoute = (a) =>
    a.pfad === '/mailings' ? [200, seite([mailing])] : a.pfad === '/mailings/3' ? [200, mailing] : a.pfad === '/mailings/platzhalter' ? [200, {}] : a.pfad === '/textvorlagen' ? [200, []] : undefined;

  async function bearbeiten() {
    const user = userEvent.setup();
    appRendern('/mailings?mailing=3');
    await user.click(await screen.findByRole('button', { name: de.allgemein.bearbeiten }));
    return { user, formular: within(await screen.findByTestId('mailing-formular')) };
  }

  it('[K-19] Zielgruppe: Ladetext statt leerer Gruppen; Speichern vor dem Laden behält die gespeicherte Zielgruppe', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_GF, mit(routen));
    const { user, formular } = await bearbeiten();
    for (const feld of ['firmentypen', 'status', 'klassifizierung']) {
      expect(formular.getByTestId(`zielgruppe-laden-${feld}`)).toHaveTextContent(LADEN);
    }
    await user.click(formular.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(gesendet('PATCH', '/mailings/3')).toHaveLength(1));
    expect(gesendet('PATCH', '/mailings/3')[0]).toMatchObject({ zielgruppe: mailing.zielgruppe });
    freigeben();
  });

  it('[K-19] Zielgruppe: nach dem Laden sind die gespeicherten Werte angehakt', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_GF, routen);
    const { formular } = await bearbeiten();
    freigeben();
    expect(await formular.findByRole('checkbox', { name: 'Kunde' })).toBeChecked();
    expect(formular.getByRole('checkbox', { name: 'Interesse' })).toBeChecked();
    expect(formular.queryByTestId('zielgruppe-laden-status')).not.toBeInTheDocument();
  });

  it('[K-19] Betreuer: Ladetext statt leerer Gruppe', async () => {
    const freigeben = zurueckgehalten(PERSONEN, RECHTE_GF, routen);
    const { formular } = await bearbeiten();
    expect(formular.getByTestId('zielgruppe-laden-betreuer')).toHaveTextContent(LADEN);
    freigeben();
    expect(await formular.findByRole('checkbox', { name: 'Anna Beispiel (AB)' })).toBeChecked();
  });
});

describe('r03: Bestellung', () => {
  const ohneKunde = testProjekt(7, PROJEKT_KURZ.name, { beteiligte: [] });
  const bestellung = testBestellung(3);
  const routen: TestRoute = (a) => {
    if (a.pfad === '/bestellungen/3') return [200, bestellung];
    if (a.pfad === '/projekte/7') return [200, ohneKunde];
    if (a.pfad === '/dokumente') return [200, seite([])];
    return undefined;
  };

  it('[B-01] [P-01] Rolle für den Kunden: Ladetext, Absenden vor dem Laden verlangt die Rolle, danach wählbar', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, mit(routen));
    const user = userEvent.setup();
    appRendern('/bestellungen/3');
    await user.click(await screen.findByRole('button', { name: de.allgemein.bearbeiten }));
    const dialog = within(await screen.findByRole('dialog'));
    const rolle = await dialog.findByLabelText(de.bestellungen.formular.beteiligenAls);
    laedt(rolle);
    await user.click(dialog.getByRole('button', { name: de.bestellungen.formular.speichern }));
    expect(await dialog.findByText(de.bestellungen.pflicht.rolle)).toBeInTheDocument();
    expect(gesendet('PATCH', '/bestellungen/3')).toHaveLength(0);
    freigeben();
    await user.selectOptions(await auswahlBereit(rolle), 'auftraggeber');
    await user.click(dialog.getByRole('button', { name: de.bestellungen.formular.speichern }));
    await waitFor(() => expect(gesendet('PATCH', '/bestellungen/3')).toEqual([{ kunde_beteiligen: { rolle: 'auftraggeber' } }]));
  });
});

describe('r03: Angebot', () => {
  const vorlage: Angebot = testAngebot(5, { vertriebsweg: { code: 'elektriker', bezeichnung: 'über Elektriker' } });

  it('[A-05] duplizieren: „wie Vorlage“ bleibt beim Laden lesbar und gilt beim Absenden', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, angebotRouten(protokoll, [vorlage, testAngebot(6)], {
      eigene: (a) => (a.pfad === '/angebote/5/duplizieren' ? [201, testAngebot(6)] : undefined),
    }));
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.duplizieren.knopf }));
    const dialog = within(await screen.findByTestId('duplizieren-dialog'));
    const weg = dialog.getByLabelText(de.angebote.felder.vertriebsweg);
    expect(weg).toBeDisabled();
    expect(weg).toHaveDisplayValue(/über Elektriker/);
    await user.click(dialog.getByRole('button', { name: de.angebote.duplizieren.senden }));
    await waitFor(() => expect(gesendet('POST', '/angebote/5/duplizieren')).toHaveLength(1));
    // null = wie Vorlage (Vertrag)
    expect(gesendet('POST', '/angebote/5/duplizieren')[0]).toMatchObject({ vertriebsweg: null });
    freigeben();
  });

  it('[A-02] anlegen: Vertriebsweg lädt, danach wählbar', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, angebotRouten(protokoll, []));
    appRendern('/angebote/neu');
    const weg = await screen.findByLabelText(de.angebote.felder.vertriebsweg);
    laedt(weg);
    freigeben();
    await userEvent.setup().selectOptions(await auswahlBereit(weg), 'elektriker');
    expect(weg).toHaveDisplayValue('über Elektriker');
  });
});

describe('r03: Sprachnotiz', () => {
  it('[K-21] [K-12] Lead-Quelle: Ladetext statt Code, auch in der Korrektur; Korrektur vor dem Laden behält die Quelle', async () => {
    const aktion = {
      typ: 'lead', quelle: 'kundentipp', firmenname: 'Musterhallen GmbH', firma_id: null, kontaktname: null, telefon: null, email: null,
      nachricht: 'baut neue Halle', tippgeber_firma_id: null, tippgeber_person_id: null, beschreibung: 'Tipp: Musterhallen GmbH',
    };
    const entwurf = {
      id: 1, status: 'entwurf', kanal: 'app_sprachnotiz', werkzeug: 'sprachnotiz', eingabe_text: 'Tipp', erkannte_firma: { id: 5, name: 'Testbau Nord GmbH' },
      zusammenfassung: 'Soll ich das so speichern?', aktionen: [aktion], entfernt: [], hinweise: [], erstellt_am: '2026-12-21T10:00:00Z',
      ablauf_am: '2026-12-21T10:30:00Z', bestaetigt_am: null, ausgefuehrt_am: null, ergebnis: null,
    };
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, mit((a) => (a.pfad === '/sprachnotizen' ? [201, entwurf] : a.pfad === '/entwuerfe/1' ? [200, entwurf] : undefined)));
    const user = userEvent.setup();
    appRendern('/');
    await user.click(await screen.findByRole('button', { name: de.sprachnotiz.knopf }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.sprachnotiz.textEingeben), 'Tipp');
    await user.click(dialog.getByRole('button', { name: de.sprachnotiz.auswerten }));
    const karte = await dialog.findByTestId('sprachnotiz-aktion');
    expect(karte).toHaveTextContent(`Neuer Lead (${LADEN})`);
    expect(karte).not.toHaveTextContent('kundentipp');
    await user.click(within(karte).getByRole('button', { name: /korrigieren/i }));
    laedt(within(karte).getByLabelText(de.leads.filter.quelle, { exact: false }));
    await user.click(within(karte).getByRole('button', { name: de.sprachnotiz.korrekturUebernehmen }));
    await waitFor(() => expect(gesendet('PATCH', '/entwuerfe/1')).toHaveLength(1));
    expect(gesendet('PATCH', '/entwuerfe/1')[0]).toMatchObject({ aktionen: [{ typ: 'lead', quelle: 'kundentipp' }] });
    freigeben();
    expect(await dialog.findByText('Neuer Lead (Kundentipp)')).toBeInTheDocument();
  });
});

describe('r03: Phasenwechsel', () => {
  const ohneAngaben = testProjekt(7, 'Halle Nord', { phase: { code: 'verloren', bezeichnung: 'Verloren' }, ist_offen: false, verantwortlich: null, wiedervorlage_am: null });
  const routen: TestRoute = (a) => (a.pfad === '/projekte/7' ? [200, ohneAngaben] : undefined);

  it('[P-08] Pflichtdialog: Verantwortlicher lädt; Absenden vor dem Laden sendet nichts und behält die Eingaben, danach geht alles in einem PATCH', async () => {
    const freigeben = zurueckgehalten(PERSONEN, RECHTE_VERKAUF, mit(routen));
    const user = userEvent.setup();
    appRendern('/projekte/7');
    await user.selectOptions(await auswahlBereit(await phaseMitOption('angebot')), 'angebot');
    const dialog = within(await screen.findByTestId('phasen-dialog'));
    const person = dialog.getByLabelText(de.projekte.felder.verantwortlich, { exact: false });
    laedt(person);
    const datum = dialog.getByLabelText(de.projekte.felder.wiedervorlageAm, { exact: false });
    fireEvent.change(datum, { target: { value: '2027-01-20' } });
    await user.type(dialog.getByLabelText(de.projekte.felder.wiedervorlageNotiz), 'Rückruf');
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    expect(dialog.getByText(de.projekte.pflicht.verantwortlich)).toBeInTheDocument();
    expect(gesendet('PATCH', '/projekte/7')).toHaveLength(0);
    freigeben();
    await user.selectOptions(await auswahlBereit(person), '2');
    expect(datum).toHaveValue('2027-01-20');
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    await waitFor(() =>
      expect(gesendet('PATCH', '/projekte/7')).toEqual([{ phase: 'angebot', verantwortlich_id: 2, wiedervorlage_am: '2027-01-20', wiedervorlage_notiz: 'Rückruf' }]),
    );
  });

  async function phaseMitOption(code: string): Promise<HTMLElement> {
    const feld = (await screen.findAllByTestId('phase-auswahl'))[0] as HTMLElement;
    await waitFor(() => expect(feld.querySelector(`option[value="${code}"]`)).not.toBeNull());
    return feld;
  }

  it('[A-08] [P-03] Phase aus der Benachrichtigung: Titel ohne Code, der Dialog wartet auf die Listen', async () => {
    const nachricht = {
      id: 1, art: 'angebot_angenommen', titel: 'Angebot A-2627-005 angenommen', text: 'x', bezug_tabelle: 'angebot', bezug_id: 5, projekt_id: 7,
      erstellt_am: '2026-12-23T10:15:00Z', gelesen_am: null,
    };
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, (a) =>
      a.pfad === '/benachrichtigungen/anzahl' ? [200, { ungelesen: 1 }] : a.pfad === '/benachrichtigungen' ? [200, seite([nachricht])] : routen(a),
    );
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await user.click(await screen.findByTestId('glocke'));
    await user.click(await screen.findByRole('button', { name: de.benachrichtigungen.aufAuftrag }));
    await screen.findByTestId('phase-setzen-dialog');
    expect(screen.getByRole('heading', { name: `Wechsel auf „${LADEN}“` })).toBeInTheDocument();
    expect(screen.queryByTestId('phasen-dialog')).not.toBeInTheDocument();
    freigeben();
    expect(await screen.findByTestId('phasen-dialog')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Wechsel auf „Auftrag“' })).toBeInTheDocument();
  });
});

describe('r03: Beteiligte und Provisionen', () => {
  const projekt = testProjekt(7, 'Halle Nord', {
    beteiligte: [{ id: 3, firma: { id: 5, name: 'Testbau Nord GmbH' }, rolle: { code: 'elektriker', bezeichnung: 'Elektriker' }, ansprechpartner: null, ist_rechnungsempfaenger: true, notiz: null }],
    provisionen: [{ id: 1, benutzer: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' }, partner_firma: null, anteil_pct: 100 }],
  });
  const routen: TestRoute = (a) => {
    if (a.pfad === '/projekte/7') return [200, projekt];
    if (a.pfad === '/projekte/7/beteiligte') return [200, projekt];
    if (a.pfad === '/firmen/5/ansprechpartner') return [200, []];
    return undefined;
  };

  it('[P-01] Beteiligte: Rolle lädt statt den Code zu zeigen; Speichern vor dem Laden behält sie', async () => {
    const freigeben = zurueckgehalten(LISTEN, RECHTE_VERKAUF, mit(routen));
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=beteiligte');
    await user.click(await screen.findByRole('button', { name: de.projekte.beteiligte.bearbeiten }));
    laedt(screen.getByLabelText(de.projekte.beteiligte.rolle));
    await user.click(screen.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(gesendet('PUT', '/projekte/7/beteiligte')).toHaveLength(1));
    expect(JSON.stringify(gesendet('PUT', '/projekte/7/beteiligte')[0])).toContain('"rolle":"elektriker"');
    await user.click(await screen.findByRole('button', { name: de.projekte.beteiligte.bearbeiten }));
    const rolle = screen.getByLabelText(de.projekte.beteiligte.rolle);
    laedt(rolle);
    freigeben();
    expect(await auswahlBereit(rolle)).toHaveDisplayValue('Elektriker');
  });

  it('[P-11] Provisionen: gespeicherte Person bleibt beim Laden lesbar, eine neue Zeile wartet auf die Liste', async () => {
    const freigeben = zurueckgehalten(PERSONEN, [...RECHTE_GF, 'provision.bearbeiten'], routen);
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=provisionen');
    await user.click(await screen.findByRole('button', { name: de.projekte.provisionen.bearbeiten }));
    const felder = () => screen.getAllByLabelText(de.projekte.provisionen.verkaeuferWahl);
    expect(felder()[0]).toHaveDisplayValue('Anna Beispiel (AB)');
    await user.click(screen.getByRole('button', { name: de.projekte.provisionen.hinzufuegen }));
    const neu = felder()[1] as HTMLElement;
    laedt(neu);
    freigeben();
    expect(await auswahlBereit(neu)).toHaveDisplayValue(de.allgemein.bitteWaehlen);
    expect(within(neu).getByRole('option', { name: 'Anna Beispiel (AB)' })).toBeInTheDocument();
  });
});

describe('r03: Freigaben und Änderungsprotokoll', () => {
  it('[K-04] Firmenvorschlag: Ladetext statt Codes, leere Angaben bleiben leer', async () => {
    const vorschlag = {
      id: 1, typ: 'firma_anlage', status: 'offen', erforderliches_recht: 'firma.anlegen',
      daten: { name: 'Tipp Firma', status: 'interesse', naechster_kontakt: '2027-01-15', typen: ['kunde', 'lieferant'] },
      bezug_tabelle: null, bezug_id: null, ergebnis_tabelle: null, ergebnis_id: null, beantragt_von: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' },
      beantragt_am: '2026-12-20T08:00:00Z', entschieden_von: null, entschieden_am: null, kommentar: null,
    };
    const freigeben = zurueckgehalten(LISTEN, ['firma.lesen_alle', 'firma.anlegen'], (a) =>
      a.pfad === '/freigaben' ? [200, seite([vorschlag])] : a.pfad === '/firmen/aehnliche' ? [200, { suchbegriff_normalisiert: 'x', treffer: [] }] : undefined,
    );
    appRendern('/freigaben');
    const karte = await screen.findByTestId('freigabe');
    expect(karte).toHaveTextContent(LADEN);
    expect(karte).not.toHaveTextContent(/interesse|kunde|lieferant/);
    expect(karte).not.toHaveTextContent(de.firmaFormular.leadQuelle);
    freigeben();
    await waitFor(() => expect(karte).toHaveTextContent('Kunde, Lieferant'));
    expect(karte).toHaveTextContent('Interesse');
    expect(karte).not.toHaveTextContent(LADEN);
  });

  it.each([
    ['danach der Name', false, 'Anna Beispiel (AB)'],
    ['nach einem Ladefehler die Id', true, '2'],
  ])('[T-06] Protokoll: Person aus der Adresse steht nicht als leer da, %s', async (_name, kaputt, text) => {
    const freigeben = zurueckgehalten(PERSONEN, ['protokoll.lesen', 'firma.lesen_alle'], (a) => (a.pfad === '/protokoll' ? [200, seite([])] : a.pfad === '/protokoll/tabellen' ? [200, ['firma']] : undefined), kaputt);
    appRendern('/verwaltung/protokoll?benutzer_id=2');
    const person = await screen.findByRole('combobox', { name: de.protokoll.filter.benutzer }).catch(() => screen.getByRole('textbox', { name: de.protokoll.filter.benutzer }));
    laedt(person);
    freigeben();
    await waitFor(() => expect(person).toHaveDisplayValue(text));
    expect(person).toBeEnabled();
  });
});

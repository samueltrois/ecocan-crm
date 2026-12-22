// [A-07] Textvorlagen und Textbausteine: Verwaltung (textvorlagen.verwalten), gemeinsam mit den Mailings (K-19),
// Textbaustein in Einleitung/Schlusstext, 422 platzhalter_unbekannt verständlich (gegen API-Vertrag Block A, gemockt).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Textvorlage } from '../api/typen';
import { angebotRouten, testAngebot } from './angebotdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const VORLAGEN: Textvorlage[] = [
  { id: 1, art: 'email', name: 'Angebot', betreff: 'Ihr Angebot {{angebot.nummer}}', inhalt: '{{briefanrede}},\nanbei …', sprache: 'de', aktiv: true, ist_standard: true },
  { id: 2, art: 'textbaustein', name: 'Einleitung Standard', betreff: null, inhalt: 'Vielen Dank für Ihre Anfrage.', sprache: 'de', aktiv: true, ist_standard: false },
  { id: 5, art: 'email', name: 'Alt (ausgemustert)', betreff: 'x', inhalt: 'x', sprache: 'de', aktiv: false, ist_standard: false },
  { id: 3, art: 'textbaustein', name: 'Schluss Lieferzeit', betreff: null, inhalt: 'Lieferzeit ca. 4 Wochen.', sprache: 'de', aktiv: true, ist_standard: false },
];
const PLATZHALTER_ANGEBOT = { briefanrede: 'Sehr geehrte Frau Beispiel', 'angebot.nummer': 'A-2627-001' };
const PLATZHALTER_MAILING = { briefanrede: 'Sehr geehrte Frau Beispiel', abmelde_link: 'https://…' };
const OHNE_VERWALTEN = RECHTE_GF.filter((r) => r !== 'textvorlagen.verwalten');
const unbekannt: [number, unknown] = [422, { code: 'platzhalter_unbekannt', meldung: 'x', details: { platzhalter: ['angebot.preis'], erlaubt: ['briefanrede', 'angebot.nummer'] } }];

function vorlagenRouten(protokoll: TestAnfrage[], o: { post?: [number, unknown]; patch?: [number, unknown] } = {}) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/textvorlagen' && a.methode === 'GET') {
      const art = a.parameter.get('art');
      // Vertrag (Ergänzung Scheibe B): ohne aktiv= nur aktive, aktiv=false nur inaktive
      const aktiv = a.parameter.get('aktiv') !== 'false';
      return [200, VORLAGEN.filter((v) => (!art || v.art === art) && v.aktiv === aktiv)];
    }
    if (a.pfad === '/textvorlagen/platzhalter') return [200, a.parameter.get('verwendung') === 'mailing' ? PLATZHALTER_MAILING : PLATZHALTER_ANGEBOT];
    if (a.pfad === '/textvorlagen' && a.methode === 'POST') return o.post ?? [201, { id: 9, aktiv: true, ...(a.body as object) }];
    if (a.pfad.startsWith('/textvorlagen/') && a.methode === 'PATCH') return o.patch ?? [200, { ...VORLAGEN[0], ...(a.body as object) }];
    if (a.pfad === '/mailings') return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 20 }];
    return undefined;
  };
}

describe('a07: Textvorlagen verwalten', () => {
  it('[A-07] /verwaltung/textvorlagen: Liste mit Standard-Markierung, Platzhalter-Hilfe beider Verwendungen bei E-Mail, anlegen als Standard', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: vorlagenRouten(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/textvorlagen');
    expect(await screen.findByRole('heading', { name: de.ansichten.textvorlagen.titel })).toBeInTheDocument();
    const karten = await screen.findAllByTestId('textvorlage');
    expect(karten).toHaveLength(2);
    const karte = within(karten[0] as HTMLElement);
    expect(karte.getByText('Angebot')).toBeInTheDocument();
    // ausgemusterte Vorlage bleibt sichtbar (zum Reaktivieren), markiert als inaktiv
    expect(within(karten[1] as HTMLElement).getByText(de.mailings.vorlagen.inaktiv)).toBeInTheDocument();
    expect(karte.getByText(de.textvorlagen.standard)).toBeInTheDocument();
    const neu = within(screen.getByTestId('textvorlage-neu'));
    const hilfe = within(await neu.findByTestId('platzhalter-hilfe'));
    expect(await hilfe.findByText('{{angebot.nummer}}')).toBeInTheDocument();
    expect(await hilfe.findByText('{{abmelde_link}}')).toBeInTheDocument();
    await user.type(neu.getByLabelText(de.mailings.vorlagen.name), 'Angebot kurz');
    await user.type(neu.getByLabelText(de.mailings.felder.betreff), 'Angebot');
    await user.type(neu.getByLabelText(de.mailings.felder.inhalt), 'Hallo');
    await user.click(neu.getByLabelText(de.textvorlagen.istStandard, { exact: false }));
    await user.click(neu.getByRole('button', { name: de.mailings.vorlagen.anlegen }));
    await waitFor(() =>
      expect(protokoll.find((a) => a.methode === 'POST')?.body).toEqual({ art: 'email', name: 'Angebot kurz', betreff: 'Angebot', inhalt: 'Hallo', sprache: 'de', ist_standard: true }),
    );
  });

  it('[A-07] Textbaustein ohne Betreff; Platzhalter-Hilfe nur für Angebote; 422 platzhalter_unbekannt nennt unbekannte und erlaubte Platzhalter', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: vorlagenRouten(protokoll, { post: unbekannt }) });
    const user = userEvent.setup();
    appRendern('/verwaltung/textvorlagen');
    await user.selectOptions(await screen.findByLabelText(de.mailings.vorlagen.artFilter), 'textbaustein');
    const neu = within(await screen.findByTestId('textvorlage-neu'));
    expect(neu.queryByLabelText(de.mailings.felder.betreff)).not.toBeInTheDocument();
    expect(await neu.findByText('{{angebot.nummer}}')).toBeInTheDocument();
    expect(neu.queryByText('{{abmelde_link}}')).not.toBeInTheDocument();
    await user.type(neu.getByLabelText(de.mailings.vorlagen.name), 'Preis');
    await user.type(neu.getByLabelText(de.mailings.felder.inhalt), 'Preis: x');
    await user.click(neu.getByRole('button', { name: de.mailings.vorlagen.anlegen }));
    expect(await neu.findByText(de.fehler.api.platzhalter_unbekannt)).toBeInTheDocument();
    expect(neu.getByTestId('platzhalter-unbekannt')).toHaveTextContent('Nicht erlaubt: {{angebot.preis}}');
    expect(neu.getByText('Erlaubt sind: {{briefanrede}}, {{angebot.nummer}}')).toBeInTheDocument();
  });

  it('[A-07] Bearbeiten per PATCH: Standard und aktiv änderbar (kein Löschen, ausmustern über aktiv)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: vorlagenRouten(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/textvorlagen');
    await user.click(await screen.findByRole('button', { name: 'Angebot bearbeiten' }));
    const form = within(await screen.findByTestId('textvorlage-bearbeiten'));
    await user.click(form.getByLabelText(de.textvorlagen.aktiv));
    await user.click(form.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'PATCH')?.pfad).toBe('/textvorlagen/1'));
    expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toMatchObject({ aktiv: false, ist_standard: true, name: 'Angebot' });
  });

  it('[A-07] [R-01] ohne textvorlagen.verwalten: keine Verwaltungsseite; im Mailing-Reiter nur lesen, kein Anlegen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(OHNE_VERWALTEN), routen: vorlagenRouten([]) });
    appRendern('/verwaltung/textvorlagen');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
  });

  it('[A-07] [K-19] Mailing-Reiter „Vorlagen“ nutzt dieselbe Verwaltung; ohne Recht nur Lesen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(OHNE_VERWALTEN), routen: vorlagenRouten([]) });
    appRendern('/mailings?reiter=vorlagen');
    expect(await screen.findByTestId('textvorlagen-verwaltung')).toBeInTheDocument();
    expect(await screen.findByTestId('textvorlage')).toHaveTextContent('Angebot');
    expect(screen.getAllByTestId('textvorlage')).toHaveLength(1);
    expect(screen.getByText(de.textvorlagen.nurLesen)).toBeInTheDocument();
    expect(screen.queryByTestId('textvorlage-neu')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Angebot bearbeiten' })).not.toBeInTheDocument();
  });
});

describe('a07: Textvorlagen am Handy', () => {
  it('[A-07] [T-01] am Handy (375 px): Liste und Formular bedienbar', async () => {
    bildschirmSetzen('handy');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: vorlagenRouten(protokoll) });
    const user = userEvent.setup();
    appRendern('/verwaltung/textvorlagen');
    expect((await screen.findAllByTestId('textvorlage'))[0]).toHaveTextContent('Angebot');
    const neu = within(screen.getByTestId('textvorlage-neu'));
    await user.type(neu.getByLabelText(de.mailings.vorlagen.name), 'Kurz');
    await user.type(neu.getByLabelText(de.mailings.felder.inhalt), 'Hallo');
    await user.click(neu.getByRole('button', { name: de.mailings.vorlagen.anlegen }));
    await waitFor(() => expect(protokoll.some((a) => a.methode === 'POST')).toBe(true));
  });
});

describe('a07: Textbausteine im Angebot', () => {
  it('[A-07] Einleitung und Schlusstext per Textbaustein einfügen (als Text, nicht verknüpft) und speichern', async () => {
    const protokoll: TestAnfrage[] = [];
    const basis = vorlagenRouten(protokoll);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [testAngebot(5, { einleitung: 'Sehr geehrte Damen und Herren,' })], { eigene: (a) => (a.pfad.startsWith('/textvorlagen') ? basis(a) : undefined) }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.kopf.bearbeiten }));
    const form = within(await screen.findByTestId('kopf-formular'));
    await user.selectOptions(await form.findByLabelText('Textbaustein einfügen in Einleitung'), 'Einleitung Standard');
    await user.selectOptions(form.getByLabelText('Textbaustein einfügen in Schlusstext'), 'Schluss Lieferzeit');
    expect(form.getByLabelText(de.angebote.felder.einleitung)).toHaveValue('Sehr geehrte Damen und Herren,\n\nVielen Dank für Ihre Anfrage.');
    expect(form.getByLabelText(de.angebote.felder.schlusstext)).toHaveValue('Lieferzeit ca. 4 Wochen.');
    expect(protokoll.find((a) => a.pfad === '/textvorlagen')?.parameter.get('aktiv')).toBe('true');
    await user.click(form.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({
      einleitung: 'Sehr geehrte Damen und Herren,\n\nVielen Dank für Ihre Anfrage.',
      schlusstext: 'Lieferzeit ca. 4 Wochen.',
    }));
  });

  it('[A-07] 422 platzhalter_unbekannt beim Speichern der Einleitung verständlich', async () => {
    const protokoll: TestAnfrage[] = [];
    const basis = vorlagenRouten(protokoll);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [testAngebot(5)], {
        eigene: (a) => (a.pfad.startsWith('/textvorlagen') ? basis(a) : a.methode === 'PATCH' ? unbekannt : undefined),
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.kopf.bearbeiten }));
    const form = within(await screen.findByTestId('kopf-formular'));
    await user.type(form.getByLabelText(de.angebote.felder.einleitung), 'Preis {{{{angebot.preis}}');
    await user.click(form.getByRole('button', { name: de.allgemein.speichern }));
    expect(await form.findByTestId('platzhalter-unbekannt')).toHaveTextContent('{{angebot.preis}}');
  });
});

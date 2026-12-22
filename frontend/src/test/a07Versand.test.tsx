// [A-07] Versand-Dialog im Angebot: Vorlage, Vorschau, Empfänger, optional Lexware-PDF, Fehler 409/422, danach
// Status „versendet“ und Mail in der Angebotshistorie (gegen API-Vertrag Block A, gemockt).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { DokumentAusgabe, Textvorlage } from '../api/typen';
import type { Angebot } from '../api/typenAngebot';
import { angebotRouten, ohneEk, testAngebot, testAnsprechpartner } from './angebotdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite } from './projektdaten';

const OHNE_EK = RECHTE_VERKAUF.filter((r) => r !== 'preise.ek_sehen');
const VORLAGEN: Textvorlage[] = [
  { id: 1, art: 'email', name: 'Angebot', betreff: 'Ihr Angebot', inhalt: '…', sprache: 'de', aktiv: true, ist_standard: true },
  { id: 4, art: 'email', name: 'Angebot kurz', betreff: 'Angebot', inhalt: '…', sprache: 'de', aktiv: true, ist_standard: false },
];
const PDF: DokumentAusgabe = {
  id: 41, dateiname: 'AG3459.pdf', mime_typ: 'application/pdf', groesse_bytes: 1000, sha256: 'a'.repeat(64),
  kategorie: { code: 'angebot_pdf', bezeichnung: 'Angebot (PDF aus Lexware)' }, beschreibung: null, firma_id: 12, projekt_id: null,
  reklamation_id: null, angebot_id: 5, hochgeladen_von: null, hochgeladen_am: '2026-12-22T09:00:00Z',
};
const AP = { id: 34, person_id: 1034, name: 'Maria Beispiel', email: 'maria@example.invalid' };
const fehler = (status: number, code: string, details: unknown = null): [number, unknown] => [status, { code, meldung: 'x', details }];

function routen(protokoll: TestAnfrage[], a: Angebot, versenden?: () => [number, unknown]) {
  return angebotRouten(protokoll, [a], {
    eigene: (x) => {
      if (x.pfad === '/textvorlagen' && x.methode === 'GET') return [200, VORLAGEN];
      if (x.pfad === '/firmen/12/ansprechpartner') return [200, [testAnsprechpartner(34, 'Maria Beispiel', 'maria@example.invalid'), testAnsprechpartner(35, 'Paul Muster', null), testAnsprechpartner(36, 'Eva Zweit', 'eva@example.invalid')]];
      if (x.pfad === '/dokumente' && x.methode === 'GET') return [200, seite(x.parameter.get('angebot_id') === '5' ? [PDF] : [])];
      if (x.pfad === '/dokumente' && x.methode === 'POST') return [201, { ...PDF, id: 42, dateiname: 'neu.pdf' }];
      if (x.pfad === '/angebote/5/versand-vorschau') {
        const an = x.parameter.get('an_beschaeftigung_id') === '36' ? 'eva@example.invalid' : 'maria@example.invalid';
        return [200, { an, betreff: 'Ihr Angebot A-2627-005', text: 'Sehr geehrte Frau Beispiel,\nanbei …', html: '<p>x</p>' }];
      }
      if (x.pfad === '/angebote/5/versenden' && x.methode === 'POST') {
        if (versenden) return versenden();
        return [200, { ...a, status: 'versendet', versendet_am: '2026-12-22T12:00:00Z', bearbeitbar: false, mails: [{ id: 70, betreff: 'Ihr Angebot A-2627-005', gesendet_am: '2026-12-22T12:00:00Z', empfaenger: ['maria@example.invalid'] }] }];
      }
      return undefined;
    },
  });
}
const sendungen = (p: TestAnfrage[]) => p.filter((x) => x.pfad === '/angebote/5/versenden');

async function oeffnen(user: ReturnType<typeof userEvent.setup>, knopf = de.angebote.versand.knopf) {
  await user.click(await screen.findByRole('button', { name: knopf }));
  return within(await screen.findByTestId('versand-dialog'));
}

describe('a07: Angebot versenden', () => {
  it('[A-07] Standardvorlage vorgewählt, Vorschau als Text, Empfänger ändern, PDF anhängen, danach versendet und Mail in der Historie', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, testAngebot(5, { ansprechpartner: AP })) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user);
    expect(await dialog.findByLabelText(de.angebote.versand.vorlage)).toHaveValue('1');
    const vorschau = within(dialog.getByTestId('versand-vorschau'));
    expect(await vorschau.findByText('Ihr Angebot A-2627-005')).toBeInTheDocument();
    expect(vorschau.getByText('An: maria@example.invalid')).toBeInTheDocument();
    expect(vorschau.queryByText('x')).not.toBeInTheDocument();
    // Person ohne E-Mail ist nicht wählbar
    expect(within(dialog.getByLabelText(de.angebote.versand.empfaenger)).getByRole('option', { name: /Paul Muster/ })).toBeDisabled();
    await user.selectOptions(dialog.getByLabelText(de.angebote.versand.empfaenger), '36');
    expect(await vorschau.findByText('An: eva@example.invalid')).toBeInTheDocument();
    await user.selectOptions(dialog.getByLabelText(de.angebote.versand.vorlage), 'Angebot kurz');
    await waitFor(() => expect(protokoll.filter((x) => x.pfad === '/angebote/5/versand-vorschau').at(-1)?.parameter.get('textvorlage_id')).toBe('4'));
    await user.click(await dialog.findByLabelText('AG3459.pdf'));
    await user.click(dialog.getByRole('button', { name: de.angebote.versand.senden }));
    await waitFor(() => expect(sendungen(protokoll)).toHaveLength(1));
    expect(sendungen(protokoll)[0]?.body).toEqual({ textvorlage_id: 4, betreff: null, inhalt: null, an_beschaeftigung_id: 36, anhaenge: [41], erneut: false });
    expect(await screen.findByTestId('versand-erfolg')).toBeInTheDocument();
    expect(screen.getAllByText(de.angebote.status.versendet).length).toBeGreaterThan(0);
    const mail = within(screen.getByTestId('angebot-mail'));
    expect(mail.getByText('Ihr Angebot A-2627-005')).toBeInTheDocument();
    expect(mail.getByText(/an maria@example\.invalid/)).toBeInTheDocument();
  });

  it('[A-07] Lexware-PDF im Dialog hochladen: POST /dokumente mit angebot_id und Kategorie angebot_pdf, danach als Anhang gewählt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, testAngebot(5, { ansprechpartner: AP })) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user);
    await dialog.findByText('Ihr Angebot A-2627-005');
    const eingabe = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(eingabe, new File(['%PDF-1.4'], 'neu.pdf', { type: 'application/pdf' }));
    await waitFor(() => expect(protokoll.some((x) => x.pfad === '/dokumente' && x.methode === 'POST')).toBe(true));
    const form = protokoll.find((x) => x.pfad === '/dokumente' && x.methode === 'POST')?.body as FormData;
    expect(form.get('angebot_id')).toBe('5');
    expect(form.get('kategorie')).toBe('angebot_pdf');
    expect(form.get('firma_id')).toBeNull();
    await user.click(dialog.getByRole('button', { name: de.angebote.versand.senden }));
    await waitFor(() => expect((sendungen(protokoll)[0]?.body as { anhaenge: number[] }).anhaenge).toEqual([42]));
  });

  it('[A-07] 503 mailversand_fehlgeschlagen verständlich', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], testAngebot(5, { ansprechpartner: AP }), () => fehler(503, 'mailversand_fehlgeschlagen')) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user);
    await dialog.findByText('Ihr Angebot A-2627-005');
    await user.click(dialog.getByRole('button', { name: de.angebote.versand.senden }));
    expect(await dialog.findByText(de.fehler.api.mailversand_fehlgeschlagen)).toBeInTheDocument();
  });

  it('[A-07] [A-03] 409 mindestmarge_freigabe_noetig verständlich mit Gründen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], testAngebot(5, { ansprechpartner: AP }), () => fehler(409, 'mindestmarge_freigabe_noetig', { gruende: ['marge_zu_niedrig'] })) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user);
    await dialog.findByText('Ihr Angebot A-2627-005');
    await user.click(dialog.getByRole('button', { name: de.angebote.versand.senden }));
    const hinweis = within(await dialog.findByTestId('versand-mindestmarge'));
    expect(hinweis.getByText(de.angebote.gruende.marge_zu_niedrig)).toBeInTheDocument();
  });

  it('[A-07] [R-02] ohne preise.ek_sehen: 409 mindestmarge ohne Gründe, nur Hinweis', async () => {
    apiAttrappe({ angemeldet: testBenutzer(OHNE_EK), routen: routen([], ohneEk(testAngebot(5, { ansprechpartner: AP })), () => fehler(409, 'mindestmarge_freigabe_noetig', null)) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user);
    await dialog.findByText('Ihr Angebot A-2627-005');
    await user.click(dialog.getByRole('button', { name: de.angebote.versand.senden }));
    const hinweis = within(await dialog.findByTestId('versand-mindestmarge'));
    expect(hinweis.getByText(de.angebote.versand.mindestmargeHinweis)).toBeInTheDocument();
    expect(hinweis.queryByRole('list')).not.toBeInTheDocument();
  });

  it('[A-07] ohne Gültigkeitsdatum: Hinweis, keine Vorschau, Versenden gesperrt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, testAngebot(5, { ansprechpartner: AP, gueltig_bis: null })) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user);
    expect(dialog.getByTestId('versand-ohne-gueltigkeit')).toHaveTextContent(de.angebote.versand.ohneGueltigkeit);
    expect(dialog.getByRole('button', { name: de.angebote.versand.senden })).toBeDisabled();
    expect(protokoll.some((x) => x.pfad === '/angebote/5/versand-vorschau')).toBe(false);
  });

  it('[A-07] abgelaufen: Hinweis zum Verlängern, Versenden gesperrt', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], testAngebot(5, { ansprechpartner: AP, gueltig_bis: '2026-12-01', abgelaufen: true })) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user);
    expect(dialog.getByTestId('versand-abgelaufen')).toBeInTheDocument();
    expect(dialog.getByRole('button', { name: de.angebote.versand.senden })).toBeDisabled();
  });

  it('[A-07] 422 empfaenger_fehlt und platzhalter_unbekannt verständlich', async () => {
    let n = 0;
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], testAngebot(5, { ansprechpartner: AP }), () =>
        n++ === 0 ? fehler(422, 'empfaenger_fehlt') : fehler(422, 'platzhalter_unbekannt', { platzhalter: ['angebot.preis'], erlaubt: ['briefanrede'] }),
      ),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user);
    await dialog.findByText('Ihr Angebot A-2627-005');
    await user.click(dialog.getByRole('button', { name: de.angebote.versand.senden }));
    expect(await dialog.findByText(de.fehler.api.empfaenger_fehlt)).toBeInTheDocument();
    await user.click(dialog.getByRole('button', { name: de.angebote.versand.senden }));
    expect(await dialog.findByTestId('platzhalter-unbekannt')).toHaveTextContent('{{angebot.preis}}');
  });

  it('[A-07] schon versendet: erneuter Versand nur ausdrücklich (erneut=true)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, testAngebot(5, { ansprechpartner: AP, status: 'versendet', bearbeitbar: false, versendet_am: '2026-12-20T09:00:00Z' })) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user, de.angebote.versand.knopfErneut);
    const knopf = dialog.getByRole('button', { name: de.angebote.versand.erneutSenden });
    expect(knopf).toBeDisabled();
    await user.click(dialog.getByLabelText(de.angebote.versand.erneutBestaetigen));
    await user.click(knopf);
    await waitFor(() => expect((sendungen(protokoll)[0]?.body as { erneut: boolean }).erneut).toBe(true));
  });

  it('[A-07] [T-01] am Handy (375 px) Dialog im Vollbild und bedienbar', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], testAngebot(5, { ansprechpartner: AP })) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user);
    expect(await dialog.findByText('Ihr Angebot A-2627-005')).toBeInTheDocument();
    expect(dialog.getByRole('button', { name: de.angebote.versand.senden })).toBeEnabled();
  });

  it('[A-07] kein Versand-Knopf bei freigabe_noetig', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], testAngebot(5, { status: 'freigabe_noetig' })) });
    appRendern('/angebote/5');
    await screen.findByRole('button', { name: de.angebote.duplizieren.knopf });
    expect(screen.queryByRole('button', { name: de.angebote.versand.knopf })).not.toBeInTheDocument();
  });

  it('[A-07] ohne Ansprechpartner und ohne gewählten Empfänger: Hinweis „Empfänger wählen“, keine Vorschau-Abfrage, nach Wahl Vorschau', async () => {
    const protokoll: TestAnfrage[] = [];
    const basis = routen(protokoll, testAngebot(5, { ansprechpartner: null }));
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      // Wie das echte Backend: Vorschau ohne Empfänger -> 422 empfaenger_fehlt
      routen: (x) =>
        x.pfad === '/angebote/5/versand-vorschau' && !x.parameter.get('an_beschaeftigung_id') ? (protokoll.push(x), fehler(422, 'empfaenger_fehlt')) : basis(x),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const dialog = await oeffnen(user);
    const vorschau = within(dialog.getByTestId('versand-vorschau'));
    expect(await vorschau.findByText(de.angebote.versand.empfaengerFehltHinweis)).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 50));
    expect(vorschau.queryByText(de.fehler.api.empfaenger_fehlt)).not.toBeInTheDocument();
    expect(protokoll.filter((x) => x.pfad === '/angebote/5/versand-vorschau')).toHaveLength(0);
    await user.selectOptions(dialog.getByLabelText(de.angebote.versand.empfaenger), '36');
    expect(await vorschau.findByText('Ihr Angebot A-2627-005')).toBeInTheDocument();
    expect(vorschau.queryByText(de.angebote.versand.empfaengerFehltHinweis)).not.toBeInTheDocument();
    expect(protokoll.filter((x) => x.pfad === '/angebote/5/versand-vorschau').every((x) => x.parameter.get('an_beschaeftigung_id') === '36')).toBe(true);
  });
});

import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { EmailAusgabe, OutlookStatus, VerlaufAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';

// Synthetische Testdaten
const FIRMA = testFirma(5, 'Muster Licht GmbH');
const seite = (eintraege: unknown[]) => ({ eintraege, gesamt: eintraege.length, seite: 1, pro_seite: 20 });

function verlauf(id: number, extra: Partial<VerlaufAusgabe> = {}): VerlaufAusgabe {
  return {
    id,
    firma: { id: 5, name: FIRMA.name },
    projekt_id: null,
    person: null,
    art: { code: 'besuch', bezeichnung: 'Besuch' },
    zeitpunkt: '2026-12-20T10:00:00+01:00',
    betreff: 'Besuch Halle',
    text: 'War bei Muster Licht. Neue Halle geplant.',
    ki_zusammenfassung: null,
    quelle: 'manuell',
    email_nachricht_id: null,
    anruf_id: null,
    erfasst_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    ...extra,
  };
}

function mail(id: number, extra: Partial<EmailAusgabe> = {}): EmailAusgabe {
  return {
    id,
    internet_message_id: `<m${id}@beispiel.example>`,
    richtung: 'eingehend',
    herkunft: 'outlook_sync',
    absender: 'einkauf@muster.example',
    empfaenger: ['verkauf@ecocan.example'],
    betreff: 'Re: Angebot Hallenbeleuchtung',
    inhalt_text: 'Danke für das Angebot, wir melden uns.',
    gesendet_am: '2026-12-19T08:30:00Z',
    postfach_benutzer_id: 1,
    firmen: [{ id: 5, name: FIRMA.name }],
    verlauf_ids: [3],
    ...extra,
  };
}

const OUTLOOK: OutlookStatus = { adapter: 'test', verbunden: false, konto: null, verbunden_am: null, delta: null, ablage: 'nur_crm' };

function routen(protokoll: TestAnfrage[], extra: (a: TestAnfrage) => [number, unknown] | undefined = () => undefined) {
  let outlook = { ...OUTLOOK };
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const sonder = extra(a);
    if (sonder) return sonder;
    if (a.pfad === '/firmen/5') return [200, FIRMA];
    if (a.pfad === '/firmen/5/ansprechpartner') return [200, []];
    if (a.pfad === '/firmen/5/verlauf')
      return [200, seite([verlauf(1), verlauf(3, { art: { code: 'email', bezeichnung: 'E-Mail' }, quelle: 'outlook', text: null, betreff: 'Re: Angebot Hallenbeleuchtung', email_nachricht_id: 21 })])];
    if (a.pfad === '/emails') return [200, seite([mail(21), mail(22, { richtung: 'ausgehend', herkunft: 'crm', absender: 'verkauf@ecocan.example', empfaenger: ['einkauf@muster.example'], betreff: 'Angebot Hallenbeleuchtung' })])];
    if (a.pfad === '/emails/21') return [200, mail(21)];
    if (a.pfad === '/integrationen/outlook') return [200, outlook];
    if (a.pfad === '/integrationen/outlook/verbinden' && a.methode === 'POST') {
      outlook = { ...outlook, verbunden: true, konto: 'test@example.invalid', verbunden_am: '2026-12-21T09:00:00Z' };
      return [201, outlook];
    }
    if (a.pfad === '/integrationen/outlook/abgleichen') return [200, { neu: 2, doppelt: 1, nicht_zugeordnet: 0, nicht_aus_crm: 4, verlaufseintraege: 2 }];
    return undefined;
  };
}

describe('k15: KI-Zusammenfassung im Verlauf', () => {
  it('k15: „Zusammenfassen“ sendet POST /verlauf/{id}/zusammenfassen und zeigt das Ergebnis samt Datenschutz-Hinweis', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, (a) =>
        a.pfad === '/verlauf/1/zusammenfassen'
          ? [200, { ...verlauf(1, { ki_zusammenfassung: '• Besuch bei Muster Licht\n• Neue Halle geplant' }), entfernt: [{ kategorie: 'gesundheit', hinweis: 'Angabe zur Gesundheit', anzahl: 1 }] }]
          : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=verlauf');
    const eintraege = await screen.findAllByTestId('verlauf-eintrag');
    const erster = within(eintraege[0] as HTMLElement);
    expect(erster.queryByTestId('ki-zusammenfassung')).not.toBeInTheDocument();
    await user.click(erster.getByRole('button', { name: de.verlauf.zusammenfassen }));
    expect(await erster.findByTestId('ki-zusammenfassung')).toHaveTextContent('Neue Halle geplant');
    expect(protokoll.some((a) => a.pfad === '/verlauf/1/zusammenfassen' && a.methode === 'POST')).toBe(true);
    expect(erster.getByTestId('verlauf-entfernt')).toHaveTextContent(de.sprachnotiz.kategorie.gesundheit);
    expect(erster.getByRole('button', { name: de.verlauf.neuZusammenfassen })).toBeInTheDocument();
  });

  it('k15: 503 ki_nicht_konfiguriert wird am Eintrag verständlich gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], (a) =>
        a.pfad === '/verlauf/1/zusammenfassen' ? [503, { code: 'ki_nicht_konfiguriert', meldung: 'x', details: { adapter: 'ollama' } }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=verlauf');
    const erster = within((await screen.findAllByTestId('verlauf-eintrag'))[0] as HTMLElement);
    await user.click(erster.getByRole('button', { name: de.verlauf.zusammenfassen }));
    expect(await erster.findByRole('alert')).toHaveTextContent(de.fehler.api.ki_nicht_konfiguriert);
  });

  it('k15: ohne firma.bearbeiten kein „Zusammenfassen“, vorhandene Zusammenfassung wird gezeigt', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(['firma.lesen_alle']),
      routen: routen([], (a) =>
        a.pfad === '/firmen/5/verlauf' ? [200, seite([verlauf(1, { ki_zusammenfassung: '• Kurzfassung' })])] : undefined,
      ),
    });
    appRendern('/firmen/5?abschnitt=verlauf');
    expect(await screen.findByTestId('ki-zusammenfassung')).toHaveTextContent('Kurzfassung');
    expect(screen.queryByRole('button', { name: de.verlauf.zusammenfassen })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.verlauf.neuZusammenfassen })).not.toBeInTheDocument();
  });
});

describe('k14: E-Mails aus Outlook', () => {
  it('k14: Tab „E-Mails“ listet gesendete und empfangene Mails der Firma, Detail zeigt den Text', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    await user.click(await screen.findByRole('tab', { name: de.firmaDetail.abschnitte.emails }));
    const mails = await screen.findAllByTestId('email');
    expect(mails).toHaveLength(2);
    expect(within(mails[0] as HTMLElement).getByText(de.emails.eingehend)).toBeInTheDocument();
    expect(within(mails[1] as HTMLElement).getByText(de.emails.ausgehend)).toBeInTheDocument();
    expect(protokoll.find((a) => a.pfad === '/emails')?.parameter.get('firma_id')).toBe('5');
    expect(await screen.findByTestId('ablage-hinweis')).toHaveTextContent(de.emails.ablage.nur_crm);

    await user.click(mails[0] as HTMLElement);
    const detail = within(await screen.findByTestId('email-detail'));
    expect(detail.getByText('Danke für das Angebot, wir melden uns.')).toBeInTheDocument();
    expect(detail.getByText('Von einkauf@muster.example')).toBeInTheDocument();

    await user.click(screen.getByRole('radio', { name: de.emails.ausgehend }));
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/emails').at(-1)?.parameter.get('richtung')).toBe('ausgehend'));
  });

  it('k14: Mail im Verlauf öffnet den Mailtext (GET /emails/{id})', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=verlauf');
    const mailEintrag = within((await screen.findAllByTestId('verlauf-eintrag'))[1] as HTMLElement);
    await user.click(mailEintrag.getByRole('button', { name: de.emails.anzeigen }));
    expect(await screen.findByTestId('email-detail')).toHaveTextContent('Danke für das Angebot');
    expect(protokoll.some((a) => a.pfad === '/emails/21')).toBe(true);
  });

  it('k14: Outlook verbinden und jetzt abgleichen (eigenes Postfach), Testmodus gekennzeichnet', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=emails');
    const postfach = within(await screen.findByTestId('outlook-postfach'));
    expect(await postfach.findByTestId('testmodus-hinweis')).toBeInTheDocument();
    await user.click(await postfach.findByRole('button', { name: de.emails.postfach.verbinden }));
    await user.click(await postfach.findByRole('button', { name: de.emails.postfach.abgleichen }));
    expect(await postfach.findByRole('status')).toHaveTextContent('2 neu');
    expect(protokoll.filter((a) => a.methode === 'POST').map((a) => a.pfad)).toEqual([
      '/integrationen/outlook/verbinden',
      '/integrationen/outlook/abgleichen',
    ]);
    // nach dem Abgleich wird die Liste neu geladen
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/emails').length).toBeGreaterThanOrEqual(2));
  });

  it('k14: 503 m365_nicht_konfiguriert beim Verbinden wird verständlich gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], (a) =>
        a.pfad === '/integrationen/outlook/verbinden' ? [503, { code: 'm365_nicht_konfiguriert', meldung: 'x', details: { adapter: 'graph' } }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=emails');
    const postfach = within(await screen.findByTestId('outlook-postfach'));
    await user.click(await postfach.findByRole('button', { name: de.emails.postfach.verbinden }));
    expect(await postfach.findByRole('alert')).toHaveTextContent(de.fehler.api.m365_nicht_konfiguriert);
  });

  it('k14 k18 t03: Band „Testmodus“ nennt die Adapter im Testmodus laut GET /system/adapter', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], (a) =>
        a.pfad === '/system/adapter'
          ? [200, { adapter: [
              { dienst: 'm365', bezeichnung: 'Outlook / Microsoft 365 (E-Mail, Kalender)', adapter: 'test', testmodus: true, bereit: true, kennungen: 'K-14, P-15' },
              { dienst: 'geo', bezeichnung: 'Geokodierung', adapter: 'test', testmodus: true, bereit: true, kennungen: 'K-18' },
              { dienst: 'routing', bezeichnung: 'Routenplanung', adapter: 'osrm', testmodus: false, bereit: true, kennungen: 'K-18' },
            ] }]
          : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    const band = await screen.findByTestId('testmodus-band');
    await user.click(within(band).getByRole('button', { name: de.testmodus.welche }));
    const liste = within(band).getByTestId('testmodus-liste');
    expect(liste).toHaveTextContent(de.testmodus.dienst.m365);
    expect(liste).toHaveTextContent(de.testmodus.dienst.geo);
    expect(liste).not.toHaveTextContent(de.testmodus.dienst.routing);
  });
});

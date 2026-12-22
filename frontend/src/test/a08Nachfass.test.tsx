// [A-08] Angebot-Editor: Nachfass-Status (Stufe, nächster Termin, warum kein weiterer), stoppen/fortsetzen,
// Öffnungen „geöffnet (ungefähr)“ je Mail und gesamt, Annahme (wann, wer, Bemerkung), Link zur Annahmeseite.
// Gegen API-Vertrag Block A („Angebot“, „Versand, Vorlagen, Nachfass“), gemockt.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Angebot } from '../api/typenAngebot';
import { benachrichtigungZiel } from '../layout/Benachrichtigungen';
import { angebotRouten, testAngebot } from './angebotdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const LINK = 'https://crm.example.invalid/annahme/6f1c2a9e-1111-4222-8333-944455556666';
const MAIL = { id: 70, betreff: 'Ihr Angebot A-2627-005', gesendet_am: '2026-12-15T09:00:00Z', empfaenger: ['maria@example.invalid'] };

function versendet(extra: Partial<Angebot> = {}): Angebot {
  return testAngebot(5, {
    status: 'versendet',
    bearbeitbar: false,
    versendet_am: '2026-12-15T09:00:00Z',
    nachfass: { stufe: 1, naechstes_am: '2026-12-29', stufen_gesamt: 2 },
    annahme: { link: LINK, angenommen_am: null, angenommen_name: null, bemerkung: null },
    oeffnung: { erste_oeffnung_am: '2026-12-15T10:30:00Z', oeffnungen: 3 },
    mails: [
      { ...MAIL, erste_oeffnung_am: '2026-12-15T10:30:00Z', oeffnungen: 3 },
      { id: 71, betreff: 'Erinnerung: Ihr Angebot', gesendet_am: '2026-12-22T07:00:00Z', empfaenger: ['maria@example.invalid'], erste_oeffnung_am: null, oeffnungen: 0 },
    ],
    ...extra,
  });
}

async function bereich() {
  return within(await screen.findByTestId('angebot-nachfass'));
}

describe('a08: Nachfass, Öffnung und Annahme im Angebot-Editor', () => {
  it('[A-08] versendet: Stufe und nächster Termin, Öffnungen gesamt und je Mail „geöffnet (ungefähr)“, Link zur Annahmeseite', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], [versendet()]) });
    appRendern('/angebote/5');
    const b = await bereich();
    expect(b.getByTestId('nachfass-zustand')).toHaveTextContent('1 von 2 Erinnerungen gesendet, nächste am 29.12.2026');
    expect(b.getByTestId('angebot-oeffnung')).toHaveTextContent('geöffnet (ungefähr): 3-mal');
    expect(b.getByTestId('annahme-link')).toHaveValue(LINK);
    expect(b.getByRole('button', { name: de.angebote.annahme.kopieren })).toBeInTheDocument();
    const mails = screen.getAllByTestId('mail-oeffnung');
    expect(mails[0]).toHaveTextContent('geöffnet (ungefähr): 3-mal');
    expect(mails[1]).toHaveTextContent(de.angebote.oeffnung.nichtGeoeffnet);
  });

  it('[A-08] Nachfass stoppen: POST nachfass-stoppen, danach „kein weiterer Nachfass“ und fortsetzbar', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const a = versendet();
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [a], {
        eigene: (x) => {
          if (x.pfad === '/angebote/5/nachfass-stoppen' && x.methode === 'POST') return [200, { ...a, nachfass: { stufe: 1, naechstes_am: null, stufen_gesamt: 2 }, geaendert_am: '2026-12-22T13:00:00Z' }];
          if (x.pfad === '/angebote/5/nachfass-fortsetzen' && x.methode === 'POST') return [200, { ...a, nachfass: { stufe: 1, naechstes_am: '2027-01-05', stufen_gesamt: 2 }, geaendert_am: '2026-12-22T14:00:00Z' }];
          return undefined;
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const b = await bereich();
    await user.click(b.getByRole('button', { name: de.angebote.nachfass.stoppen }));
    await waitFor(() => expect(protokoll.some((x) => x.pfad === '/angebote/5/nachfass-stoppen')).toBe(true));
    expect(await b.findByText(/Kein weiterer Nachfass geplant/)).toBeInTheDocument();
    await user.click(b.getByRole('button', { name: de.angebote.nachfass.fortsetzen }));
    expect(await b.findByText(/nächste am 05\.01\.2027/)).toBeInTheDocument();
  });

  it('[A-08] fortsetzen nach der letzten Stufe: 409 nachfass_ende verständlich', async () => {
    bildschirmSetzen('pc');
    const a = versendet({ nachfass: { stufe: 1, naechstes_am: null, stufen_gesamt: 2 } });
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten([], [a], {
        eigene: (x) => (x.pfad === '/angebote/5/nachfass-fortsetzen' ? [409, { code: 'nachfass_ende', meldung: 'x', details: null }] : undefined),
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const b = await bereich();
    await user.click(b.getByRole('button', { name: de.angebote.nachfass.fortsetzen }));
    expect(await b.findByText(de.fehler.api.nachfass_ende)).toBeInTheDocument();
  });

  it.each([
    ['alle Stufen gesendet', { nachfass: { stufe: 2, naechstes_am: null, stufen_gesamt: 2 } }, de.angebote.nachfass.gestoppt.alleStufen.replace('{{gesamt}}', '2')],
    ['abgelaufen', { abgelaufen: true, nachfass: { stufe: 1, naechstes_am: null, stufen_gesamt: 2 } }, de.angebote.nachfass.gestoppt.abgelaufen],
    ['abgelehnt', { status: 'abgelehnt' as const, nachfass: { stufe: 1, naechstes_am: null, stufen_gesamt: 2 } }, de.angebote.nachfass.gestoppt.abgelehnt],
  ])('[A-08] gestoppt weil %s: Grund verständlich, kein Stoppen/Fortsetzen', async (_n, extra, text) => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], [versendet(extra as Partial<Angebot>)]) });
    appRendern('/angebote/5');
    const b = await bereich();
    expect(b.getByTestId('nachfass-zustand')).toHaveTextContent(text);
    expect(b.queryByRole('button', { name: de.angebote.nachfass.stoppen })).not.toBeInTheDocument();
    expect(b.queryByRole('button', { name: de.angebote.nachfass.fortsetzen })).not.toBeInTheDocument();
  });

  it('[A-08] angenommen: Zeitpunkt, Name und Bemerkung des Kunden; Nachfass gestoppt', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten([], [
        versendet({
          status: 'angenommen',
          nachfass: { stufe: 1, naechstes_am: null, stufen_gesamt: 2 },
          annahme: { link: LINK, angenommen_am: '2026-12-23T10:15:00Z', angenommen_name: 'Maria Beispiel', bemerkung: 'bitte inkl. Option 2' },
        }),
      ]),
    });
    appRendern('/angebote/5');
    const b = await bereich();
    expect(b.getByTestId('angebot-annahme')).toHaveTextContent('Maria Beispiel');
    expect(b.getByTestId('annahme-bemerkung')).toHaveTextContent('bitte inkl. Option 2');
    expect(b.getByTestId('nachfass-zustand')).toHaveTextContent(de.angebote.nachfass.gestoppt.angenommen);
  });

  it('[A-08] Entwurf ohne Versand: kein Nachfass-Bereich, kein Link', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], [testAngebot(5, { annahme: { link: null, angenommen_am: null, angenommen_name: null, bemerkung: null } })]) });
    appRendern('/angebote/5');
    expect(await screen.findByText(de.angebote.pos.titel)).toBeInTheDocument();
    expect(screen.queryByTestId('angebot-nachfass')).not.toBeInTheDocument();
  });

  it('[A-08] ohne angebot.bearbeiten: Status sichtbar, aber kein Stoppen', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: angebotRouten([], [versendet()]) });
    appRendern('/angebote/5');
    const b = await bereich();
    expect(b.getByTestId('nachfass-zustand')).toBeInTheDocument();
    expect(b.queryByRole('button', { name: de.angebote.nachfass.stoppen })).not.toBeInTheDocument();
  });

  it('[A-08] [T-01] am Handy: Link-Feld und Kopieren-Knopf bedienbar', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], [versendet()]) });
    appRendern('/angebote/5');
    const b = await bereich();
    expect(b.getByTestId('annahme-link')).toHaveValue(LINK);
    expect(b.getByRole('button', { name: de.angebote.annahme.kopieren })).toBeInTheDocument();
    expect(b.getByRole('button', { name: de.angebote.nachfass.stoppen })).toBeInTheDocument();
  });
});

describe('a08: Benachrichtigungen zum Angebot', () => {
  it.each(['angebot_angenommen', 'angebot_geoeffnet', 'angebot_abgelaufen', 'angebot_nachfass_ende', 'angebot_nachfass_fehler'])(
    '[A-08] %s führt zum Angebot',
    (art) => {
      const b = { id: 1, art, titel: 'x', text: null, bezug_tabelle: 'angebot', bezug_id: 5, gelesen_am: null, erstellt_am: '2026-12-22T08:00:00Z' };
      expect(benachrichtigungZiel(b as never, false)).toBe('/angebote/5');
    },
  );
});

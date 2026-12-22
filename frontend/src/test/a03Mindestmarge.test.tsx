import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { angebotRouten, testAngebot, testMindestmargeFreigabe } from './angebotdaten';
import { seite } from './projektdaten';

const UNTER = {
  vk_netto: 1548,
  vk_optional: 0,
  anzahl_pflicht: 2,
  anzahl_ohne_ek: 1,
  ek_netto: 1300,
  marge_eur: 248,
  marge_pct: 16,
  min_marge_pct_optional: null,
  mindestmarge_pct: 20,
  unter_mindestmarge: true,
  gruende: ['marge_zu_niedrig', 'ek_fehlt'],
};

describe('a03: Mindestmarge und Freigabe im Angebot', () => {
  it('a03: Marge, Mindestmarge und Hinweis „unter Mindestmarge“ mit Gründen; Freigabe anfordern mit Kommentar', async () => {
    const protokoll: TestAnfrage[] = [];
    let angefordert = false;
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [], {
        eigene: (a) => {
          if (a.pfad === '/angebote/5' && a.methode === 'GET') {
            return [200, testAngebot(5, angefordert
              ? { status: 'freigabe_noetig', kalkulation: UNTER, freigabe: { id: 40, status: 'offen', entschieden_von: null, entschieden_am: null, kommentar: null, gilt_fuer_aktuellen_stand: true } }
              : { kalkulation: UNTER })];
          }
          if (a.pfad === '/angebote/5/freigabe-anfordern') {
            angefordert = true;
            return [201, testMindestmargeFreigabe(40)];
          }
          return undefined;
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const kalk = within(await screen.findByTestId('kalkulation'));
    expect(kalk.getByTestId('marge')).toHaveTextContent('16 %');
    expect(kalk.getByTestId('ek-netto')).toHaveTextContent('1.300,00');
    const hinweis = kalk.getByTestId('unter-mindestmarge');
    expect(hinweis).toHaveTextContent(de.angebote.kalkulation.unterMindestmarge);
    expect(hinweis).toHaveTextContent(de.angebote.gruende.marge_zu_niedrig);
    expect(hinweis).toHaveTextContent(de.angebote.gruende.ek_fehlt);
    await user.click(kalk.getByRole('button', { name: de.angebote.freigabe.anfordern }));
    await user.type(await screen.findByLabelText(de.angebote.freigabe.kommentar), 'Großkunde, Folgeauftrag');
    await user.click(screen.getByRole('button', { name: de.angebote.freigabe.anfordernSenden }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/angebote/5/freigabe-anfordern')).toBe(true));
    expect(protokoll.find((a) => a.pfad === '/angebote/5/freigabe-anfordern')?.body).toEqual({ kommentar: 'Großkunde, Folgeauftrag' });
    expect(await screen.findByText(de.angebote.freigabe.angefordert)).toBeInTheDocument();
    expect(screen.getByTestId('freigabe-stand')).toHaveTextContent(de.angebote.freigabe.offen);
    expect(screen.getByText(de.angebote.status.freigabe_noetig)).toBeInTheDocument();
  });

  it('a03: Marge erreicht – kein Knopf „Freigabe anfordern“ (mit EK-Recht)', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], [testAngebot(5)]) });
    appRendern('/angebote/5');
    expect(await screen.findByTestId('mindestmarge-erreicht')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.angebote.freigabe.anfordern })).not.toBeInTheDocument();
  });

  it('a03: Hinweis, dass Änderungen die Freigabe aufheben; „Freigabe vom … gilt nicht mehr“ bei geändertem Stand', async () => {
    const a = testAngebot(5, {
      status: 'freigegeben',
      freigabe: {
        id: 40,
        status: 'freigegeben',
        entschieden_von: { id: 2, kuerzel: 'GF', name: 'Gerda Führung' },
        entschieden_am: '2026-12-20T10:00:00Z',
        kommentar: null,
        gilt_fuer_aktuellen_stand: true,
      },
    });
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [a], {
        eigene: (x) =>
          x.methode === 'PUT'
            ? [200, { ...a, status: 'entwurf', geaendert_am: '2026-12-22T14:00:00Z', freigabe: { ...a.freigabe, gilt_fuer_aktuellen_stand: false } }]
            : undefined,
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    expect(await screen.findByTestId('freigabe-stand')).toHaveTextContent('Freigegeben von Gerda Führung');
    expect(screen.getByTestId('hinweis-freigabe-aufheben')).toHaveTextContent(de.angebote.freigabe.aenderungHebtAuf);
    await user.clear(screen.getByLabelText('Menge Position 1'));
    await user.type(screen.getByLabelText('Menge Position 1'), '10');
    await user.click(screen.getByRole('button', { name: de.angebote.pos.speichern }));
    await waitFor(() => expect(screen.getByTestId('freigabe-stand')).toHaveTextContent('gilt nicht mehr (Angebot geändert)'));
    expect(screen.getByText(de.angebote.status.entwurf)).toBeInTheDocument();
  });
});

describe('a03: Freigaben-Liste (Typ mindestmarge)', () => {
  it('a03: GF sieht das Angebot mit Marge, Mindestmarge und Gründen und gibt frei', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: (a) => {
        protokoll.push(a);
        if (a.pfad === '/freigaben' && a.methode === 'GET') return [200, seite([testMindestmargeFreigabe(40)])];
        if (a.pfad === '/freigaben/40/entscheiden') return [200, testMindestmargeFreigabe(40, { status: 'freigegeben' })];
        return undefined;
      },
    });
    const user = userEvent.setup();
    appRendern('/freigaben?typ=mindestmarge');
    const karte = within(await screen.findByTestId('freigabe'));
    expect(karte.getByRole('link', { name: 'Angebot A-2627-005' })).toHaveAttribute('href', '/angebote/5');
    expect(karte.getByRole('link', { name: 'Muster Licht GmbH' })).toBeInTheDocument();
    expect(karte.getByText('16 %')).toBeInTheDocument();
    expect(karte.getByText('20 %')).toBeInTheDocument();
    expect(karte.getByText(de.angebote.gruende.marge_zu_niedrig)).toBeInTheDocument();
    expect(protokoll.find((a) => a.pfad === '/freigaben')?.parameter.get('typ')).toBe('mindestmarge');
    await user.type(karte.getByLabelText(de.freigaben.kommentar), 'ok wegen Folgeauftrag');
    await user.click(karte.getByRole('button', { name: de.freigaben.freigeben }));
    expect(await screen.findByText('Angebot A-2627-005 ist freigegeben.')).toBeInTheDocument();
    expect(protokoll.find((a) => a.pfad === '/freigaben/40/entscheiden')?.body).toEqual({ entscheidung: 'freigeben', kommentar: 'ok wegen Folgeauftrag' });
  });

  it('a03: 409 freigabe_veraltet – das Angebot wurde geändert, die Freigabe gilt nicht mehr', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_GF),
      routen: (a) => {
        if (a.pfad === '/freigaben' && a.methode === 'GET') return [200, seite([testMindestmargeFreigabe(40)])];
        if (a.pfad === '/freigaben/40/entscheiden') return [409, { code: 'freigabe_veraltet', meldung: 'x', details: null }];
        return undefined;
      },
    });
    const user = userEvent.setup();
    appRendern('/freigaben?typ=mindestmarge');
    const karte = within(await screen.findByTestId('freigabe'));
    await user.click(karte.getByRole('button', { name: de.freigaben.freigeben }));
    expect(await karte.findAllByText(de.fehler.api.freigabe_veraltet)).not.toHaveLength(0);
    expect(karte.queryByRole('button', { name: de.freigaben.freigeben })).not.toBeInTheDocument();
  });
});

describe('a03: Kasten „Unter der Mindestmarge“ nach der Freigabe', () => {
  const freigabe = (gilt: boolean) => ({
    id: 40,
    status: 'freigegeben',
    entschieden_von: { id: 2, kuerzel: 'GF', name: 'Gerda Führung' },
    entschieden_am: '2026-12-20T10:00:00Z',
    kommentar: null,
    gilt_fuer_aktuellen_stand: gilt,
  });

  it.each([
    ['freigegeben', {}],
    ['versendet', { bearbeitbar: false, versendet_am: '2026-12-21T09:00:00Z' }],
  ])('[A-03] Status %s, Freigabe gilt für den aktuellen Stand: Marge unter Mindestmarge, aber von der GF freigegeben', async (status, extra) => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten([], [testAngebot(5, { status, kalkulation: UNTER, freigabe: freigabe(true), ...extra } as Parameters<typeof testAngebot>[1])]),
    });
    appRendern('/angebote/5');
    const hinweis = await screen.findByTestId('unter-mindestmarge');
    expect(hinweis).toHaveTextContent(de.angebote.kalkulation.unterMindestmarge);
    expect(hinweis).toHaveTextContent(de.angebote.kalkulation.unterMindestmargeFreigegeben);
    expect(hinweis).not.toHaveTextContent(de.angebote.kalkulation.unterMindestmargeHinweis);
    expect(screen.getByTestId('freigabe-stand')).toHaveTextContent('Freigegeben von Gerda Führung');
  });

  it('[A-03] Freigabe gilt nicht mehr (Angebot geändert): weiter der Hinweis, dass eine Freigabe nötig ist', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten([], [testAngebot(5, { status: 'entwurf', kalkulation: UNTER, freigabe: freigabe(false) } as Parameters<typeof testAngebot>[1])]),
    });
    appRendern('/angebote/5');
    const hinweis = await screen.findByTestId('unter-mindestmarge');
    expect(hinweis).toHaveTextContent(de.angebote.kalkulation.unterMindestmargeHinweis);
    expect(hinweis).not.toHaveTextContent(de.angebote.kalkulation.unterMindestmargeFreigegeben);
    expect(screen.getByTestId('freigabe-stand')).toHaveTextContent('gilt nicht mehr');
  });
});

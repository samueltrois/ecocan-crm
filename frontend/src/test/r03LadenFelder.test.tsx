// [R-03] [T-06] Solange GET /felddefinitionen unterwegs ist: neutraler Ladezustand, kein Feldcode. Gemockte API.
import { screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { FeldDefinition } from '../api/verwaltung';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestRoute } from './hilfen';
import { testFirma } from './testdaten';

const def = (id: number, code: string, bezeichnung: string, aktiv = true): FeldDefinition => ({
  id, objekt: 'firma', code, bezeichnung, uebersetzungen: {}, datentyp: 'text', auswahlliste: null, pflicht: false, aktiv, sortierung: id * 10,
});
const DEFS = [def(1, 'hallen_code', 'Anzahl Hallen'), def(2, 'alt_code', 'Alte Kennung', false)];
const MIT_WERTEN = { zusatzfelder: { hallen_code: '3' }, zusatzfelder_inaktiv: { alt_code: 'X-17' }, zusatzfelder_fehlend: ['hallen_code'] };

/** Hält /felddefinitionen zurück, bis `freigeben` gerufen wird. */
function mitZurueckgehaltenenFeldern(rechte: string[], routen: TestRoute): () => void {
  const attrappe = apiAttrappe({ angemeldet: testBenutzer(rechte), routen: (a) => (a.pfad === '/felddefinitionen' ? [200, DEFS] : routen(a)) });
  let freigeben: () => void = () => undefined;
  const tor = new Promise<void>((r) => {
    freigeben = r;
  });
  vi.stubGlobal('fetch', async (eingabe: RequestInfo | URL, init?: RequestInit) => {
    if (String(eingabe).includes('/felddefinitionen')) await tor;
    return attrappe(eingabe, init);
  });
  return () => freigeben();
}

const firma = (extra: Parameters<typeof testFirma>[2]): TestRoute => (a) =>
  a.pfad === '/firmen/5' ? [200, testFirma(5, 'Muster Licht GmbH', extra)] : a.pfad === '/firmen/5/ansprechpartner' ? [200, []] : undefined;

describe('r03: Ladezustand der eigenen Felder', () => {
  it('[R-03] Anzeige: „Wird geladen …“ statt Feldcode, danach die Bezeichnungen', async () => {
    const freigeben = mitZurueckgehaltenenFeldern(RECHTE_VERKAUF, firma(MIT_WERTEN));
    appRendern('/firmen/5');
    expect(await screen.findByTestId('zusatzfelder-laden')).toHaveTextContent(de.allgemein.laden);
    expect(screen.queryByTestId('zusatzfelder-anzeige')).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/hallen_code|alt_code/);
    freigeben();
    const anzeige = await screen.findByTestId('zusatzfelder-anzeige');
    expect(within(anzeige).getByTestId('zusatzfelder-fehlend')).toHaveTextContent('Pflichtangabe fehlt: Anzahl Hallen');
    expect(within(anzeige).getByTestId('zusatzwert-inaktiv-alt_code')).toHaveTextContent('Alte Kennung: X-17');
    expect(screen.queryByTestId('zusatzfelder-laden')).not.toBeInTheDocument();
  });

  it('[R-03] ohne gespeicherte Werte blitzt kein Ladetext auf', async () => {
    mitZurueckgehaltenenFeldern(RECHTE_VERKAUF, firma({ zusatzfelder: {}, zusatzfelder_inaktiv: {}, zusatzfelder_fehlend: [] }));
    appRendern('/firmen/5');
    await screen.findByRole('button', { name: de.firmaDetail.stammdatenBearbeiten });
    expect(screen.queryByTestId('zusatzfelder-laden')).not.toBeInTheDocument();
  });

  it('[R-03] [T-06] Änderungsprotokoll: Ladezustand statt Feldcode, danach die Bezeichnung', async () => {
    const eintrag = {
      id: 1, zeitpunkt: '2026-12-22T08:00:00Z', benutzer: null, kanal: 'web', aktion: 'UPDATE', tabelle: 'firma', datensatz_id: 5,
      alt: { zusatzfelder: { hallen_code: '2' } }, neu: { zusatzfelder: { hallen_code: '3' } }, geaenderte_felder: ['zusatzfelder'],
    };
    const freigeben = mitZurueckgehaltenenFeldern([...RECHTE_VERKAUF, 'protokoll.lesen'], (a) =>
      a.pfad === '/protokoll' ? [200, { eintraege: [eintrag], gesamt: 1, seite: 1, pro_seite: 50 }] : undefined,
    );
    appRendern('/verwaltung/protokoll');
    const zeile = await screen.findByTestId('protokoll-aenderung');
    expect(zeile).toHaveTextContent(de.allgemein.laden);
    expect(zeile).not.toHaveTextContent('hallen_code');
    freigeben();
    await waitFor(() => expect(screen.getByTestId('protokoll-aenderung')).toHaveTextContent('Anzahl Hallen'));
  });
});

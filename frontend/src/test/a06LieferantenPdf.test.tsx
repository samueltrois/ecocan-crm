// [A-06] Lieferanten-PDF im Angebot-Editor (gegen API-Vertrag Block A „KI aus Lieferanten-PDF“, gemockt):
// nur mit angebot.bearbeiten UND preise.ek_sehen und bei bearbeitbarem Angebot; Hinweis „ein Mensch gibt frei“,
// Datenschutz-Hinweis, 503 bei gesperrtem externem KI-Dienst, 409 pdf_vorhanden. [T-01] Handy.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { FreigabeAusgabe } from '../api/typen';
import { angebotRouten, testAngebot } from './angebotdaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite } from './projektdaten';
import { testKiFreigabe } from './kidaten';

const OHNE_EK = RECHTE_VERKAUF.filter((r) => r !== 'preise.ek_sehen');
const pdf = () => new File(['%PDF-1.4 Beispiel'], 'lieferant.pdf', { type: 'application/pdf' });
const ADAPTER = { adapter: [{ dienst: 'ki', bezeichnung: 'KI', adapter: 'test', testmodus: true, bereit: true, kennungen: 'A-06' }] };

function routen(protokoll: TestAnfrage[], o: { hochladen?: () => [number, unknown]; offene?: FreigabeAusgabe[] } = {}) {
  return angebotRouten(protokoll, [testAngebot(5)], {
    eigene: (x) => {
      if (x.pfad === '/system/adapter') return [200, ADAPTER];
      if (x.pfad === '/freigaben' && x.methode === 'GET') return [200, seite(o.offene ?? [])];
      if (x.pfad === '/angebote/5/lieferanten-pdf' && x.methode === 'POST') return o.hochladen?.() ?? [201, testKiFreigabe(90)];
      return undefined;
    },
  });
}

async function hochladen(user: ReturnType<typeof userEvent.setup>) {
  const element = await screen.findByTestId('lieferanten-pdf');
  const bereich = within(element);
  await user.upload(element.querySelector('input[type="file"]') as HTMLInputElement, pdf());
  await user.click(bereich.getByRole('button', { name: de.angebote.ki.auslesen }));
  return bereich;
}

describe('a06: Lieferanten-PDF im Angebot-Editor', () => {
  it('[A-06] Hochladen als multipart `datei`, danach Ergebnis mit Hinweis „ein Mensch gibt frei“ und Link zur Freigabe', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const bereich = within(await screen.findByTestId('lieferanten-pdf'));
    expect(bereich.getByTestId('ki-datenschutz')).toHaveTextContent(/Datenschutz/);
    expect(await bereich.findByTestId('testmodus-hinweis')).toBeInTheDocument();
    await hochladen(user);
    await waitFor(() => expect(protokoll.some((x) => x.pfad === '/angebote/5/lieferanten-pdf')).toBe(true));
    const body = protokoll.find((x) => x.pfad === '/angebote/5/lieferanten-pdf')?.body;
    expect(body).toBeInstanceOf(FormData);
    expect((body as FormData).get('datei')).toBeInstanceOf(File);
    const ergebnis = within(await bereich.findByTestId('ki-ergebnis'));
    expect(ergebnis.getByText('2 Positionen erkannt.')).toBeInTheDocument();
    expect(ergebnis.getByText(de.angebote.ki.menschGibtFrei)).toBeInTheDocument();
    expect(ergebnis.getByText('Seite 3 nicht lesbar')).toBeInTheDocument();
    expect(ergebnis.getByRole('link', { name: de.angebote.ki.zurFreigabe })).toHaveAttribute('href', '/freigaben?typ=ki_angebot&id=90');
  });

  it('[A-06] ohne Datei: Hinweis, kein Aufruf', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const bereich = within(await screen.findByTestId('lieferanten-pdf'));
    await user.click(bereich.getByRole('button', { name: de.angebote.ki.auslesen }));
    expect(bereich.getByText(de.angebote.ki.pruef.datei)).toBeInTheDocument();
    expect(protokoll.some((x) => x.pfad === '/angebote/5/lieferanten-pdf')).toBe(false);
  });

  it('[A-06] 503 adapter_nicht_konfiguriert: Datenschutz-Sperre für externen KI-Dienst verständlich', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { hochladen: () => [503, { code: 'adapter_nicht_konfiguriert', meldung: 'Lieferanten-PDFs werden nur …', details: null }] }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const bereich = await hochladen(user);
    expect(await bereich.findByTestId('ki-gesperrt')).toHaveTextContent('KI_DOKUMENTE_EXTERN');
  });

  it('[A-06] Hinweis vorab, wenn ein externer KI-Dienst eingestellt und KI_DOKUMENTE_EXTERN nicht erlaubt ist (dokumente_extern=false)', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten([], [testAngebot(5)], {
        eigene: (x) => {
          if (x.pfad === '/system/adapter') return [200, { adapter: [{ dienst: 'ki', bezeichnung: 'KI', adapter: 'anthropic', testmodus: false, bereit: true, kennungen: 'A-06', dokumente_extern: false }] }];
          if (x.pfad === '/freigaben') return [200, seite([])];
          return undefined;
        },
      }),
    });
    appRendern('/angebote/5');
    expect(await screen.findByTestId('ki-extern-gesperrt')).toHaveTextContent('KI_DOKUMENTE_EXTERN');
  });

  it('[A-06] lokaler KI-Dienst (ollama): kein Datenschutz-Sperrhinweis', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten([], [testAngebot(5)], {
        eigene: (x) => {
          if (x.pfad === '/system/adapter') return [200, { adapter: [{ dienst: 'ki', bezeichnung: 'KI', adapter: 'ollama', testmodus: false, bereit: true, kennungen: 'A-06', dokumente_extern: false }] }];
          if (x.pfad === '/freigaben') return [200, seite([])];
          return undefined;
        },
      }),
    });
    appRendern('/angebote/5');
    expect(await screen.findByTestId('lieferanten-pdf')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByTestId('ki-extern-gesperrt')).not.toBeInTheDocument());
  });

  it('[A-06] 409 pdf_vorhanden mit details.freigabe_id: Link direkt auf diese Freigabe', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { hochladen: () => [409, { code: 'pdf_vorhanden', meldung: 'x', details: { dokument_id: 31, freigabe_id: 90 } }] }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const bereich = await hochladen(user);
    const hinweis = within(await bereich.findByTestId('ki-pdf-vorhanden'));
    expect(hinweis.getByText(de.fehler.api.pdf_vorhanden, { exact: false })).toBeInTheDocument();
    expect(hinweis.getByRole('link', { name: de.angebote.ki.zurFreigabe })).toHaveAttribute('href', '/freigaben?typ=ki_angebot&id=90');
  });

  it('[A-06] 409 pdf_vorhanden mit freigabe_id null: schon entschieden, kein Link', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { hochladen: () => [409, { code: 'pdf_vorhanden', meldung: 'x', details: { dokument_id: 31, freigabe_id: null } }] }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const bereich = await hochladen(user);
    const hinweis = await bereich.findByTestId('ki-pdf-vorhanden');
    expect(hinweis).toHaveTextContent(de.angebote.ki.pdfSchonEntschieden);
    expect(within(hinweis).queryByRole('link')).not.toBeInTheDocument();
  });

  it('[A-06] offene KI-Freigaben des Angebots über GET /freigaben mit bezug_tabelle=angebot und bezug_id', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, { offene: [testKiFreigabe(90)] }) });
    appRendern('/angebote/5');
    const offen = await screen.findByTestId('ki-offen');
    expect(offen).toHaveTextContent(de.angebote.ki.offen_one);
    expect(within(offen).getByRole('link', { name: de.angebote.ki.zurFreigabe })).toHaveAttribute('href', '/freigaben?typ=ki_angebot&id=90');
    const abfrage = protokoll.find((x) => x.pfad === '/freigaben' && x.methode === 'GET');
    expect(abfrage?.parameter.get('typ')).toBe('ki_angebot');
    expect(abfrage?.parameter.get('status')).toBe('offen');
    expect(abfrage?.parameter.get('bezug_tabelle')).toBe('angebot');
    expect(abfrage?.parameter.get('bezug_id')).toBe('5');
  });

  it('[A-06] mehrere offene KI-Freigaben: Anzahl aus gesamt, Link zur gefilterten Liste', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], { offene: [testKiFreigabe(90), testKiFreigabe(91)] }) });
    appRendern('/angebote/5');
    const offen = await screen.findByTestId('ki-offen');
    expect(offen).toHaveTextContent(de.angebote.ki.offen_other.replace('{{count}}', '2'));
    expect(within(offen).getByRole('link', { name: de.angebote.ki.zurFreigabe })).toHaveAttribute('href', '/freigaben?typ=ki_angebot');
  });

  it('[A-06] [R-02] ohne preise.ek_sehen kein Hochladen', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(OHNE_EK), routen: routen([]) });
    appRendern('/angebote/5');
    expect(await screen.findByText(de.angebote.pos.titel)).toBeInTheDocument();
    expect(screen.queryByTestId('lieferanten-pdf')).not.toBeInTheDocument();
  });

  it('[A-06] gesperrtes Angebot (nicht bearbeitbar): kein Hochladen', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten([], [testAngebot(5, { bearbeitbar: false, exportiert_am: '2026-12-22T10:00:00Z' })], {
        eigene: (x) => (x.pfad === '/freigaben' ? [200, seite([])] : undefined),
      }),
    });
    appRendern('/angebote/5');
    expect(await screen.findByText(de.angebote.pos.titel)).toBeInTheDocument();
    expect(screen.queryByTestId('lieferanten-pdf')).not.toBeInTheDocument();
  });

  it('[A-06] [T-01] am Handy bedienbar', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const bereich = await hochladen(user);
    expect(await bereich.findByTestId('ki-ergebnis')).toBeInTheDocument();
  });
});

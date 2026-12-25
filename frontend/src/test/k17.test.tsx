import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnrufAusgabe } from '../api/typen';
import { telLink } from '../telefon/telLink';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

let telLinkOeffnen = vi.fn();

// Synthetische Testdaten
function anruf(id: number, extra: Partial<AnrufAusgabe> = {}): AnrufAusgabe {
  return {
    id,
    richtung: 'eingehend',
    rufnummer: '+43316123456',
    benutzer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    beginn: '2026-12-21T10:15:00+01:00',
    dauer_sekunden: 95,
    angenommen: true,
    anlage_ref: 'test-1',
    herkunft: 'ereignis',
    erkannt_firma: { id: 5, name: 'Muster Licht GmbH' },
    erkannt_person: { id: 8, name: 'Herr Beispiel' },
    verlauf_ids: [],
    ...extra,
  };
}

const HEUTE = [
  { firma_id: 5, name: 'Muster Licht GmbH', naechster_kontakt: '2026-12-01', ueberfaellig_tage: 20, status: { code: 'angebot', bezeichnung: 'Angebot' }, status_sortierung: 10, klassifizierung: null, telefon: '+43316123456', betreuer_id: 1 },
];

interface Optionen {
  waehlen?: (a: TestAnfrage) => [number, unknown];
  neue?: AnrufAusgabe[];
  liste?: AnrufAusgabe[];
  notiz?: (a: TestAnfrage) => [number, unknown];
}

function routen(protokoll: TestAnfrage[], o: Optionen = {}) {
  let neueGeliefert = false;
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/heute-anrufen') return [200, { eintraege: HEUTE, gesamt: 1, seite: 1, pro_seite: 100 }];
    if (a.pfad === '/telefon/waehlen') {
      return o.waehlen?.(a) ?? [200, { adapter: 'tel_link', status: 'tel_link', nummer: '+43316123456', tel_link: 'tel:+43316123456', anruf_id: 31 }];
    }
    if (a.pfad === '/anrufe/31') return [200, anruf(31, { richtung: 'ausgehend' })];
    if (a.pfad === '/anrufe' && a.parameter.has('seit')) {
      if (neueGeliefert || !o.neue) return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 5 }];
      neueGeliefert = true;
      return [200, { eintraege: o.neue, gesamt: o.neue.length, seite: 1, pro_seite: 5 }];
    }
    if (a.pfad === '/anrufe') {
      const l = o.liste ?? [];
      return [200, { eintraege: l, gesamt: l.length, seite: 1, pro_seite: 20 }];
    }
    if (/^\/anrufe\/\d+\/notiz$/.test(a.pfad)) {
      return o.notiz?.(a) ?? [201, { id: 90, firma: { id: 5, name: 'Muster Licht GmbH' }, art: { code: 'telefon', bezeichnung: 'Telefonat' }, anruf_id: 31 }];
    }
    if (a.pfad === '/telefon/erkennen') {
      return [200, { nummer: '+43316123456', erkannt: { art: 'zentrale', firma: { id: 5, name: 'Muster Licht GmbH' }, person: null }, treffer: [{ art: 'zentrale', firma: { id: 5, name: 'Muster Licht GmbH' }, person: null }] }];
    }
    if (a.pfad === '/firmen' && a.methode === 'GET') {
      return [200, { eintraege: [{ id: 5, name: 'Muster Licht GmbH' }], gesamt: 1, seite: 1, pro_seite: 8 }];
    }
    return undefined;
  };
}

beforeEach(() => {
  telLinkOeffnen = vi.fn();
  vi.spyOn(telLink, 'oeffnen').mockImplementation(telLinkOeffnen);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('k17: Klick zum Wählen und Telefonnotiz', () => {
  it('k17: Klick auf die Nummer wählt über POST /telefon/waehlen (Adapter tel_link öffnet tel:), danach Telefonnotiz', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/');
    const karte = within(await screen.findByTestId('heute-eintrag'));
    const link = karte.getByRole('link', { name: /\+43316123456/ });
    expect(link).toHaveAttribute('href', 'tel:+43316123456');
    await user.click(link);
    await waitFor(() => expect(protokoll.find((a) => a.pfad === '/telefon/waehlen')?.body).toEqual({ nummer: '+43316123456', firma_id: 5 }));
    await waitFor(() => expect(telLinkOeffnen).toHaveBeenCalledWith('tel:+43316123456'));

    const dialog = within(await screen.findByTestId('anruf-dialog'));
    await user.type(dialog.getByLabelText(de.telefon.notiz), 'Angebot nachgefragt');
    await user.click(dialog.getByRole('button', { name: de.telefon.notizSpeichern }));
    await waitFor(() =>
      expect(protokoll.find((a) => a.pfad === '/anrufe/31/notiz')?.body).toEqual({
        text: 'Angebot nachgefragt',
        betreff: null,
        firma_id: 5,
        person_id: 8,
      }),
    );
    expect(await dialog.findByRole('status')).toHaveTextContent(de.telefon.notizGespeichert);
  });

  it('k17 t01: nach dem ersten Wählen mit tel_link bleibt der tel:-Link direkt wirksam, der Anruf wird nebenbei gemeldet', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/');
    const link = within(await screen.findByTestId('heute-eintrag')).getByRole('link', { name: /\+43316123456/ });
    await user.click(link);
    await waitFor(() => expect(telLinkOeffnen).toHaveBeenCalledTimes(1));
    await screen.findByTestId('anruf-dialog');
    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByTestId('anruf-dialog')).not.toBeInTheDocument());
    // zweiter Klick: Browser öffnet tel: selbst (kein preventDefault), POST /telefon/waehlen trotzdem
    const ereignis = new MouseEvent('click', { bubbles: true, cancelable: true });
    link.dispatchEvent(ereignis);
    expect(ereignis.defaultPrevented).toBe(false);
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/telefon/waehlen')).toHaveLength(2));
    expect(telLinkOeffnen).toHaveBeenCalledTimes(1);
    expect(await screen.findByTestId('anruf-dialog')).toBeInTheDocument();
  });

  it('k17: Adapter test wählt über die Anlage (kein tel:) und kennzeichnet den Testmodus', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { waehlen: () => [200, { adapter: 'test', status: 'gewaehlt', nummer: '+43316123456', tel_link: 'tel:+43316123456', anruf_id: 31 }] }),
    });
    const user = userEvent.setup();
    appRendern('/');
    await user.click(within(await screen.findByTestId('heute-eintrag')).getByRole('link', { name: /\+43316123456/ }));
    const dialog = within(await screen.findByTestId('anruf-dialog'));
    expect(dialog.getByTestId('testmodus-hinweis')).toBeInTheDocument();
    expect(telLinkOeffnen).not.toHaveBeenCalled();
  });

  it('k17: 503 telefon_nicht_konfiguriert -> das Handy wählt selbst (tel:)', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { waehlen: () => [503, { code: 'telefon_nicht_konfiguriert', meldung: 'x', details: { adapter: 'anlage' } }] }),
    });
    const user = userEvent.setup();
    appRendern('/');
    await user.click(within(await screen.findByTestId('heute-eintrag')).getByRole('link', { name: /\+43316123456/ }));
    await waitFor(() => expect(telLinkOeffnen).toHaveBeenCalledWith('tel:+43316123456'));
    expect(screen.queryByTestId('anruf-dialog')).not.toBeInTheDocument();
  });

  it('k17: eingehender Anruf wird erkannt und angezeigt (GET /anrufe?seit=…)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, { neue: [anruf(40)] }) });
    appRendern('/');
    const dialog = within(await screen.findByTestId('anruf-dialog'));
    expect(screen.getByTestId('anruf-dialog')).toHaveAttribute('data-art', 'eingehend');
    expect(dialog.getByTestId('anrufer')).toHaveTextContent('Herr Beispiel · Muster Licht GmbH');
    const abfrage = protokoll.find((a) => a.pfad === '/anrufe' && a.parameter.has('seit'));
    expect(abfrage?.parameter.get('richtung')).toBe('eingehend');
  });

  it('k17: unbekannter Anrufer -> Firma wählen, Notiz geht mit firma_id', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, { neue: [anruf(41, { erkannt_firma: null, erkannt_person: null, rufnummer: '+43699000000' })] }),
    });
    const user = userEvent.setup();
    appRendern('/');
    const dialog = within(await screen.findByTestId('anruf-dialog'));
    expect(dialog.getByText(de.telefon.unbekannt)).toBeInTheDocument();
    await user.type(dialog.getByLabelText(de.telefon.notiz), 'Anfrage Hallenlicht');
    expect(dialog.getByRole('button', { name: de.telefon.notizSpeichern })).toBeDisabled();
    await user.type(dialog.getByLabelText(de.telefon.firma), 'Muster');
    await user.click(await dialog.findByRole('listitem', { name: 'Muster Licht GmbH wählen' }));
    await user.click(dialog.getByRole('button', { name: de.telefon.notizSpeichern }));
    await waitFor(() => expect(protokoll.find((a) => a.pfad === '/anrufe/41/notiz')?.body).toMatchObject({ firma_id: 5, text: 'Anfrage Hallenlicht' }));
  });
});

describe('k17: Anrufliste und Anrufer erkennen', () => {
  const adapter = (testmodus: boolean) => ({
    adapter: [
      { dienst: 'telefon', bezeichnung: 'Telefonie', adapter: testmodus ? 'test' : 'tel_link', testmodus, bereit: true, kennungen: 'K-17' },
      { dienst: 'ki', bezeichnung: 'KI', adapter: 'test', testmodus: true, bereit: true, kennungen: 'K-15' },
    ],
  });

  it('[K-17] Block „Testanruf“ nur, wenn die Telefonie im Testmodus läuft (nicht wegen anderer Dienste)', async () => {
    let imTest = true;
    const basis = routen([]);
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: (a) => (a.pfad === '/system/adapter' ? [200, adapter(imTest)] : basis(a)) });
    const { unmount } = appRendern('/anrufe');
    expect(await screen.findByTestId('testanruf')).toBeInTheDocument();
    unmount();
    imTest = false;
    appRendern('/anrufe');
    expect(await screen.findByTestId('testmodus-band')).toBeInTheDocument();
    expect(screen.queryByTestId('testanruf')).not.toBeInTheDocument();
  });

  it('[K-17] Adapterstand unbekannt (Fehler): kein Block „Testanruf“', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/anrufe');
    await screen.findByText(de.anrufe.leer);
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/system/adapter')).toBe(true));
    expect(screen.queryByTestId('testanruf')).not.toBeInTheDocument();
  });

  it('k17: Anrufliste zeigt Richtung, erkannte Firma, verpasste Anrufe und Notiz-Status', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, { liste: [anruf(50, { angenommen: false }), anruf(51, { richtung: 'ausgehend', herkunft: 'waehlen', verlauf_ids: [12] })] }),
    });
    const user = userEvent.setup();
    appRendern('/anrufe');
    const karten = await screen.findAllByTestId('anruf');
    expect(karten).toHaveLength(2);
    expect(within(karten[0] as HTMLElement).getByText(de.anrufe.verpasst)).toBeInTheDocument();
    expect(within(karten[0] as HTMLElement).getByRole('link', { name: 'Muster Licht GmbH' })).toHaveAttribute('href', '/firmen/5');
    expect(within(karten[1] as HTMLElement).getByText(de.anrufe.notizVorhanden)).toBeInTheDocument();
    // Herkunft des Anrufs: Meldung der Anlage bzw. im CRM gewählt
    expect(within(karten[0] as HTMLElement).getByTestId('anruf-herkunft')).toHaveTextContent(de.anrufe.herkunft.ereignis);
    expect(within(karten[1] as HTMLElement).getByTestId('anruf-herkunft')).toHaveTextContent(de.anrufe.herkunft.waehlen);

    await user.click(within(karten[0] as HTMLElement).getByRole('button', { name: de.anrufe.notizErfassen }));
    expect(await screen.findByTestId('anruf-dialog')).toHaveAttribute('data-art', 'notiz');

    await user.click(screen.getByRole('radio', { name: de.anrufe.ausgehend }));
    await waitFor(() =>
      expect(protokoll.filter((a) => a.pfad === '/anrufe' && !a.parameter.has('seit')).at(-1)?.parameter.get('richtung')).toBe('ausgehend'),
    );
  });

  it('k17: Nummer eingeben erkennt den Anrufer (auch Zentrale bei unbekannter Durchwahl)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/anrufe');
    const bereich = within(await screen.findByTestId('anrufer-erkennen'));
    await user.type(bereich.getByLabelText(de.anrufe.erkennen), '0316 123456-99');
    await user.click(bereich.getByRole('button', { name: de.anrufe.pruefen }));
    const ergebnis = within(await bereich.findByTestId('erkennen-ergebnis'));
    expect(ergebnis.getByText(de.anrufe.treffer.zentrale)).toBeInTheDocument();
    expect(ergebnis.getByRole('link', { name: 'Muster Licht GmbH' })).toHaveAttribute('href', '/firmen/5');
    expect(protokoll.find((a) => a.pfad === '/telefon/erkennen')?.parameter.get('nummer')).toBe('0316 123456-99');
  });
});

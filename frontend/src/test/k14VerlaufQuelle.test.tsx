// [K-14] [A-08] Nachfass-Mail im Firmen- und Projektverlauf (quelle `system`, §12.16, Befund B-A2): eigenes
// Kennzeichen „automatisch“ mit Symbol und „im Namen von {Kürzel}“, damit sie nicht wie eine manuelle Notiz (K-10)
// aussieht. Alle Quellen der CHECK-Liste (inkl. `kunde`) haben einen Text aus de.json. Synthetische Daten, API gemockt.
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { VerlaufAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer } from './hilfen';
import { testProjekt } from './projektdaten';
import { testFirma } from './testdaten';

const FIRMA = testFirma(5, 'Muster Licht GmbH');
const seite = (eintraege: unknown[]) => ({ eintraege, gesamt: eintraege.length, seite: 1, pro_seite: 20 });

function verlauf(id: number, extra: Partial<VerlaufAusgabe> = {}): VerlaufAusgabe {
  return {
    id,
    firma: { id: 5, name: FIRMA.name },
    projekt_id: 7,
    person: null,
    art: { code: 'notiz', bezeichnung: 'Notiz' },
    zeitpunkt: '2026-12-20T10:00:00+01:00',
    betreff: 'Rückruf vereinbart',
    text: 'Kunde ruft nächste Woche an.',
    ki_zusammenfassung: null,
    quelle: 'manuell',
    email_nachricht_id: null,
    anruf_id: null,
    erfasst_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
    ...extra,
  };
}

const NACHFASS = verlauf(2, {
  art: { code: 'email', bezeichnung: 'E-Mail' },
  quelle: 'system',
  betreff: 'Angebot A-2627-005 Nachfass (Stufe 1): Ihr Angebot A-2627-005',
  text: null,
  email_nachricht_id: 44,
  person: { id: 3, name: 'Eva Beispiel' },
});

const EINTRAEGE = [NACHFASS, verlauf(1)];

function routen() {
  return (a: { pfad: string; methode: string }): [number, unknown] | undefined => {
    if (a.pfad === '/firmen/5') return [200, FIRMA];
    if (a.pfad === '/firmen/5/ansprechpartner') return [200, []];
    if (a.pfad === '/firmen/5/verlauf') return [200, seite(EINTRAEGE)];
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, testProjekt(7, 'Hallenbeleuchtung Nord')];
    if (a.pfad === '/projekte/7/verlauf') return [200, seite(EINTRAEGE)];
    return undefined;
  };
}

function pruefen(eintraege: HTMLElement[]) {
  const auto = eintraege.find((e) => e.getAttribute('data-verlauf-id') === '2') as HTMLElement;
  const hand = eintraege.find((e) => e.getAttribute('data-verlauf-id') === '1') as HTMLElement;
  const a = within(auto);
  const kennzeichen = a.getByTestId('verlauf-quelle');
  expect(kennzeichen).toHaveTextContent(de.verlauf.quelle.system);
  expect(kennzeichen).toHaveAttribute('data-quelle', 'system');
  expect(kennzeichen.querySelector('svg')).not.toBeNull();
  expect(a.getByText(de.verlauf.imNamenVon.replace('{{kuerzel}}', 'TV'))).toBeInTheDocument();
  expect(a.queryByText(de.verlauf.von.replace('{{kuerzel}}', 'TV'))).not.toBeInTheDocument();
  expect(a.getByText(NACHFASS.betreff as string)).toBeInTheDocument();
  // Manuelle Notiz (K-10): kein Kennzeichen, „erfasst von“
  const h = within(hand);
  expect(h.queryByTestId('verlauf-quelle')).not.toBeInTheDocument();
  expect(h.getByText(de.verlauf.von.replace('{{kuerzel}}', 'TV'))).toBeInTheDocument();
}

describe('k14 a08: Quelle „system“ im Verlauf', () => {
  it('[K-14] [A-08] Firmenverlauf: Nachfass-Mail (quelle system) zeigt „automatisch“ mit Symbol und „im Namen von“, manuelle Notiz ohne Kennzeichen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen() });
    appRendern('/firmen/5?abschnitt=verlauf');
    await screen.findByText(NACHFASS.betreff as string);
    pruefen(screen.getAllByTestId('verlauf-eintrag'));
  });

  it('[K-14] [A-08] Projektverlauf: Nachfass-Mail (quelle system) ebenso als „automatisch“ gekennzeichnet', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen() });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    await user.click(await screen.findByRole('tab', { name: de.projekte.abschnitte.verlauf }));
    const bereich = within(await screen.findByTestId('projekt-verlauf'));
    await bereich.findByText(NACHFASS.betreff as string);
    pruefen(bereich.getAllByTestId('verlauf-eintrag'));
  });

  it('[K-14] [A-08] [K-10] jede Quelle der Liste (auch „kunde“) hat einen Text aus de.json; andere Quellen bekommen ein Kennzeichen ohne Symbol', async () => {
    const quellen = ['manuell', 'import', 'outlook', 'telefonanlage', 'website', 'sprachnotiz', 'mcp', 'kunde', 'system'] as const;
    for (const q of quellen) expect(de.verlauf.quelle[q]).toBeTruthy();
    const liste = [verlauf(10, { quelle: 'kunde', betreff: 'Angebot A-2627-005 digital angenommen' }), verlauf(11, { quelle: 'outlook', betreff: 'Re: Angebot' })];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => (a.pfad === '/firmen/5/verlauf' ? [200, seite(liste)] : routen()(a)),
    });
    appRendern('/firmen/5?abschnitt=verlauf');
    await screen.findByText('Angebot A-2627-005 digital angenommen');
    const [kunde, outlook] = screen.getAllByTestId('verlauf-eintrag') as [HTMLElement, HTMLElement];
    expect(within(kunde).getByTestId('verlauf-quelle')).toHaveTextContent(de.verlauf.quelle.kunde);
    expect(within(kunde).getByText(de.verlauf.von.replace('{{kuerzel}}', 'TV'))).toBeInTheDocument();
    expect(within(outlook).getByTestId('verlauf-quelle')).toHaveTextContent(de.verlauf.quelle.outlook);
    expect(within(outlook).getByTestId('verlauf-quelle').querySelector('svg')).toBeNull();
  });
});

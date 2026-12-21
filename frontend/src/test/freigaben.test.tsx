import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { AehnlicheFirma, FreigabeAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const RECHTE_INNENDIENST = ['firma.lesen_alle', 'firma.anlegen', 'firma.bearbeiten'];

// Synthetische Testdaten
function vorschlag(id: number, name: string, extra: Partial<FreigabeAusgabe> = {}): FreigabeAusgabe {
  return {
    id,
    typ: 'firma_anlage',
    status: 'offen',
    erforderliches_recht: 'firma.anlegen',
    daten: { name, status: 'interesse', naechster_kontakt: '2027-01-15', typen: ['kunde'], uid: 'ATU12345678', plz: '1010', ort: 'Wien' },
    bezug_tabelle: null,
    bezug_id: null,
    ergebnis_tabelle: null,
    ergebnis_id: null,
    beantragt_von: { id: 2, kuerzel: 'TVK', name: 'Viktor Probe' },
    beantragt_am: '2026-12-20T08:00:00Z',
    entschieden_von: null,
    entschieden_am: null,
    kommentar: null,
    ...extra,
  };
}

const AEHNLICH: AehnlicheFirma = { id: 5, name: 'Tipp Firma GmbH', plz: '1010', ort: 'Wien', aehnlichkeit: 0.9, sichtbar: true };

function routen(
  protokoll: TestAnfrage[],
  o: { aehnliche?: AehnlicheFirma[]; entscheiden?: (a: TestAnfrage) => [number, unknown] } = {},
) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/freigaben') {
      return [200, { eintraege: [vorschlag(1, 'Tipp Firma')], gesamt: 1, seite: 1, pro_seite: 20 }];
    }
    if (a.pfad === '/firmen/aehnliche') {
      return [200, { suchbegriff_normalisiert: 'x', treffer: o.aehnliche ?? [] }];
    }
    if (a.pfad === '/freigaben/1/entscheiden') {
      if (o.entscheiden) return o.entscheiden(a);
      const body = a.body as { entscheidung: string };
      return [
        200,
        vorschlag(1, 'Tipp Firma', {
          status: body.entscheidung === 'freigeben' ? 'freigegeben' : 'abgelehnt',
          ergebnis_tabelle: body.entscheidung === 'freigeben' ? 'firma' : null,
          ergebnis_id: body.entscheidung === 'freigeben' ? 42 : null,
        }),
      ];
    }
    return undefined;
  };
}

const entscheidungen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/freigaben/1/entscheiden');

describe('k04: Freigaben von Firmenvorschlägen', () => {
  it('k04: zeigt offene Firmenvorschläge mit Antragsteller', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    appRendern('/freigaben');
    const karte = within(await screen.findByTestId('freigabe'));
    expect(karte.getByText('Tipp Firma')).toBeInTheDocument();
    expect(karte.getByText(/Viktor Probe/)).toBeInTheDocument();
    expect(karte.getByText(/ATU12345678/)).toBeInTheDocument();
    const p = protokoll.find((a) => a.pfad === '/freigaben')?.parameter;
    expect(p?.get('status')).toBe('offen');
    expect(p?.get('typ')).toBe('firma_anlage');
  });

  it('k04: Freigeben mit Kommentar sendet die Entscheidung und verlinkt die neue Firma', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await screen.findByTestId('freigabe');
    await waitFor(() => expect(screen.getByRole('button', { name: de.freigaben.freigeben })).toBeEnabled());
    await user.type(screen.getByLabelText(de.freigaben.kommentar), 'Passt');
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));

    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    expect(entscheidungen(protokoll)[0]?.body).toEqual({ entscheidung: 'freigeben', kommentar: 'Passt', aehnliche_bestaetigt: false });
    const meldung = await screen.findByRole('status');
    expect(within(meldung).getByRole('link', { name: de.freigaben.zurFirma })).toHaveAttribute('href', '/firmen/42');
  });

  it('k04: Ablehnen sendet entscheidung=ablehnen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await user.click(await screen.findByRole('button', { name: de.freigaben.ablehnen }));
    await waitFor(() => expect(entscheidungen(protokoll)[0]?.body).toMatchObject({ entscheidung: 'ablehnen' }));
    expect(await screen.findByRole('status')).toHaveTextContent('„Tipp Firma“ ist abgelehnt.');
  });

  it('k03 k04: bei ähnlichen Firmen muss die entscheidende Person bestätigen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll, { aehnliche: [AEHNLICH] }) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    expect(await screen.findByTestId('freigabe-aehnliche')).toHaveTextContent('Tipp Firma GmbH');
    expect(screen.getByRole('button', { name: de.freigaben.freigeben })).toBeDisabled();
    await user.click(screen.getByLabelText(de.freigaben.bestaetigen));
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));
    await waitFor(() => expect(entscheidungen(protokoll)[0]?.body).toMatchObject({ aehnliche_bestaetigt: true }));
  });

  it('k03 k04: 409 aehnliche_firmen beim Freigeben zeigt Treffer und verlangt Bestätigung', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen(protokoll, {
        entscheiden: () => [409, { code: 'aehnliche_firmen', meldung: 'x', details: { treffer: [AEHNLICH] } }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await screen.findByTestId('freigabe');
    await waitFor(() => expect(screen.getByRole('button', { name: de.freigaben.freigeben })).toBeEnabled());
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));
    expect(await screen.findByTestId('freigabe-aehnliche')).toHaveTextContent('Tipp Firma GmbH');
    expect(screen.getByRole('alert')).toHaveTextContent(de.fehler.api.aehnliche_firmen);
    expect(screen.getByRole('button', { name: de.freigaben.freigeben })).toBeDisabled();
  });

  it('k02 k04: 409 dublette_uid beim Freigeben zeigt die Sperre mit der vorhandenen Firma', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen([], {
        entscheiden: () => [409, { code: 'dublette_uid', meldung: 'x', details: { feld: 'uid', wert: 'ATU12345678', treffer: [AEHNLICH] } }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await screen.findByTestId('freigabe');
    await waitFor(() => expect(screen.getByRole('button', { name: de.freigaben.freigeben })).toBeEnabled());
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));
    const meldung = await screen.findByRole('alert');
    expect(meldung).toHaveTextContent(de.fehler.api.dublette_uid);
    expect(within(meldung).getByRole('link', { name: 'Tipp Firma GmbH' })).toHaveAttribute('href', '/firmen/5');
  });

  it('k04: schon entschiedene Freigabe meldet das und lädt neu', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen(protokoll, { entscheiden: () => [409, { code: 'freigabe_entschieden', meldung: 'x', details: null }] }),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await user.click(await screen.findByRole('button', { name: de.freigaben.ablehnen }));
    expect(await screen.findByRole('alert')).toHaveTextContent(de.fehler.api.freigabe_entschieden);
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/freigaben')).toHaveLength(2));
  });

  it('k04: ohne das erforderliche Recht keine Entscheidungsknöpfe', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['person.freigeben']), routen: routen([]) });
    appRendern('/freigaben');
    await screen.findByTestId('freigabe');
    expect(screen.queryByRole('button', { name: de.freigaben.freigeben })).not.toBeInTheDocument();
  });

  it('k04: Verkauf ohne Freigaberecht kommt nicht in die Ansicht', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/freigaben');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
  });
});

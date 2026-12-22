// [A-08] Benachrichtigung angebot_angenommen: Aktion „Projekt auf Auftrag setzen“ (§12.12, API-Vertrag Block A,
// Klärungen aus dem Frontend Nr. 8 und 9). Kein eigener Endpunkt: PATCH /projekte/{projekt_id} mit phase auftrag,
// Pflichtangaben (z. B. wiedervorlage_am) aus dem Phasen-Dialog [P-03] [P-08]. Nur mit projekt.bearbeiten. Gemockt.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Benachrichtigung, ProjektAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testProjekt } from './projektdaten';

function angenommen(extra: Partial<Benachrichtigung> = {}): Benachrichtigung {
  return {
    id: 1,
    art: 'angebot_angenommen',
    titel: 'Angebot A-2627-005 angenommen',
    text: 'Angenommen von Maria Beispiel',
    bezug_tabelle: 'angebot',
    bezug_id: 5,
    projekt_id: 7,
    erstellt_am: '2026-12-23T10:15:00Z',
    gelesen_am: null,
    ...extra,
  };
}

function routen(
  protokoll: TestAnfrage[],
  o: { nachrichten?: Benachrichtigung[]; projekt?: ProjektAusgabe; patch?: (x: TestAnfrage) => [number, unknown] } = {},
) {
  const projekt = o.projekt ?? testProjekt(7, 'Halle Beispiel', { phase: { code: 'verhandlung', bezeichnung: 'Verhandlung' }, wiedervorlage_am: null });
  const liste = o.nachrichten ?? [angenommen()];
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/benachrichtigungen/anzahl') return [200, { ungelesen: liste.length }];
    if (a.pfad === '/benachrichtigungen') return [200, { eintraege: liste, gesamt: liste.length, seite: 1, pro_seite: 20 }];
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, projekt];
    if (a.pfad === '/projekte/7' && a.methode === 'PATCH') {
      if (o.patch) return o.patch(a);
      return [200, { ...projekt, ...(a.body as object), phase: { code: 'auftrag', bezeichnung: 'Auftrag' } }];
    }
    return undefined;
  };
}

async function listeOeffnen(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByTestId('glocke'));
  const liste = within(await screen.findByTestId('benachrichtigungen-liste'));
  expect((await liste.findAllByTestId('benachrichtigung')).length).toBeGreaterThan(0);
  return liste;
}

const patches = (p: TestAnfrage[]) => p.filter((x) => x.pfad === '/projekte/7' && x.methode === 'PATCH');

describe('a08: Projekt auf Auftrag setzen aus der Benachrichtigung', () => {
  it('[A-08] angebot_angenommen mit projekt_id: Aktion fragt die Wiedervorlage ab und sendet PATCH phase auftrag', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const liste = await listeOeffnen(user);
    expect(liste.getByText(de.benachrichtigungen.art.angebot_angenommen, { exact: false })).toBeInTheDocument();
    await user.click(liste.getByRole('button', { name: de.benachrichtigungen.aufAuftrag }));
    const dialog = within(await screen.findByTestId('phasen-dialog'));
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    expect(patches(protokoll)).toHaveLength(0);
    expect(dialog.getByText(de.projekte.pflicht.wiedervorlage)).toBeInTheDocument();
    await user.type(dialog.getByLabelText(de.projekte.felder.wiedervorlageAm, { exact: false }), '2027-01-20');
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    await waitFor(() => expect(patches(protokoll)).toHaveLength(1));
    expect(patches(protokoll)[0]?.body).toEqual({ phase: 'auftrag', wiedervorlage_am: '2027-01-20' });
    await waitFor(() => expect(screen.queryByTestId('phasen-dialog')).not.toBeInTheDocument());
  });

  it('[A-08] Fehler vom Server (z. B. 409) verständlich im Dialog, Dialog bleibt offen', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, {
        projekt: testProjekt(7, 'Halle Beispiel', { phase: { code: 'verhandlung', bezeichnung: 'Verhandlung' } }),
        patch: () => [409, { code: 'konflikt', meldung: 'Das Projekt wurde inzwischen geändert.', details: null }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const liste = await listeOeffnen(user);
    await user.click(liste.getByRole('button', { name: de.benachrichtigungen.aufAuftrag }));
    const dialog = within(await screen.findByTestId('phasen-dialog'));
    await user.click(dialog.getByRole('button', { name: de.projekte.pflichtDialog.speichern }));
    await waitFor(() => expect(patches(protokoll)).toHaveLength(1));
    expect(patches(protokoll)[0]?.body).toEqual({ phase: 'auftrag' });
    expect(await dialog.findByRole('alert')).toBeInTheDocument();
    expect(screen.getByTestId('phasen-dialog')).toBeInTheDocument();
  });

  it('[A-08] Projekt schon im Auftrag: Hinweis statt PATCH', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, { projekt: testProjekt(7, 'Halle Beispiel', { phase: { code: 'auftrag', bezeichnung: 'Auftrag' } }) }),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const liste = await listeOeffnen(user);
    await user.click(liste.getByRole('button', { name: de.benachrichtigungen.aufAuftrag }));
    const dialog = within(await screen.findByTestId('phase-setzen-dialog'));
    expect(await dialog.findByText(/ist schon in der Phase/)).toBeInTheDocument();
    expect(patches(protokoll)).toHaveLength(0);
  });

  it('[A-08] Projekt nicht sichtbar (404): verständlicher Fehler', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const basis = routen(protokoll);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => (a.pfad === '/projekte/7' && a.methode === 'GET' ? [404, { code: 'nicht_gefunden', meldung: 'x', details: null }] : basis(a)),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const liste = await listeOeffnen(user);
    await user.click(liste.getByRole('button', { name: de.benachrichtigungen.aufAuftrag }));
    const dialog = within(await screen.findByTestId('phase-setzen-dialog'));
    expect(await dialog.findByText(de.fehler.api.nicht_gefunden)).toBeInTheDocument();
  });

  it('[A-08] ohne projekt.bearbeiten, ohne projekt_id oder andere Art: keine Aktion', async () => {
    bildschirmSetzen('pc');
    const nachrichten = [
      angenommen({ id: 1, projekt_id: null, titel: 'Ohne Projekt' }),
      angenommen({ id: 2, art: 'angebot_geoeffnet', titel: 'Geöffnet' }),
    ];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], { nachrichten }) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const liste = await listeOeffnen(user);
    expect(await liste.findByText('Geöffnet')).toBeInTheDocument();
    expect(liste.queryByRole('button', { name: de.benachrichtigungen.aufAuftrag })).not.toBeInTheDocument();
  });

  it('[A-08] [R-02] ohne Recht projekt.bearbeiten: keine Aktion', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF.filter((r) => r !== 'projekt.bearbeiten')), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const liste = await listeOeffnen(user);
    expect(await liste.findByText('Angebot A-2627-005 angenommen')).toBeInTheDocument();
    expect(liste.queryByRole('button', { name: de.benachrichtigungen.aufAuftrag })).not.toBeInTheDocument();
  });

  it('[A-08] [T-01] am Handy bedienbar', async () => {
    bildschirmSetzen('handy');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const liste = await listeOeffnen(user);
    await user.click(liste.getByRole('button', { name: de.benachrichtigungen.aufAuftrag }));
    expect(await screen.findByTestId('phasen-dialog')).toBeInTheDocument();
  });
});

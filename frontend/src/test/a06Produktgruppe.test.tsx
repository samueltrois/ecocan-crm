// [A-06] KI-Freigabe: Produktgruppe als Vorschlag (§12.16, Befund B-A1, API-Vertrag „Nachträge aus der Abnahme Block A“).
// Je Zeile Herkunft der Gruppe („vom Artikel“ / „von der KI vorgeschlagen, bitte prüfen“), Hinweise gruppe_vorgeschlagen
// und gruppe_vorschlag_verworfen, Gruppe wählbar. Eine geänderte Gruppe geht als `produktgruppe` in den Body (auch null),
// eine unveränderte nicht (dann gilt Artikel bzw. Vorschlag). Synthetische Daten, API gemockt.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { FreigabeAusgabe } from '../api/typen';
import type { KiDaten, Produktgruppe } from '../api/typenAngebot';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testKiDaten, testKiFreigabe } from './kidaten';
import { seite } from './projektdaten';

const GRUPPEN: Produktgruppe[] = [
  { id: 1, code: 'leuchten', name: 'Leuchten', aktiv: true },
  { id: 2, code: 'steuerung', name: 'Steuerung', aktiv: true },
  { id: 3, code: 'altbestand', name: 'Altbestand', aktiv: false },
];

function gruppenDaten(hinweise: string[] = []): KiDaten {
  const d = testKiDaten();
  const [z1, z2] = d.positionen as [KiDaten['positionen'][number], KiDaten['positionen'][number]];
  return {
    ...d,
    hinweise,
    positionen: [
      { ...z1, produktgruppe: 'leuchten', produktgruppe_quelle: 'artikel' },
      { ...z2, produktgruppe: 'leuchten', produktgruppe_quelle: 'vorschlag', faktor: 1.45, faktor_quelle: 'standard', vk_einzel: 10.44, hinweise: ['gruppe_vorgeschlagen'] },
      {
        ...z2,
        zeile: 3,
        text_original: 'SENSOR PIR',
        text: 'Bewegungssensor PIR',
        produktgruppe: null,
        produktgruppe_quelle: null,
        artikel_kandidaten: [],
        hinweise: ['gruppe_vorschlag_verworfen', 'faktor_fehlt'],
      },
    ],
  };
}

function freigabe(extra: Partial<FreigabeAusgabe> = {}, hinweise: string[] = []): FreigabeAusgabe {
  return testKiFreigabe(90, { daten: gruppenDaten(hinweise) as unknown as FreigabeAusgabe['daten'], ...extra });
}

function routen(protokoll: TestAnfrage[], f: FreigabeAusgabe) {
  return (x: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(x);
    if (x.pfad === '/produktgruppen' && x.methode === 'GET') return [200, GRUPPEN];
    if (x.pfad === '/freigaben' && x.methode === 'GET') return [200, seite([f])];
    if (x.pfad === '/freigaben/90/entscheiden' && x.methode === 'POST') return [200, { ...f, status: 'freigegeben', ergebnis_tabelle: 'angebot', ergebnis_id: 5 }];
    return undefined;
  };
}

const entscheidungen = (p: TestAnfrage[]) => p.filter((x) => x.pfad.endsWith('/entscheiden'));
const knopf = (anzahl: number) => (anzahl === 1 ? de.freigaben.ki.freigeben_one : de.freigaben.ki.freigeben_other.replace('{{count}}', String(anzahl)));

async function zeilen() {
  const k = within(await screen.findByTestId('freigabe'));
  await waitFor(() => expect(k.getAllByRole('option', { name: 'Steuerung' }).length).toBeGreaterThan(0));
  return { k, z: k.getAllByTestId('ki-position').map((e) => within(e)) };
}

describe('a06: Produktgruppe als KI-Vorschlag in der Freigabe', () => {
  it('[A-06] je Zeile Herkunft der Gruppe („vom Artikel“, „von der KI vorgeschlagen, bitte prüfen“) und verständliche Hinweise; nur aktive Gruppen wählbar', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], freigabe()) });
    appRendern('/freigaben');
    const { z } = await zeilen();
    const [z1, z2, z3] = z as [typeof z[number], typeof z[number], typeof z[number]];
    expect(z1.getByLabelText(de.freigaben.ki.produktgruppe)).toHaveValue('leuchten');
    expect(z1.getByText(de.freigaben.ki.gruppeQuelle.artikel)).toBeInTheDocument();
    expect(z2.getByLabelText(de.freigaben.ki.produktgruppe)).toHaveValue('leuchten');
    expect(z2.getByText(de.freigaben.ki.gruppeQuelle.vorschlag)).toBeInTheDocument();
    expect(z2.getByText(de.angebote.ki.hinweise.gruppe_vorgeschlagen)).toBeInTheDocument();
    expect(z3.getByLabelText(de.freigaben.ki.produktgruppe)).toHaveValue('');
    expect(z3.getByText(de.angebote.ki.hinweise.gruppe_vorschlag_verworfen)).toBeInTheDocument();
    expect(z3.queryByText(de.freigaben.ki.gruppeQuelle.vorschlag)).not.toBeInTheDocument();
    expect(z1.queryByRole('option', { name: 'Altbestand' })).not.toBeInTheDocument();
  });

  it('[A-06] Hinweis gruppe_vorschlag_verworfen auch für die ganze Freigabe (Antwort mit falscher Länge) als Text', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], freigabe({}, ['gruppe_vorschlag_verworfen'])) });
    appRendern('/freigaben');
    const { k } = await zeilen();
    expect(k.getAllByText(de.angebote.ki.hinweise.gruppe_vorschlag_verworfen)).toHaveLength(2);
    expect(k.queryByText('gruppe_vorschlag_verworfen')).not.toBeInTheDocument();
  });

  it('[A-06] vorgeschlagene Gruppe korrigieren: Body sendet die neue Gruppe, unveränderte Zeile ohne Feld produktgruppe; Server rechnet Faktor/VK neu', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, freigabe()) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const { k, z } = await zeilen();
    const [, z2, z3] = z as [typeof z[number], typeof z[number], typeof z[number]];
    expect(k.getByRole('button', { name: knopf(3) })).toBeDisabled();
    await user.selectOptions(z2.getByLabelText(de.freigaben.ki.produktgruppe), 'steuerung');
    expect(z2.getByText(de.freigaben.ki.gruppeQuelle.manuell)).toBeInTheDocument();
    expect(z2.queryByText(de.freigaben.ki.gruppeQuelle.vorschlag)).not.toBeInTheDocument();
    expect(z2.getByLabelText(de.freigaben.ki.vk)).toHaveValue('');
    expect(z2.getByTestId('ki-gruppe-neu-rechnen')).toHaveTextContent(de.freigaben.ki.gruppeNeuRechnen);
    // Zeile ohne Gruppe (Vorschlag verworfen): Gruppe wählen genügt, den Preis rechnet der Server
    await user.selectOptions(z3.getByLabelText(de.freigaben.ki.produktgruppe), 'leuchten');
    await user.click(k.getByRole('button', { name: knopf(3) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    const [p1, p2, p3] = (entscheidungen(protokoll)[0]?.body as { positionen: Record<string, unknown>[] }).positionen as [Record<string, unknown>, Record<string, unknown>, Record<string, unknown>];
    expect(p1).not.toHaveProperty('produktgruppe');
    expect(p2).toMatchObject({ zeile: 2, produktgruppe: 'steuerung', faktor: 1.45, vk_einzel: 10.44 });
    expect(p3).toMatchObject({ zeile: 3, produktgruppe: 'leuchten', vk_einzel: null });
  });

  it('[A-06] vorgeschlagene Gruppe entfernen sendet produktgruppe: null; ohne Gruppe ist ein VK nötig', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, freigabe()) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const { k, z } = await zeilen();
    const [, z2] = z as [typeof z[number], typeof z[number]];
    await user.click(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '3')));
    expect(k.getByRole('button', { name: knopf(2) })).toBeEnabled();
    await user.selectOptions(z2.getByLabelText(de.freigaben.ki.produktgruppe), '');
    expect(z2.getByText(de.freigaben.ki.pruef.vk)).toBeInTheDocument();
    expect(k.getByRole('button', { name: knopf(2) })).toBeDisabled();
    await user.type(z2.getByLabelText(de.freigaben.ki.vk), '12');
    await user.click(k.getByRole('button', { name: knopf(2) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    const positionen = (entscheidungen(protokoll)[0]?.body as { positionen: Record<string, unknown>[] }).positionen;
    expect(positionen[1]).toHaveProperty('produktgruppe', null);
    expect(positionen[1]).toMatchObject({ zeile: 2, vk_einzel: 12 });
    expect(positionen[0]).not.toHaveProperty('produktgruppe');
    expect(positionen[2]).toMatchObject({ zeile: 3, weglassen: true });
    expect(positionen[2]).not.toHaveProperty('produktgruppe');
  });

  it('[A-06] zurück auf die vorgeschlagene Gruppe stellt Faktor und VK des Vorschlags wieder her und sendet keine Gruppe', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, freigabe()) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const { k, z } = await zeilen();
    const [, z2] = z as [typeof z[number], typeof z[number]];
    await user.selectOptions(z2.getByLabelText(de.freigaben.ki.produktgruppe), 'steuerung');
    await user.selectOptions(z2.getByLabelText(de.freigaben.ki.produktgruppe), 'leuchten');
    expect(z2.getByLabelText(de.freigaben.ki.vk)).toHaveValue('10,44');
    expect(z2.getByLabelText(de.freigaben.ki.faktor)).toHaveValue('1,45');
    expect(z2.getByText(de.freigaben.ki.gruppeQuelle.vorschlag)).toBeInTheDocument();
    await user.click(k.getByLabelText(de.freigaben.ki.weglassenZeile.replace('{{zeile}}', '3')));
    await user.click(k.getByRole('button', { name: knopf(2) }));
    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    const positionen = (entscheidungen(protokoll)[0]?.body as { positionen: Record<string, unknown>[] }).positionen;
    expect(positionen[1]).not.toHaveProperty('produktgruppe');
  });

  it('[A-06] entschiedene Freigabe zeigt Gruppe mit Namen und Herkunft (nur lesend)', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], freigabe({ status: 'freigegeben' })) });
    appRendern('/freigaben');
    const k = within(await screen.findByTestId('freigabe'));
    const z2 = within(k.getAllByTestId('ki-position')[1] as HTMLElement);
    expect(await z2.findByText(`Leuchten · ${de.freigaben.ki.gruppeQuelle.vorschlag}`)).toBeInTheDocument();
    expect(z2.queryByLabelText(de.freigaben.ki.produktgruppe)).not.toBeInTheDocument();
  });
});

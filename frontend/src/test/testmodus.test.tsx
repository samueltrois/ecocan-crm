// [T-03] Testmodus überall sichtbar: Quelle ist GET /system/adapter (Block P, Scheibe C). Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { AdapterEintrag } from '../api/typen';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

function adapter(dienst: string, extra: Partial<AdapterEintrag> = {}): AdapterEintrag {
  return { dienst, bezeichnung: `Dienst ${dienst}`, adapter: 'test', testmodus: true, bereit: true, kennungen: null, ...extra };
}

function mitAdaptern(liste: AdapterEintrag[], protokoll: TestAnfrage[] = []) {
  apiAttrappe({
    angemeldet: testBenutzer(RECHTE_VERKAUF),
    routen: (a) => {
      protokoll.push(a);
      if (a.pfad === '/system/adapter') return [200, { adapter: liste }];
      if (a.pfad === '/heute-anrufen') return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 20 }];
      return undefined;
    },
  });
}

describe('t03: Testmodus-Band aus GET /system/adapter', () => {
  it('t03: Band erscheint auf jeder Seite, sobald ein Adapter im Testmodus ist; Antippen zeigt welche', async () => {
    const protokoll: TestAnfrage[] = [];
    mitAdaptern(
      [
        adapter('m365'),
        adapter('ki', { adapter: 'ollama', testmodus: false }),
        adapter('telefon'),
        adapter('neuer_dienst', { bezeichnung: 'Neuer Beispieldienst' }),
      ],
      protokoll,
    );
    const user = userEvent.setup();
    appRendern('/heute');
    const band = await screen.findByTestId('testmodus-band');
    expect(band).toHaveTextContent(de.testmodus.bandKurz_other.replace('{{count}}', '3'));
    expect(within(band).queryByTestId('testmodus-liste')).not.toBeInTheDocument();
    const knopf = within(band).getByRole('button', { name: de.testmodus.welche });
    expect(knopf).toHaveAttribute('aria-expanded', 'false');
    await user.click(knopf);
    const liste = within(band).getByTestId('testmodus-liste');
    expect(liste).toHaveTextContent(de.testmodus.dienst.m365);
    expect(liste).toHaveTextContent(de.testmodus.dienst.telefon);
    // unbekannter Dienst: Bezeichnung des Servers
    expect(liste).toHaveTextContent('Neuer Beispieldienst');
    expect(liste).not.toHaveTextContent(de.testmodus.dienst.ki);
    // nur eine Quelle, keine Einzelannahmen mehr
    expect(protokoll.some((a) => a.pfad === '/integrationen/outlook')).toBe(false);
    expect(protokoll.some((a) => a.pfad === '/karte/einstellungen')).toBe(false);
  });

  it('t03: kein Adapter im Testmodus -> kein Band', async () => {
    mitAdaptern([adapter('m365', { adapter: 'graph', testmodus: false }), adapter('geo', { adapter: 'nominatim', testmodus: false })]);
    appRendern('/heute');
    await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument());
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByTestId('testmodus-band')).not.toBeInTheDocument();
  });

  it('t03 t01: Band auch am Handy sichtbar', async () => {
    bildschirmSetzen('handy');
    mitAdaptern([adapter('geo')]);
    appRendern('/heute');
    expect(await screen.findByTestId('testmodus-band')).toBeVisible();
  });
});

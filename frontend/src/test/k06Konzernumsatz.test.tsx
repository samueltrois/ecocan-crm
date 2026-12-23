// [K-06] [W-02] [R-02] Kachel „Konzernumsatz“ in Konzern-Detail (Vertrag Block W, W4; §15.5). Synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { euroText, umsatzMarge, umsatzZeile } from './auswertungdaten';
import { apiAttrappe, appRendern, de, RECHTE_GF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';

const KONZERN = { id: 3, name: 'Muster Holding', notiz: null, anzahl_firmen: 2, name_normalisiert: 'muster' };
const FIRMEN = [testFirma(1, 'Muster Licht GmbH'), testFirma(2, 'Muster Bau GmbH')];

function routen(protokoll: TestAnfrage[], nurSichtbare = false) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/konzerne/3') return [200, KONZERN];
    if (a.pfad === '/konzerne/3/firmen') return [200, { eintraege: FIRMEN, gesamt: 2, seite: 1, pro_seite: 50 }];
    if (a.pfad === '/auswertungen/umsatz-marge' && a.parameter.get('gruppe') === 'konzern') {
      return [200, umsatzMarge([umsatzZeile({ konzern: { id: 3, name: 'Muster Holding' }, ist: 30000, auftragseingang: 30000, umsatz_rechnung: 21000 })], { gruppe: 'konzern', nur_sichtbare_firmen: nurSichtbare })];
    }
    if (a.pfad === '/auswertungen/umsatz-marge' && a.parameter.get('gruppe') === 'kunde') {
      const zeilen = [
        umsatzZeile({ kunde: { id: 1, name: 'Muster Licht GmbH' }, ist: 18000, auftragseingang: 18000, umsatz_rechnung: 13000 }),
        umsatzZeile({ kunde: { id: 2, name: 'Muster Bau GmbH' }, ist: 12000, auftragseingang: 12000, umsatz_rechnung: 8000 }),
      ];
      return [200, umsatzMarge(nurSichtbare ? zeilen.slice(0, 1) : zeilen, { gruppe: 'kunde', nur_sichtbare_firmen: nurSichtbare })];
    }
    return undefined;
  };
}

describe('k06: Konzernumsatz', () => {
  it('[K-06] [W-02] Kachel zeigt Konzernumsatz (Summe) und die Gesellschaften; Anfragen mit gruppe=konzern/kunde und konzern_id', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    appRendern('/konzerne/3');
    const kachel = await screen.findByTestId('konzernumsatz');
    expect(within(kachel).getByRole('heading', { name: de.auswertung.konzern.titel })).toBeInTheDocument();
    expect(await within(kachel).findByTestId('konzernumsatz-ist-wert')).toHaveTextContent(euroText(30000));
    expect(within(kachel).getByTestId('konzernumsatz-andere-wert')).toHaveTextContent(euroText(21000));
    const firmen = await within(kachel).findAllByTestId('konzernumsatz-firma');
    expect(firmen).toHaveLength(2);
    expect(within(firmen[0] as HTMLElement).getByRole('link', { name: 'Muster Licht GmbH' })).toHaveAttribute('href', '/firmen/1');
    expect(firmen[1]).toHaveTextContent(euroText(12000));
    const anfragen = protokoll.filter((a) => a.pfad === '/auswertungen/umsatz-marge');
    expect(anfragen.map((a) => a.parameter.get('gruppe')).sort()).toEqual(['konzern', 'kunde']);
    expect(anfragen.every((a) => a.parameter.get('konzern_id') === '3' && a.parameter.has('gj'))).toBe(true);
  });

  it('[K-06] [R-02] ohne firma.lesen_alle: Hinweis „nur sichtbare Firmen“, nur die sichtbare Gesellschaft', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF.filter((r) => r !== 'firma.lesen_alle')), routen: routen([], true) });
    appRendern('/konzerne/3');
    const kachel = await screen.findByTestId('konzernumsatz');
    expect(await within(kachel).findByTestId('hinweis-nur-sichtbare')).toHaveTextContent(de.auswertung.nurSichtbareFirmen);
    expect(await within(kachel).findAllByTestId('konzernumsatz-firma')).toHaveLength(1);
    expect(kachel).not.toHaveTextContent('Muster Bau GmbH');
  });

  it('[K-06] Geschäftsjahr wählen lädt neu', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_GF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/konzerne/3');
    const kachel = await screen.findByTestId('konzernumsatz');
    const feld = within(kachel).getByLabelText(de.auswertung.geschaeftsjahr) as HTMLSelectElement;
    const vorjahr = String(Number(feld.value) - 1);
    await user.selectOptions(feld, vorjahr);
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/auswertungen/umsatz-marge').at(-1)?.parameter.get('gj')).toBe(vorjahr));
  });

  it('[K-06] [R-02] ohne Auswertungsrecht keine Abfrage und keine Kachel', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: routen(protokoll) });
    appRendern('/konzerne/3');
    expect(await screen.findAllByTestId('konzern-firma')).toHaveLength(2);
    expect(screen.queryByTestId('konzernumsatz')).not.toBeInTheDocument();
    expect(protokoll.some((a) => a.pfad === '/auswertungen/umsatz-marge')).toBe(false);
  });
});

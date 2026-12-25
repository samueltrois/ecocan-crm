// [A-01] [B-01] [R-02] Bestellung aus einem angenommenen Angebot: Bestellvorschlag je Lieferant, Optionen,
// 409 bestellung_vorhanden mit „trotzdem“ (API-Vertrag Block B, gemockt). Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { angebotRouten, testAngebot } from './angebotdaten';
import { ohneEk as bestellOhneEk, testBestellung, testBestellvorschlag } from './bestelldaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite } from './projektdaten';
import { testFirma } from './testdaten';

const RECHTE_OHNE_EK = RECHTE_VERKAUF.filter((r) => r !== 'preise.ek_sehen');
const ANGENOMMEN = testAngebot(5, {
  status: 'angenommen',
  bestellungen: [{ id: 4, nummer: 'B-2627-004', lieferant: { id: 12, name: 'Masten Beispiel GmbH' }, lieferstatus: 'offen' }],
});

function routen(protokoll: TestAnfrage[], o: { mitEk?: boolean; post?: (a: TestAnfrage) => [number, unknown] } = {}) {
  const aus = <T,>(w: T): T => (o.mitEk === false ? bestellOhneEk(w) : w);
  return angebotRouten(protokoll, [ANGENOMMEN, testAngebot(6, { status: 'versendet' })], {
    eigene: (a) => {
      if (a.pfad === '/angebote/5/bestellvorschlag') return [200, aus(testBestellvorschlag())];
      if (a.pfad === '/bestellungen' && a.methode === 'POST') return o.post ? o.post(a) : [201, aus(testBestellung(3, { angebot: { id: 5, nummer: 'A-2627-005', lexware_nummer: null } }))];
      if (a.pfad === '/bestellungen/3') return [200, aus(testBestellung(3))];
      if (a.pfad === '/lieferanten') return [200, [{ id: 13, name: 'Kabel Beispiel KG', ort: 'Linz' }]];
      if (a.pfad === '/dokumente') return [200, seite([])];
      if (a.pfad === '/einstellungen/garantie_monate_standard') return [200, { schluessel: 'garantie_monate_standard', wert: 24 }];
      return undefined;
    },
  });
}

const posts = (p: TestAnfrage[]) => p.filter((a) => a.methode === 'POST' && a.pfad === '/bestellungen');

describe('b01 a01: Bestellung aus dem Angebot', () => {
  it('b01: angenommenes Angebot zeigt vorhandene Bestellungen und „Bestellung anlegen“; Vorschlag je Lieferant mit VK, EK und Optionen; POST aus_angebot', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    const bereich = within(await screen.findByTestId('angebot-bestellungen'));
    expect(bereich.getByRole('link', { name: 'B-2627-004' })).toHaveAttribute('href', '/bestellungen/4');
    await user.click(bereich.getByRole('button', { name: de.bestellungen.anlegen }));
    const dialog = within(await screen.findByTestId('bestellvorschlag'));
    expect(await dialog.findByTestId('annahme-bemerkung')).toHaveTextContent('Bitte mit Option Notlicht');
    const gruppen = dialog.getAllByTestId('vorschlag-gruppe');
    expect(gruppen).toHaveLength(2);
    const erste = within(gruppen[0] as HTMLElement);
    expect(erste.getByTestId('gruppe-vk')).toHaveTextContent(/15\.200,00/);
    expect(erste.getByTestId('gruppe-ek')).toHaveTextContent(/10\.100,00/);
    await user.click(erste.getByRole('checkbox', { name: /Notlichtmodul/ }));
    expect(erste.getByTestId('gruppe-vk')).toHaveTextContent(/16\.400,00/);
    expect(within(gruppen[1] as HTMLElement).getByTestId('gruppe-ek')).toHaveTextContent(de.bestellungen.ausAngebotDialog.ekUnvollstaendig_one.replace('{{anzahl}}', '1'));
    await user.click(erste.getByRole('button', { name: de.bestellungen.ausAngebotDialog.anlegenFuer.replace('{{gruppe}}', 'Leuchten Beispiel AG') }));
    await waitFor(() => expect(posts(protokoll)).toHaveLength(1));
    expect(posts(protokoll)[0]?.body).toEqual({ aus_angebot: { angebot_id: 5, gruppe_lieferant_id: 9, optionen: [81] }, lieferant_firma_id: 9 });
    expect(await screen.findByText(de.bestellungen.angelegt.replace('{{nummer}}', 'B-2627-003'))).toBeInTheDocument();
  });

  it('b01: Gruppe ohne Lieferant verlangt die Wahl des Lieferanten (GET /lieferanten)', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(within(await screen.findByTestId('angebot-bestellungen')).getByRole('button', { name: de.bestellungen.anlegen }));
    const gruppen = await screen.findAllByTestId('vorschlag-gruppe');
    const zweite = within(gruppen[1] as HTMLElement);
    const knopf = zweite.getByRole('button', { name: de.bestellungen.ausAngebotDialog.anlegenFuer.replace('{{gruppe}}', de.bestellungen.ausAngebotDialog.ohneLieferant) });
    await user.click(knopf);
    expect(await zweite.findByText(de.bestellungen.pflicht.lieferant)).toBeInTheDocument();
    await user.type(zweite.getByRole('searchbox', { name: de.bestellungen.felder.lieferant }), 'Kab');
    await user.click(await zweite.findByRole('listitem', { name: de.bestellungen.wahl.waehlen.replace('{{name}}', 'Kabel Beispiel KG') }));
    await user.click(knopf);
    await waitFor(() => expect(posts(protokoll)).toHaveLength(1));
    expect(posts(protokoll)[0]?.body).toEqual({ aus_angebot: { angebot_id: 5, gruppe_lieferant_id: null, optionen: [] }, lieferant_firma_id: 13 });
  });

  it('b01: 409 bestellung_vorhanden – Hinweis mit Link zur Bestellung und „trotzdem anlegen“ sendet trotzdem: true', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, {
        post: (a) =>
          (a.body as { trotzdem?: boolean }).trotzdem
            ? [201, testBestellung(3)]
            : [409, { code: 'bestellung_vorhanden', meldung: 'x', details: { bestellung_id: 4, nummer: 'B-2627-004' } }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(within(await screen.findByTestId('angebot-bestellungen')).getByRole('button', { name: de.bestellungen.anlegen }));
    const erste = within((await screen.findAllByTestId('vorschlag-gruppe'))[0] as HTMLElement);
    await user.click(erste.getByRole('button', { name: de.bestellungen.ausAngebotDialog.anlegenFuer.replace('{{gruppe}}', 'Leuchten Beispiel AG') }));
    const hinweis = within(await erste.findByTestId('bestellung-vorhanden'));
    expect(hinweis.getByRole('link', { name: 'B-2627-004' })).toHaveAttribute('href', '/bestellungen/4');
    await user.click(hinweis.getByRole('button', { name: de.bestellungen.ausAngebotDialog.trotzdem }));
    await waitFor(() => expect(posts(protokoll)).toHaveLength(2));
    expect(posts(protokoll)[1]?.body).toMatchObject({ trotzdem: true, lieferant_firma_id: 9 });
  });

  it('r02 b01: ohne preise.ek_sehen keine EK-Angaben im Vorschlag', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_OHNE_EK), routen: routen([], { mitEk: false }) });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(within(await screen.findByTestId('angebot-bestellungen')).getByRole('button', { name: de.bestellungen.anlegen }));
    await screen.findAllByTestId('vorschlag-gruppe');
    expect(screen.queryByTestId('gruppe-ek')).not.toBeInTheDocument();
    expect(screen.getByTestId('bestellvorschlag')).not.toHaveTextContent(/10\.100/);
  });

  it('b01 r01: nicht angenommen oder ohne bestellung.bearbeiten kein Knopf', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/angebote/6');
    await screen.findByText(/A-2627/);
    expect(screen.queryByTestId('angebot-bestellungen')).not.toBeInTheDocument();
  });
  it('b01: Firma ohne Typ Lieferant – mit firma.bearbeiten „als Lieferant kennzeichnen“ (vorhandene Typen + lieferant), danach neu laden; ohne Recht nur Hinweis', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    let gekennzeichnet = false;
    const vorschlag = () => {
      const v = testBestellvorschlag();
      return { ...v, gruppen: [{ ...v.gruppen[0], lieferant: { id: 9, name: 'Leuchten Beispiel AG', ist_lieferant: gekennzeichnet } }] };
    };
    const basis = routen(protokoll);
    const mitTyp = (a: TestAnfrage): [number, unknown] | undefined => {
      if (a.pfad === '/angebote/5/bestellvorschlag') {
        protokoll.push(a);
        return [200, vorschlag()];
      }
      if (a.pfad === '/firmen/9' && a.methode === 'GET') return [200, testFirma(9, 'Leuchten Beispiel AG', { typen: [{ code: 'interessent', bezeichnung: 'Interessent' }] })];
      if (a.pfad === '/firmen/9' && a.methode === 'PATCH') {
        protokoll.push(a);
        gekennzeichnet = true;
        return [200, testFirma(9, 'Leuchten Beispiel AG')];
      }
      return basis(a);
    };
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: mitTyp });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(within(await screen.findByTestId('angebot-bestellungen')).getByRole('button', { name: de.bestellungen.anlegen }));
    const hinweis = within(await screen.findByTestId('kein-lieferant'));
    await user.click(hinweis.getByRole('button', { name: de.bestellungen.ausAngebotDialog.alsLieferant }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'PATCH' && a.pfad === '/firmen/9')).toHaveLength(1));
    expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ typen: ['interessent', 'lieferant'] });
    await waitFor(() => expect(screen.queryByTestId('kein-lieferant')).not.toBeInTheDocument());
  });

  it('b01 r01: ohne firma.bearbeiten kein Knopf „als Lieferant kennzeichnen“', async () => {
    bildschirmSetzen('pc');
    const basis = routen([]);
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF.filter((r) => r !== 'firma.bearbeiten')),
      routen: (a) => {
        if (a.pfad === '/angebote/5/bestellvorschlag') {
          const v = testBestellvorschlag();
          return [200, { ...v, gruppen: [{ ...v.gruppen[0], lieferant: { id: 9, name: 'Leuchten Beispiel AG', ist_lieferant: false } }] }];
        }
        return basis(a);
      },
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(within(await screen.findByTestId('angebot-bestellungen')).getByRole('button', { name: de.bestellungen.anlegen }));
    const hinweis = await screen.findByTestId('kein-lieferant');
    expect(within(hinweis).queryByRole('button')).not.toBeInTheDocument();
  });
});

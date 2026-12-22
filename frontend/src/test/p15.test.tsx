// [P-15] Outlook-Kalender in den Aufgaben, [P-14] [P-12] Löschen mit Rückfrage (API-Vertrag Block P, Scheibe C, gemockt).
// Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Aufgabe } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite, testAufgabe, testAusschreibung, testProjekt } from './projektdaten';

const MIT_PROJEKT = { projekt: { id: 7, nummer: 'P-2627-007', name: 'Hallenbeleuchtung Nord' } };
const VERKNUEPFT = testAufgabe(1, 'Lichtberechnung schicken', {
  ...MIT_PROJEKT,
  outlook_event_id: 'AAMkBeispiel1',
  outlook_sync_am: '2026-12-22T08:30:00Z',
});
const OHNE = testAufgabe(2, 'Muster bestellen', MIT_PROJEKT);

type Antwort = [number, unknown] | undefined;

function routen(protokoll: TestAnfrage[], extra: (a: TestAnfrage) => Antwort = () => undefined, aufgaben: Aufgabe[] = [VERKNUEPFT, OHNE]) {
  let liste = [...aufgaben];
  return (a: TestAnfrage): Antwort => {
    protokoll.push(a);
    const sonder = extra(a);
    if (sonder) return sonder;
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, testProjekt(7, 'Hallenbeleuchtung Nord')];
    if (a.pfad === '/aufgaben' && a.methode === 'GET') return [200, seite(liste)];
    const loeschen = /^\/aufgaben\/(\d+)$/.exec(a.pfad);
    if (loeschen && a.methode === 'DELETE') {
      liste = liste.filter((x) => x.id !== Number(loeschen[1]));
      return [204, null];
    }
    if (a.pfad === '/integrationen/outlook') return [200, { adapter: 'test', verbunden: false, konto: null, verbunden_am: null, delta: null, ablage: 'nur_crm' }];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);
const ABGLEICH = '/integrationen/outlook/kalender/abgleichen';

describe('p15: Outlook-Kalender in den Aufgaben', () => {
  it('p15: jede Aufgabe zeigt, ob sie mit Outlook verknüpft ist und wann zuletzt abgeglichen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/projekte/7?abschnitt=aufgaben');
    const karten = await screen.findAllByTestId('aufgabe');
    const erste = within(karten[0] as HTMLElement).getByTestId('outlook-status');
    expect(erste).toHaveAttribute('data-verknuepft', 'true');
    expect(erste).toHaveTextContent(de.aufgaben.outlook.verknuepft);
    expect(erste).toHaveTextContent(/22\.12\.2026/);
    const zweite = within(karten[1] as HTMLElement).getByTestId('outlook-status');
    expect(zweite).toHaveAttribute('data-verknuepft', 'false');
    expect(zweite).toHaveTextContent(de.aufgaben.outlook.nichtVerknuepft);
  });

  it('p15: Aufgabe ohne Datum wird nicht abgeglichen (Hinweis statt Status)', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], undefined, [testAufgabe(3, 'Irgendwann', { ...MIT_PROJEKT, faellig_am: null, faellig: null })]),
    });
    appRendern('/projekte/7?abschnitt=aufgaben');
    const karte = await screen.findByTestId('aufgabe');
    expect(within(karte).getByTestId('outlook-status')).toHaveTextContent(de.aufgaben.outlook.ohneDatum);
  });

  it('p15: „Jetzt mit Outlook abgleichen“ ruft den Kalenderabgleich, zeigt das Ergebnis und lädt neu', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, (a) =>
        a.pfad === ABGLEICH && a.methode === 'POST'
          ? [200, { angelegt: 1, aktualisiert: 2, uebernommen: 1, konflikte: 1, in_outlook_geloescht: 0, geloescht_nachgeholt: 0 }]
          : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=aufgaben');
    await screen.findAllByTestId('aufgabe');
    const vorher = anfragen(protokoll, 'GET', '/aufgaben').length;
    await user.click(screen.getByRole('button', { name: de.aufgaben.outlook.abgleichen }));
    const ergebnis = await screen.findByTestId('kalender-ergebnis');
    expect(anfragen(protokoll, 'POST', ABGLEICH)).toHaveLength(1);
    expect(ergebnis).toHaveTextContent(
      de.aufgaben.outlook.ergebnis
        .replace('{{angelegt}}', '1')
        .replace('{{aktualisiert}}', '2')
        .replace('{{uebernommen}}', '1')
        .replace('{{geloescht}}', '0'),
    );
    expect(ergebnis).toHaveTextContent(de.aufgaben.outlook.konflikte_one);
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/aufgaben').length).toBeGreaterThan(vorher));
  });

  it('p15: 409 nicht_verbunden erklärt, dass Outlook zuerst verbunden werden muss, und bietet „Verbinden“ an', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], (a) => (a.pfad === ABGLEICH ? [409, { code: 'nicht_verbunden', meldung: 'x', details: null }] : undefined)),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=aufgaben');
    await screen.findAllByTestId('aufgabe');
    await user.click(screen.getByRole('button', { name: de.aufgaben.outlook.abgleichen }));
    expect(await screen.findByText(de.aufgaben.outlook.nichtVerbunden)).toBeInTheDocument();
    const postfach = within(await screen.findByTestId('outlook-postfach'));
    expect(await postfach.findByRole('button', { name: de.emails.postfach.verbinden })).toBeInTheDocument();
  });

  it('p15: 503 m365_nicht_konfiguriert wird verständlich gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], (a) => (a.pfad === ABGLEICH ? [503, { code: 'm365_nicht_konfiguriert', meldung: 'x', details: null }] : undefined)),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=aufgaben');
    await screen.findAllByTestId('aufgabe');
    await user.click(screen.getByRole('button', { name: de.aufgaben.outlook.abgleichen }));
    expect(await screen.findByText(de.fehler.api.m365_nicht_konfiguriert)).toBeInTheDocument();
  });
});

describe('p15 p14: Aufgabe löschen mit Rückfrage', () => {
  it('p15 p14: Löschen fragt nach; Abbrechen sendet nichts, Bestätigen sendet DELETE /aufgaben/{id} und lädt neu', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=aufgaben');
    await screen.findAllByTestId('aufgabe');
    const knopf = de.aufgaben.loeschenFuer.replace('{{titel}}', 'Lichtberechnung schicken');
    await user.click(screen.getByRole('button', { name: knopf }));
    let dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('Lichtberechnung schicken');
    expect(dialog).toHaveTextContent(de.aufgaben.loeschenOutlook);
    await user.click(within(dialog).getByRole('button', { name: de.allgemein.abbrechen }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(anfragen(protokoll, 'DELETE', '/aufgaben/1')).toHaveLength(0);

    await user.click(screen.getByRole('button', { name: knopf }));
    dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('button', { name: de.aufgaben.loeschen }));
    await waitFor(() => expect(anfragen(protokoll, 'DELETE', '/aufgaben/1')).toHaveLength(1));
    await waitFor(() => expect(screen.getAllByTestId('aufgabe')).toHaveLength(1));
  });

  it('p15 r01: ohne projekt.bearbeiten kein Löschen bei Projektaufgaben', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle', 'firma.bearbeiten']), routen: routen([]) });
    appRendern('/projekte/7?abschnitt=aufgaben');
    await screen.findAllByTestId('aufgabe');
    expect(screen.queryByRole('button', { name: de.aufgaben.loeschenFuer.replace('{{titel}}', 'Lichtberechnung schicken') })).not.toBeInTheDocument();
  });
});

describe('p12: Ausschreibung löschen mit Rückfrage', () => {
  it('p12: Löschen fragt nach und sendet DELETE /ausschreibungen/{id}', async () => {
    const protokoll: TestAnfrage[] = [];
    let liste = [testAusschreibung(1, 'LV Beleuchtung Halle 3'), testAusschreibung(2, 'LV Parkdeck')];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: (a) => {
        protokoll.push(a);
        if (a.pfad === '/projekte/7') return [200, testProjekt(7, 'Hallenbeleuchtung Nord')];
        if (a.pfad === '/ausschreibungen' && a.methode === 'GET') return [200, seite(liste)];
        if (a.pfad === '/ausschreibungen/1' && a.methode === 'DELETE') {
          liste = liste.filter((x) => x.id !== 1);
          return [204, null];
        }
        return undefined;
      },
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=ausschreibungen');
    await screen.findAllByTestId('ausschreibung');
    await user.click(screen.getByRole('button', { name: de.ausschreibungen.loeschenFuer.replace('{{bezeichnung}}', 'LV Beleuchtung Halle 3') }));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('LV Beleuchtung Halle 3');
    await user.click(within(dialog).getByRole('button', { name: de.ausschreibungen.loeschen }));
    await waitFor(() => expect(anfragen(protokoll, 'DELETE', '/ausschreibungen/1')).toHaveLength(1));
    await waitFor(() => expect(screen.getAllByTestId('ausschreibung')).toHaveLength(1));
  });

  it('p12 r01: ohne projekt.bearbeiten kein Löschen', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(['firma.lesen_alle']),
      routen: (a) =>
        a.pfad === '/projekte/7' ? [200, testProjekt(7, 'Hallenbeleuchtung Nord')] : a.pfad === '/ausschreibungen' ? [200, seite([testAusschreibung(1, 'LV Beleuchtung Halle 3')])] : undefined,
    });
    appRendern('/projekte/7?abschnitt=ausschreibungen');
    await screen.findAllByTestId('ausschreibung');
    expect(screen.queryByRole('button', { name: de.ausschreibungen.loeschenFuer.replace('{{bezeichnung}}', 'LV Beleuchtung Halle 3') })).not.toBeInTheDocument();
  });
});

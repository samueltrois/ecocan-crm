import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { angebotRouten, testAngebot } from './angebotdaten';
import { testFirma } from './testdaten';
import { testProjekt } from './projektdaten';

const OHNE_ANGEBOT = RECHTE_VERKAUF.filter((r) => r !== 'angebot.bearbeiten');
const listenAbfragen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/angebote' && a.methode === 'GET');

describe('a01: Angebotsliste und Anlegen', () => {
  it('a01 t01: am PC Tabelle mit Nummer, Firma, Status und Summe; Filter Status, Suche und Sortierung gehen an die API', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten(protokoll, [testAngebot(5, { lexware_nummer: 'AG3459' })]) });
    const user = userEvent.setup();
    appRendern('/angebote');
    expect(await screen.findByRole('heading', { name: de.ansichten.angebote.titel })).toBeInTheDocument();
    const zeile = within(await screen.findByTestId('angebot-zeile'));
    expect(zeile.getByRole('link', { name: 'A-2627-005' })).toHaveAttribute('href', '/angebote/5');
    expect(zeile.getByText('AG3459')).toBeInTheDocument();
    expect(zeile.getByText('Muster Licht GmbH')).toBeInTheDocument();
    expect(zeile.getByText(de.angebote.status.entwurf)).toBeInTheDocument();
    expect(zeile.getByText(/1\.920,36/)).toBeInTheDocument();
    expect(screen.queryByTestId('angebot-karte')).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(de.angebote.felder.status), 'versendet');
    await user.selectOptions(screen.getByLabelText(de.angebote.liste.sortierung), 'gueltig_bis');
    await user.type(screen.getByLabelText(de.angebote.liste.suche), 'AG34');
    await waitFor(() => expect(listenAbfragen(protokoll).at(-1)?.parameter.get('suche')).toBe('AG34'));
    const p = listenAbfragen(protokoll).at(-1)?.parameter;
    expect(p?.getAll('status')).toEqual(['versendet']);
    expect(p?.get('sortierung')).toBe('gueltig_bis');
  });

  it('a01 t01: am Handy Karten statt Tabelle', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], [testAngebot(5)]) });
    appRendern('/angebote');
    const karte = within(await screen.findByTestId('angebot-karte'));
    expect(karte.getByRole('link', { name: 'A-2627-005' })).toBeInTheDocument();
    expect(screen.queryByTestId('angebot-zeile')).not.toBeInTheDocument();
  });

  it('a01 r01: ohne angebot.bearbeiten kein Knopf „Angebot anlegen“ in der Liste', async () => {
    apiAttrappe({ angemeldet: testBenutzer(OHNE_ANGEBOT), routen: angebotRouten([], [testAngebot(5)]) });
    appRendern('/angebote');
    await screen.findByTestId('angebot-zeile');
    expect(screen.queryByRole('link', { name: de.angebote.anlegen })).not.toBeInTheDocument();
  });

  it('a01 r01: /angebote/neu ohne angebot.bearbeiten zeigt „Keine Berechtigung“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(OHNE_ANGEBOT), routen: angebotRouten([], []) });
    appRendern('/angebote/neu');
    expect(await screen.findByText(de.fehler.keineBerechtigung.titel)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.angebote.anlegen })).not.toBeInTheDocument();
  });

  it('a01: Firma-Detail hat den Abschnitt „Angebote“ mit firma_id-Filter und Anlegen mit vorgewählter Firma', async () => {
    const protokoll: TestAnfrage[] = [];
    const firma = testFirma(12, 'Muster Licht GmbH');
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [testAngebot(5)], {
        eigene: (a) => {
          if (a.pfad === '/firmen/12' && a.methode === 'GET') return [200, firma];
          if (a.pfad === '/firmen/12/ansprechpartner') return [200, []];
          if (a.pfad === '/firmen/12/projekte') return [200, []];
          if (a.pfad === '/angebote' && a.methode === 'POST') return [201, testAngebot(9)];
          if (a.pfad === '/angebote/9' && a.methode === 'GET') return [200, testAngebot(9)];
          return undefined;
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/firmen/12?abschnitt=angebote');
    expect(await screen.findByTestId('angebot-zeile')).toBeInTheDocument();
    expect(listenAbfragen(protokoll).at(-1)?.parameter.get('firma_id')).toBe('12');
    await user.click(screen.getByRole('link', { name: de.angebote.anlegen }));
    expect(await screen.findByRole('heading', { name: de.ansichten.angebotAnlegen.titel })).toBeInTheDocument();
    expect(screen.getByText('Muster Licht GmbH')).toBeInTheDocument();
    // [A-02] ohne Projekt ist der Vertriebsweg Pflicht – geprüft vor dem Senden
    await user.click(screen.getByRole('button', { name: de.angebote.anlegen }));
    expect(await screen.findByText(de.fehler.api.vertriebsweg_fehlt)).toBeInTheDocument();
    expect(protokoll.filter((a) => a.methode === 'POST')).toHaveLength(0);
    await waitFor(() => expect(screen.getByLabelText(de.angebote.felder.vertriebsweg, { exact: false })).toHaveTextContent('über Elektriker'));
    await user.selectOptions(screen.getByLabelText(de.angebote.felder.vertriebsweg, { exact: false }), 'elektriker');
    await user.click(screen.getByRole('button', { name: de.angebote.anlegen }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'POST')).toHaveLength(1));
    const body = protokoll.find((a) => a.methode === 'POST')?.body as Record<string, unknown>;
    expect(body).toMatchObject({ firma_id: 12, vertriebsweg: 'elektriker', projekt_id: null });
    // [Z-01] die Nummer vergibt der Server
    expect(body).not.toHaveProperty('nummer');
    expect(await screen.findByText('Angebot A-2627-009 ist angelegt.')).toBeInTheDocument();
  });

  it('a01: unsichtbares oder unbekanntes Angebot zeigt „nicht gefunden“ mit Weg zur Liste (R-02)', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: angebotRouten([], []) });
    appRendern('/angebote/99');
    expect(await screen.findByRole('link', { name: de.angebote.zurListe })).toHaveAttribute('href', '/angebote');
  });

  it('a01: Kopfdaten ändern sendet nur geänderte Felder (z. B. Lexware-Nummer)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [testAngebot(5)], { eigene: (a) => (a.pfad === '/firmen/12/ansprechpartner' ? [200, []] : undefined) }),
    });
    const user = userEvent.setup();
    appRendern('/angebote/5');
    await user.click(await screen.findByRole('button', { name: de.angebote.kopf.bearbeiten }));
    await user.type(screen.getByLabelText(de.angebote.felder.lexwareNummer, { exact: false }), 'AG3459');
    await user.click(within(screen.getByTestId('kopf-formular')).getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.filter((a) => a.methode === 'PATCH')).toHaveLength(1));
    expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ lexware_nummer: 'AG3459' });
  });

  it('a01: Projekt-Detail hat den Abschnitt „Angebote“ mit projekt_id-Filter', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: angebotRouten(protokoll, [testAngebot(5)], { eigene: (a) => (a.pfad === '/projekte/7' ? [200, testProjekt(7, 'Halle Nord')] : undefined) }),
    });
    appRendern('/projekte/7?abschnitt=angebote');
    expect(await screen.findByTestId('angebot-zeile')).toBeInTheDocument();
    expect(listenAbfragen(protokoll).at(-1)?.parameter.get('projekt_id')).toBe('7');
  });
});

// [R-03] [K-01] [K-08] [P-07] [P-13] [T-06] Langsame Verbindung: Solange GET /auswahllisten unterwegs ist, zeigt die
// Oberfläche „Wird geladen …“ und nie „Alle“, „Bitte wählen“ oder eine Id anstelle des echten Werts. Gemockte API.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { apiAttrappe, appRendern, auswahlBereit, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage, type TestRoute } from './hilfen';
import { seite, testProjekt } from './projektdaten';
import { FIRMA_UPDATE, seite as protokollSeite } from './protokolldaten';
import { testFirma } from './testdaten';

const LADEN = de.allgemein.laden;

/** Hält Anfragen an `pfad` zurück, bis die gelieferte Funktion gerufen wird; mit `kaputt` scheitern sie danach. */
function zurueckgehalten(pfad: string, rechte: string[], routen: TestRoute, kaputt = false): () => void {
  const attrappe = apiAttrappe({
    angemeldet: testBenutzer(rechte),
    routen: (a) => (kaputt && a.pfad === pfad ? [500, { code: 'intern', meldung: 'x', details: null }] : routen(a)),
  });
  let freigeben: () => void = () => undefined;
  const tor = new Promise<void>((r) => {
    freigeben = r;
  });
  vi.stubGlobal('fetch', async (eingabe: RequestInfo | URL, init?: RequestInit) => {
    if (new URL(String(eingabe), 'http://test').pathname.endsWith(pfad)) await tor;
    return attrappe(eingabe, init);
  });
  return () => freigeben();
}

const FIRMA = testFirma(5, 'Muster Licht GmbH', {
  status: { code: 'interesse', bezeichnung: 'Interesse' },
  klassifizierung: { code: 'b', bezeichnung: 'B' },
  typen: [{ code: 'lieferant', bezeichnung: 'Lieferant' }],
});
const firmaRouten: TestRoute = (a) => {
  if (a.pfad === '/firmen/5') return [200, FIRMA];
  if (a.pfad === '/firmen/5/ansprechpartner') return [200, []];
  if (a.pfad === '/firmen') return [200, seite([FIRMA])];
  if (a.pfad === '/konzerne') return [200, seite([{ id: 3, name: 'Muster Holding' }])];
  return undefined;
};

describe('r03: Ladezustand der Auswahlfelder', () => {
  it('[K-08] [K-11] [K-01] Stammdaten bearbeiten: gesperrt mit Ladetext, danach die gespeicherten Werte', async () => {
    const freigeben = zurueckgehalten('/auswahllisten', RECHTE_VERKAUF, firmaRouten);
    appRendern('/firmen/5');
    await userEvent.setup().click(await screen.findByRole('button', { name: de.firmaDetail.stammdatenBearbeiten }));
    const status = screen.getByLabelText(de.firmaFormular.status, { exact: false });
    const klasse = screen.getByLabelText(de.firmaFormular.klassifizierung);
    for (const feld of [status, klasse]) {
      expect(feld).toBeDisabled();
      expect(feld).toHaveDisplayValue(LADEN);
    }
    expect(screen.getByTestId('typen-laden')).toHaveTextContent(LADEN);
    freigeben();
    expect(await auswahlBereit(status)).toHaveDisplayValue('Interesse');
    expect(klasse).toHaveDisplayValue('B');
    expect(screen.queryByTestId('typen-laden')).not.toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'Lieferant' })).toBeChecked();
  });

  it('[K-01] [K-08] Firmenliste: eingestellter Filter steht nicht als „Alle“ da', async () => {
    const freigeben = zurueckgehalten('/auswahllisten', RECHTE_VERKAUF, firmaRouten);
    appRendern('/firmen?typ=lieferant');
    const typ = await screen.findByLabelText(de.firmen.filter.typ);
    expect(typ).toBeDisabled();
    expect(typ).toHaveDisplayValue(LADEN);
    freigeben();
    expect(await auswahlBereit(typ)).toHaveDisplayValue('Lieferant');
    expect(screen.getByLabelText(de.firmen.filter.status)).toHaveDisplayValue(de.allgemein.alle);
  });

  it('[K-06] Firmenliste: Konzernfilter wartet auf die Konzerne', async () => {
    const freigeben = zurueckgehalten('/konzerne', RECHTE_VERKAUF, firmaRouten);
    appRendern('/firmen?konzern_id=3');
    const konzern = await screen.findByLabelText(de.firmen.filter.konzern);
    expect(konzern).toHaveDisplayValue(LADEN);
    freigeben();
    expect(await auswahlBereit(konzern)).toHaveDisplayValue('Muster Holding');
  });

  it('[K-09] Firmenliste: „Nur meine“ bleibt ohne Personenliste wählbar, eine bestimmte Person wartet auf den Namen', async () => {
    const freigeben = zurueckgehalten('/benutzer/auswahl', RECHTE_VERKAUF, firmaRouten);
    const ansicht = appRendern('/firmen?betreuer=ich');
    const ich = await screen.findByLabelText(de.firmen.filter.betreuer);
    expect(ich).toBeEnabled();
    expect(ich).toHaveDisplayValue(de.firmen.nurMeine);
    ansicht.unmount();
    appRendern('/firmen?betreuer=2');
    const person = await screen.findByLabelText(de.firmen.filter.betreuer);
    expect(person).toHaveDisplayValue(LADEN);
    freigeben();
    expect(await auswahlBereit(person)).toHaveDisplayValue('Anna Beispiel (AB)');
  });

  it('[R-03] Ladefehler sperrt die Felder nicht dauerhaft', async () => {
    const freigeben = zurueckgehalten('/auswahllisten', RECHTE_VERKAUF, firmaRouten, true);
    appRendern('/firmen');
    const typ = await screen.findByLabelText(de.firmen.filter.typ);
    expect(typ).toBeDisabled();
    freigeben();
    expect(await auswahlBereit(typ)).toHaveDisplayValue(de.allgemein.alle);
  });

  it('[P-07] Verlustgrund: Ladetext statt „Bitte wählen“, danach der gespeicherte Grund', async () => {
    const p = testProjekt(7, 'Halle Nord', {
      phase: { code: 'verloren', bezeichnung: 'Verloren' },
      ist_offen: false,
      verlustgrund: { code: 'preis', bezeichnung: 'Preis zu hoch' },
    });
    const freigeben = zurueckgehalten('/auswahllisten', RECHTE_VERKAUF, (a) => (a.pfad === '/projekte/7' ? [200, p] : undefined));
    appRendern('/projekte/7');
    const verlust = within(await screen.findByTestId('projekt-verlust'));
    await userEvent.setup().click(verlust.getByRole('button', { name: de.projekte.verlust.bearbeiten }));
    const grund = verlust.getByLabelText(de.projekte.verlust.grund, { exact: false });
    expect(grund).toBeDisabled();
    expect(grund).toHaveDisplayValue(LADEN);
    freigeben();
    await auswahlBereit(grund);
    expect(grund).toHaveValue('preis');
    expect(grund).toHaveDisplayValue('Preis zu hoch');
  });

  it('[P-17] Förderung anlegen: Programm gesperrt mit Ladetext, danach wählbar', async () => {
    const freigeben = zurueckgehalten('/auswahllisten', RECHTE_VERKAUF, (a) =>
      a.pfad === '/projekte/7' ? [200, testProjekt(7, 'Halle Nord')] : a.pfad === '/foerderungen' ? [200, seite([])] : undefined,
    );
    appRendern('/projekte/7?abschnitt=foerderungen');
    await userEvent.setup().click(await screen.findByRole('button', { name: de.foerderungen.anlegen }));
    const programm = within(await screen.findByRole('dialog')).getByLabelText(new RegExp(de.foerderungen.felder.programm));
    expect(programm).toBeDisabled();
    expect(programm).toHaveDisplayValue(LADEN);
    freigeben();
    expect(await auswahlBereit(programm)).toHaveDisplayValue(de.allgemein.bitteWaehlen);
    expect(within(programm).getByRole('option', { name: 'Beispielprogramm Licht' })).toBeInTheDocument();
  });

  it.each([
    ['danach geht das Foto mit Kategorie Foto hoch', false, 'foto'],
    ['bei Ladefehler geht es ohne Kategorie hoch', true, null],
  ])('[P-13] [T-01] Foto vor dem Laden aufgenommen: Hochladen wartet, %s', async (_name, kaputt, kategorie) => {
    bildschirmSetzen('handy');
    const protokoll: TestAnfrage[] = [];
    const freigeben = zurueckgehalten('/auswahllisten', RECHTE_VERKAUF, (a) => {
      protokoll.push(a);
      if (a.pfad === '/projekte/7') return [200, testProjekt(7, 'Halle Nord')];
      if (a.pfad === '/dokumente' && a.methode === 'POST') return [201, { id: 22 }];
      if (a.pfad === '/dokumente') return [200, seite([])];
      return undefined;
    }, kaputt);
    const user = userEvent.setup();
    const { container } = appRendern('/projekte/7?abschnitt=dokumente');
    await screen.findByRole('button', { name: de.dokumente.fotoAufnehmen });
    await user.upload(container.querySelector('input[type="file"][capture]') as HTMLInputElement, new File(['jpg'], 'baustelle.jpg', { type: 'image/jpeg' }));
    const hochladen = screen.getByRole('button', { name: de.dokumente.hochladen });
    expect(hochladen).toBeDisabled();
    freigeben();
    await waitFor(() => expect(hochladen).toBeEnabled());
    await user.click(hochladen);
    await waitFor(() => expect(protokoll.some((a) => a.methode === 'POST')).toBe(true));
    expect((protokoll.find((a) => a.methode === 'POST')?.body as FormData).get('kategorie')).toBe(kategorie);
  });

  it('[T-06] Änderungsprotokoll: Ladetext statt Id, danach „Chance → Interesse“', async () => {
    const freigeben = zurueckgehalten('/auswahllisten', ['protokoll.lesen', 'firma.lesen_alle'], (a) =>
      a.pfad === '/protokoll' ? [200, protokollSeite([FIRMA_UPDATE])] : undefined,
    );
    appRendern('/verwaltung/protokoll');
    const zeile = (await screen.findAllByTestId('protokoll-aenderung'))[0] as HTMLElement;
    expect(zeile).toHaveTextContent(`${LADEN} → ${LADEN}`);
    freigeben();
    await waitFor(() => expect(zeile).toHaveTextContent('Chance → Interesse'));
  });
});

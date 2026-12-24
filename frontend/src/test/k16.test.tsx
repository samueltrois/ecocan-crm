import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { RechercheVorschlag } from '../api/typen';
import { apiAttrappe, auswahlBereit, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';

const RECHTE_INNENDIENST = ['firma.lesen_alle', 'firma.anlegen', 'firma.bearbeiten', 'firma.vorschlagen'];

// Synthetische Testdaten (Beispielfirmen des Test-Adapters laut Vertrag)
const PRUEFUNG = { id: 3, uid: 'ATU99000001', gueltig: true, name: 'BEISPIEL LEUCHTEN GMBH', adresse: 'Lichtgasse 1, 1010 Wien', geprueft_am: '2026-12-21T09:00:00Z', adapter: 'test' };
const VORSCHLAG: RechercheVorschlag = {
  daten: {
    name: 'Beispiel Leuchten GmbH',
    strasse: 'Lichtgasse 1',
    plz: '1010',
    ort: 'Wien',
    land: 'AT',
    uid: 'ATU99000001',
    firmenbuchnummer: '999001A',
    telefon: '+4319990001',
    email: 'office@beispiel-leuchten.example',
    website: 'https://beispiel-leuchten.example',
  },
  quelle: 'https://beispiel-leuchten.example/impressum',
  uid_pruefung: PRUEFUNG,
  dublette: null,
  aehnliche: [],
  uebernahme: 'anlegen',
};

function routen(protokoll: TestAnfrage[], vorschlaege: RechercheVorschlag[] = [VORSCHLAG]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/firmen/recherche') return [200, { adapter: 'test', vorschlaege }];
    if (a.pfad === '/firmen/aehnliche') return [200, { suchbegriff_normalisiert: '', treffer: [] }];
    if (a.pfad === '/konzerne') return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 200 }];
    if (a.pfad === '/firmen' && a.methode === 'POST') return [201, testFirma(77, 'Beispiel Leuchten GmbH')];
    if (a.pfad === '/firmenvorschlaege') return [201, { id: 9, typ: 'firma_anlage', status: 'offen' }];
    if (a.pfad === '/firmen/77') return [200, testFirma(77, 'Beispiel Leuchten GmbH')];
    if (a.pfad.startsWith('/uid/')) return [200, { ...PRUEFUNG, id: 4, uid: 'ATU99000002', gueltig: false, name: null, adresse: null }];
    return undefined;
  };
}

async function recherchieren(user: ReturnType<typeof userEvent.setup>, text: string) {
  const bereich = within(await screen.findByTestId('firmen-recherche'));
  await user.type(bereich.getByLabelText(de.recherche.eingabe), text);
  await user.click(bereich.getByRole('button', { name: de.recherche.suchen }));
  return bereich;
}

async function pflichtSetzen(user: ReturnType<typeof userEvent.setup>) {
  await user.selectOptions(await auswahlBereit(screen.getByLabelText(de.firmaFormular.status, { exact: false })), 'interesse');
  fireEvent.change(screen.getByLabelText(de.firmaFormular.naechsterKontakt, { exact: false }), { target: { value: '2027-01-15' } });
}

describe('k16: Firmenanlage aus dem Internet', () => {
  it('k16: Suche nach Website schickt {website}, nach Name {name}; Vorschlag mit UID-Prüfergebnis', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const bereich = await recherchieren(user, 'beispiel-leuchten.example');
    const vorschlag = within(await bereich.findByTestId('recherche-vorschlag'));
    expect(protokoll.find((a) => a.pfad === '/firmen/recherche')?.body).toEqual({ website: 'beispiel-leuchten.example' });
    expect(vorschlag.getByText('Beispiel Leuchten GmbH')).toBeInTheDocument();
    expect(vorschlag.getByTestId('uid-pruefung')).toHaveTextContent(de.recherche.uidGueltig);
    expect(vorschlag.getByTestId('uid-pruefung')).toHaveTextContent('BEISPIEL LEUCHTEN GMBH');
    expect(bereich.getAllByTestId('testmodus-hinweis').length).toBeGreaterThan(0);
    // es wird nichts angelegt, bevor ein Mensch bestätigt
    expect(protokoll.some((a) => a.pfad === '/firmen' && a.methode === 'POST')).toBe(false);

    await user.clear(bereich.getByLabelText(de.recherche.eingabe));
    await recherchieren(user, 'Beispiel Leuchten');
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/firmen/recherche').at(-1)?.body).toEqual({ name: 'Beispiel Leuchten' }));
  });

  it('k16 k02 k03: Übernehmen füllt das Formular; erst Speichern legt an, mit uid_pruefung_id', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const bereich = await recherchieren(user, 'Beispiel');
    await user.click(await bereich.findByRole('button', { name: de.recherche.uebernehmen }));
    expect(screen.getByTestId('recherche-uebernommen')).toBeInTheDocument();
    expect(screen.getByLabelText(de.firmaFormular.name, { exact: false })).toHaveValue('Beispiel Leuchten GmbH');
    expect(screen.getByLabelText(de.firmaFormular.uid)).toHaveValue('ATU99000001');
    expect(protokoll.some((a) => a.pfad === '/firmen' && a.methode === 'POST')).toBe(false);

    await pflichtSetzen(user);
    const speichern = screen.getByRole('button', { name: de.firmaAnlegen.speichern });
    await waitFor(() => expect(speichern).toBeEnabled());
    await user.click(speichern);
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/firmen' && a.methode === 'POST')).toBe(true));
    expect(protokoll.find((a) => a.pfad === '/firmen' && a.methode === 'POST')?.body).toMatchObject({
      name: 'Beispiel Leuchten GmbH',
      uid: 'ATU99000001',
      firmenbuchnummer: '999001A',
      status: 'interesse',
      naechster_kontakt: '2027-01-15',
      uid_pruefung_id: 3,
    });
  });

  it('k16: UID nach Übernahme geändert -> keine uid_pruefung_id, „UID prüfen“ holt eine neue Prüfung', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const bereich = await recherchieren(user, 'Beispiel');
    await user.click(await bereich.findByRole('button', { name: de.recherche.uebernehmen }));
    const uid = screen.getByLabelText(de.firmaFormular.uid);
    await user.clear(uid);
    await user.type(uid, 'ATU99000002');
    const uidBereich = within(screen.getByTestId('uid-bereich'));
    await user.click(uidBereich.getByRole('button', { name: de.recherche.uidPruefen }));
    expect(await uidBereich.findByTestId('uid-pruefung')).toHaveTextContent(de.recherche.uidUngueltig);
    expect(protokoll.some((a) => a.pfad === '/uid/ATU99000002/pruefung')).toBe(true);
    await pflichtSetzen(user);
    const speichern = screen.getByRole('button', { name: de.firmaAnlegen.speichern });
    await waitFor(() => expect(speichern).toBeEnabled());
    await user.click(speichern);
    await waitFor(() => expect(protokoll.find((a) => a.pfad === '/firmen' && a.methode === 'POST')?.body).toMatchObject({ uid: 'ATU99000002', uid_pruefung_id: 4 }));
  });

  it('k16 k02: Dublette sperrt die Übernahme', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen([], [
        {
          ...VORSCHLAG,
          dublette: { code: 'dublette_uid', meldung: 'x', treffer: [{ id: 5, name: 'Beispiel Leuchten GmbH', plz: '1010', ort: 'Wien', aehnlichkeit: 1, sichtbar: true }] },
          uebernahme: 'keine',
        },
      ]),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const bereich = await recherchieren(user, 'Beispiel');
    expect(await bereich.findByTestId('recherche-dublette')).toHaveTextContent(de.recherche.dublette);
    expect(bereich.getByRole('button', { name: de.recherche.uebernehmen })).toBeDisabled();
  });

  it('k16 k04: ohne firma.anlegen wird nach der Übernahme ein Vorschlag mit uid_pruefung_id eingereicht', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, [{ ...VORSCHLAG, uebernahme: 'vorschlagen' }]) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const bereich = await recherchieren(user, 'Beispiel');
    await user.click(await bereich.findByRole('button', { name: de.recherche.uebernehmen }));
    await pflichtSetzen(user);
    const senden = screen.getByRole('button', { name: de.firmaAnlegen.vorschlagSenden });
    await waitFor(() => expect(senden).toBeEnabled());
    await user.click(senden);
    await waitFor(() => expect(protokoll.find((a) => a.pfad === '/firmenvorschlaege')?.body).toMatchObject({ uid_pruefung_id: 3 }));
  });

  it('k16: 503 recherche_nicht_konfiguriert wird verständlich gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: (a) => (a.pfad === '/firmen/recherche' ? [503, { code: 'recherche_nicht_konfiguriert', meldung: 'x', details: { adapter: 'web' } }] : undefined),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    const bereich = await recherchieren(user, 'Beispiel');
    expect(await bereich.findByRole('alert')).toHaveTextContent(de.fehler.api.recherche_nicht_konfiguriert);
  });
});

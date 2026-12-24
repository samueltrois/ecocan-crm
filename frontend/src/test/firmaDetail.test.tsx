import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { AnsprechpartnerAusgabe } from '../api/typen';
import { apiAttrappe, auswahlBereit, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';

// Synthetische Testdaten
const FIRMA = testFirma(5, 'Muster Licht GmbH', {
  status: { code: 'angebot', bezeichnung: 'Angebot' },
  typen: [
    { code: 'kunde', bezeichnung: 'Kunde' },
    { code: 'partner_planer', bezeichnung: 'Partner Planer' },
  ],
  klassifizierung: { code: 'a', bezeichnung: 'A' },
  lead_quelle: { code: 'messe', bezeichnung: 'Messe' },
  telefon: '+431234',
  uid: 'ATU12345678',
});

function ap(id: number, personId: number, name: string, extra: Partial<AnsprechpartnerAusgabe> = {}): AnsprechpartnerAusgabe {
  return {
    beschaeftigung_id: id,
    person: { id: personId, name },
    anrede: null,
    titel: null,
    vorname: null,
    nachname: name,
    mobil: null,
    funktion: 'Einkauf',
    abteilung: null,
    telefon: null,
    email: null,
    ist_hauptkontakt: false,
    von: null,
    bis: null,
    aktuell: true,
    ...extra,
  };
}

const ANSPRECHPARTNER = [
  ap(7, 1, 'Dr. Anna Beispiel', { ist_hauptkontakt: true, telefon: '+43111', mobil: '+43664111' }),
  ap(8, 2, 'Bernd Probe'),
  ap(9, 3, 'Clara Früher', { aktuell: false, von: '2020-01-01', bis: '2025-06-30' }),
];

const seite = (eintraege: unknown[]) => ({ eintraege, gesamt: eintraege.length, seite: 1, pro_seite: 20 });

function routen(protokoll: TestAnfrage[], extra: (a: TestAnfrage) => [number, unknown] | undefined = () => undefined) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    const sonder = extra(a);
    if (sonder) return sonder;
    if (a.pfad === '/firmen/5' && a.methode === 'GET') return [200, FIRMA];
    if (a.pfad === '/firmen/5' && a.methode === 'PATCH') return [200, { ...FIRMA, ...(a.body as object) }];
    if (a.pfad === '/konzerne') return [200, seite([{ id: 3, name: 'Muster Holding', notiz: null, anzahl_firmen: 2 }])];
    if (a.pfad === '/firmen/5/ansprechpartner') return [200, ANSPRECHPARTNER];
    if (a.pfad === '/firmen' && a.methode === 'GET')
      return [200, seite([FIRMA, testFirma(9, 'Neue Heimat GmbH', { plz: '4020', ort: 'Linz' })])];
    if (a.pfad === '/personen' && a.methode === 'POST') return [201, { id: 4, name: 'x', beschaeftigungen: [] }];
    if (a.pfad.endsWith('/firmenwechsel')) return [200, { id: 1, name: 'Dr. Anna Beispiel', beschaeftigungen: [] }];
    if (a.pfad === '/firmen/5/verlauf')
      return [
        200,
        seite([
          {
            id: 1,
            firma: { id: 5, name: FIRMA.name },
            projekt_id: null,
            reklamation_id: null,
            person: { id: 3, name: 'Clara Früher' },
            art: { code: 'telefon', bezeichnung: 'Telefonat' },
            zeitpunkt: '2026-03-01T10:00:00+01:00',
            betreff: 'Altes Gespräch',
            text: 'Mit früherer Ansprechpartnerin',
            quelle: 'manuell',
            erfasst_von: { id: 2, kuerzel: 'TVK', name: 'V' },
          },
        ]),
      ];
    if (a.pfad === '/verlauf' && a.methode === 'POST') return [201, { id: 2 }];
    if (a.pfad === '/dokumente' && a.methode === 'GET')
      return [
        200,
        seite([
          {
            id: 12,
            dateiname: 'Datenblatt Leuchte.pdf',
            mime_typ: 'application/pdf',
            groesse_bytes: 2048,
            sha256: 'a'.repeat(64),
            kategorie: { code: 'datenblatt', bezeichnung: 'Datenblatt' },
            beschreibung: null,
            firma_id: 5,
            projekt_id: null,
            reklamation_id: null,
            hochgeladen_von: { id: 2, kuerzel: 'TVK', name: 'V' },
            hochgeladen_am: '2026-12-01T09:00:00Z',
          },
        ]),
      ];
    if (a.pfad === '/dokumente' && a.methode === 'POST') return [201, { id: 13 }];
    return undefined;
  };
}

async function abschnittOeffnen(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.click(await screen.findByRole('tab', { name }));
}

describe('k01 k06 k08 k11 k12: Firmendetail Stammdaten', () => {
  it('k01 k08 k11 k12: Kopf und Stammdaten zeigen Status, Typen, A/B/C, Lead-Quelle und Telefon', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/firmen/5');
    expect(await screen.findByRole('heading', { level: 1, name: 'Muster Licht GmbH' })).toBeInTheDocument();
    expect(screen.getAllByText('Angebot').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Partner Planer').length).toBeGreaterThan(0);
    expect(screen.getByText('Klasse A')).toBeInTheDocument();
    expect(screen.getByText('Messe')).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: '+431234' })[0]).toHaveAttribute('href', 'tel:+431234');
  });

  it('k06 k08: Bearbeiten sendet nur geänderte Felder (Konzern zuordnen, nächster Kontakt)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    await user.click(await screen.findByRole('button', { name: de.firmaDetail.stammdatenBearbeiten }));
    const konzern = screen.getByLabelText(de.firmaFormular.konzern);
    await waitFor(() => expect(konzern).toHaveTextContent('Muster Holding'));
    await user.selectOptions(konzern, '3');
    fireEvent.change(screen.getByLabelText(de.firmaFormular.naechsterKontakt, { exact: false }), {
      target: { value: '2027-03-01' },
    });
    await user.click(screen.getByRole('button', { name: de.allgemein.speichern }));

    await waitFor(() => expect(protokoll.some((a) => a.methode === 'PATCH')).toBe(true));
    expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ konzern_id: 3, naechster_kontakt: '2027-03-01' });
    expect(await screen.findByRole('status')).toHaveTextContent(de.firmaDetail.gespeichert);
  });

  it('k06: Konzernzuordnung lösen sendet konzern_id null', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, (a) =>
        a.pfad === '/firmen/5' && a.methode === 'GET' ? [200, { ...FIRMA, konzern: { id: 3, name: 'Muster Holding' } }] : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    expect((await screen.findAllByRole('link', { name: 'Muster Holding' }))[0]).toHaveAttribute('href', '/konzerne/3');
    await user.click(screen.getByRole('button', { name: de.firmaDetail.stammdatenBearbeiten }));
    await user.selectOptions(screen.getByLabelText(de.firmaFormular.konzern), '');
    await user.click(screen.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({ konzern_id: null }));
  });

  it('k02: PATCH mit doppelter UID zeigt die Sperre mit der vorhandenen Firma', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], (a) =>
        a.methode === 'PATCH'
          ? [409, { code: 'dublette_uid', meldung: 'x', details: { feld: 'uid', wert: 'ATU99999999', treffer: [{ id: 6, name: 'Andere GmbH', plz: null, ort: null, aehnlichkeit: 1, sichtbar: true }] } }]
          : undefined,
      ),
    });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    await user.click(await screen.findByRole('button', { name: de.firmaDetail.stammdatenBearbeiten }));
    const uid = screen.getByLabelText(de.firmaFormular.uid);
    await user.clear(uid);
    await user.type(uid, 'ATU99999999');
    await user.click(screen.getByRole('button', { name: de.allgemein.speichern }));
    const meldung = await screen.findByRole('alert');
    expect(meldung).toHaveTextContent(de.fehler.api.dublette_uid);
    expect(within(meldung).getByRole('link', { name: 'Andere GmbH' })).toHaveAttribute('href', '/firmen/6');
  });

  it('k08: ohne firma.bearbeiten kein Bearbeiten-Knopf; unbekannte Firma zeigt Hinweis', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.vorschlagen']), routen: routen([]) });
    appRendern('/firmen/5');
    await screen.findByRole('heading', { level: 1, name: 'Muster Licht GmbH' });
    expect(screen.queryByRole('button', { name: de.firmaDetail.stammdatenBearbeiten })).not.toBeInTheDocument();
  });

  it('k08: nicht sichtbare Firma (404, R-02) zeigt „nicht gefunden“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/firmen/999');
    expect(await screen.findByRole('alert')).toHaveTextContent(de.fehler.api.nicht_gefunden);
  });
});

describe('k05 k07: Ansprechpartner', () => {
  it('k05: zeigt aktuelle und ehemalige Ansprechpartner mit Telefon-Links', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    await abschnittOeffnen(user, de.firmaDetail.abschnitte.ansprechpartner);

    const aktuelle = within(await screen.findByTestId('aktuelle-ansprechpartner'));
    expect(aktuelle.getByText('Dr. Anna Beispiel')).toBeInTheDocument();
    expect(aktuelle.getByText('Bernd Probe')).toBeInTheDocument();
    expect(aktuelle.getByText(de.ansprechpartner.hauptkontakt)).toBeInTheDocument();
    expect(aktuelle.getByRole('link', { name: 'Dr. Anna Beispiel anrufen' })).toHaveAttribute('href', 'tel:+43111');
    const ehemalige = within(screen.getByTestId('ehemalige-ansprechpartner'));
    expect(ehemalige.getByText('Clara Früher')).toBeInTheDocument();
    expect(ehemalige.getByText(/30\.06\.2025/)).toBeInTheDocument();
    expect(ehemalige.queryByRole('button', { name: /Firmenwechsel/ })).not.toBeInTheDocument();
    expect(protokoll.find((a) => a.pfad === '/firmen/5/ansprechpartner')?.parameter.get('ehemalige')).toBe('true');
  });

  it('k05: neuer Ansprechpartner wird als Person mit Beschäftigung bei dieser Firma angelegt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    await abschnittOeffnen(user, de.firmaDetail.abschnitte.ansprechpartner);
    await user.click(await screen.findByRole('button', { name: de.ansprechpartner.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(de.ansprechpartner.felder.vorname), 'Dora');
    await user.type(dialog.getByLabelText(de.ansprechpartner.felder.nachname, { exact: false }), 'Neu');
    await user.type(dialog.getByLabelText(de.ansprechpartner.felder.funktion), 'Technik');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));

    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/personen' && a.methode === 'POST')).toBe(true));
    expect(protokoll.find((a) => a.pfad === '/personen')?.body).toMatchObject({
      vorname: 'Dora',
      nachname: 'Neu',
      beschaeftigung: { firma_id: 5, funktion: 'Technik', ist_hauptkontakt: false },
    });
  });

  it('k07: Firmenwechsel sendet dieselbe Person mit Beschäftigung und neuer Firma', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    await abschnittOeffnen(user, de.firmaDetail.abschnitte.ansprechpartner);
    await user.click(await screen.findByRole('button', { name: 'Firmenwechsel für Dr. Anna Beispiel' }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByText(/Verlauf bleibt bei Muster Licht GmbH/)).toBeInTheDocument();
    await user.type(dialog.getByLabelText(de.ansprechpartner.neueFirmaSuchen), 'Heimat');
    // die bisherige Firma wird nicht angeboten
    await user.click(await dialog.findByLabelText(/Neue Heimat GmbH/));
    expect(dialog.queryByLabelText(/^Muster Licht GmbH/)).not.toBeInTheDocument();
    fireEvent.change(dialog.getByLabelText(de.ansprechpartner.wechselDatum), { target: { value: '2027-02-01' } });
    await user.click(dialog.getByRole('button', { name: de.ansprechpartner.wechselBestaetigen }));

    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/personen/1/firmenwechsel')).toBe(true));
    expect(protokoll.find((a) => a.pfad === '/personen/1/firmenwechsel')?.body).toEqual({
      neue_firma_id: 9,
      beschaeftigung_id: 7,
      datum: '2027-02-01',
      funktion: null,
    });
    const meldung = await screen.findByRole('status');
    expect(within(meldung).getByRole('link', { name: 'Neue Heimat GmbH' })).toHaveAttribute('href', '/firmen/9?abschnitt=ansprechpartner');
  });

  it('k05: ohne firma.bearbeiten weder Anlegen noch Firmenwechsel', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.vorschlagen']), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    await abschnittOeffnen(user, de.firmaDetail.abschnitte.ansprechpartner);
    await screen.findByText('Bernd Probe');
    expect(screen.queryByRole('button', { name: de.ansprechpartner.anlegen })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Firmenwechsel/ })).not.toBeInTheDocument();
  });
});

describe('k10: Kontaktverlauf', () => {
  it('k10 k07: zeigt den Verlauf (auch mit früheren Ansprechpartnern) und speichert eine neue Notiz', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=verlauf');

    const eintrag = within(await screen.findByTestId('verlauf-eintrag'));
    expect(eintrag.getByText('Altes Gespräch')).toBeInTheDocument();
    expect(eintrag.getByText('mit Clara Früher')).toBeInTheDocument();
    expect(eintrag.getByText('Telefonat')).toBeInTheDocument();

    await user.type(screen.getByLabelText(de.verlauf.text), 'Angebot besprochen, Rückruf Freitag');
    await user.click(screen.getByRole('button', { name: de.verlauf.speichern }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/verlauf' && a.methode === 'POST')).toBe(true));
    expect(protokoll.find((a) => a.pfad === '/verlauf')?.body).toEqual({
      firma_id: 5,
      person_id: null,
      art: 'notiz',
      betreff: null,
      text: 'Angebot besprochen, Rückruf Freitag',
    });
    // danach neu geladen
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/firmen/5/verlauf')).toHaveLength(2));
  });

  it('k10: leere Notiz wird nicht gesendet', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=verlauf');
    await user.click(await screen.findByRole('button', { name: de.verlauf.speichern }));
    expect(await screen.findByText(de.fehler.api.inhalt_fehlt)).toBeInTheDocument();
    expect(protokoll.some((a) => a.pfad === '/verlauf')).toBe(false);
  });
});

describe('k13: Dokumente je Firma', () => {
  it('k13: Liste mit Download-Link', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/firmen/5?abschnitt=dokumente');
    const dok = within(await screen.findByTestId('dokument'));
    expect(dok.getByRole('link', { name: 'Datenblatt Leuchte.pdf' })).toHaveAttribute('href', '/api/v1/dokumente/12/datei');
    expect(dok.getByRole('link', { name: 'Datenblatt Leuchte.pdf herunterladen' })).toHaveAttribute('download', 'Datenblatt Leuchte.pdf');
    expect(dok.getByText('Datenblatt')).toBeInTheDocument();
  });

  async function hochladen(protokoll: TestAnfrage[], extra?: (a: TestAnfrage) => [number, unknown] | undefined) {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, extra) });
    const user = userEvent.setup();
    const { container } = appRendern('/firmen/5?abschnitt=dokumente');
    await screen.findByTestId('dokument');
    const eingabe = container.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(eingabe, new File(['%PDF-1.4 test'], 'Plan.pdf', { type: 'application/pdf' }));
    await user.selectOptions(await auswahlBereit(screen.getByLabelText(de.dokumente.kategorie)), 'plan');
    await user.click(screen.getByRole('button', { name: de.dokumente.hochladen }));
  }

  it('k13: Hochladen sendet multipart mit Datei, firma_id und Kategorie', async () => {
    const protokoll: TestAnfrage[] = [];
    await hochladen(protokoll);
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/dokumente' && a.methode === 'POST')).toBe(true));
    const body = protokoll.find((a) => a.methode === 'POST')?.body;
    expect(body).toBeInstanceOf(FormData);
    const formular = body as FormData;
    expect((formular.get('datei') as File).name).toBe('Plan.pdf');
    expect(formular.get('firma_id')).toBe('5');
    expect(formular.get('kategorie')).toBe('plan');
  });

  it('k13: 413 meldet „zu groß“ mit erlaubter Größe', async () => {
    await hochladen([], (a) =>
      a.methode === 'POST' ? [413, { code: 'datei_zu_gross', meldung: 'x', details: { max_bytes: 25 * 1024 * 1024 } }] : undefined,
    );
    expect(await screen.findByRole('alert')).toHaveTextContent('Die Datei ist zu groß. Erlaubt sind höchstens 25 MB.');
  });

  it('k13: 413 ohne JSON (vom Proxy) wird trotzdem verständlich gemeldet', async () => {
    await hochladen([], (a) => (a.methode === 'POST' ? [413, null] : undefined));
    expect(await screen.findByRole('alert')).toHaveTextContent(de.fehler.api.datei_zu_gross);
  });

  it('k13: 409 meldet, dass die Datei schon abgelegt ist', async () => {
    await hochladen([], (a) =>
      a.methode === 'POST'
        ? [409, { code: 'dokument_doppelt', meldung: 'x', details: { dokument_id: 12, dateiname: 'Datenblatt Leuchte.pdf' } }]
        : undefined,
    );
    const meldung = await screen.findByRole('alert');
    expect(meldung).toHaveTextContent(de.fehler.api.dokument_doppelt);
    expect(meldung).toHaveTextContent('Schon abgelegt als „Datenblatt Leuchte.pdf“.');
  });

  it('k13: ohne firma.bearbeiten kein Hochladen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.vorschlagen']), routen: routen([]) });
    appRendern('/firmen/5?abschnitt=dokumente');
    await screen.findByTestId('dokument');
    expect(screen.queryByRole('button', { name: de.dokumente.hochladen })).not.toBeInTheDocument();
  });
});

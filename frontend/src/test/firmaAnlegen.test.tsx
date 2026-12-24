import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { AehnlicheFirma } from '../api/typen';
import { apiAttrappe, auswahlBereit, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';

const RECHTE_INNENDIENST = ['firma.lesen_alle', 'firma.anlegen', 'firma.bearbeiten', 'firma.vorschlagen'];

// Synthetische Treffer
const MUSTER: AehnlicheFirma = { id: 5, name: 'Muster Licht GmbH', plz: '1010', ort: 'Wien', aehnlichkeit: 0.92, sichtbar: true };
const VERBORGEN: AehnlicheFirma = { id: null, name: 'Muster Licht KG', plz: '8010', ort: 'Graz', aehnlichkeit: 0.81, sichtbar: false };

interface Optionen {
  aehnliche?: (name: string) => AehnlicheFirma[];
  post?: (a: TestAnfrage) => [number, unknown];
}

function routen(protokoll: TestAnfrage[], o: Optionen = {}) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/firmen/aehnliche') {
      const name = a.parameter.get('name') ?? '';
      return [200, { suchbegriff_normalisiert: name.toLowerCase(), treffer: o.aehnliche?.(name) ?? [] }];
    }
    if ((a.pfad === '/firmen' || a.pfad === '/firmenvorschlaege') && a.methode === 'POST') {
      return o.post?.(a) ?? [201, a.pfad === '/firmen' ? testFirma(77, 'Neu GmbH') : { id: 9, typ: 'firma_anlage', status: 'offen' }];
    }
    if (a.pfad === '/konzerne') {
      return [200, { eintraege: [], gesamt: 0, seite: 1, pro_seite: 200 }];
    }
    if (a.pfad === '/firmen/77') {
      return [200, testFirma(77, 'Neu GmbH')];
    }
    return undefined;
  };
}

async function pflichtfelderAusfuellen(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.type(await screen.findByLabelText(de.firmaFormular.name, { exact: false }), name);
  await user.selectOptions(await auswahlBereit(screen.getByLabelText(de.firmaFormular.status, { exact: false })), 'interesse');
  fireEvent.change(screen.getByLabelText(de.firmaFormular.naechsterKontakt, { exact: false }), {
    target: { value: '2027-01-15' },
  });
}

const posts = (p: TestAnfrage[]) => p.filter((a) => a.methode === 'POST');
const speichernKnopf = () => screen.getByRole('button', { name: de.firmaAnlegen.speichern });

describe('k03: ähnliche Firmen beim Tippen', () => {
  it('k03: zeigt ähnliche Firmen entprellt; Speichern erst nach ausdrücklicher Bestätigung', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen(protokoll, { aehnliche: () => [MUSTER, VERBORGEN] }),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await pflichtfelderAusfuellen(user, 'Muster Licht');

    const liste = await screen.findByTestId('aehnliche-treffer');
    expect(within(liste).getByRole('link', { name: 'Muster Licht GmbH' })).toHaveAttribute('href', '/firmen/5');
    // nicht sichtbarer Treffer (R-02) nur als Text, ohne Link
    expect(within(liste).getByText('Muster Licht KG')).toBeInTheDocument();
    expect(within(liste).queryByRole('link', { name: 'Muster Licht KG' })).not.toBeInTheDocument();
    expect(within(liste).getByText(de.treffer.nichtSichtbar)).toBeInTheDocument();
    // entprellt: nicht je Tastendruck angefragt
    const anfragen = protokoll.filter((a) => a.pfad === '/firmen/aehnliche');
    expect(anfragen.length).toBeLessThan(4);
    expect(anfragen[anfragen.length - 1]?.parameter.get('name')).toBe('Muster Licht');

    expect(speichernKnopf()).toBeDisabled();
    await user.click(screen.getByLabelText(de.firmaAnlegen.bestaetigen));
    expect(speichernKnopf()).toBeEnabled();
    await user.click(speichernKnopf());

    await waitFor(() => expect(posts(protokoll)).toHaveLength(1));
    expect(posts(protokoll)[0]?.pfad).toBe('/firmen');
    expect(posts(protokoll)[0]?.body).toMatchObject({ name: 'Muster Licht', aehnliche_bestaetigt: true });
  });

  it('k03: ändert sich der Name nach der Bestätigung, muss neu bestätigt werden', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen(protokoll, { aehnliche: () => [MUSTER] }),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await pflichtfelderAusfuellen(user, 'Muster Licht');
    await user.click(await screen.findByLabelText(de.firmaAnlegen.bestaetigen));
    expect(speichernKnopf()).toBeEnabled();

    await user.type(screen.getByLabelText(de.firmaFormular.name, { exact: false }), ' Nord');
    const checkbox = await screen.findByLabelText(de.firmaAnlegen.bestaetigen);
    expect(checkbox).not.toBeChecked();
    expect(speichernKnopf()).toBeDisabled();
  });

  it('k03 k08: ohne Treffer wird mit aehnliche_bestaetigt=false gespeichert; Typen mehrfach (k01)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await pflichtfelderAusfuellen(user, 'Ganz Neu');
    await user.click(screen.getByLabelText('Kunde'));
    await user.click(screen.getByLabelText('Lieferant'));
    expect(await screen.findByText(de.firmaAnlegen.keineAehnlichen)).toBeInTheDocument();
    await user.click(speichernKnopf());

    await waitFor(() => expect(posts(protokoll)).toHaveLength(1));
    expect(posts(protokoll)[0]?.body).toMatchObject({
      name: 'Ganz Neu',
      status: 'interesse',
      naechster_kontakt: '2027-01-15',
      typen: ['kunde', 'lieferant'],
      aehnliche_bestaetigt: false,
    });
    // weiter zur neuen Firma: das Formular verschwindet
    await waitFor(() => expect(screen.queryByLabelText(de.firmaFormular.name, { exact: false })).not.toBeInTheDocument());
  });

  it('k03: 409 aehnliche_firmen vom Server zeigt Treffer und verlangt Bestätigung, dann erneuter Versuch', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen(protokoll, {
        post: (a) =>
          (a.body as { aehnliche_bestaetigt: boolean }).aehnliche_bestaetigt
            ? [201, testFirma(77, 'Neu GmbH')]
            : [409, { code: 'aehnliche_firmen', meldung: 'x', details: { treffer: [MUSTER] } }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await pflichtfelderAusfuellen(user, 'Mustr');
    await screen.findByText(de.firmaAnlegen.keineAehnlichen);
    await user.click(speichernKnopf());

    expect(await screen.findByTestId('aehnliche-treffer')).toHaveTextContent('Muster Licht GmbH');
    expect(speichernKnopf()).toBeDisabled();
    await user.click(screen.getByLabelText(de.firmaAnlegen.bestaetigen));
    await user.click(speichernKnopf());
    await waitFor(() => expect(posts(protokoll)).toHaveLength(2));
    expect(posts(protokoll)[1]?.body).toMatchObject({ aehnliche_bestaetigt: true });
  });

  it('k03: schlägt die Ähnlichkeitsprüfung fehl, steht das da (nicht „keine ähnlichen“)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: (a) =>
        a.pfad === '/firmen/aehnliche' ? [500, { code: 'serverfehler', meldung: 'x', details: null }] : routen(protokoll)(a),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await pflichtfelderAusfuellen(user, 'Muster');
    expect(await screen.findByText(de.firmaAnlegen.aehnlicheFehler)).toBeInTheDocument();
    expect(screen.queryByText(de.firmaAnlegen.keineAehnlichen)).not.toBeInTheDocument();
  });

  it('k08: ohne Status und nächsten Kontakt wird nicht gesendet', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await user.type(await screen.findByLabelText(de.firmaFormular.name, { exact: false }), 'Ohne Status');
    await screen.findByText(de.firmaAnlegen.keineAehnlichen);
    await user.click(speichernKnopf());
    expect(await screen.findAllByText(de.firmaFormular.pflicht)).toHaveLength(2);
    expect(posts(protokoll)).toHaveLength(0);
  });
});

describe('k02: Dublettenschutz UID, Firmenbuchnummer, Gemeinde', () => {
  it.each([
    ['dublette_uid', de.fehler.api.dublette_uid],
    ['dublette_firmenbuchnummer', de.fehler.api.dublette_firmenbuchnummer],
    ['dublette_gemeinde', de.fehler.api.dublette_gemeinde],
  ])('k02: 409 %s sperrt und zeigt die vorhandene Firma', async (code, text) => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen(protokoll, {
        post: () => [409, { code, meldung: 'x', details: { feld: 'uid', wert: 'ATU12345678', treffer: [MUSTER] } }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await pflichtfelderAusfuellen(user, 'Andere Firma');
    await user.type(screen.getByLabelText(de.firmaFormular.uid), 'ATU12345678');
    await screen.findByText(de.firmaAnlegen.keineAehnlichen);
    await user.click(speichernKnopf());

    const meldung = await screen.findByRole('alert');
    expect(meldung).toHaveTextContent(text);
    expect(within(meldung).getByRole('link', { name: 'Muster Licht GmbH' })).toHaveAttribute('href', '/firmen/5');
    // keine Bestätigung, die die Sperre aufheben könnte
    expect(screen.queryByLabelText(de.firmaAnlegen.bestaetigen)).not.toBeInTheDocument();
  });
});

describe('k04: Verkäufer schlagen vor, Innendienst legt an', () => {
  it('k04: ohne firma.anlegen heißt die Aktion „Firma vorschlagen“ und geht an POST /firmenvorschlaege', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    expect(await screen.findByRole('heading', { level: 1, name: de.firmaAnlegen.aktionVorschlagen })).toBeInTheDocument();
    expect(screen.getByTestId('vorschlag-hinweis')).toHaveTextContent(de.firmaAnlegen.vorschlagHinweis);

    await pflichtfelderAusfuellen(user, 'Tipp Firma');
    await screen.findByText(de.firmaAnlegen.keineAehnlichen);
    await user.click(screen.getByRole('button', { name: de.firmaAnlegen.vorschlagSenden }));

    await waitFor(() => expect(posts(protokoll)).toHaveLength(1));
    expect(posts(protokoll)[0]?.pfad).toBe('/firmenvorschlaege');
    expect(await screen.findByRole('status')).toHaveTextContent('wird vom Innendienst freigegeben');
  });

  it('k04: offener Vorschlag für dieselbe Firma wird gemeldet', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], { post: () => [409, { code: 'vorschlag_vorhanden', meldung: 'x', details: { freigabe_id: 3 } }] }),
    });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await pflichtfelderAusfuellen(user, 'Tipp Firma');
    await screen.findByText(de.firmaAnlegen.keineAehnlichen);
    await user.click(screen.getByRole('button', { name: de.firmaAnlegen.vorschlagSenden }));
    expect(await screen.findByRole('alert')).toHaveTextContent(de.fehler.api.vorschlag_vorhanden);
  });

  it('k04: mit firma.anlegen heißt die Aktion „Firma anlegen“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen([]) });
    appRendern('/firmen/neu');
    expect(await screen.findByRole('heading', { level: 1, name: de.firmaAnlegen.aktionAnlegen })).toBeInTheDocument();
    expect(screen.queryByTestId('vorschlag-hinweis')).not.toBeInTheDocument();
  });

  it('k04: ohne firma.anlegen und ohne firma.vorschlagen kein Formular und kein Menüpunkt', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['auswertung.eigene']), routen: routen([]) });
    appRendern('/firmen/neu');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
    expect(screen.queryByLabelText(de.firmaFormular.name, { exact: false })).not.toBeInTheDocument();
    const leiste = within(screen.getByTestId('seitenleiste'));
    expect(leiste.queryByRole('link', { name: de.firmaAnlegen.aktionAnlegen })).not.toBeInTheDocument();
    expect(leiste.queryByRole('link', { name: de.firmaAnlegen.aktionVorschlagen })).not.toBeInTheDocument();
  });

  it('k04: Menüpunkt heißt für Verkauf „Firma vorschlagen“, für den Innendienst „Firma anlegen“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const { unmount } = appRendern('/firmen');
    let leiste = within(await screen.findByTestId('seitenleiste'));
    expect(leiste.getByRole('link', { name: de.firmaAnlegen.aktionVorschlagen })).toHaveAttribute('href', '/firmen/neu');
    expect(leiste.queryByRole('link', { name: de.firmaAnlegen.aktionAnlegen })).not.toBeInTheDocument();
    unmount();

    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen([]) });
    appRendern('/firmen');
    leiste = within(await screen.findByTestId('seitenleiste'));
    expect(leiste.getByRole('link', { name: de.firmaAnlegen.aktionAnlegen })).toHaveAttribute('href', '/firmen/neu');
    expect(leiste.queryByRole('link', { name: de.firmaAnlegen.aktionVorschlagen })).not.toBeInTheDocument();
  });

  it('k04 t01: am Handy steht „Firma vorschlagen“ unter „Mehr“', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    const user = userEvent.setup();
    appRendern('/firmen');
    await user.click(await screen.findByRole('button', { name: de.navigation.mehr }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByRole('link', { name: de.firmaAnlegen.aktionVorschlagen })).toBeInTheDocument();
  });
});

describe('k09 r02: Betreuer im Firmenformular', () => {
  it('k09 r02: Betreuer aus GET /benutzer/auswahl wählen, geht als betreuer_id mit', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/neu');
    await pflichtfelderAusfuellen(user, 'Betreut GmbH');
    const feld = screen.getByLabelText(de.firmaFormular.betreuer);
    await waitFor(() => expect(feld).toHaveTextContent('Anna Beispiel (AB)'));
    await user.selectOptions(feld, '2');
    await waitFor(() => expect(speichernKnopf()).toBeEnabled());
    await user.click(speichernKnopf());
    await waitFor(() => expect(posts(protokoll).find((a) => a.pfad === '/firmen')?.body).toMatchObject({ betreuer_id: 2 }));
  });
});

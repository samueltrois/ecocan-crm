import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { AehnlicheFirma, FreigabeAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const RECHTE_INNENDIENST = ['firma.lesen_alle', 'firma.anlegen', 'firma.bearbeiten'];

// Synthetische Testdaten
function vorschlag(id: number, name: string, extra: Partial<FreigabeAusgabe> = {}): FreigabeAusgabe {
  return {
    id,
    typ: 'firma_anlage',
    status: 'offen',
    erforderliches_recht: 'firma.anlegen',
    daten: { name, status: 'interesse', naechster_kontakt: '2027-01-15', typen: ['kunde'], uid: 'ATU12345678', plz: '1010', ort: 'Wien' },
    bezug_tabelle: null,
    bezug_id: null,
    ergebnis_tabelle: null,
    ergebnis_id: null,
    beantragt_von: { id: 2, kuerzel: 'TVK', name: 'Viktor Probe' },
    beantragt_am: '2026-12-20T08:00:00Z',
    entschieden_von: null,
    entschieden_am: null,
    kommentar: null,
    ...extra,
  };
}

const AEHNLICH: AehnlicheFirma = { id: 5, name: 'Tipp Firma GmbH', plz: '1010', ort: 'Wien', aehnlichkeit: 0.9, sichtbar: true };

function routen(
  protokoll: TestAnfrage[],
  o: { aehnliche?: AehnlicheFirma[]; entscheiden?: (a: TestAnfrage) => [number, unknown] } = {},
) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/freigaben') {
      return [200, { eintraege: [vorschlag(1, 'Tipp Firma')], gesamt: 1, seite: 1, pro_seite: 20 }];
    }
    if (a.pfad === '/firmen/aehnliche') {
      return [200, { suchbegriff_normalisiert: 'x', treffer: o.aehnliche ?? [] }];
    }
    if (a.pfad === '/freigaben/1/entscheiden') {
      if (o.entscheiden) return o.entscheiden(a);
      const body = a.body as { entscheidung: string };
      return [
        200,
        vorschlag(1, 'Tipp Firma', {
          status: body.entscheidung === 'freigeben' ? 'freigegeben' : 'abgelehnt',
          ergebnis_tabelle: body.entscheidung === 'freigeben' ? 'firma' : null,
          ergebnis_id: body.entscheidung === 'freigeben' ? 42 : null,
        }),
      ];
    }
    return undefined;
  };
}

const entscheidungen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/freigaben/1/entscheiden');

describe('k04: Freigaben von Firmenvorschlägen', () => {
  it('k04: zeigt offene Firmenvorschläge mit Antragsteller', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    appRendern('/freigaben');
    const karte = within(await screen.findByTestId('freigabe'));
    expect(karte.getByText('Tipp Firma')).toBeInTheDocument();
    expect(karte.getByText(/Viktor Probe/)).toBeInTheDocument();
    expect(karte.getByText(/ATU12345678/)).toBeInTheDocument();
    const p = protokoll.find((a) => a.pfad === '/freigaben')?.parameter;
    expect(p?.get('status')).toBe('offen');
    expect(p?.get('typ')).toBe('firma_anlage');
  });

  it('k04: Freigeben mit Kommentar sendet die Entscheidung und verlinkt die neue Firma', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await screen.findByTestId('freigabe');
    await waitFor(() => expect(screen.getByRole('button', { name: de.freigaben.freigeben })).toBeEnabled());
    await user.type(screen.getByLabelText(de.freigaben.kommentar), 'Passt');
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));

    await waitFor(() => expect(entscheidungen(protokoll)).toHaveLength(1));
    expect(entscheidungen(protokoll)[0]?.body).toEqual({ entscheidung: 'freigeben', kommentar: 'Passt', aehnliche_bestaetigt: false });
    const meldung = await screen.findByRole('status');
    expect(within(meldung).getByRole('link', { name: de.freigaben.zurFirma })).toHaveAttribute('href', '/firmen/42');
  });

  it('k04: Ablehnen sendet entscheidung=ablehnen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await user.click(await screen.findByRole('button', { name: de.freigaben.ablehnen }));
    await waitFor(() => expect(entscheidungen(protokoll)[0]?.body).toMatchObject({ entscheidung: 'ablehnen' }));
    expect(await screen.findByRole('status')).toHaveTextContent('„Tipp Firma“ ist abgelehnt.');
  });

  it('k03 k04: bei ähnlichen Firmen muss die entscheidende Person bestätigen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST), routen: routen(protokoll, { aehnliche: [AEHNLICH] }) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    expect(await screen.findByTestId('freigabe-aehnliche')).toHaveTextContent('Tipp Firma GmbH');
    expect(screen.getByRole('button', { name: de.freigaben.freigeben })).toBeDisabled();
    await user.click(screen.getByLabelText(de.freigaben.bestaetigen));
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));
    await waitFor(() => expect(entscheidungen(protokoll)[0]?.body).toMatchObject({ aehnliche_bestaetigt: true }));
  });

  it('k03 k04: 409 aehnliche_firmen beim Freigeben zeigt Treffer und verlangt Bestätigung', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen(protokoll, {
        entscheiden: () => [409, { code: 'aehnliche_firmen', meldung: 'x', details: { treffer: [AEHNLICH] } }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await screen.findByTestId('freigabe');
    await waitFor(() => expect(screen.getByRole('button', { name: de.freigaben.freigeben })).toBeEnabled());
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));
    expect(await screen.findByTestId('freigabe-aehnliche')).toHaveTextContent('Tipp Firma GmbH');
    expect(screen.getByRole('alert')).toHaveTextContent(de.fehler.api.aehnliche_firmen);
    expect(screen.getByRole('button', { name: de.freigaben.freigeben })).toBeDisabled();
  });

  it('k02 k04: 409 dublette_uid beim Freigeben zeigt die Sperre mit der vorhandenen Firma', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen([], {
        entscheiden: () => [409, { code: 'dublette_uid', meldung: 'x', details: { feld: 'uid', wert: 'ATU12345678', treffer: [AEHNLICH] } }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await screen.findByTestId('freigabe');
    await waitFor(() => expect(screen.getByRole('button', { name: de.freigaben.freigeben })).toBeEnabled());
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));
    const meldung = await screen.findByRole('alert');
    expect(meldung).toHaveTextContent(de.fehler.api.dublette_uid);
    expect(within(meldung).getByRole('link', { name: 'Tipp Firma GmbH' })).toHaveAttribute('href', '/firmen/5');
  });

  it('k04: schon entschiedene Freigabe meldet das und lädt neu', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_INNENDIENST),
      routen: routen(protokoll, { entscheiden: () => [409, { code: 'freigabe_entschieden', meldung: 'x', details: null }] }),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await user.click(await screen.findByRole('button', { name: de.freigaben.ablehnen }));
    expect(await screen.findByRole('alert')).toHaveTextContent(de.fehler.api.freigabe_entschieden);
    await waitFor(() => expect(protokoll.filter((a) => a.pfad === '/freigaben')).toHaveLength(2));
  });

  it('k04: ohne das erforderliche Recht keine Entscheidungsknöpfe', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['person.freigeben']), routen: routen([]) });
    appRendern('/freigaben');
    await screen.findByTestId('freigabe');
    expect(screen.queryByRole('button', { name: de.freigaben.freigeben })).not.toBeInTheDocument();
  });

  it('k04: ohne Freigaberecht (auch ohne angebot.bearbeiten, A-06) kommt niemand in die Ansicht', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF.filter((r) => r !== 'angebot.bearbeiten')), routen: routen([]) });
    appRendern('/freigaben');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// [K-21] [K-04] Ansprechpartner-Freigaben (person_anlage, person_aenderung)

const RECHTE_INNENDIENST_PERSON = ['firma.lesen_alle', 'firma.anlegen', 'firma.bearbeiten', 'person.freigeben'];

function personVorschlag(extra: Partial<FreigabeAusgabe> = {}): FreigabeAusgabe {
  return vorschlag(11, '', {
    typ: 'person_anlage',
    erforderliches_recht: 'person.freigeben',
    entwurf_id: 3,
    bezug_tabelle: 'firma',
    bezug_id: 5,
    daten: {
      anrede: 'Herr',
      vorname: null,
      nachname: 'Zettler',
      funktion: 'Einkaufsleiter',
      telefon: '+4312345',
      firma_id: 5,
      firma_name: 'Testbau Nord GmbH',
      name: 'Herr Zettler',
    },
    ...extra,
  });
}

function personAenderung(): FreigabeAusgabe {
  return vorschlag(12, '', {
    typ: 'person_aenderung',
    erforderliches_recht: 'person.freigeben',
    bezug_tabelle: 'firma',
    bezug_id: 5,
    daten: {
      firma_id: 5,
      firma_name: 'Testbau Nord GmbH',
      person_id: 7,
      beschaeftigung_id: 9,
      name: 'Frau Altmann',
      aenderungen: { funktion: 'Geschäftsführerin', bis: '2027-01-31' },
      vorher: { funktion: 'Einkauf', bis: null },
    },
  });
}

const VORHANDEN = {
  id: 7,
  anrede: 'Herr',
  titel: null,
  vorname: 'Zeno',
  nachname: 'Zettler',
  name: 'Herr Zeno Zettler',
  mobil: null,
  notiz: null,
  beschaeftigungen: [
    { id: 2, person_id: 7, firma: { id: 9, name: 'Alte Probe AG' }, funktion: null, abteilung: null, telefon: null, email: null, ist_hauptkontakt: false, von: null, bis: null, aktuell: true },
  ],
};

function personRouten(
  protokoll: TestAnfrage[],
  o: { personen?: unknown[]; entscheiden?: (a: TestAnfrage) => [number, unknown] } = {},
) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/freigaben') {
      const typ = a.parameter.get('typ');
      const liste = typ === 'person_anlage' ? [personVorschlag()] : typ === 'person_aenderung' ? [personAenderung()] : [vorschlag(1, 'Tipp Firma')];
      return [200, { eintraege: liste, gesamt: liste.length, seite: 1, pro_seite: 20 }];
    }
    if (a.pfad === '/personen') return [200, { eintraege: o.personen ?? [], gesamt: (o.personen ?? []).length, seite: 1, pro_seite: 10 }];
    if (a.pfad === '/firmen/aehnliche') return [200, { suchbegriff_normalisiert: 'x', treffer: [] }];
    if (a.pfad === '/freigaben/11/entscheiden' || a.pfad === '/freigaben/12/entscheiden') {
      if (o.entscheiden) return o.entscheiden(a);
      const basis = a.pfad.includes('/11/') ? personVorschlag() : personAenderung();
      const body = a.body as { entscheidung: string };
      return [
        200,
        {
          ...basis,
          status: body.entscheidung === 'freigeben' ? 'freigegeben' : 'abgelehnt',
          ergebnis_tabelle: body.entscheidung === 'freigeben' ? 'beschaeftigung' : null,
          ergebnis_id: body.entscheidung === 'freigeben' ? 20 : null,
        },
      ];
    }
    return undefined;
  };
}

describe('k04 k21: Freigaben von Ansprechpartnern', () => {
  it('k04 k21: nur mit person.freigeben startet die Ansicht bei neuen Ansprechpartnern und zeigt den Vorschlag', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle', 'person.freigeben']), routen: personRouten(protokoll) });
    appRendern('/freigaben');
    const karte = within(await screen.findByTestId('freigabe'));
    expect(karte.getByText('Herr Zettler')).toBeInTheDocument();
    expect(karte.getByRole('link', { name: 'Testbau Nord GmbH' })).toHaveAttribute('href', '/firmen/5?abschnitt=ansprechpartner');
    expect(karte.getByText(/Einkaufsleiter/)).toBeInTheDocument();
    expect(karte.getByText(de.freigaben.person.ausSprachnotiz)).toBeInTheDocument();
    expect(protokoll.find((a) => a.pfad === '/freigaben')?.parameter.get('typ')).toBe('person_anlage');
    // keine Firmen-Ähnlichkeitssuche mit dem Personennamen
    expect(protokoll.some((a) => a.pfad === '/firmen/aehnliche')).toBe(false);
  });

  it('k04 k21: Freigeben legt den Ansprechpartner an und verlinkt die Ansprechpartner der Firma', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_INNENDIENST_PERSON), routen: personRouten(protokoll) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await user.click(await screen.findByRole('radio', { name: de.freigaben.typ.person_anlage }));
    await screen.findByText('Herr Zettler');
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));
    await waitFor(() => expect(protokoll.find((a) => a.pfad === '/freigaben/11/entscheiden')?.body).toEqual({
      entscheidung: 'freigeben',
      kommentar: null,
      aehnliche_bestaetigt: false,
    }));
    const meldung = await screen.findByRole('status');
    expect(meldung).toHaveTextContent('„Herr Zettler“ ist freigegeben und gespeichert.');
    expect(within(meldung).getByRole('link', { name: de.freigaben.zuDenAnsprechpartnern })).toHaveAttribute(
      'href',
      '/firmen/5?abschnitt=ansprechpartner',
    );
  });

  it('k04 k21 k07: vorhandene Person wählen sendet person_id (keine zweite Person)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['person.freigeben']), routen: personRouten(protokoll, { personen: [VORHANDEN] }) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    const auswahl = within(await screen.findByTestId('freigabe-personen'));
    expect(protokoll.find((a) => a.pfad === '/personen')?.parameter.get('suche')).toBe('Zettler');
    await user.click(auswahl.getByRole('radio', { name: 'Herr Zeno Zettler (derzeit bei Alte Probe AG)' }));
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));
    await waitFor(() => expect(protokoll.find((a) => a.pfad === '/freigaben/11/entscheiden')?.body).toMatchObject({
      entscheidung: 'freigeben',
      person_id: 7,
    }));
  });

  it('k04 k21: 409 ansprechpartner_vorhanden zeigt Hinweis mit Link zur Person, Freigabe bleibt offen', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(['person.freigeben']),
      routen: personRouten([], {
        entscheiden: () => [409, { code: 'ansprechpartner_vorhanden', meldung: 'x', details: { person_id: 7 } }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await user.click(await screen.findByRole('button', { name: de.freigaben.freigeben }));
    const meldung = await screen.findByRole('alert');
    expect(meldung).toHaveTextContent(de.fehler.api.ansprechpartner_vorhanden);
    expect(within(meldung).getByRole('link', { name: de.freigaben.person.vorhandeneOeffnen })).toHaveAttribute('href', '/personen/7');
    expect(screen.getByRole('button', { name: de.freigaben.ablehnen })).toBeEnabled();
  });

  it('k04 k21: Änderung zeigt bisher/neu, 409 beschaeftigung_beendet wird gemeldet', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(['person.freigeben']),
      routen: personRouten(protokoll, { entscheiden: () => [409, { code: 'beschaeftigung_beendet', meldung: 'x', details: null }] }),
    });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await user.click(await screen.findByRole('radio', { name: de.freigaben.typ.person_aenderung }));
    const tabelle = within(await screen.findByTestId('freigabe-aenderungen'));
    expect(tabelle.getByText('Einkauf')).toBeInTheDocument();
    expect(tabelle.getByText('Geschäftsführerin')).toBeInTheDocument();
    expect(tabelle.getByText('31.01.2027')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Frau Altmann' })).toHaveAttribute('href', '/personen/7');
    await user.click(screen.getByRole('button', { name: de.freigaben.freigeben }));
    expect(await screen.findByRole('alert')).toHaveTextContent(de.fehler.api.beschaeftigung_beendet);
    expect(protokoll.find((a) => a.pfad === '/freigaben/12/entscheiden')?.body).toEqual({
      entscheidung: 'freigeben',
      kommentar: null,
      aehnliche_bestaetigt: false,
    });
  });

  it('k04 k21: Ablehnen eines Ansprechpartner-Vorschlags', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['person.freigeben']), routen: personRouten(protokoll) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await user.type(await screen.findByLabelText(de.freigaben.kommentar), 'Schon bekannt');
    await user.click(screen.getByRole('button', { name: de.freigaben.ablehnen }));
    await waitFor(() =>
      expect(protokoll.find((a) => a.pfad === '/freigaben/11/entscheiden')?.body).toMatchObject({ entscheidung: 'ablehnen', kommentar: 'Schon bekannt' }),
    );
  });

  it('k04 k21: ohne person.freigeben keine Entscheidung über Ansprechpartner', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle', 'firma.anlegen']), routen: personRouten([]) });
    const user = userEvent.setup();
    appRendern('/freigaben');
    await screen.findByText('Tipp Firma');
    await user.click(screen.getByRole('radio', { name: de.freigaben.typ.person_anlage }));
    await screen.findByText('Herr Zettler');
    expect(screen.queryByRole('button', { name: de.freigaben.freigeben })).not.toBeInTheDocument();
    expect(screen.getByText(de.freigaben.person.wartet)).toBeInTheDocument();
  });
});

describe('k04 t01: Freigaben am Handy', () => {
  it('k04 k21 t01: am Handy (375 px) sind Typ-Auswahl und Entscheidungsknöpfe bedienbar', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(['person.freigeben']), routen: personRouten([]) });
    appRendern('/freigaben');
    expect(await screen.findByRole('button', { name: de.freigaben.freigeben })).toBeVisible();
    expect(screen.getByRole('radio', { name: de.freigaben.typ.person_aenderung })).toBeInTheDocument();
    expect(screen.getByTestId('untere-navigation')).toBeInTheDocument();
  });
});

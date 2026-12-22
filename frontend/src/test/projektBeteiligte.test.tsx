import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { ProjektAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';
import { seite, testProjekt } from './projektdaten';

const MIT_BETEILIGTEN = testProjekt(7, 'Hallenbeleuchtung Nord', {
  beteiligte: [
    {
      id: 3,
      firma: { id: 5, name: 'Testbau Nord GmbH' },
      rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' },
      ansprechpartner: { id: 12, person_id: 4, name: 'Max Beispielmann' },
      ist_rechnungsempfaenger: false,
      notiz: null,
    },
    {
      id: 4,
      firma: { id: 9, name: 'Elektro Beispiel GmbH' },
      rolle: { code: 'elektriker', bezeichnung: 'Elektriker' },
      ansprechpartner: null,
      ist_rechnungsempfaenger: true,
      notiz: null,
    },
  ],
  provisionen: [
    { id: 1, benutzer: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' }, partner_firma: null, anteil_pct: 60 },
    { id: 2, benutzer: null, partner_firma: { id: 9, name: 'Elektro Beispiel GmbH' }, anteil_pct: 40 },
  ],
});

function ansprechpartner(beschaeftigungId: number, personId: number, name: string) {
  return {
    beschaeftigung_id: beschaeftigungId,
    person: { id: personId, name },
    anrede: null, titel: null, vorname: null, nachname: name, mobil: null, funktion: null, abteilung: null,
    telefon: null, email: null, ist_hauptkontakt: false, von: null, bis: null, aktuell: true,
  };
}

function routen(protokoll: TestAnfrage[], projekt: ProjektAusgabe, o: { put?: (a: TestAnfrage) => [number, unknown] | undefined } = {}) {
  let aktuell = projekt;
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, aktuell];
    if (a.methode === 'PUT') {
      const eigene = o.put?.(a);
      if (eigene) return eigene;
      aktuell = { ...aktuell, geaendert_am: '2026-12-22T10:00:00Z' };
      return [200, aktuell];
    }
    if (a.pfad === '/firmen' && a.methode === 'GET') {
      const suche = a.parameter.get('suche') ?? '';
      return [200, seite(suche.startsWith('Testbau') ? [testFirma(5, 'Testbau Nord GmbH')] : [testFirma(11, 'Planbüro Muster')])];
    }
    if (a.pfad === '/firmen/5/ansprechpartner') return [200, [ansprechpartner(12, 4, 'Max Beispielmann'), ansprechpartner(13, 6, 'Eva Musterfrau')]];
    if (/^\/firmen\/\d+\/ansprechpartner$/.test(a.pfad)) return [200, []];
    return undefined;
  };
}

const puts = (p: TestAnfrage[], pfad: string) => p.filter((a) => a.methode === 'PUT' && a.pfad === pfad);

describe('p01 p04: Beteiligte', () => {
  it('p01 p04: zeigt Firmen mit Rolle, Ansprechpartner und den Rechnungsempfänger', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], MIT_BETEILIGTEN) });
    appRendern('/projekte/7?abschnitt=beteiligte');
    const zeilen = await screen.findAllByTestId('beteiligung');
    expect(zeilen).toHaveLength(2);
    expect(within(zeilen[0] as HTMLElement).getByText('Auftraggeber')).toBeInTheDocument();
    expect(within(zeilen[0] as HTMLElement).getByRole('link', { name: 'Max Beispielmann' })).toHaveAttribute('href', '/personen/4');
    expect(within(zeilen[1] as HTMLElement).getByText(de.projekte.beteiligte.rechnungsempfaengerKurz)).toBeInTheDocument();
  });

  it('p01 p04: Bearbeiten sendet die ganze Liste mit beschaeftigung.id als Ansprechpartner; nur ein Rechnungsempfänger', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, MIT_BETEILIGTEN) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=beteiligte');
    await user.click(await screen.findByRole('button', { name: de.projekte.beteiligte.bearbeiten }));
    const reihen = screen.getAllByTestId('beteiligung-bearbeiten');
    const erste = within(reihen[0] as HTMLElement);
    const ap = erste.getByLabelText(de.projekte.beteiligte.ansprechpartner);
    await waitFor(() => expect(ap).toHaveTextContent('Eva Musterfrau'));
    await user.selectOptions(ap, '13');
    // Rechnungsempfänger auf die erste Firma setzen: die zweite verliert das Häkchen [P-04]
    await user.click(erste.getByLabelText(de.projekte.beteiligte.rechnungsempfaenger));
    expect(within(reihen[1] as HTMLElement).getByLabelText(de.projekte.beteiligte.rechnungsempfaenger)).not.toBeChecked();
    // dritte Firma als Planer
    await user.click(screen.getByRole('button', { name: de.projekte.beteiligte.hinzufuegen }));
    const dritte = within(screen.getAllByTestId('beteiligung-bearbeiten')[2] as HTMLElement);
    await user.type(dritte.getByLabelText(de.projekte.beteiligte.firma), 'Planbüro');
    await user.click(await dritte.findByRole('listitem', { name: /Planbüro Muster/ }));
    await user.selectOptions(dritte.getByLabelText(de.projekte.beteiligte.rolle), 'planer');
    await user.click(screen.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(puts(protokoll, '/projekte/7/beteiligte')).toHaveLength(1));
    expect(puts(protokoll, '/projekte/7/beteiligte')[0]?.body).toEqual({
      beteiligte: [
        { firma_id: 5, rolle: 'auftraggeber', ansprechpartner_id: 13, ist_rechnungsempfaenger: true, notiz: null },
        { firma_id: 9, rolle: 'elektriker', ansprechpartner_id: null, ist_rechnungsempfaenger: false, notiz: null },
        { firma_id: 11, rolle: 'planer', ansprechpartner_id: null, ist_rechnungsempfaenger: false, notiz: null },
      ],
    });
  });

  it('p01 p04: dieselbe Firma in derselben Rolle doppelt wird vor dem Senden gemeldet; Serverfehler wird verständlich angezeigt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, MIT_BETEILIGTEN, {
        put: () => [422, { code: 'rechnungsempfaenger_mehrfach', meldung: 'x', details: null }],
      }),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=beteiligte');
    await user.click(await screen.findByRole('button', { name: de.projekte.beteiligte.bearbeiten }));
    const zweite = within(screen.getAllByTestId('beteiligung-bearbeiten')[1] as HTMLElement);
    await user.click(zweite.getByRole('button', { name: de.sprachnotiz.andereFirma }));
    await user.type(zweite.getByLabelText(de.projekte.beteiligte.firma), 'Testbau');
    await user.click(await zweite.findByRole('listitem', { name: /Testbau Nord GmbH/ }));
    await user.selectOptions(zweite.getByLabelText(de.projekte.beteiligte.rolle), 'auftraggeber');
    await user.click(screen.getByRole('button', { name: de.projekte.speichern }));
    expect(zweite.getByText(de.projekte.beteiligte.doppelt)).toBeInTheDocument();
    expect(puts(protokoll, '/projekte/7/beteiligte')).toHaveLength(0);
    await user.selectOptions(zweite.getByLabelText(de.projekte.beteiligte.rolle), 'architekt');
    await user.click(screen.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(puts(protokoll, '/projekte/7/beteiligte')).toHaveLength(1));
    expect(await screen.findByText(de.fehler.api.rechnungsempfaenger_mehrfach)).toBeInTheDocument();
  });

  it('r01: ohne projekt.bearbeiten kein Bearbeiten der Beteiligten', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF.filter((r) => r !== 'projekt.bearbeiten')), routen: routen([], MIT_BETEILIGTEN) });
    appRendern('/projekte/7?abschnitt=beteiligte');
    await screen.findAllByTestId('beteiligung');
    expect(screen.queryByRole('button', { name: de.projekte.beteiligte.bearbeiten })).not.toBeInTheDocument();
  });
});

describe('p11: Provisionen', () => {
  const GF_MIT_PROVISION = [...RECHTE_GF, 'provision.bearbeiten'];

  it('p11: ohne provision.bearbeiten nur lesen (Anteile und Summe sichtbar)', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], MIT_BETEILIGTEN) });
    appRendern('/projekte/7?abschnitt=provisionen');
    expect(await screen.findByTestId('provisionen-nur-lesen')).toHaveTextContent(de.projekte.provisionen.nurLesen);
    const zeilen = screen.getAllByTestId('provision');
    expect(zeilen[0]).toHaveTextContent('Test Verkauf (TV)');
    expect(zeilen[0]).toHaveTextContent('60 %');
    expect(zeilen[1]).toHaveTextContent('Elektro Beispiel GmbH');
    expect(screen.getByText('Summe: 100 %')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.projekte.provisionen.bearbeiten })).not.toBeInTheDocument();
  });

  it('p11: Summe ungleich 100 % wird vor dem Senden angezeigt und nichts gesendet; mit 100 % geht die ganze Aufteilung per PUT', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(GF_MIT_PROVISION), routen: routen(protokoll, MIT_BETEILIGTEN) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=provisionen');
    await user.click(await screen.findByRole('button', { name: de.projekte.provisionen.bearbeiten }));
    const reihen = screen.getAllByTestId('provision-reihe');
    const anteil = within(reihen[0] as HTMLElement).getByLabelText(de.projekte.provisionen.anteil);
    await user.clear(anteil);
    await user.type(anteil, '59');
    expect(screen.getByTestId('provision-summe')).toHaveTextContent('Summe: 99 %');
    await user.click(screen.getByRole('button', { name: de.projekte.speichern }));
    expect(screen.getByTestId('provision-summe-hinweis')).toHaveTextContent('Die Anteile ergeben 99 %. Nötig sind genau 100 %.');
    expect(puts(protokoll, '/projekte/7/provisionen')).toHaveLength(0);

    // 33,33 + 33,33 + 33,34 = 100 ohne Rundungsfehler
    await user.clear(anteil);
    await user.type(anteil, '33,33');
    const zweiter = within(reihen[1] as HTMLElement).getByLabelText(de.projekte.provisionen.anteil);
    await user.clear(zweiter);
    await user.type(zweiter, '33,33');
    await user.click(screen.getByRole('button', { name: de.projekte.provisionen.hinzufuegen }));
    const dritte = within(screen.getAllByTestId('provision-reihe')[2] as HTMLElement);
    const verkaeufer = dritte.getByLabelText(de.projekte.provisionen.verkaeuferWahl);
    await waitFor(() => expect(verkaeufer).toHaveTextContent('Anna Beispiel'));
    await user.selectOptions(verkaeufer, '2');
    await user.type(dritte.getByLabelText(de.projekte.provisionen.anteil), '33,34');
    expect(screen.getByTestId('provision-summe')).toHaveTextContent('Summe: 100 %');
    await user.click(screen.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(puts(protokoll, '/projekte/7/provisionen')).toHaveLength(1));
    expect(puts(protokoll, '/projekte/7/provisionen')[0]?.body).toEqual({
      provisionen: [
        { benutzer_id: 1, partner_firma_id: null, anteil_pct: 33.33 },
        { benutzer_id: null, partner_firma_id: 9, anteil_pct: 33.33 },
        { benutzer_id: 2, partner_firma_id: null, anteil_pct: 33.34 },
      ],
    });
  });

  it('p11: leere Aufteilung ist erlaubt; Serverfehler provision_summe_ungueltig nennt die Summe', async () => {
    const protokoll: TestAnfrage[] = [];
    let erster = true;
    apiAttrappe({
      angemeldet: testBenutzer(GF_MIT_PROVISION),
      routen: routen(protokoll, MIT_BETEILIGTEN, {
        put: () => {
          if (!erster) return undefined;
          erster = false;
          return [422, { code: 'provision_summe_ungueltig', meldung: 'x', details: { summe: 99.5 } }];
        },
      }),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=provisionen');
    await user.click(await screen.findByRole('button', { name: de.projekte.provisionen.bearbeiten }));
    await user.click(screen.getByRole('button', { name: de.projekte.speichern }));
    expect(await screen.findByText('Die Provisionsanteile ergeben 99,5 %, nötig sind genau 100 %. Es wurde nichts gespeichert.')).toBeInTheDocument();
    for (const knopf of screen.getAllByRole('button', { name: de.projekte.provisionen.entfernen })) {
      await user.click(knopf);
    }
    expect(screen.getByText(de.projekte.provisionen.leer)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: de.projekte.speichern }));
    await waitFor(() => expect(puts(protokoll, '/projekte/7/provisionen')).toHaveLength(2));
    expect(puts(protokoll, '/projekte/7/provisionen')[1]?.body).toEqual({ provisionen: [] });
  });
});

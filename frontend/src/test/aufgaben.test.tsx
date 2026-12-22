// [P-14] Aufgaben und Termine je Projekt und Firma (gegen API-Vertrag Block P, Scheibe B, gemockt).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';
import { seite, testAufgabe, testProjekt } from './projektdaten';
import { zeitpunktAusLokal } from '../werkzeuge/datum';

const PROJEKT = testProjekt(7, 'Hallenbeleuchtung Nord', {
  beteiligte: [
    {
      id: 3,
      firma: { id: 5, name: 'Testbau Nord GmbH' },
      rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' },
      ansprechpartner: { id: 12, person_id: 4, name: 'Max Beispielmann' },
      ist_rechnungsempfaenger: true,
      notiz: null,
    },
  ],
});

function routen(protokoll: TestAnfrage[], aufgaben = [testAufgabe(1, 'Lichtberechnung schicken', { ueberfaellig: true, faellig: '2026-12-20', faellig_am: '2026-12-20' }), testAufgabe(2, 'Baustellentermin', { art: 'termin', faellig_am: null, beginn: '2027-01-12T09:00:00+01:00', ende: '2027-01-12T10:30:00+01:00', faellig: '2027-01-12', ort: 'Linz' })]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, PROJEKT];
    if (a.pfad === '/firmen/5' && a.methode === 'GET') return [200, testFirma(5, 'Testbau Nord GmbH')];
    if (a.pfad === '/aufgaben' && a.methode === 'GET') return [200, seite(aufgaben)];
    if (a.pfad === '/aufgaben' && a.methode === 'POST') return [201, testAufgabe(9, 'neu')];
    if (/^\/aufgaben\/\d+\/erledigt$/.test(a.pfad)) return [200, testAufgabe(1, 'x', { erledigt: true })];
    if (/^\/aufgaben\/\d+$/.test(a.pfad) && a.methode === 'PATCH') return [200, testAufgabe(1, 'x')];
    if (/^\/firmen\/\d+\/ansprechpartner$/.test(a.pfad)) return [200, []];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string | RegExp) =>
  p.filter((a) => a.methode === methode && (typeof pfad === 'string' ? a.pfad === pfad : pfad.test(a.pfad)));

describe('p14: Aufgaben und Termine', () => {
  it('p14: Projekt-Tab lädt offene Aufgaben des Projekts, überfällige rot, Termin mit Zeitraum und Ort', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/projekte/7?abschnitt=aufgaben');
    const karten = await screen.findAllByTestId('aufgabe');
    expect(karten).toHaveLength(2);
    expect(karten[0]).toHaveAttribute('data-ueberfaellig', 'true');
    expect(within(karten[0] as HTMLElement).getByText(new RegExp(de.aufgaben.ueberfaellig))).toBeInTheDocument();
    expect(within(karten[1] as HTMLElement).getByText(/Linz/)).toBeInTheDocument();
    const get = anfragen(protokoll, 'GET', '/aufgaben')[0];
    expect(get?.parameter.get('projekt_id')).toBe('7');
    expect(get?.parameter.get('offen')).toBe('true');
  });

  it('p14: Filter „Fällig“ fragt offen=true und faellig_bis=heute ab', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=aufgaben');
    await screen.findAllByTestId('aufgabe');
    await user.click(screen.getByText(de.aufgaben.filter.faellig));
    await waitFor(() => expect(anfragen(protokoll, 'GET', '/aufgaben').some((a) => a.parameter.has('faellig_bis'))).toBe(true));
    const letzte = anfragen(protokoll, 'GET', '/aufgaben').at(-1);
    expect(letzte?.parameter.get('faellig_bis')).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(letzte?.parameter.get('offen')).toBe('true');
  });

  it('p14: Termin im Projekt anlegen sendet Beginn und Ende mit Zeitzone, Verantwortlichen und Person', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, []) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=aufgaben');
    await user.click(await screen.findByRole('button', { name: de.aufgaben.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.click(dialog.getByText(de.aufgaben.art.termin));
    await user.type(dialog.getByLabelText(new RegExp(de.aufgaben.felder.titel)), 'Bemusterung vor Ort');
    // ohne Beginn: Pflichthinweis, nichts gesendet
    await user.click(dialog.getByRole('button', { name: de.aufgaben.speichern }));
    expect(await dialog.findByText(de.aufgaben.pflicht.beginn)).toBeInTheDocument();
    expect(anfragen(protokoll, 'POST', '/aufgaben')).toHaveLength(0);
    await user.type(dialog.getByLabelText(new RegExp(de.aufgaben.felder.beginnDatum.replace(/[()]/g, '.'))), '2027-01-12');
    await user.type(dialog.getByLabelText(de.aufgaben.felder.beginnZeit), '09:00');
    await user.type(dialog.getByLabelText(de.aufgaben.felder.endeDatum), '2027-01-12');
    await user.type(dialog.getByLabelText(de.aufgaben.felder.endeZeit), '10:30');
    await user.type(dialog.getByLabelText(de.aufgaben.felder.ort), 'Linz');
    await user.selectOptions(dialog.getByLabelText(de.aufgaben.felder.person), '4');
    await user.click(dialog.getByRole('button', { name: de.aufgaben.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/aufgaben')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/aufgaben')[0]?.body).toEqual({
      art: 'termin',
      titel: 'Bemusterung vor Ort',
      beschreibung: null,
      faellig_am: null,
      beginn: zeitpunktAusLokal('2027-01-12', '09:00'),
      ende: zeitpunktAusLokal('2027-01-12', '10:30'),
      ort: 'Linz',
      verantwortlich_id: 1,
      person_id: 4,
      projekt_id: 7,
      firma_id: null,
    });
  });

  it('p14: Ende vor Beginn wird vor dem Senden gemeldet', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, []) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=aufgaben');
    await user.click(await screen.findByRole('button', { name: de.aufgaben.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.click(dialog.getByText(de.aufgaben.art.termin));
    await user.type(dialog.getByLabelText(new RegExp(de.aufgaben.felder.titel)), 'Termin');
    await user.type(dialog.getByLabelText(new RegExp(de.aufgaben.felder.beginnDatum.replace(/[()]/g, '.'))), '2027-01-12');
    await user.type(dialog.getByLabelText(de.aufgaben.felder.beginnZeit), '11:00');
    await user.type(dialog.getByLabelText(de.aufgaben.felder.endeDatum), '2027-01-12');
    await user.type(dialog.getByLabelText(de.aufgaben.felder.endeZeit), '10:00');
    await user.click(dialog.getByRole('button', { name: de.aufgaben.speichern }));
    expect(await dialog.findByText(de.fehler.api.zeitraum_ungueltig)).toBeInTheDocument();
    expect(anfragen(protokoll, 'POST', '/aufgaben')).toHaveLength(0);
  });

  it('p14: erledigt markieren ruft POST /aufgaben/{id}/erledigt, wieder öffnen PATCH erledigt=false', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen(protokoll, [testAufgabe(1, 'Angebot prüfen', { projekt: { id: 7, nummer: 'P-2627-007', name: 'Hallenbeleuchtung Nord' } }), testAufgabe(2, 'Muster schicken', { erledigt: true, erledigt_am: '2026-12-20T10:00:00Z', projekt: { id: 7, nummer: 'P-2627-007', name: 'Hallenbeleuchtung Nord' } })]),
    });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=aufgaben');
    await user.click(await screen.findByRole('button', { name: de.aufgaben.erledigenFuer.replace('{{titel}}', 'Angebot prüfen') }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/aufgaben/1/erledigt')).toHaveLength(1));
    await user.click(screen.getByRole('button', { name: de.aufgaben.wiederOeffnenFuer.replace('{{titel}}', 'Muster schicken') }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/aufgaben/2')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/aufgaben/2')[0]?.body).toEqual({ erledigt: false });
  });

  it('p14: Firma-Tab Aufgaben lädt mit firma_id und legt mit firma_id an; ohne Recht kein Anlegen', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, []) });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=aufgaben');
    await user.click(await screen.findByRole('button', { name: de.aufgaben.anlegen }));
    expect(anfragen(protokoll, 'GET', '/aufgaben')[0]?.parameter.get('firma_id')).toBe('5');
    const dialog = within(await screen.findByRole('dialog'));
    await user.type(dialog.getByLabelText(new RegExp(de.aufgaben.felder.titel)), 'Rückruf');
    await user.type(dialog.getByLabelText(de.aufgaben.felder.faelligAm), '2027-01-10');
    await user.click(dialog.getByRole('button', { name: de.aufgaben.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/aufgaben')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/aufgaben')[0]?.body).toMatchObject({ art: 'aufgabe', titel: 'Rückruf', faellig_am: '2027-01-10', firma_id: 5, projekt_id: null, beginn: null });
  });

  it('p14 r01: ohne projekt.bearbeiten kein Anlegen und kein Erledigen im Projekt', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle']), routen: routen([]) });
    appRendern('/projekte/7?abschnitt=aufgaben');
    await screen.findAllByTestId('aufgabe');
    expect(screen.queryByRole('button', { name: de.aufgaben.anlegen })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /als erledigt markieren/ })).not.toBeInTheDocument();
  });
});

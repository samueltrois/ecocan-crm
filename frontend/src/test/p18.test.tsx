// [P-18] Reklamationen und Garantiefälle im Projekt und in der Firma, Dokumente zur Reklamation
// (API-Vertrag Block P, Scheibe C, gemockt). Garantieablauf je Lieferung kommt mit Block B. Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Reklamation } from '../api/typen';
import { lokalesDatum } from '../werkzeuge/datum';
import { apiAttrappe, appRendern, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { testFirma } from './testdaten';
import { seite, testProjekt, testReklamation } from './projektdaten';

const PROJEKT = testProjekt(7, 'Hallenbeleuchtung Nord', {
  beteiligte: [
    { id: 3, firma: { id: 5, name: 'Testbau Nord GmbH' }, rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' }, ansprechpartner: null, ist_rechnungsempfaenger: true, notiz: null },
    { id: 4, firma: { id: 9, name: 'Leuchten Beispiel AG' }, rolle: { code: 'lieferant', bezeichnung: 'Lieferant' }, ansprechpartner: null, ist_rechnungsempfaenger: false, notiz: null },
  ],
});

const LISTE = [
  testReklamation(1, { lieferant: { id: 9, name: 'Leuchten Beispiel AG' }, dokumente: 2 }),
  testReklamation(2, { art: 'garantiefall', status: 'erledigt', offen: false, erledigt_am: '2026-12-21', beschreibung: 'Treiber defekt' }),
];

const DOKUMENT = {
  id: 31, dateiname: 'Foto Leuchte.jpg', mime_typ: 'image/jpeg', groesse_bytes: 1024, sha256: 'b'.repeat(64), kategorie: null, beschreibung: null,
  firma_id: null, projekt_id: 7, reklamation_id: 1, hochgeladen_von: null, hochgeladen_am: '2026-12-21T10:00:00Z',
};

function routen(protokoll: TestAnfrage[], liste: Reklamation[] = LISTE) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, PROJEKT];
    if (a.pfad === '/firmen/5' && a.methode === 'GET') return [200, testFirma(5, 'Testbau Nord GmbH')];
    if (a.pfad === '/firmen/5/projekte') return [200, [{ projekt_id: 7, nummer: 'P-2627-007', name: 'Hallenbeleuchtung Nord', rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' }, phase: { code: 'auftrag', bezeichnung: 'Auftrag' }, ist_rechnungsempfaenger: true }]];
    if (a.pfad === '/firmen' && a.methode === 'GET') return [200, seite([testFirma(9, 'Leuchten Beispiel AG')])];
    if (a.pfad === '/reklamationen' && a.methode === 'GET') return [200, seite(liste)];
    if (a.pfad === '/reklamationen' && a.methode === 'POST') return [201, testReklamation(9)];
    if (/^\/reklamationen\/\d+$/.test(a.pfad) && a.methode === 'PATCH') return [200, testReklamation(1)];
    if (a.pfad === '/dokumente' && a.methode === 'GET') return [200, seite([DOKUMENT])];
    if (a.pfad === '/dokumente' && a.methode === 'POST') return [201, { ...DOKUMENT, id: 32 }];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

describe('p18: Reklamationen und Garantiefälle', () => {
  it('p18: Projekt-Tab listet die Reklamationen des Projekts mit Art, Status, Lieferant, Verantwortlichem und Dokumentanzahl', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7');
    await user.click(await screen.findByRole('tab', { name: de.projekte.abschnitte.reklamationen }));
    const karten = await screen.findAllByTestId('reklamation');
    expect(anfragen(protokoll, 'GET', '/reklamationen')[0]?.parameter.get('projekt_id')).toBe('7');
    expect(karten).toHaveLength(2);
    expect(karten[0]).toHaveTextContent(de.reklamationen.art.reklamation);
    expect(karten[0]).toHaveTextContent(de.reklamationen.status.offen);
    expect(karten[0]).toHaveTextContent('Leuchten Beispiel AG');
    expect(karten[0]).toHaveTextContent('Zwei Leuchten flackern');
    expect(karten[0]).toHaveTextContent('TV');
    expect(within(karten[0] as HTMLElement).getByRole('button', { name: de.reklamationen.dokumenteFuer.replace('{{anzahl}}', '2').replace('{{beschreibung}}', 'Zwei Leuchten flackern') })).toBeInTheDocument();
    expect(karten[1]).toHaveTextContent(de.reklamationen.art.garantiefall);
    expect(karten[1]).toHaveTextContent(de.reklamationen.status.erledigt);
    expect(karten[1]).toHaveTextContent(/21\.12\.2026/);
  });

  it('p18: im Projekt anlegen – Kunde ist der Auftraggeber, Lieferant wählbar, Verantwortlicher man selbst, gemeldet heute; ohne Lieferung', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, []) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=reklamationen');
    await user.click(await screen.findByRole('button', { name: de.reklamationen.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByTestId('sprachnotiz-firma')).toHaveTextContent('Testbau Nord GmbH');
    await user.click(dialog.getByRole('radio', { name: de.reklamationen.art.garantiefall }));
    await user.click(dialog.getByRole('button', { name: de.reklamationen.speichern }));
    expect(await dialog.findByText(de.reklamationen.pflicht.beschreibung)).toBeInTheDocument();
    expect(anfragen(protokoll, 'POST', '/reklamationen')).toHaveLength(0);
    await user.type(dialog.getByLabelText(new RegExp(de.reklamationen.felder.beschreibung)), 'Zwei Leuchten flackern');
    await user.type(dialog.getByLabelText(de.reklamationen.felder.lieferant), 'Leuchten');
    await user.click(await dialog.findByRole('listitem', { name: /Leuchten Beispiel AG/ }));
    await user.click(dialog.getByRole('button', { name: de.reklamationen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/reklamationen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/reklamationen')[0]?.body).toEqual({
      art: 'garantiefall',
      firma_id: 5,
      projekt_id: 7,
      lieferant_firma_id: 9,
      gemeldet_am: lokalesDatum(),
      beschreibung: 'Zwei Leuchten flackern',
      status: 'offen',
      verantwortlich_id: 1,
    });
  });

  it('p18: bearbeiten sendet nur Geändertes (Status erledigt, anderer Verantwortlicher)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=reklamationen');
    const karte = within((await screen.findAllByTestId('reklamation'))[0] as HTMLElement);
    await user.click(karte.getByRole('button', { name: de.reklamationen.bearbeitenFuer.replace('{{beschreibung}}', 'Zwei Leuchten flackern') }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.selectOptions(dialog.getByLabelText(new RegExp(de.reklamationen.felder.status)), 'erledigt');
    await user.selectOptions(dialog.getByLabelText(de.reklamationen.felder.verantwortlich), '2');
    await user.click(dialog.getByRole('button', { name: de.reklamationen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/reklamationen/1')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/reklamationen/1')[0]?.body).toEqual({ status: 'erledigt', verantwortlich_id: 2 });
  });

  it('p18: Firma-Tab listet mit firma_id und legt für die Firma an (Projekt aus den Projekten der Firma wählbar)', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/firmen/5');
    await user.click(await screen.findByRole('tab', { name: de.firmaDetail.abschnitte.reklamationen }));
    const karten = await screen.findAllByTestId('reklamation');
    expect(karten).toHaveLength(2);
    expect(anfragen(protokoll, 'GET', '/reklamationen')[0]?.parameter.get('firma_id')).toBe('5');
    expect(within(karten[0] as HTMLElement).getByRole('link', { name: /P-2627-007/ })).toHaveAttribute('href', '/projekte/7');
    await user.click(screen.getByRole('button', { name: de.reklamationen.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByTestId('sprachnotiz-firma')).toHaveTextContent('Testbau Nord GmbH');
    await user.type(dialog.getByLabelText(new RegExp(de.reklamationen.felder.beschreibung)), 'Lieferung unvollständig');
    await user.selectOptions(await dialog.findByLabelText(de.reklamationen.felder.projekt), '7');
    await user.click(dialog.getByRole('button', { name: de.reklamationen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/reklamationen')).toHaveLength(1));
    expect(anfragen(protokoll, 'POST', '/reklamationen')[0]?.body).toMatchObject({ art: 'reklamation', firma_id: 5, projekt_id: 7, lieferant_firma_id: null });
  });

  it('p18 p13: Dokumente zur Reklamation – Liste mit reklamation_id, Hochladen mit reklamation_id und Projekt', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    const { container } = appRendern('/projekte/7?abschnitt=reklamationen');
    const karte = within((await screen.findAllByTestId('reklamation'))[0] as HTMLElement);
    await user.click(karte.getByRole('button', { name: de.reklamationen.dokumenteFuer.replace('{{anzahl}}', '2').replace('{{beschreibung}}', 'Zwei Leuchten flackern') }));
    expect(await karte.findByText('Foto Leuchte.jpg')).toBeInTheDocument();
    const get = anfragen(protokoll, 'GET', '/dokumente')[0];
    expect(get?.parameter.get('reklamation_id')).toBe('1');
    expect(get?.parameter.has('projekt_id')).toBe(false);
    const eingabe = container.querySelector('[data-testid="reklamation"] input[type="file"]:not([capture])') as HTMLInputElement;
    await user.upload(eingabe, new File(['jpg'], 'Typenschild.jpg', { type: 'image/jpeg' }));
    await user.click(karte.getByRole('button', { name: de.dokumente.hochladen }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/dokumente')).toHaveLength(1));
    const formular = anfragen(protokoll, 'POST', '/dokumente')[0]?.body as FormData;
    expect(formular.get('reklamation_id')).toBe('1');
    expect(formular.get('projekt_id')).toBe('7');
    expect(formular.get('firma_id')).toBeNull();
  });

  it('p18 r01: ohne projekt.bearbeiten kein Anlegen und kein Bearbeiten (auch in der Firma)', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle', 'firma.bearbeiten']), routen: routen([]) });
    appRendern('/firmen/5?abschnitt=reklamationen');
    await screen.findAllByTestId('reklamation');
    expect(screen.queryByRole('button', { name: de.reklamationen.anlegen })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.reklamationen.bearbeitenFuer.replace('{{beschreibung}}', 'Zwei Leuchten flackern') })).not.toBeInTheDocument();
  });
});

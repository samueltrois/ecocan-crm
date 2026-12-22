// [P-18] Block B: Reklamation mit Lieferung (Auswahl, Projekt und Lieferant aus der Lieferung, Garantieende, Hinweis
// „außerhalb der Garantie“) und Garantie-Benachrichtigung bis zur Lieferung (API-Vertrag Block B, gemockt).
// Nur synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { KUNDE, LIEFERANT, PROJEKT_KURZ, testBestellung, testLieferung } from './bestelldaten';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite, testProjekt, testReklamation } from './projektdaten';
import { testFirma } from './testdaten';

const PROJEKT = testProjekt(7, PROJEKT_KURZ.name, {
  beteiligte: [{ id: 3, firma: KUNDE, rolle: { code: 'auftraggeber', bezeichnung: 'Auftraggeber' }, ansprechpartner: null, ist_rechnungsempfaenger: true, notiz: null }],
});
const LIEFERUNGEN = [
  testLieferung(21, { bestellung: { id: 3, nummer: 'B-2627-003', kunde: KUNDE, lieferant: LIEFERANT } }),
  testLieferung(22, { lieferdatum: '2024-01-10', lieferschein_nr: 'LS-1', garantie_monate: 12, garantie_bis: '2025-01-10', in_garantie: false }),
];
const MIT_LIEFERUNG = testReklamation(1, {
  art: 'garantiefall',
  lieferung_id: 22,
  aus_lieferung: true,
  lieferant: LIEFERANT,
  lieferung: { id: 22, lieferdatum: '2024-01-10', lieferschein_nr: 'LS-1', bestellung: { id: 3, nummer: 'B-2627-003' }, garantie_bis: '2025-01-10' },
  in_garantie: false,
});

function routen(protokoll: TestAnfrage[], reklamationen = [MIT_LIEFERUNG]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7') return [200, PROJEKT];
    if (a.pfad === '/firmen/5' && a.methode === 'GET') return [200, testFirma(5, KUNDE.name)];
    if (a.pfad === '/firmen/5/projekte') return [200, []];
    if (a.pfad === '/reklamationen' && a.methode === 'GET') return [200, seite(reklamationen)];
    if (a.pfad === '/reklamationen' && a.methode === 'POST') return [201, testReklamation(9)];
    if (/^\/reklamationen\/\d+$/.test(a.pfad) && a.methode === 'PATCH') return [200, testReklamation(1)];
    if (a.pfad === '/lieferungen' && a.methode === 'GET') return [200, seite(LIEFERUNGEN)];
    if (a.pfad === '/lieferungen/21') return [200, LIEFERUNGEN[0]];
    if (a.pfad === '/bestellungen/3') return [200, testBestellung(3, { lieferungen: LIEFERUNGEN, anzahl_lieferungen: 2, lieferstatus: 'teilgeliefert' })];
    if (a.pfad === '/dokumente') return [200, seite([])];
    if (a.pfad === '/einstellungen/garantie_monate_standard') return [200, { schluessel: 'garantie_monate_standard', wert: 24 }];
    if (a.pfad === '/benachrichtigungen/anzahl') return [200, { ungelesen: 1 }];
    if (a.pfad === '/benachrichtigungen' && a.methode === 'GET') {
      return [200, seite([{ id: 1, art: 'garantie_ablauf', titel: 'Garantie läuft ab', text: null, bezug_tabelle: 'lieferung', bezug_id: 21, projekt_id: 7, erstellt_am: '2026-12-22T08:00:00Z', gelesen_am: null }])];
    }
    if (/^\/benachrichtigungen\/\d+\/gelesen$/.test(a.pfad)) return [200, {}];
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[], methode: string, pfad: string) => p.filter((a) => a.methode === methode && a.pfad === pfad);

describe('p18: Reklamation mit Lieferung', () => {
  it('p18: Lieferung wählen (gefiltert nach Firma und Projekt) – Projekt und Lieferant aus der Lieferung, Garantieende, nicht mitgesendet', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, []) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=reklamationen');
    await user.click(await screen.findByRole('button', { name: de.reklamationen.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    const auswahl = await dialog.findByLabelText(de.reklamationen.felder.lieferung);
    await waitFor(() => expect(within(auswahl).getAllByRole('option')).toHaveLength(3));
    const p = anfragen(protokoll, 'GET', '/lieferungen').at(-1)?.parameter;
    expect(p?.get('firma_id')).toBe('5');
    expect(p?.get('projekt_id')).toBe('7');
    expect(within(auswahl).getByRole('option', { name: /10\.01\.2027.*LS-4721.*B-2627-003.*10\.01\.2029/ })).toBeInTheDocument();
    await user.selectOptions(auswahl, '21');
    expect(dialog.getByTestId('aus-lieferung')).toHaveTextContent(LIEFERANT.name);
    expect(dialog.getByTestId('aus-lieferung')).toHaveTextContent(PROJEKT_KURZ.name);
    expect(dialog.getByTestId('rekl-garantie-bis')).toHaveTextContent('10.01.2029');
    expect(dialog.queryByLabelText(de.reklamationen.felder.lieferant)).not.toBeInTheDocument();
    await user.type(dialog.getByLabelText(new RegExp(de.reklamationen.felder.beschreibung)), 'Treiber defekt');
    await user.click(dialog.getByRole('button', { name: de.reklamationen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'POST', '/reklamationen')).toHaveLength(1));
    const body = anfragen(protokoll, 'POST', '/reklamationen')[0]?.body as Record<string, unknown>;
    expect(body).toMatchObject({ lieferung_id: 21, firma_id: 5 });
    expect(body).not.toHaveProperty('projekt_id');
    expect(body).not.toHaveProperty('lieferant_firma_id');
  });

  it('p18: Garantiefall nach Garantieende – Hinweis „außerhalb der Garantie“, wird trotzdem gespeichert', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll, []) });
    const user = userEvent.setup();
    appRendern('/firmen/5?abschnitt=reklamationen');
    await user.click(await screen.findByRole('button', { name: de.reklamationen.anlegen }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.click(dialog.getByRole('radio', { name: de.reklamationen.art.garantiefall }));
    const auswahl = await dialog.findByLabelText(de.reklamationen.felder.lieferung);
    await waitFor(() => expect(within(auswahl).getAllByRole('option')).toHaveLength(3));
    expect(anfragen(protokoll, 'GET', '/lieferungen').at(-1)?.parameter.get('projekt_id')).toBeNull();
    await user.selectOptions(auswahl, '22');
    expect(await dialog.findByTestId('ausserhalb-garantie')).toHaveTextContent(de.reklamationen.ausserhalbGarantie);
    await user.selectOptions(auswahl, '21');
    expect(dialog.queryByTestId('ausserhalb-garantie')).not.toBeInTheDocument();
  });

  it('p18: Karte zeigt die Lieferung mit Link zur Bestellung, Garantieende und „außerhalb der Garantie“', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/projekte/7?abschnitt=reklamationen');
    const karte = within(await screen.findByTestId('reklamation'));
    expect(karte.getByRole('link', { name: /B-2627-003/ })).toHaveAttribute('href', '/bestellungen/3?lieferung=22');
    expect(karte.getByTestId('reklamation-lieferung')).toHaveTextContent('10.01.2025');
    expect(karte.getByTestId('badge-ausserhalb-garantie')).toHaveTextContent(de.reklamationen.ausserhalbGarantieKurz);
  });

  it('p18: Lieferung entfernen sendet lieferung_id null', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/projekte/7?abschnitt=reklamationen');
    await user.click(await screen.findByRole('button', { name: de.reklamationen.bearbeitenFuer.replace('{{beschreibung}}', 'Zwei Leuchten flackern') }));
    const dialog = within(await screen.findByRole('dialog'));
    const auswahl = dialog.getByLabelText(de.reklamationen.felder.lieferung);
    expect(auswahl).toHaveValue('22');
    await user.selectOptions(auswahl, '');
    await user.click(dialog.getByRole('button', { name: de.reklamationen.speichern }));
    await waitFor(() => expect(anfragen(protokoll, 'PATCH', '/reklamationen/1')).toHaveLength(1));
    expect(anfragen(protokoll, 'PATCH', '/reklamationen/1')[0]?.body).toMatchObject({ lieferung_id: null });
  });

  it('p18: Garantie-Benachrichtigung öffnet die Bestellung mit hervorgehobener Lieferung', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/lieferungen/21?projekt=7');
    const karten = await screen.findAllByTestId('lieferung');
    expect(karten[0]).toHaveAttribute('data-hervorgehoben', 'true');
    expect(anfragen(protokoll, 'GET', '/lieferungen/21')).toHaveLength(1);
  });

  it('p18: nicht sichtbare Lieferung aus der Benachrichtigung führt zum Projekt', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/lieferungen/99?projekt=7');
    expect(await screen.findByRole('tab', { name: de.projekte.abschnitte.bestellungen, selected: true })).toBeInTheDocument();
  });
});

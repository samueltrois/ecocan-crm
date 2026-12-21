import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { PersonAusgabe } from '../api/typen';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

// Synthetische Testdaten
function person(extra: Partial<PersonAusgabe> = {}): PersonAusgabe {
  return {
    id: 1,
    anrede: 'Frau',
    titel: 'Dr.',
    vorname: 'Anna',
    nachname: 'Beispiel',
    name: 'Dr. Anna Beispiel',
    mobil: '+436641234567',
    notiz: 'Nachfolgerin von Herrn Muster',
    beschaeftigungen: [
      {
        id: 7,
        person_id: 1,
        firma: { id: 5, name: 'Neue Testbau GmbH' },
        funktion: 'Einkauf',
        abteilung: null,
        telefon: '+4312345',
        email: 'a@example.invalid',
        ist_hauptkontakt: true,
        von: '2026-02-01',
        bis: null,
        aktuell: true,
      },
      {
        id: 3,
        person_id: 1,
        firma: { id: 2, name: 'Alte Probe AG' },
        funktion: 'Technik',
        abteilung: null,
        telefon: null,
        email: null,
        ist_hauptkontakt: false,
        von: '2020-01-01',
        bis: '2026-01-31',
        aktuell: false,
      },
    ],
    ...extra,
  };
}

function routen(protokoll: TestAnfrage[], patch?: (a: TestAnfrage) => [number, unknown]) {
  let aktuell = person();
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/personen/1' && a.methode === 'GET') return [200, aktuell];
    if (a.pfad === '/personen/1' && a.methode === 'PATCH') {
      if (patch) return patch(a);
      aktuell = { ...aktuell, ...(a.body as Partial<PersonAusgabe>), name: 'Dr. Anna Neuname' };
      return [200, aktuell];
    }
    return undefined;
  };
}

describe('k05: Personenseite', () => {
  it('k05 k07: zeigt Stammdaten, aktuelle und ehemalige Beschäftigungen mit Links zur Firma', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/personen/1');
    expect(await screen.findByRole('heading', { name: 'Dr. Anna Beispiel' })).toBeInTheDocument();
    expect(screen.getByText('Nachfolgerin von Herrn Muster')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /\+436641234567/ })).toHaveAttribute('href', 'tel:+436641234567');
    const [aktuell, frueher, ...rest] = screen.getAllByTestId('beschaeftigung');
    if (!aktuell || !frueher) throw new Error('Beschäftigungen fehlen');
    expect(rest).toHaveLength(0);
    expect(aktuell).toHaveAttribute('data-aktuell', 'true');
    expect(within(aktuell).getByRole('link', { name: 'Neue Testbau GmbH' })).toHaveAttribute(
      'href',
      '/firmen/5?abschnitt=ansprechpartner',
    );
    expect(within(aktuell).getByText(de.ansprechpartner.hauptkontakt)).toBeInTheDocument();
    expect(frueher).toHaveAttribute('data-aktuell', 'false');
    expect(within(frueher).getByText(/31\.01\.2026/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Früher bei 1 Firma' })).toBeInTheDocument();
  });

  it('k05: mit firma.bearbeiten Stammdaten ändern (PATCH /personen/{id})', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    appRendern('/personen/1');
    await user.click(await screen.findByRole('button', { name: de.person.bearbeiten }));
    const dialog = within(await screen.findByRole('dialog'));
    const nachname = dialog.getByLabelText(new RegExp(de.ansprechpartner.felder.nachname));
    await user.clear(nachname);
    await user.type(nachname, 'Neuname');
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    await waitFor(() => expect(protokoll.some((a) => a.methode === 'PATCH')).toBe(true));
    expect(protokoll.find((a) => a.methode === 'PATCH')?.body).toEqual({
      anrede: 'Frau',
      titel: 'Dr.',
      vorname: 'Anna',
      nachname: 'Neuname',
      mobil: '+436641234567',
      notiz: 'Nachfolgerin von Herrn Muster',
    });
    expect(await screen.findByRole('status')).toHaveTextContent(de.firmaDetail.gespeichert);
    expect(await screen.findByRole('heading', { name: 'Dr. Anna Neuname' })).toBeInTheDocument();
  });

  it('k05: Fehler beim Speichern bleiben im Dialog sichtbar', async () => {
    apiAttrappe({
      angemeldet: testBenutzer(RECHTE_VERKAUF),
      routen: routen([], () => [422, { code: 'validierung', meldung: 'x', details: [{ feld: 'body.mobil', hinweis: 'Format +43…' }] }]),
    });
    const user = userEvent.setup();
    appRendern('/personen/1');
    await user.click(await screen.findByRole('button', { name: de.person.bearbeiten }));
    const dialog = within(await screen.findByRole('dialog'));
    await user.click(dialog.getByRole('button', { name: de.allgemein.speichern }));
    expect(await dialog.findByText('Format +43…')).toBeInTheDocument();
    expect(dialog.getByRole('alert')).toHaveTextContent(de.fehler.api.validierung);
  });

  it('k05: ohne firma.bearbeiten kein Bearbeiten-Knopf', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle', 'firma.vorschlagen']), routen: routen([]) });
    appRendern('/personen/1');
    await screen.findByRole('heading', { name: 'Dr. Anna Beispiel' });
    expect(screen.queryByRole('button', { name: de.person.bearbeiten })).not.toBeInTheDocument();
  });

  it('k05: nicht sichtbare Person zeigt Hinweis', async () => {
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF) });
    appRendern('/personen/99');
    expect(await screen.findByRole('alert')).toHaveTextContent(de.fehler.api.nicht_gefunden);
  });

  it('k05 t01: am Handy (375 px) bedienbar', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([]) });
    appRendern('/personen/1');
    expect(await screen.findByRole('heading', { name: 'Dr. Anna Beispiel' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: de.person.bearbeiten })).toBeVisible();
    expect(screen.getByTestId('untere-navigation')).toBeInTheDocument();
  });
});

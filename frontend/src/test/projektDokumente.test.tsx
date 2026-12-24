// [P-13] Dokumentenablage je Projekt (gegen API-Vertrag Block P, Scheibe B, gemockt).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, auswahlBereit, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';
import { seite, testProjekt } from './projektdaten';

const DOKUMENT = {
  id: 21,
  dateiname: 'Lichtberechnung Halle 3.pdf',
  mime_typ: 'application/pdf',
  groesse_bytes: 204800,
  sha256: 'a'.repeat(64),
  kategorie: { code: 'lichtberechnung', bezeichnung: 'Lichtberechnung' },
  beschreibung: null,
  firma_id: null,
  projekt_id: 7,
  reklamation_id: null,
  hochgeladen_von: { id: 1, kuerzel: 'TV', name: 'Test Verkauf' },
  hochgeladen_am: '2026-12-20T10:00:00Z',
};

function routen(protokoll: TestAnfrage[]) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(a);
    if (a.pfad === '/projekte/7' && a.methode === 'GET') return [200, testProjekt(7, 'Hallenbeleuchtung Nord')];
    if (a.pfad === '/dokumente' && a.methode === 'GET') return [200, seite([DOKUMENT])];
    if (a.pfad === '/dokumente' && a.methode === 'POST') return [201, { ...DOKUMENT, id: 22 }];
    return undefined;
  };
}

describe('p13: Projektdokumente', () => {
  it('p13: Liste mit projekt_id, Kategorie und Download-Link', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    appRendern('/projekte/7?abschnitt=dokumente');
    const dok = within(await screen.findByTestId('dokument'));
    expect(dok.getByRole('link', { name: 'Lichtberechnung Halle 3.pdf' })).toHaveAttribute('href', '/api/v1/dokumente/21/datei');
    expect(dok.getByText('Lichtberechnung')).toBeInTheDocument();
    const get = protokoll.find((a) => a.pfad === '/dokumente' && a.methode === 'GET');
    expect(get?.parameter.get('projekt_id')).toBe('7');
    expect(get?.parameter.has('firma_id')).toBe(false);
  });

  it('p13: Hochladen sendet nur projekt_id (ohne firma_id) mit Kategorie', async () => {
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    const { container } = appRendern('/projekte/7?abschnitt=dokumente');
    await screen.findByTestId('dokument');
    const eingabe = container.querySelector('input[type="file"]:not([capture])') as HTMLInputElement;
    await user.upload(eingabe, new File(['%PDF-1.4 test'], 'Plan EG.pdf', { type: 'application/pdf' }));
    await user.selectOptions(await auswahlBereit(screen.getByLabelText(de.dokumente.kategorie)), 'plan');
    await user.click(screen.getByRole('button', { name: de.dokumente.hochladen }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/dokumente' && a.methode === 'POST')).toBe(true));
    const formular = protokoll.find((a) => a.methode === 'POST')?.body as FormData;
    expect(formular.get('projekt_id')).toBe('7');
    expect(formular.get('firma_id')).toBeNull();
    expect(formular.get('kategorie')).toBe('plan');
  });

  it('p13 t01: am Handy „Foto aufnehmen“ mit Kamera (accept image/*, capture) wählt Kategorie Foto', async () => {
    bildschirmSetzen('handy');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen(protokoll) });
    const user = userEvent.setup();
    const { container } = appRendern('/projekte/7?abschnitt=dokumente');
    expect(await screen.findByRole('button', { name: de.dokumente.fotoAufnehmen })).toBeInTheDocument();
    const kamera = container.querySelector('input[type="file"][capture]') as HTMLInputElement;
    expect(kamera).toHaveAttribute('accept', 'image/*');
    expect(kamera).toHaveAttribute('capture', 'environment');
    await user.upload(kamera, new File(['jpg'], 'baustelle.jpg', { type: 'image/jpeg' }));
    expect(await auswahlBereit(screen.getByLabelText(de.dokumente.kategorie))).toHaveValue('foto');
    await user.click(screen.getByRole('button', { name: de.dokumente.hochladen }));
    await waitFor(() => expect(protokoll.some((a) => a.pfad === '/dokumente' && a.methode === 'POST')).toBe(true));
    const formular = protokoll.find((a) => a.methode === 'POST')?.body as FormData;
    expect((formular.get('datei') as File).name).toBe('baustelle.jpg');
    expect(formular.get('kategorie')).toBe('foto');
  });

  it('p13 r01: ohne projekt.bearbeiten kein Hochladen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['firma.lesen_alle', 'firma.bearbeiten']), routen: routen([]) });
    appRendern('/projekte/7?abschnitt=dokumente');
    await screen.findByTestId('dokument');
    expect(screen.queryByRole('button', { name: de.dokumente.hochladen })).not.toBeInTheDocument();
  });
});

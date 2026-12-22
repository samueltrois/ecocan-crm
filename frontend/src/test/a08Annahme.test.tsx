// [A-08] Öffentliche Annahmeseite /annahme/:token gegen API-Vertrag Block A („Öffentliche Annahmeseite“, gemockt):
// ohne Anmeldung, ohne App-Navigation und Testmodus-Band, nie EK/Faktor/Marge, Zustände und Annahme. [T-01] Handy.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { AnnahmeSeite } from '../api/typenAngebot';
import { serviceWorkerErlaubt } from '../werkzeuge/serviceWorker';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_VERKAUF, testBenutzer, type TestAnfrage } from './hilfen';

const TOKEN = '6f1c2a9e-1111-4222-8333-944455556666';

function seite(extra: Partial<AnnahmeSeite> = {}): AnnahmeSeite {
  return {
    firma: { name: 'Muster Licht GmbH' },
    angebot: { nummer: 'A-2627-005', lexware_nummer: 'AG3459', datum: '2026-12-22', gueltig_bis: '2027-01-21' },
    einleitung: 'Sehr geehrte Frau Beispiel, gerne bieten wir an:',
    schlusstext: 'Mit freundlichen Grüßen',
    positionen: [
      { pos_nr: 1, text: 'LED-Panel 60×60, 4000 K', menge: 12, einheit: 'Stk', vk_einzel: 122.53, rabatt_pct: 0, vk_gesamt: 1470.36, ist_optional: false },
      { pos_nr: 2, text: 'Notlichtmodul', menge: 2, einheit: 'Stk', vk_einzel: 80, rabatt_pct: 5, vk_gesamt: 152, ist_optional: true },
    ],
    summe_netto: 1470.36,
    hinweis_preise: 'Alle Preise netto zuzüglich USt.',
    kontakt: { name: 'Test Verkauf', email: 'verkauf@example.invalid' },
    status: 'offen',
    angenommen_am: null,
    angenommen_name: null,
    ...extra,
  };
}

function routen(protokoll: TestAnfrage[], antworten: { get: () => [number, unknown]; post?: () => [number, unknown] }) {
  return (x: TestAnfrage): [number, unknown] | undefined => {
    protokoll.push(x);
    if (x.pfad === `/annahme/${TOKEN}` && x.methode === 'GET') return antworten.get();
    if (x.pfad === `/annahme/${TOKEN}` && x.methode === 'POST') return antworten.post?.() ?? [500, null];
    return undefined;
  };
}

const fehler = (status: number, code: string): [number, unknown] => [status, { code, meldung: 'x', details: null }];

/** Alle Adressen, die im ganzen App-Aufbau (Wurzel mit AuthProvider + App-Routen) abgerufen wurden. */
function abgerufen(f: ReturnType<typeof apiAttrappe>): string[] {
  return f.mock.calls.map(([u]) => String(u));
}

describe('a08: Öffentliche Annahmeseite', () => {
  it('[A-08] ohne Anmeldung erreichbar: kein Login-Redirect, keine Navigation, kein Testmodus-Band, nur /annahme abgerufen', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const f = apiAttrappe({ angemeldet: null, routen: routen(protokoll, { get: () => [200, seite()] }) });
    appRendern(`/annahme/${TOKEN}`);
    expect(await screen.findByRole('heading', { name: 'Angebot A-2627-005' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: de.anmeldung.absenden })).not.toBeInTheDocument();
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
    expect(screen.queryByText(/Testmodus/)).not.toBeInTheDocument();
    expect(abgerufen(f).every((u) => u.startsWith(`/api/v1/annahme/${TOKEN}`))).toBe(true);
  });

  it('[A-08] App-Aufbau (App.tsx in Wurzel mit AuthProvider): auf /annahme/… kein GET /auth/ich, nur /annahme/{token}', async () => {
    bildschirmSetzen('handy');
    const protokoll: TestAnfrage[] = [];
    const f = apiAttrappe({ angemeldet: null, routen: routen(protokoll, { get: () => [200, seite()] }) });
    appRendern(`/annahme/${TOKEN}`);
    expect(await screen.findByRole('heading', { name: 'Angebot A-2627-005' })).toBeInTheDocument();
    // Etwas warten, damit ein verspäteter Aufruf des AuthProviders sichtbar würde
    await new Promise((r) => setTimeout(r, 50));
    const urls = abgerufen(f);
    expect(urls.some((u) => u.includes('/auth/ich'))).toBe(false);
    expect(urls).toEqual([`/api/v1/annahme/${TOKEN}`]);
  });

  it('[A-08] [R-01] außerhalb der Annahmeseite fragt der AuthProvider die Anmeldung weiterhin ab', async () => {
    const f = apiAttrappe({ angemeldet: null });
    appRendern('/');
    expect(await screen.findByRole('button', { name: de.anmeldung.absenden })).toBeInTheDocument();
    expect(abgerufen(f)).toContain('/api/v1/auth/ich');
  });

  it('[A-08] [R-02] zeigt Positionen mit VK, Summe netto, optional gekennzeichnet, nie EK/Faktor/Marge (auch wenn die Antwort sie fälschlich enthielte)', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    const falsch = seite();
    // Falls der Server je zu viel schickte: die Seite zeigt nur ausdrücklich genannte Felder
    (falsch.positionen[0] as unknown as Record<string, unknown>).ek_einzel = 84.5;
    (falsch.positionen[0] as unknown as Record<string, unknown>).faktor = 1.45;
    (falsch as unknown as Record<string, unknown>).marge_pct = 31.03;
    apiAttrappe({ angemeldet: null, routen: routen(protokoll, { get: () => [200, falsch] }) });
    appRendern(`/annahme/${TOKEN}`);
    const tabelle = within(await screen.findByTestId('annahme-positionen'));
    expect(tabelle.getByText('LED-Panel 60×60, 4000 K')).toBeInTheDocument();
    expect(tabelle.getByText(/122,53/)).toBeInTheDocument();
    expect(tabelle.getByText(de.annahme.optional)).toBeInTheDocument();
    expect(within(screen.getByTestId('annahme-summe')).getByText(/1\.470,36/)).toBeInTheDocument();
    expect(screen.getByText(/Alle Preise netto zuzüglich USt\./)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/84,5|1,45|31,03/);
    expect(screen.getByText('Sehr geehrte Frau Beispiel, gerne bieten wir an:')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'verkauf@example.invalid' })).toHaveAttribute('href', 'mailto:verkauf@example.invalid');
  });

  it('[A-08] Annehmen: Name und Bestätigung Pflicht, Bemerkung optional; POST {name, bestaetigt: true, bemerkung}, danach Dank', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: null,
      routen: routen(protokoll, {
        get: () => [200, seite()],
        post: () => [200, seite({ status: 'angenommen', angenommen_am: '2026-12-23T10:15:00Z', angenommen_name: 'Maria Beispiel' })],
      }),
    });
    const user = userEvent.setup();
    appRendern(`/annahme/${TOKEN}`);
    const formular = within(await screen.findByTestId('annahme-formular'));
    await user.click(formular.getByRole('button', { name: de.annahme.annehmen }));
    expect(formular.getByText(de.annahme.pruef.name)).toBeInTheDocument();
    expect(formular.getByText(de.annahme.pruef.bestaetigt)).toBeInTheDocument();
    expect(protokoll.filter((x) => x.methode === 'POST')).toHaveLength(0);
    await user.type(formular.getByLabelText(new RegExp(de.annahme.name)), '  Maria Beispiel ');
    await user.type(formular.getByLabelText(de.annahme.bemerkung), 'bitte inkl. Option 2');
    await user.click(formular.getByLabelText(de.annahme.bestaetigen));
    await user.click(formular.getByRole('button', { name: de.annahme.annehmen }));
    await waitFor(() => expect(protokoll.filter((x) => x.methode === 'POST')).toHaveLength(1));
    expect(protokoll.find((x) => x.methode === 'POST')?.body).toEqual({ name: 'Maria Beispiel', bestaetigt: true, bemerkung: 'bitte inkl. Option 2' });
    const zustand = await screen.findByTestId('annahme-zustand');
    expect(zustand).toHaveAttribute('data-zustand', 'angenommen');
    expect(zustand).toHaveTextContent('Maria Beispiel');
    expect(screen.queryByTestId('annahme-formular')).not.toBeInTheDocument();
  });

  it('[A-08] Bemerkung leer wird als null gesendet', async () => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: null, routen: routen(protokoll, { get: () => [200, seite()], post: () => [200, seite({ status: 'angenommen', angenommen_name: 'Max', angenommen_am: '2026-12-23T10:00:00Z' })] }) });
    const user = userEvent.setup();
    appRendern(`/annahme/${TOKEN}`);
    const formular = within(await screen.findByTestId('annahme-formular'));
    await user.type(formular.getByLabelText(new RegExp(de.annahme.name)), 'Max');
    await user.click(formular.getByLabelText(de.annahme.bestaetigen));
    await user.click(formular.getByRole('button', { name: de.annahme.annehmen }));
    await waitFor(() => expect(protokoll.find((x) => x.methode === 'POST')?.body).toEqual({ name: 'Max', bestaetigt: true, bemerkung: null }));
  });

  it.each([
    ['angenommen', seite({ status: 'angenommen', angenommen_am: '2026-12-23T10:15:00Z', angenommen_name: 'Maria Beispiel' }), de.annahme.zustand.angenommenTitel],
    ['abgelaufen', seite({ status: 'abgelaufen' }), de.annahme.zustand.abgelaufenTitel],
    ['nicht_mehr_gueltig', seite({ status: 'nicht_mehr_gueltig' }), de.annahme.zustand.nichtMehrGueltigTitel],
  ])('[A-08] Zustand %s verständlich, ohne Annahme-Formular', async (code, daten, titel) => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: null, routen: routen([], { get: () => [200, daten] }) });
    appRendern(`/annahme/${TOKEN}`);
    const zustand = await screen.findByTestId('annahme-zustand');
    expect(zustand).toHaveAttribute('data-zustand', code);
    expect(within(zustand).getByText(titel)).toBeInTheDocument();
    expect(screen.queryByTestId('annahme-formular')).not.toBeInTheDocument();
  });

  it('[A-08] unbekannter Link (404): verständlicher Hinweis, kein Login', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: null, routen: routen([], { get: () => fehler(404, 'nicht_gefunden') }) });
    appRendern(`/annahme/${TOKEN}`);
    const zustand = await screen.findByTestId('annahme-zustand');
    expect(zustand).toHaveAttribute('data-zustand', 'unbekannt');
    expect(zustand).toHaveTextContent(de.annahme.zustand.unbekanntTitel);
    expect(screen.queryByRole('button', { name: de.anmeldung.absenden })).not.toBeInTheDocument();
  });

  it.each([
    ['bereits_angenommen', seite({ status: 'angenommen', angenommen_am: '2026-12-23T09:00:00Z', angenommen_name: 'Paul Muster' }), 'angenommen'],
    ['abgelaufen', seite({ status: 'abgelaufen' }), 'abgelaufen'],
    ['nicht_annehmbar', seite({ status: 'nicht_mehr_gueltig' }), 'nicht_mehr_gueltig'],
  ])('[A-08] POST 409 %s: Seite lädt neu und zeigt den aktuellen Zustand', async (code, nachher, zustandCode) => {
    bildschirmSetzen('pc');
    const protokoll: TestAnfrage[] = [];
    let gets = 0;
    apiAttrappe({
      angemeldet: null,
      routen: routen(protokoll, {
        get: () => {
          gets += 1;
          return [200, gets === 1 ? seite() : nachher];
        },
        post: () => fehler(409, code),
      }),
    });
    const user = userEvent.setup();
    appRendern(`/annahme/${TOKEN}`);
    const formular = within(await screen.findByTestId('annahme-formular'));
    await user.type(formular.getByLabelText(new RegExp(de.annahme.name)), 'Maria Beispiel');
    await user.click(formular.getByLabelText(de.annahme.bestaetigen));
    await user.click(formular.getByRole('button', { name: de.annahme.annehmen }));
    expect(await screen.findByTestId('annahme-zustand')).toHaveAttribute('data-zustand', zustandCode);
    expect(screen.queryByTestId('annahme-formular')).not.toBeInTheDocument();
  });

  it('[A-08] auch angemeldet bleibt die Seite ohne App-Navigation', async () => {
    bildschirmSetzen('pc');
    apiAttrappe({ angemeldet: testBenutzer(RECHTE_VERKAUF), routen: routen([], { get: () => [200, seite()] }) });
    appRendern(`/annahme/${TOKEN}`);
    expect(await screen.findByRole('heading', { name: 'Angebot A-2627-005' })).toBeInTheDocument();
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
  });

  it('[A-08] [T-01] am Handy: Positionen als Karten, Annehmen-Knopf über die ganze Breite', async () => {
    bildschirmSetzen('handy');
    apiAttrappe({ angemeldet: null, routen: routen([], { get: () => [200, seite()] }) });
    appRendern(`/annahme/${TOKEN}`);
    const karten = await screen.findAllByTestId('annahme-position');
    expect(karten).toHaveLength(2);
    expect(karten[0]?.tagName).not.toBe('TR');
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(within(karten[0] as HTMLElement).getByText(/12 Stk × 122,53/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: de.annahme.annehmen })).toBeInTheDocument();
  });
});

describe('a08: Service Worker nicht auf der Annahmeseite', () => {
  it('[A-08] [T-01] kein Service Worker für /annahme/…, in der App weiterhin', () => {
    expect(serviceWorkerErlaubt(`/annahme/${TOKEN}`)).toBe(false);
    expect(serviceWorkerErlaubt('/')).toBe(true);
    expect(serviceWorkerErlaubt('/angebote/5')).toBe(true);
    expect(serviceWorkerErlaubt('/anmelden')).toBe(true);
  });
});

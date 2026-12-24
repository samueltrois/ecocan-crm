// [T-06] [R-01] [R-02] Änderungsprotokoll in der Verwaltung (/verwaltung/protokoll, architektur.md §14.6, Vertrag R5).
// Gemockte API, synthetische Daten.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { apiAttrappe, appRendern, bildschirmSetzen, de, testBenutzer, type TestAnfrage } from './hilfen';
import { BESTELLUNG_NUR_EK, FIRMA_INSERT, FIRMA_UPDATE, LIEFERUNG_DELETE, seite } from './protokolldaten';

const LESER = ['protokoll.lesen', 'firma.lesen_alle'];

/** Antwort von GET /protokoll/tabellen für eine Person ohne benutzer.verwalten und ohne preise.ek_sehen (R5). */
const TABELLEN_STANDARD = ['angebot', 'angebot_position', 'bestellung', 'firma', 'person', 'rechnung'];

function routen(
  protokoll: TestAnfrage[],
  antwort: [number, unknown] = [200, seite([FIRMA_UPDATE, FIRMA_INSERT])],
  tabellen: [number, unknown] = [200, TABELLEN_STANDARD],
) {
  return (a: TestAnfrage): [number, unknown] | undefined => {
    if (a.pfad === '/protokoll/tabellen') {
      protokoll.push(a);
      return tabellen;
    }
    if (a.pfad === '/protokoll') {
      protokoll.push(a);
      return antwort;
    }
    return undefined;
  };
}

const anfragen = (p: TestAnfrage[]) => p.filter((a) => a.pfad === '/protokoll');
const letzte = (p: TestAnfrage[]) => anfragen(p).at(-1)?.parameter;

describe('t06: Änderungsprotokoll, Gesamtliste', () => {
  it('[T-06] zeigt je Eintrag Zeitpunkt, Person, Kanal, Aktion und geänderte Felder „alt → neu“ mit deutschen Feldnamen', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(LESER), routen: routen(p) });
    appRendern('/verwaltung/protokoll');
    const zeilen = await screen.findAllByTestId('protokoll-eintrag');
    expect(zeilen).toHaveLength(2);
    const z = within(zeilen[0] as HTMLElement);
    expect(z.getByText('Anna Beispiel (AB)')).toBeInTheDocument();
    expect(z.getByText(de.protokoll.kanaele.web)).toBeInTheDocument();
    expect(z.getByText(de.protokoll.aktionen.UPDATE)).toBeInTheDocument();
    expect(z.getByText(de.protokoll.tabellen.firma)).toBeInTheDocument();
    const aenderungen = z.getAllByTestId('protokoll-aenderung');
    expect(aenderungen.map((a) => a.getAttribute('data-feld'))).toEqual(['status_id', 'naechster_kontakt', 'zusatzfelder.messe_kontakt']);
    // Status als Bezeichnung des Auswahlwerts statt Id, Datum deutsch
    // (Auswahllisten und Felddefinitionen kommen einzeln an, bis dahin steht „Wird geladen …“ da)
    await waitFor(() => aenderungen.forEach((x) => expect(x).not.toHaveTextContent(de.allgemein.laden)));
    expect(aenderungen[0]).toHaveTextContent(`${de.protokoll.spalten.allgemein.status_id}: Chance → Interesse`);
    expect(aenderungen[1]).toHaveTextContent(`${de.protokoll.spalten.allgemein.naechster_kontakt}: 01.12.2026 → 15.01.2027`);
    expect(aenderungen[2]).toHaveTextContent('Eigenes Feld „messe_kontakt“: nein → ja');
    // INSERT ohne Person (Import): „System“, Kanal Import, ganzer Stand aufklappbar
    const z2 = within(zeilen[1] as HTMLElement);
    expect(z2.getByText(de.protokoll.ohneBenutzer)).toBeInTheDocument();
    expect(z2.getByText(de.protokoll.kanaele.import)).toBeInTheDocument();
    expect(z2.getByText(de.protokoll.angelegt)).toBeInTheDocument();
    expect(z2.queryByTestId('protokoll-stand')).not.toBeInTheDocument();
    await userEvent.setup().click(z2.getByRole('button', { name: de.protokoll.standZeigen }));
    const stand = z2.getByTestId('protokoll-stand');
    expect(within(stand).getByText(de.protokoll.spalten.allgemein.ort)).toBeInTheDocument();
    expect(within(stand).getByText('Musterstadt')).toBeInTheDocument();
    expect(within(stand).getByText(de.allgemein.ja)).toBeInTheDocument();
    // Anfrage: Gesamtliste ohne objekt, Seite 1, pro_seite höchstens 200
    const par = letzte(p);
    expect(par?.get('objekt')).toBeNull();
    expect(par?.get('seite')).toBe('1');
    expect(Number(par?.get('pro_seite'))).toBeLessThanOrEqual(200);
  });

  it('[T-06] Filter aus der Adresse: Tabelle, Datensatz, Person, Kanal (wiederholt), Aktion, Zeitraum, Seite', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(LESER), routen: routen(p, [200, seite([FIRMA_UPDATE], 120, 2)]) });
    appRendern('/verwaltung/protokoll?tabelle=firma&datensatz_id=12&benutzer_id=2&kanal=web&kanal=api&aktion=UPDATE&von=2026-12-01&bis=2026-12-31&seite=2');
    await screen.findAllByTestId('protokoll-eintrag');
    const par = letzte(p);
    expect(par?.get('tabelle')).toBe('firma');
    expect(par?.get('datensatz_id')).toBe('12');
    expect(par?.get('benutzer_id')).toBe('2');
    expect(par?.getAll('kanal')).toEqual(['web', 'api']);
    expect(par?.get('aktion')).toBe('UPDATE');
    expect(par?.get('von')).toBe('2026-12-01');
    expect(par?.get('bis')).toBe('2026-12-31');
    expect(par?.get('seite')).toBe('2');
    expect(screen.getByText(de.liste.gesamt_other.replace('{{anzahl}}', '120'))).toBeInTheDocument();
  });

  it('[T-06] Seitenblättern lädt die nächste Seite; eine Filteränderung springt auf Seite 1 zurück', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(LESER), routen: routen(p, [200, seite([FIRMA_UPDATE], 120)]) });
    const user = userEvent.setup();
    appRendern('/verwaltung/protokoll?tabelle=firma');
    await screen.findAllByTestId('protokoll-eintrag');
    await user.click(screen.getByRole('button', { name: de.liste.weiter }));
    await waitFor(() => expect(letzte(p)?.get('seite')).toBe('2'));
    await user.type(screen.getByLabelText(de.protokoll.filter.datensatz), '7');
    await waitFor(() => expect(letzte(p)?.get('datensatz_id')).toBe('7'));
    expect(letzte(p)?.get('seite')).toBe('1');
  });

  it('[T-06] Datum außerhalb 2000–2099: Fehler am Feld, keine Anfrage mit diesem Filter', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(LESER), routen: routen(p) });
    appRendern('/verwaltung/protokoll?von=1999-12-31');
    expect(await screen.findByText(de.protokoll.filter.datumGrenzen)).toBeInTheDocument();
    expect(anfragen(p)).toHaveLength(0);
  });

  it('[T-06] [T-01] am Handy erscheinen die Einträge als Karten', async () => {
    bildschirmSetzen('handy');
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(LESER), routen: routen(p) });
    appRendern('/verwaltung/protokoll');
    const karten = await screen.findByTestId('protokoll-karten');
    expect(within(karten).getAllByTestId('protokoll-eintrag')).toHaveLength(2);
    expect(screen.queryByTestId('protokoll-tabelle')).not.toBeInTheDocument();
  });

  it('[T-06] leere Liste zeigt einen Hinweis', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(LESER), routen: routen(p, [200, seite([])]) });
    appRendern('/verwaltung/protokoll');
    expect(await screen.findByText(de.protokoll.listeLeer)).toBeInTheDocument();
  });

  it('[T-06] Datensatz-Nr. nur zusammen mit einer Tabelle (Vertrag R5), sonst nicht gesendet und das Feld gesperrt', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(LESER), routen: routen(p) });
    appRendern('/verwaltung/protokoll?datensatz_id=12');
    await screen.findAllByTestId('protokoll-eintrag');
    expect(letzte(p)?.get('datensatz_id')).toBeNull();
    expect(screen.getByLabelText(de.protokoll.filter.datensatz)).toBeDisabled();
  });
});

describe('r01: Recht protokoll.lesen', () => {
  it('[R-01] [T-06] Kachel „Änderungsprotokoll“ in der Verwaltung nur mit protokoll.lesen', async () => {
    apiAttrappe({ angemeldet: testBenutzer(['protokoll.lesen']) });
    appRendern('/verwaltung');
    expect(await screen.findByTestId('kachel-protokoll')).toHaveAttribute('href', '/verwaltung/protokoll');
  });

  it('[R-01] ohne protokoll.lesen: keine Kachel, die Adresse zeigt „Keine Berechtigung“ und fragt nichts ab', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['benutzer.verwalten', 'firma.lesen_alle']), routen: routen(p) });
    appRendern('/verwaltung');
    await screen.findByTestId('kachel-verwaltungBenutzer');
    expect(screen.queryByTestId('kachel-protokoll')).not.toBeInTheDocument();
    appRendern('/verwaltung/protokoll');
    expect(await screen.findByRole('heading', { name: de.fehler.keineBerechtigung.titel })).toBeInTheDocument();
    expect(anfragen(p)).toHaveLength(0);
  });

  it('[R-01] 403 keine_berechtigung der API wird verständlich angezeigt', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(LESER),
      routen: routen(p, [403, { code: 'keine_berechtigung', meldung: 'x', details: { recht: 'protokoll.lesen' } }]),
    });
    appRendern('/verwaltung/protokoll');
    expect(await screen.findByRole('alert')).toHaveTextContent(de.fehler.api.keine_berechtigung);
  });
});

describe('r02: Gesamtliste nur mit firma.lesen_alle, EK-Felder fehlen ohne Fehler', () => {
  it('[R-01] [R-02] Tabellen-Filter zeigt genau die Tabellen aus GET /protokoll/tabellen (Rechte prüft die API), mit Bezeichnungen aus der Sprachdatei', async () => {
    const user = userEvent.setup();
    const optionen = async () => {
      const eingabe = screen.getByLabelText(de.protokoll.filter.tabelle, { selector: 'input' });
      await user.click(eingabe);
      // nur die Optionen dieses Auswahlfelds (die anderen Felder haben eigene Listen)
      const liste = await waitFor(() => {
        const id = eingabe.getAttribute('aria-controls');
        const el = id ? document.getElementById(id) : null;
        if (!el) throw new Error('Liste fehlt');
        return el;
      });
      return within(liste).getAllByRole('option', { hidden: true }).map((o) => o.textContent);
    };
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(LESER), routen: routen(p) });
    const { unmount } = appRendern('/verwaltung/protokoll');
    await screen.findAllByTestId('protokoll-eintrag');
    const ohne = await optionen();
    expect([...ohne].sort()).toEqual(TABELLEN_STANDARD.map((x) => de.protokoll.tabellen[x as keyof typeof de.protokoll.tabellen]).sort());
    for (const tabelle of ['benutzer', 'benutzer_recht', 'rollenvorlage_recht', 'benutzer_verbindung', 'recht', 'aufschlagsfaktor', 'projekt_faktor'] as const) {
      expect(ohne).not.toContain(de.protokoll.tabellen[tabelle]);
    }
    expect(p.filter((a) => a.pfad === '/protokoll/tabellen')).toHaveLength(1);
    unmount();
    // Mit benutzer.verwalten und preise.ek_sehen liefert die API mehr Tabellen; die Oberfläche filtert nicht selbst nach,
    // eine unbekannte Tabelle erscheint mit ihrem Code.
    const mehr = [...TABELLEN_STANDARD, 'benutzer', 'benutzer_recht', 'benutzer_verbindung', 'recht', 'rollenvorlage_recht', 'aufschlagsfaktor', 'projekt_faktor', 'zugangstoken'];
    apiAttrappe({ angemeldet: testBenutzer(LESER), routen: routen([], undefined, [200, mehr]) });
    appRendern('/verwaltung/protokoll');
    await screen.findAllByTestId('protokoll-eintrag');
    const mit = await optionen();
    for (const tabelle of ['benutzer', 'benutzer_recht', 'benutzer_verbindung', 'recht', 'rollenvorlage_recht', 'aufschlagsfaktor', 'projekt_faktor'] as const) {
      expect(mit).toContain(de.protokoll.tabellen[tabelle]);
    }
    expect(mit).toContain('zugangstoken');
  });

  it('[R-02] Fehler bei GET /protokoll/tabellen: die Liste lädt trotzdem, eine Tabelle aus der Adresse bleibt gewählt', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(LESER),
      routen: routen(p, undefined, [403, { code: 'keine_berechtigung', meldung: 'x', details: { recht: 'firma.lesen_alle' } }]),
    });
    appRendern('/verwaltung/protokoll?tabelle=firma');
    expect(await screen.findAllByTestId('protokoll-eintrag')).toHaveLength(2);
    expect(screen.getByLabelText(de.protokoll.filter.tabelle, { selector: 'input' })).toHaveValue(de.protokoll.tabellen.firma);
  });

  it('[R-02] ohne firma.lesen_alle: Hinweis auf den Reiter „Änderungen“, keine Anfrage an die Gesamtliste', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(['protokoll.lesen']), routen: routen(p) });
    appRendern('/verwaltung/protokoll');
    expect(await screen.findByTestId('protokoll-ohne-alle-kunden')).toHaveTextContent(de.protokoll.ohneAlleKunden);
    expect(anfragen(p)).toHaveLength(0);
    // auch keine Anfrage an GET /protokoll/tabellen (gleiche Rechte wie die Gesamtliste)
    expect(p.filter((a) => a.pfad === '/protokoll/tabellen')).toHaveLength(0);
  });

  it('[R-02] 403 mit details.recht = firma.lesen_alle zeigt denselben Hinweis', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({
      angemeldet: testBenutzer(LESER),
      routen: routen(p, [403, { code: 'keine_berechtigung', meldung: 'x', details: { recht: 'firma.lesen_alle' } }]),
    });
    appRendern('/verwaltung/protokoll');
    expect(await screen.findByTestId('protokoll-ohne-alle-kunden')).toBeInTheDocument();
    expect(screen.queryByText(de.fehler.api.keine_berechtigung)).not.toBeInTheDocument();
  });

  it('[R-02] ohne preise.ek_sehen fehlt ek_netto in alt und neu: kein Fehler, kein leerer Wert, sondern „keine sichtbaren Änderungen“', async () => {
    const p: TestAnfrage[] = [];
    apiAttrappe({ angemeldet: testBenutzer(LESER), routen: routen(p, [200, seite([BESTELLUNG_NUR_EK, LIEFERUNG_DELETE])]) });
    appRendern('/verwaltung/protokoll');
    const zeilen = await screen.findAllByTestId('protokoll-eintrag');
    const z = within(zeilen[0] as HTMLElement);
    expect(z.queryAllByTestId('protokoll-aenderung')).toHaveLength(0);
    expect(z.getByTestId('protokoll-keine-sichtbaren')).toHaveTextContent(de.protokoll.keineSichtbaren);
    expect(z.queryByText(/ek_netto|EK netto/)).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    // DELETE ohne Kanal: „ohne Angabe“, Datensatz gelöscht
    const z2 = within(zeilen[1] as HTMLElement);
    expect(z2.getByText(de.protokoll.geloescht)).toBeInTheDocument();
    expect(z2.getByText(de.protokoll.kanaele.ohne)).toBeInTheDocument();
  });
});

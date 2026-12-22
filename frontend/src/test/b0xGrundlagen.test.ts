// [B-01] [B-03] [P-18] Hilfen Block B: Geschäftsjahr, Garantieende-Vorschau, Fehlertexte. Nur synthetische Daten.
import { describe, expect, it } from 'vitest';
import { ApiFehler } from '../api/client';
import i18n from '../i18n';
import { feldFehler, fehlerText } from '../werkzeuge/fehler';
import { BESTELLDATUM_MAX, BESTELLDATUM_MIN, datumImBereich, geschaeftsjahrAuswahl, geschaeftsjahrBegrenzt, garantieBisVorschau, geschaeftsjahrAusText, geschaeftsjahrGrenzen, geschaeftsjahrKurz, geschaeftsjahrVon } from '../werkzeuge/geschaeftsjahr';

describe('b03: Geschäftsjahr 1.7. bis 30.6.', () => {
  it('b03: 30.6. gehört zum alten, 1.7. zum neuen Geschäftsjahr (lokales Datum)', () => {
    expect(geschaeftsjahrVon(new Date(2027, 5, 30))).toBe(2026);
    expect(geschaeftsjahrVon(new Date(2026, 6, 1))).toBe(2026);
    expect(geschaeftsjahrVon(new Date(2026, 11, 22))).toBe(2026);
    expect(geschaeftsjahrVon(new Date(2026, 0, 1))).toBe(2025);
    expect(geschaeftsjahrAusText('2027-06-30')).toBe(2026);
    expect(geschaeftsjahrAusText('2027-07-01')).toBe(2027);
  });

  it('b03: Anzeige „2026/27“ und Grenzen 1.7.–30.6.', () => {
    expect(geschaeftsjahrKurz(2026)).toBe('2026/27');
    expect(geschaeftsjahrKurz(2099)).toBe('2099/00');
    expect(geschaeftsjahrGrenzen(2026)).toEqual({ von: '2026-07-01', bis: '2027-06-30' });
  });
});

describe('p18: Garantieende wie in der Datenbank', () => {
  it('p18: Lieferdatum + Monate, Monatsende begrenzt (31.1. + 1 Monat = 28./29.2.), 0 Monate = Lieferdatum', () => {
    expect(garantieBisVorschau('2027-01-10', 24)).toBe('2029-01-10');
    expect(garantieBisVorschau('2027-01-31', 1)).toBe('2027-02-28');
    expect(garantieBisVorschau('2028-01-31', 1)).toBe('2028-02-29');
    expect(garantieBisVorschau('2026-12-15', 0)).toBe('2026-12-15');
    expect(garantieBisVorschau('2026-11-30', 3)).toBe('2027-02-28');
    expect(garantieBisVorschau('', 24)).toBeNull();
    expect(garantieBisVorschau('2027-01-10', -1)).toBeNull();
  });
});

describe('b01 b02: Fehlertexte Block B', () => {
  const t = i18n.getFixedT('de');
  it('b02: anteil_zu_hoch nennt Summe und Bestellwert, ohne Beträge (R-02) nur den allgemeinen Text', () => {
    const mit = fehlerText(t, new ApiFehler(422, { code: 'anteil_zu_hoch', meldung: 'x', details: { feld: 'vk_netto', summe: 12000, bestellwert: 10000 } }));
    expect(mit).toMatch(/12\.000,00/);
    expect(mit).toMatch(/10\.000,00/);
    expect(fehlerText(t, new ApiFehler(422, { code: 'anteil_zu_hoch', meldung: 'x', details: { feld: 'ek_netto' } }))).toBe(
      i18n.t('fehler.api.anteil_zu_hoch', { lng: 'de' }),
    );
  });

  it('b01: bestellung_storniert nennt das gesperrte Feld, bestellung_vorhanden die Nummer', () => {
    expect(fehlerText(t, new ApiFehler(409, { code: 'bestellung_storniert', meldung: 'x', details: { feld: 'vk_netto' } }))).toContain('VK netto');
    expect(fehlerText(t, new ApiFehler(409, { code: 'bestellung_vorhanden', meldung: 'x', details: { bestellung_id: 3, nummer: 'B-2627-001' } }))).toContain('B-2627-001');
  });

  it('b01 b02 p18: jeder neue 409/422-Code hat einen eigenen deutschen Text', () => {
    for (const code of [
      'bestellung_hat_lieferungen', 'keine_lieferung', 'bestellung_geliefert', 'lieferschein_doppelt', 'lieferung_in_reklamation',
      'kein_lieferant', 'kunde_nicht_beteiligt', 'projekt_verloren', 'angebot_passt_nicht', 'geschaeftsjahr_wechsel',
      'lieferdatum_vor_bestellung', 'garantie_monate_fehlt', 'bestellung_unbekannt', 'bestellung_passt_nicht', 'verkaeufer_fehlt',
    ]) {
      expect(fehlerText(t, new ApiFehler(409, { code, meldung: 'server' }))).toBe(i18n.t(`fehler.api.${code}`, { lng: 'de' }));
    }
  });
});

describe('b01 b02 b03: Jahresgrenzen der API', () => {
  const t = i18n.getFixedT('de');
  it('b03: Geschäftsjahr-Auswahl bietet nur 2000 bis 2098 an, auch an den Rändern', () => {
    expect(geschaeftsjahrAuswahl(new Date(2026, 11, 22))).toEqual([2026, 2025, 2024, 2023, 2022, 2021, 2020, 2019, 2018, 2017]);
    expect(geschaeftsjahrAuswahl(new Date(2004, 0, 15))).toEqual([2003, 2002, 2001, 2000]);
    expect(geschaeftsjahrAuswahl(new Date(2099, 8, 1))[0]).toBe(2098);
    expect(geschaeftsjahrAuswahl(new Date(2099, 8, 1)).every((j) => j >= 2000 && j <= 2098)).toBe(true);
    expect(geschaeftsjahrBegrenzt(1999)).toBe(2000);
    expect(geschaeftsjahrBegrenzt(2099)).toBe(2098);
  });

  it('b03: Datum im Bereich 2000-01-01 bis 2099-12-31, Bestelldatum 2000-07-01 bis 2099-06-30', () => {
    expect(datumImBereich('2000-01-01')).toBe(true);
    expect(datumImBereich('2099-12-31')).toBe(true);
    expect(datumImBereich('1999-12-31')).toBe(false);
    expect(datumImBereich('2100-01-01')).toBe(false);
    expect(datumImBereich('0202-01-01')).toBe(false);
    expect(datumImBereich('')).toBe(false);
    expect(datumImBereich('2000-06-30', BESTELLDATUM_MIN, BESTELLDATUM_MAX)).toBe(false);
    expect(datumImBereich('2099-06-30', BESTELLDATUM_MIN, BESTELLDATUM_MAX)).toBe(true);
  });

  it('b01 b02 b03: 422 validierung an query.gj, query.stichtag, bestelldatum, lieferdatum ergibt eine verständliche Meldung', () => {
    const fall = (feld: string, fehler = 'less_than_equal') =>
      fehlerText(t, new ApiFehler(422, { code: 'validierung', meldung: 'x', details: [{ feld, fehler, hinweis: 'Input should be less than or equal' }] }));
    expect(fall('query.gj')).toBe(i18n.t('fehler.grenzen.gj', { lng: 'de' }));
    expect(fall('query.stichtag', 'greater_than_equal')).toBe(i18n.t('fehler.grenzen.stichtag', { lng: 'de' }));
    expect(fall('bestelldatum')).toBe(i18n.t('fehler.grenzen.bestelldatum', { lng: 'de' }));
    expect(fall('lieferdatum')).toBe(i18n.t('fehler.grenzen.lieferdatum', { lng: 'de' }));
    expect(fall('query.datum_von')).toBe(i18n.t('fehler.grenzen.datumFilter', { lng: 'de' }));
    expect(fall('nummer')).toBe(i18n.t('fehler.api.validierung', { lng: 'de' }));
  });

  it('b01 b02: feldFehler ersetzt den allgemeinen Hinweis an Bestell- und Lieferdatum durch die Grenzen', () => {
    const f = new ApiFehler(422, {
      code: 'validierung',
      meldung: 'x',
      details: [
        { feld: 'bestelldatum', fehler: 'less_than_equal', hinweis: 'Der Wert ist zu groß.' },
        { feld: 'lieferdatum', fehler: 'greater_than_equal', hinweis: 'Der Wert ist zu klein.' },
        { feld: 'nummer', fehler: 'string_too_long', hinweis: 'Zu lang.' },
      ],
    });
    expect(feldFehler(f)).toEqual({
      bestelldatum: i18n.t('fehler.grenzen.bestelldatum', { lng: 'de' }),
      lieferdatum: i18n.t('fehler.grenzen.lieferdatum', { lng: 'de' }),
      nummer: 'Zu lang.',
    });
  });
});

// [B-01] [B-03] [P-18] Hilfen Block B: Geschäftsjahr, Garantieende-Vorschau, Fehlertexte. Nur synthetische Daten.
import { describe, expect, it } from 'vitest';
import { ApiFehler } from '../api/client';
import i18n from '../i18n';
import { fehlerText } from '../werkzeuge/fehler';
import { garantieBisVorschau, geschaeftsjahrAusText, geschaeftsjahrGrenzen, geschaeftsjahrKurz, geschaeftsjahrVon } from '../werkzeuge/geschaeftsjahr';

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

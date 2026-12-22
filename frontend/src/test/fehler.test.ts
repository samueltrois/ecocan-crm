import { describe, expect, it } from 'vitest';
import { ApiFehler } from '../api/client';
import i18n from '../i18n';
import { FEHLER_SCHLUESSEL, fehlerText } from '../werkzeuge/fehler';

describe('Fehlertexte aus der Sprachdatei [T-04] [K-02] [K-13]', () => {
  it('[T-04] jeder Fehlercode aus dem API-Vertrag hat einen Text in de.json', () => {
    const fehlend = Object.values(FEHLER_SCHLUESSEL).filter((s) => !i18n.exists(s, { lng: 'de' }));
    expect(fehlend).toEqual([]);
  });

  it('k02 k13: bekannte Codes ergeben den deutschen Text, unbekannte die Server-Meldung', () => {
    const t = i18n.getFixedT('de');
    expect(fehlerText(t, new ApiFehler(409, { code: 'dublette_uid', meldung: 'x' }))).toBe(
      i18n.t('fehler.api.dublette_uid', { lng: 'de' }),
    );
    expect(fehlerText(t, new ApiFehler(413, null))).toBe(i18n.t('fehler.api.datei_zu_gross', { lng: 'de' }));
    expect(fehlerText(t, new ApiFehler(409, { code: 'neu_unbekannt', meldung: 'Serverseitig erklärt' }))).toBe('Serverseitig erklärt');
    expect(fehlerText(t, new TypeError('Failed to fetch'))).toBe(i18n.t('fehler.api.allgemein', { lng: 'de' }));
  });

  it('p11: provision_summe_ungueltig nennt die Summe aus details', () => {
    const t = i18n.getFixedT('de');
    const text = fehlerText(t, new ApiFehler(422, { code: 'provision_summe_ungueltig', meldung: 'x', details: { summe: 99 } }));
    expect(text).toBe(i18n.t('fehler.api.provision_summe_ungueltig_mit', { lng: 'de', summe: 99 }));
    expect(text).toContain('99');
  });

  it('p03 p08: Pflichtregeln beim Phasenwechsel haben verständliche Texte', () => {
    const t = i18n.getFixedT('de');
    for (const code of ['verantwortlich_fehlt', 'wiedervorlage_fehlt', 'verlustgrund_fehlt']) {
      expect(fehlerText(t, new ApiFehler(422, { code, meldung: 'server' }))).toBe(i18n.t(`fehler.api.${code}`, { lng: 'de' }));
    }
  });
});

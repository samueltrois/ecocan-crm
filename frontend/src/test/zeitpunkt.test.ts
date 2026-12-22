// [P-12] [P-14] Abgabefrist und Termine: lokales Datum + Uhrzeit <-> ISO-Zeitpunkt mit Versatz.
import { describe, expect, it } from 'vitest';
import { ApiFehler } from '../api/client';
import i18n from '../i18n';
import { lokalAusZeitpunkt, zeitpunktAusLokal } from '../werkzeuge/datum';
import { fehlerText } from '../werkzeuge/fehler';

describe('p12 p14: Zeitpunkte', () => {
  it('p12: Datum und Uhrzeit ergeben einen ISO-Zeitpunkt mit dem lokalen Versatz an diesem Tag (Winter und Sommer)', () => {
    for (const [datum, zeit] of [['2027-01-20', '12:00'], ['2027-07-01', '09:30']] as const) {
      const iso = zeitpunktAusLokal(datum, zeit);
      expect(iso).toMatch(new RegExp(`^${datum}T${zeit}:00[+-]\\d{2}:\\d{2}$`));
      const d = new Date(iso ?? '');
      expect([d.getFullYear(), d.getMonth() + 1, d.getDate(), d.getHours(), d.getMinutes()]).toEqual([
        Number(datum.slice(0, 4)), Number(datum.slice(5, 7)), Number(datum.slice(8, 10)), Number(zeit.slice(0, 2)), Number(zeit.slice(3, 5)),
      ]);
      expect(lokalAusZeitpunkt(iso)).toEqual({ datum, zeit });
    }
  });

  it('p12: unvollständige Eingaben ergeben null bzw. leere Felder', () => {
    expect(zeitpunktAusLokal('2027-01-20', '')).toBeNull();
    expect(zeitpunktAusLokal('', '12:00')).toBeNull();
    expect(lokalAusZeitpunkt(null)).toEqual({ datum: '', zeit: '' });
  });

  it('p10 p14: neue Fehlercodes haben verständliche Texte', () => {
    const t = i18n.getFixedT('de');
    for (const code of ['rechnung_doppelt', 'projekt_unbekannt', 'beginn_fehlt']) {
      expect(fehlerText(t, new ApiFehler(422, { code, meldung: 'server' }))).toBe(i18n.t(`fehler.api.${code}`, { lng: 'de' }));
    }
  });
});

// [W-02] [W-05] [K-06] [R-02] Marge laut Rechnungen ehrlich anzeigen (§15.14): Sie zählt nur Rechnungen mit Gegenstück.
// - Rechnungen ohne Gegenstück stehen als Anzahl darunter (sichtbarer Text, kein Tooltip: Handy, T-01).
// - Marge 0, Prozentwert null und mindestens eine Rechnung ohne Gegenstück: „–“, weil nichts zu rechnen ist.
// - Ein Eurobetrag ungleich 0 bleibt stehen, auch ohne Prozentwert (Paar auf mehrere Zeilen verteilt).
import { Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import type { UmsatzWerte } from '../../api/auswertungen';
import { useFormat } from './teile';

function nichtBerechenbar(w: UmsatzWerte): boolean {
  return w.marge_rechnung_eur === 0 && w.marge_rechnung_pct === null && ((w.marge_rechnung_anzahl_ohne_ek ?? 0) > 0 || (w.marge_rechnung_anzahl_ohne_umsatz ?? 0) > 0);
}

/** Betrag oder „–“, darunter die Rechnungen ohne Gegenstück. Nur Phrasing-Inhalt, damit er in Zelle, Karte und Text passt. */
export function RechnungsmargeWert({ w }: { w: UmsatzWerte }) {
  const { t } = useTranslation();
  const f = useFormat();
  const ohneEk = w.marge_rechnung_anzahl_ohne_ek ?? 0;
  const ohneUmsatz = w.marge_rechnung_anzahl_ohne_umsatz ?? 0;
  return (
    <>
      <span data-testid="rechnungsmarge">{f.euro(nichtBerechenbar(w) ? null : w.marge_rechnung_eur)}</span>
      {ohneEk > 0 && (
        <Text component="span" display="block" size="xs" fw={400} c="dimmed" data-testid="ohne-gegenstueck">
          {t('auswertung.rechnungsmarge.kundenrechnungen', { count: ohneEk })}
        </Text>
      )}
      {ohneUmsatz > 0 && (
        <Text component="span" display="block" size="xs" fw={400} c="dimmed" data-testid="ohne-gegenstueck">
          {t('auswertung.rechnungsmarge.lieferantenrechnungen', { count: ohneUmsatz })}
        </Text>
      )}
    </>
  );
}

// [A-07] [K-19] 422 platzhalter_unbekannt verständlich: welche Platzhalter unbekannt sind und welche erlaubt wären
// (details {platzhalter, erlaubt} wie K-19). Andere Fehler zeigt der normale Fehlerhinweis.
import { Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { fehlerCode, fehlerDetails } from '../werkzeuge/fehler';
import { Fehlerhinweis } from './Fehlerhinweis';

function liste(wert: unknown): string[] {
  if (Array.isArray(wert)) return wert.map(String);
  if (typeof wert === 'string' && wert) return [wert];
  return [];
}

export function PlatzhalterFehler({ fehler }: { fehler: unknown }) {
  const { t } = useTranslation();
  if (fehlerCode(fehler) !== 'platzhalter_unbekannt') return <Fehlerhinweis fehler={fehler} />;
  const d = fehlerDetails(fehler);
  const unbekannt = liste(d.platzhalter);
  const erlaubt = liste(d.erlaubt);
  return (
    <Fehlerhinweis fehler={fehler}>
      {unbekannt.length > 0 && (
        <Text size="sm" data-testid="platzhalter-unbekannt">
          {t('textvorlagen.platzhalterUnbekannt', { liste: unbekannt.map((p) => `{{${p}}}`).join(', ') })}
        </Text>
      )}
      {erlaubt.length > 0 && (
        <Text size="xs" c="dimmed">
          {t('textvorlagen.platzhalterErlaubt', { liste: erlaubt.map((p) => `{{${p}}}`).join(', ') })}
        </Text>
      )}
    </Fehlerhinweis>
  );
}

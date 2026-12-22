// [A-07] Verwaltung der Textvorlagen und Textbausteine unter /verwaltung/textvorlagen (Recht textvorlagen.verwalten).
// Dieselbe Komponente wie im Reiter „Vorlagen“ der Mailings (K-19), damit es nur eine Pflege gibt.
import { Stack, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { TextvorlagenVerwaltung } from '../komponenten/TextvorlagenVerwaltung';

export function Textvorlagen() {
  const { t } = useTranslation();
  return (
    <Stack gap="md" data-ansicht="textvorlagen">
      <Seitenkopf titel={t('ansichten.textvorlagen.titel')} />
      <Text size="sm" c="dimmed">
        {t('textvorlagen.hinweis')}
      </Text>
      <TextvorlagenVerwaltung />
    </Stack>
  );
}

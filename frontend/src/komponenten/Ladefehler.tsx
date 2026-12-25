// [P-08] [P-07] Eine Auswahl konnte nicht geladen werden: verständliche Meldung mit „Erneut laden“. Der Knopf lädt nur
// die Auswahl neu und sendet kein Formular ab, Eingaben bleiben stehen.
import { Alert, Button, Stack, Text } from '@mantine/core';
import { IconAlertCircle, IconRefresh } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';

export function Ladefehler({ text, neuLaden }: { text: string; neuLaden: () => void }) {
  const { t } = useTranslation();
  return (
    <Alert color="red" variant="light" icon={<IconAlertCircle size={18} />} role="alert">
      <Stack gap="xs" align="flex-start">
        <Text size="sm">{text}</Text>
        <Button type="button" size="xs" variant="default" leftSection={<IconRefresh size={14} />} onClick={neuLaden}>
          {t('allgemein.erneutLaden')}
        </Button>
      </Stack>
    </Alert>
  );
}

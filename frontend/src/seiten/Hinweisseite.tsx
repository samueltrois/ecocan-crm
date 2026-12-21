// Keine Berechtigung [R-01] oder unbekannte Adresse.
import { Button, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

export function Hinweisseite({ art }: { art: 'keineBerechtigung' | 'nichtGefunden' }) {
  const { t } = useTranslation();
  const titel = art === 'keineBerechtigung' ? t('fehler.keineBerechtigung.titel') : t('fehler.nichtGefunden.titel');
  const text = art === 'keineBerechtigung' ? t('fehler.keineBerechtigung.text') : t('fehler.nichtGefunden.text');
  return (
    <Stack gap="md" align="flex-start">
      <Title order={1} size="h2">
        {titel}
      </Title>
      <Text>{text}</Text>
      <Button component={Link} to="/" variant="light">
        {t('fehler.zurStartseite')}
      </Button>
    </Stack>
  );
}

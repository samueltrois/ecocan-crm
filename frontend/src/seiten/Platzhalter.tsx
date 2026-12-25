// Ansicht, die es noch nicht gibt: Titel, kurze Beschreibung und ein verständlicher Hinweis.
import { Alert, Badge, Group, Stack, Text, Title } from '@mantine/core';
import { IconTools } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';
import type { Ansicht } from '../ansichten';

export function Platzhalter({ ansicht }: { ansicht: Ansicht }) {
  const { t } = useTranslation();
  const { id } = useParams();
  const Symbol = ansicht.icon;

  return (
    <Stack gap="md" data-ansicht={ansicht.code}>
      <Group gap="sm" wrap="nowrap">
        <Symbol size={28} stroke={1.6} aria-hidden />
        <Title order={1} size="h2">
          {t(ansicht.titelSchluessel)}
        </Title>
      </Group>
      {id !== undefined && <Text c="dimmed">{t('allgemein.kennung', { id })}</Text>}
      <Text>{t(ansicht.beschreibungSchluessel)}</Text>
      <Alert variant="light" color="gray" icon={<IconTools size={18} />}>
        {t('allgemein.nochNichtVerfuegbar')}
      </Alert>
      <Group gap={6}>
        {ansicht.kennungen.map((k) => (
          <Badge key={k} variant="outline" color="gray" size="sm">
            {k}
          </Badge>
        ))}
      </Group>
    </Stack>
  );
}

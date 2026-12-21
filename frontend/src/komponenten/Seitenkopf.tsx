import { Group, Title } from '@mantine/core';
import type { ReactNode } from 'react';

/** Überschrift einer Ansicht (h1) mit optionalen Aktionen rechts; am Handy umbrechend (T-01). */
export function Seitenkopf({ titel, aktionen }: { titel: ReactNode; aktionen?: ReactNode }) {
  return (
    <Group justify="space-between" align="center" gap="sm">
      <Title order={1} size="h2" style={{ wordBreak: 'break-word' }}>
        {titel}
      </Title>
      {aktionen && <Group gap="xs">{aktionen}</Group>}
    </Group>
  );
}

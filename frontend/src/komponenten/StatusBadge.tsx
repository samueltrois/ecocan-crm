// [K-08] Status als farbige Marke. Die Bezeichnung kommt vom Server (Auswahlliste kundenstatus).
import { Badge } from '@mantine/core';
import type { Wert } from '../api/typen';

const FARBEN: Readonly<Record<string, string>> = {
  angebot: 'green',
  chance: 'teal',
  interesse: 'blue',
  kontakt_halten: 'gray',
  derzeit_kein_bedarf: 'dark',
};

export function StatusBadge({ status }: { status: Wert | null | undefined }) {
  if (!status) {
    return null;
  }
  return (
    <Badge color={FARBEN[status.code] ?? 'gray'} variant="light" data-status={status.code}>
      {status.bezeichnung}
    </Badge>
  );
}

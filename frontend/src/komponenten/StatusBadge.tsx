// [K-08] Status als farbige Marke. Bezeichnung und Reihenfolge kommen vom Server (Auswahlliste
// kundenstatus, Angebote zuerst); die Farbe ergibt sich aus der Position, nicht aus geratenen Codes.
import { Badge } from '@mantine/core';
import type { Wert } from '../api/typen';
import { useAuswahl } from '../werkzeuge/auswahlKontext';

const FARBEN_NACH_POSITION = ['green', 'teal', 'blue', 'gray', 'dark'] as const;

export function StatusBadge({ status }: { status: Wert | null | undefined }) {
  const auswahl = useAuswahl();
  if (!status) {
    return null;
  }
  const position = auswahl.optionen('kundenstatus').findIndex((o) => o.value === status.code);
  const farbe = position >= 0 ? (FARBEN_NACH_POSITION[Math.min(position, FARBEN_NACH_POSITION.length - 1)] ?? 'gray') : 'gray';
  return (
    <Badge color={farbe} variant="light" data-status={status.code}>
      {status.bezeichnung}
    </Badge>
  );
}

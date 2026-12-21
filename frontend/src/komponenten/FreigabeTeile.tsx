// Gemeinsame Bausteine der Freigaben-Karten [K-04] [K-21].
import { Text } from '@mantine/core';
import type { FreigabeStatus } from '../api/typen';

export const STATUS_SCHLUESSEL: Readonly<Record<FreigabeStatus, string>> = {
  offen: 'freigaben.status.offen',
  freigegeben: 'freigaben.status.freigegeben',
  abgelehnt: 'freigaben.status.abgelehnt',
  zurueckgezogen: 'freigaben.status.zurueckgezogen',
};

export function Zeile({ label, wert }: { label: string; wert: string | null | undefined }) {
  if (!wert) return null;
  return (
    <Text size="sm" style={{ wordBreak: 'break-word' }}>
      <Text span c="dimmed">
        {label}:
      </Text>{' '}
      {wert}
    </Text>
  );
}

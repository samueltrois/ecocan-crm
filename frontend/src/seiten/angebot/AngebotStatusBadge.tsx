// [A-01] [A-03] Status eines Angebots als farbige Marke; „abgelaufen“ zusätzlich (gueltig_bis < heute).
import { Badge, Group } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import type { AngebotStatus } from '../../api/typenAngebot';
import { STATUS_SCHLUESSEL } from './schluessel';

const FARBE: Readonly<Record<AngebotStatus, string>> = {
  entwurf: 'gray',
  freigabe_noetig: 'orange',
  freigegeben: 'teal',
  versendet: 'blue',
  angenommen: 'green',
  abgelehnt: 'red',
  storniert: 'dark',
};

export function AngebotStatusBadge({ status, abgelaufen }: { status: AngebotStatus; abgelaufen?: boolean }) {
  const { t } = useTranslation();
  return (
    <Group gap={4} wrap="nowrap">
      <Badge color={FARBE[status] ?? 'gray'} variant="light" data-status={status} style={{ textTransform: 'none' }}>
        {t(STATUS_SCHLUESSEL[status] ?? 'angebote.status.entwurf')}
      </Badge>
      {abgelaufen && (
        <Badge color="red" variant="outline" style={{ textTransform: 'none' }}>
          {t('angebote.abgelaufen')}
        </Badge>
      )}
    </Group>
  );
}

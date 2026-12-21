import { Group, Pagination, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

/** Seitenblättern für Listen {eintraege, gesamt, seite, pro_seite}. */
export function Seitenblaettern({
  gesamt,
  seite,
  proSeite,
  aendern,
}: {
  gesamt: number;
  seite: number;
  proSeite: number;
  aendern: (seite: number) => void;
}) {
  const { t } = useTranslation();
  const seiten = Math.max(1, Math.ceil(gesamt / proSeite));
  return (
    <Group justify="space-between" gap="xs">
      <Text size="sm" c="dimmed">
        {t('liste.gesamt', { count: gesamt, anzahl: gesamt })}
      </Text>
      {seiten > 1 && (
        <Pagination
          total={seiten}
          value={seite}
          onChange={aendern}
          size="sm"
          siblings={0}
          aria-label={t('liste.seitenblaettern')}
          getControlProps={(art) =>
            art === 'next'
              ? { 'aria-label': t('liste.weiter') }
              : art === 'previous'
                ? { 'aria-label': t('liste.zurueck') }
                : {}
          }
        />
      )}
    </Group>
  );
}

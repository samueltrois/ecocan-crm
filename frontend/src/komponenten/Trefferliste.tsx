// [K-02] [K-03] Ähnliche bzw. doppelte Firmen. Nicht sichtbare Treffer (R-02) ohne Link.
import { Anchor, Badge, Group, List, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import type { AehnlicheFirma } from '../api/typen';

export function Trefferliste({ treffer, testId }: { treffer: AehnlicheFirma[]; testId?: string }) {
  const { t } = useTranslation();
  return (
    <List spacing={4} size="sm" data-testid={testId}>
      {treffer.map((f, i) => {
        const ort = [f.plz, f.ort].filter(Boolean).join(' ');
        return (
          <List.Item key={f.id ?? `n${i}`}>
            <Group gap={6} wrap="wrap">
              {f.sichtbar && f.id !== null ? (
                <Anchor component={Link} to={`/firmen/${f.id}`} target="_blank" fw={600}>
                  {f.name}
                </Anchor>
              ) : (
                <Text span fw={600}>
                  {f.name}
                </Text>
              )}
              {ort && (
                <Text span c="dimmed">
                  {ort}
                </Text>
              )}
              <Badge size="xs" variant="outline" color="gray">
                {t('treffer.aehnlichkeit', { prozent: Math.round(f.aehnlichkeit * 100) })}
              </Badge>
              {!f.sichtbar && (
                <Text span size="xs" c="dimmed">
                  {t('treffer.nichtSichtbar')}
                </Text>
              )}
            </Group>
          </List.Item>
        );
      })}
    </List>
  );
}

/** Treffer aus details.treffer einer 409-Antwort. */
export function trefferAusDetails(details: Record<string, unknown>): AehnlicheFirma[] {
  return Array.isArray(details.treffer) ? (details.treffer as AehnlicheFirma[]) : [];
}

// [P-02] In jeder Firma sichtbar: an welchen Projekten sie in welcher Rolle beteiligt ist (GET /firmen/{id}/projekte).
import { Anchor, Badge, Button, Card, Group, Loader, Stack, Text } from '@mantine/core';
import { IconPlus } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { firmaProjekteLaden } from '../../api/projekte';
import type { FirmaAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

export function ProjekteAbschnitt({ firma }: { firma: FirmaAusgabe }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const liste = useAnfrage(`firma-projekte|${firma.id}`, (signal) => firmaProjekteLaden(firma.id, signal));
  const eintraege = liste.daten ?? [];

  return (
    <Stack gap="sm">
      {hatEinesDerRechte(['projekt.bearbeiten']) && (
        <Button component={Link} to="/projekte/neu" state={{ firma: { id: firma.id, name: firma.name } }} variant="light" leftSection={<IconPlus size={16} />} w="fit-content">
          {t('projekte.anlegen')}
        </Button>
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('projekte.firma.leer')}</Text>}
      {eintraege.map((e) => (
        <Card key={`${e.projekt_id}|${e.rolle.code}`} withBorder padding="sm" radius="md" data-testid="firma-projekt">
          <Group justify="space-between" wrap="wrap" gap="xs">
            <Stack gap={0}>
              <Anchor component={Link} to={`/projekte/${e.projekt_id}`} fw={600}>
                {e.name}
              </Anchor>
              <Text size="xs" c="dimmed">
                {e.nummer}
              </Text>
            </Stack>
            <Group gap={4}>
              <Badge variant="outline" color="gray">
                {e.rolle.bezeichnung}
              </Badge>
              <Badge variant="light">{e.phase.bezeichnung}</Badge>
              {e.ist_rechnungsempfaenger && (
                <Badge color="teal" variant="light">
                  {t('projekte.firma.rechnungsempfaenger')}
                </Badge>
              )}
            </Group>
          </Group>
        </Card>
      ))}
    </Stack>
  );
}

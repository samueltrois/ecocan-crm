// [R-01] Rollenvorlagen nur lesend (§14.1, Frage 38): Vorlage -> Rechte. Geändert wird eine Vorlage bis zur Antwort
// nur über eine Migration, weil sie auf alle Personen der Vorlage auf einmal wirkt.
import { Alert, Card, Loader, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { IconLock } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { rechteLaden, rollenvorlagenLaden } from '../../api/verwaltung';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

export function Rollenvorlagen() {
  const { t } = useTranslation();
  const vorlagen = useAnfrage('rollenvorlagen', (signal) => rollenvorlagenLaden(signal));
  const rechte = useAnfrage('rechte', (signal) => rechteLaden(signal));
  const name = (code: string) => rechte.daten?.find((r) => r.code === code)?.bezeichnung ?? code;
  return (
    <Stack gap="md" data-ansicht="rollenvorlagen">
      <Seitenkopf titel={t('ansichten.rollenvorlagen.titel')} />
      <Alert color="gray" variant="light" icon={<IconLock size={18} />}>
        {t('verwaltung.rollenvorlagen.nurLesend')}
      </Alert>
      <Fehlerhinweis fehler={vorlagen.fehler} />
      {vorlagen.laden && !vorlagen.daten && <Loader aria-label={t('allgemein.laden')} />}
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
        {(vorlagen.daten ?? []).map((v) => (
          <Card key={v.code} withBorder padding="md" radius="md" data-testid="rollenvorlage">
            <Stack gap="xs">
              <Title order={2} size="h4">
                {v.bezeichnung}
              </Title>
              <Text size="xs" c="dimmed">
                {t('verwaltung.rollenvorlagen.anzahl', { count: v.rechte.length, anzahl: v.rechte.length })}
              </Text>
              <Stack gap={2} component="ul" style={{ margin: 0, paddingLeft: 18 }}>
                {[...v.rechte].sort().map((r) => (
                  <Text key={r} size="sm" component="li">
                    {name(r)}
                  </Text>
                ))}
              </Stack>
            </Stack>
          </Card>
        ))}
      </SimpleGrid>
    </Stack>
  );
}

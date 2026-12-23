// [R-01] [R-03] [T-06] Verwaltung-Übersicht (§14.5): je Bereich eine Kachel, jede nur mit ihrem Recht sichtbar.
// Die API prüft dasselbe Recht, die Oberfläche blendet nur aus. Hat niemand felder.verwalten, sehen Personen mit
// benutzer.verwalten einen Hinweis (GET /rechte/inhaber?recht=felder.verwalten, nur mit benutzer.verwalten abgefragt).
import { Alert, Anchor, Card, Group, SimpleGrid, Stack, Text } from '@mantine/core';
import { IconInfoCircle } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ANSICHTEN, type Ansicht } from '../../ansichten';
import { rechtInhaberLaden } from '../../api/verwaltung';
import { useAuth } from '../../auth/kontext';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

/** Bereiche der Verwaltung in der Reihenfolge der Kacheln (§14.5). Datenschutz mit Teil 3 (T-06). */
export const VERWALTUNG_BEREICHE: readonly string[] = [
  'verwaltungBenutzer',
  'rollenvorlagen',
  'teams',
  'felder',
  'auswahllisten',
  'einstellungen',
  'sollWerte',
  'produktgruppen',
  'exportprofile',
  'textvorlagen',
  'protokoll',
  'datenschutz',
  'import',
];

function Kachel({ ansicht }: { ansicht: Ansicht }) {
  const { t } = useTranslation();
  const Symbol = ansicht.icon;
  return (
    <Card withBorder padding="md" radius="md" component={Link} to={ansicht.pfad} data-testid={`kachel-${ansicht.code}`}>
      <Group gap="sm" wrap="nowrap" align="flex-start">
        <Symbol size={28} stroke={1.6} aria-hidden />
        <Stack gap={2}>
          <Text fw={600}>{t(ansicht.titelSchluessel)}</Text>
          <Text size="sm" c="dimmed">
            {t(ansicht.beschreibungSchluessel)}
          </Text>
        </Stack>
      </Group>
    </Card>
  );
}

function FelderHinweis() {
  const { t } = useTranslation();
  const { daten } = useAnfrage('rechte/inhaber/felder.verwalten', (signal) => rechtInhaberLaden('felder.verwalten', signal));
  if (!daten || daten.length > 0) return null;
  return (
    <Alert color="yellow" variant="light" icon={<IconInfoCircle size={18} />} data-testid="hinweis-felder-niemand">
      {t('verwaltung.niemandFelder')}{' '}
      <Anchor component={Link} to="/verwaltung/benutzer">
        {t('verwaltung.zuBenutzern')}
      </Anchor>
    </Alert>
  );
}

export function Verwaltung() {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const kacheln = VERWALTUNG_BEREICHE.map((code) => ANSICHTEN.find((a) => a.code === code)).filter(
    (a): a is Ansicht => a !== undefined && hatEinesDerRechte(a.rechte),
  );
  return (
    <Stack gap="md" data-ansicht="verwaltung">
      <Seitenkopf titel={t('ansichten.verwaltung.titel')} />
      {hatEinesDerRechte(['benutzer.verwalten']) && <FelderHinweis />}
      {kacheln.length === 0 ? (
        <Text c="dimmed">{t('verwaltung.keineBereiche')}</Text>
      ) : (
        <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="md">
          {kacheln.map((a) => (
            <Kachel key={a.code} ansicht={a} />
          ))}
        </SimpleGrid>
      )}
    </Stack>
  );
}

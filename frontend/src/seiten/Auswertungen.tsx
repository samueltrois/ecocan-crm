// Auswertungen. Gebaut: [P-09] Pipeline-Ampel je Verkäufer (Anzahl, Volumen, gewichtetes Volumen der Pipeline
// Anfrage bis Verhandlung, darunter Auftrag/Lieferung als eigene Zeile, überfällige Wiedervorlagen, rot ab Einstellung).
// Mit auswertung.alle alle Verkäufer, mit auswertung.eigene nur die eigene Zeile (filtert der Server).
// [P-16] Referenzliste auf Knopfdruck (für alle Angemeldeten, R-02 filtert der Server). W-01 bis W-04 folgen.
import { Alert, Anchor, Badge, Card, Group, Loader, SimpleGrid, Stack, Table, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { pipelineAmpelLaden } from '../api/projektarbeit';
import type { AmpelZeile } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { betragAnzeigen } from './projekt/werkzeug';
import { ReferenzlisteBereich } from './Referenzliste';

function Ampelkarte({ z }: { z: AmpelZeile }) {
  const { t, i18n } = useTranslation();
  const euro = (n: number) => betragAnzeigen(n, i18n.language);
  return (
    <Card
      withBorder
      padding="sm"
      radius="md"
      data-testid="ampel"
      data-rot={z.rot ? 'true' : 'false'}
      style={{ borderLeftWidth: 6, borderLeftColor: `var(--mantine-color-${z.rot ? 'red' : 'green'}-6)` }}
    >
      <Stack gap="xs">
        <Group justify="space-between" wrap="nowrap">
          <Text fw={600}>
            {z.benutzer.name} ({z.benutzer.kuerzel})
          </Text>
          <Badge color={z.rot ? 'red' : 'green'} variant="filled">
            {t(z.rot ? 'ampel.rot' : 'ampel.gruen')}
          </Badge>
        </Group>
        <Table.ScrollContainer minWidth={300}>
        <Table withRowBorders={false} verticalSpacing={2} fz="sm">
          <Table.Thead>
            <Table.Tr>
              <Table.Th />
              <Table.Th ta="right">{t('ampel.anzahl')}</Table.Th>
              <Table.Th ta="right">{t('ampel.volumen')}</Table.Th>
              <Table.Th ta="right">{t('ampel.gewichtet')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            <Table.Tr data-testid="ampel-pipeline">
              <Table.Td>{t('ampel.pipeline')}</Table.Td>
              <Table.Td ta="right">{z.anzahl_pipeline}</Table.Td>
              <Table.Td ta="right">{euro(z.volumen_pipeline)}</Table.Td>
              <Table.Td ta="right">{euro(z.volumen_pipeline_gewichtet)}</Table.Td>
            </Table.Tr>
            <Table.Tr data-testid="ampel-auftrag">
              <Table.Td c="dimmed">{t('ampel.auftragLieferung')}</Table.Td>
              <Table.Td ta="right" c="dimmed">
                {z.anzahl_offen - z.anzahl_pipeline}
              </Table.Td>
              <Table.Td ta="right" c="dimmed">
                {euro(z.volumen - z.volumen_pipeline)}
              </Table.Td>
              <Table.Td ta="right" c="dimmed">
                {euro(z.volumen_gewichtet - z.volumen_pipeline_gewichtet)}
              </Table.Td>
            </Table.Tr>
          </Table.Tbody>
        </Table>
        </Table.ScrollContainer>
        <Text size="sm" c={z.rot ? 'red.7' : undefined} fw={z.rot ? 600 : undefined} data-testid="ampel-ueberfaellig">
          {t('ampel.ueberfaellig', { anzahl: z.anzahl_ueberfaellig })}
        </Text>
      </Stack>
    </Card>
  );
}

function PipelineAmpel() {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const ampel = useAnfrage('pipeline-ampel', (signal) => pipelineAmpelLaden({}, signal));
  const daten = ampel.daten;
  return (
    <Stack gap="sm" data-testid="pipeline-ampel">
      <Title order={2} size="h3">
        {t('ampel.titel')}
      </Title>
      <Text size="sm" c="dimmed">
        {t('ampel.erklaerung')}
      </Text>
      <Fehlerhinweis fehler={ampel.fehler} />
      {ampel.laden && !daten && <Loader aria-label={t('allgemein.laden')} />}
      {daten && (
        <Group gap="xs" wrap="wrap">
          <Text size="sm">
            {daten.schwelle_rot === null ? t('ampel.keineSchwelle') : t('ampel.schwelle', { anzahl: daten.schwelle_rot })}
          </Text>
          {hatEinesDerRechte(['einstellungen.verwalten']) && (
            <Anchor component={Link} to="/verwaltung/einstellungen" size="sm">
              {t('ampel.schwelleAendern')}
            </Anchor>
          )}
        </Group>
      )}
      {daten && daten.verkaeufer.length === 0 && <Text c="dimmed">{t('ampel.leer')}</Text>}
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="sm">
        {daten?.verkaeufer.map((z) => <Ampelkarte key={z.benutzer.id} z={z} />)}
      </SimpleGrid>
    </Stack>
  );
}

export function Auswertungen() {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const darfAmpel = hatEinesDerRechte(['auswertung.alle', 'auswertung.eigene']);
  return (
    <Stack gap="md" data-ansicht="auswertungen">
      <Seitenkopf titel={t('ansichten.auswertungen.titel')} />
      {darfAmpel ? (
        <PipelineAmpel />
      ) : (
        <Alert color="gray" variant="light" role="note">
          {t('ampel.ohneRecht')}
        </Alert>
      )}
      <ReferenzlisteBereich />
      <Alert color="gray" variant="light" role="note">
        {t('ampel.weitereFolgen')}
      </Alert>
    </Stack>
  );
}

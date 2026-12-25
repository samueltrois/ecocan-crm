// [P-16] Referenzliste auf Knopfdruck: abgeschlossene Projekte mit „als Referenz freigegeben“, die man sehen darf (R-02).
// Vorschau als Tabelle (GET /referenzliste?format=json), Download als PDF und Excel (format=pdf|xlsx).
import { Anchor, Button, Card, Group, Loader, Stack, Table, Text, Title } from '@mantine/core';
import { IconDownload, IconFileSpreadsheet, IconListDetails } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { apiAdresse } from '../api/client';
import { referenzlisteLaden } from '../api/projektarbeit';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { datumAnzeigen, zeitpunktAnzeigen } from '../werkzeuge/datum';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { zahlAnzeigen } from './projekt/werkzeug';

export function ReferenzlisteBereich() {
  const { t, i18n } = useTranslation();
  const sprache = i18n.language;
  const [abruf, setAbruf] = useState(0);
  const liste = useAnfrage(abruf > 0 ? `referenzliste|${abruf}` : null, (signal) => referenzlisteLaden(signal));
  const r = liste.daten;
  const zahl = (n: number | null) => (n === null ? '' : zahlAnzeigen(n, sprache));

  return (
    <Stack gap="sm" data-testid="referenzliste">
      <Title order={2} size="h3">
        {t('referenzliste.titel')}
      </Title>
      <Text size="sm" c="dimmed">
        {t('referenzliste.erklaerung')}
      </Text>
      <Group gap="xs" wrap="wrap">
        <Button leftSection={<IconListDetails size={16} />} onClick={() => setAbruf((n) => n + 1)} loading={liste.laden}>
          {t('referenzliste.anzeigen')}
        </Button>
        <Button component="a" href={apiAdresse('/referenzliste?format=pdf')} download variant="default" leftSection={<IconDownload size={16} />}>
          {t('referenzliste.pdf')}
        </Button>
        <Button component="a" href={apiAdresse('/referenzliste?format=xlsx')} download variant="default" leftSection={<IconFileSpreadsheet size={16} />}>
          {t('referenzliste.excel')}
        </Button>
      </Group>
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !r && <Loader aria-label={t('allgemein.laden')} />}
      {r && r.eintraege.length === 0 && <Text c="dimmed">{t('referenzliste.leer')}</Text>}
      {r && r.eintraege.length > 0 && (
        <Card withBorder padding="xs" radius="md">
          <Text size="xs" c="dimmed" mb={4}>
            {t('referenzliste.stand', { zeitpunkt: zeitpunktAnzeigen(r.erstellt_am, sprache) })}
          </Text>
          <Table.ScrollContainer minWidth={720}>
            <Table striped fz="sm" verticalSpacing={4}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('referenzliste.spalten.projekt')}</Table.Th>
                  <Table.Th>{t('referenzliste.spalten.auftraggeber')}</Table.Th>
                  <Table.Th>{t('referenzliste.spalten.ort')}</Table.Th>
                  <Table.Th>{t('referenzliste.spalten.umsetzungBis')}</Table.Th>
                  <Table.Th ta="right">{t('referenzliste.spalten.kwh')}</Table.Th>
                  <Table.Th ta="right">{t('referenzliste.spalten.co2')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {r.eintraege.map((e) => (
                  <Table.Tr key={e.projekt_id} data-testid="referenz">
                    <Table.Td>
                      <Anchor component={Link} to={`/projekte/${e.projekt_id}`} size="sm">
                        {e.nummer}
                      </Anchor>{' '}
                      {e.name}
                    </Table.Td>
                    <Table.Td>{e.auftraggeber?.name ?? ''}</Table.Td>
                    <Table.Td>{e.ort ?? ''}</Table.Td>
                    <Table.Td>{datumAnzeigen(e.umsetzung_bis, sprache)}</Table.Td>
                    <Table.Td ta="right">{zahl(e.einsparung_kwh_jahr)}</Table.Td>
                    <Table.Td ta="right">
                      {e.co2_faktor_fehlt ? (
                        <Text span size="sm" c="orange.8">
                          {t('projekte.energie.faktorFehlt')}
                        </Text>
                      ) : (
                        zahl(e.einsparung_co2_kg_jahr)
                      )}
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
              <Table.Tfoot>
                <Table.Tr data-testid="referenz-summe" fw={700}>
                  <Table.Td colSpan={4}>
                    {t('referenzliste.summe', { count: r.summe.projekte, anzahl: r.summe.projekte })}
                    <Text size="xs" c="dimmed" fw={400}>
                      {t('referenzliste.co2Anteil', { count: r.summe.projekte, mit: r.summe.projekte_mit_co2, gesamt: r.summe.projekte })}
                    </Text>
                  </Table.Td>
                  <Table.Td ta="right">{zahl(r.summe.einsparung_kwh_jahr)}</Table.Td>
                  <Table.Td ta="right">{zahl(r.summe.einsparung_co2_kg_jahr)}</Table.Td>
                </Table.Tr>
              </Table.Tfoot>
            </Table>
          </Table.ScrollContainer>
        </Card>
      )}
    </Stack>
  );
}

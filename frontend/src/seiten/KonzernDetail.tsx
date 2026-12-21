// [K-06] Konzern mit seinen Gesellschaften. Jede Gesellschaft ist eine eigene Firma.
// Der Konzernumsatz kommt mit den Auswertungen (W-02); hier wird keine Zahl gezeigt.
import { Alert, Anchor, Badge, Card, Group, Loader, Stack, Text, Title } from '@mantine/core';
import { IconChartBar } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { konzernFirmenLaden, konzernLaden } from '../api/crm';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../komponenten/Seitenblaettern';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { StatusBadge } from '../komponenten/StatusBadge';
import { datumAnzeigen } from '../werkzeuge/datum';
import { useAnfrage } from '../werkzeuge/useAnfrage';

const PRO_SEITE = 50;

export function KonzernDetail() {
  const { t, i18n } = useTranslation();
  const { id = '' } = useParams();
  const [seite, setSeite] = useState(1);
  const konzern = useAnfrage(`konzern|${id}`, (signal) => konzernLaden(id, signal));
  const firmen = useAnfrage(`konzern-firmen|${id}|${seite}`, (signal) =>
    konzernFirmenLaden(id, { seite, pro_seite: PRO_SEITE }, signal),
  );
  const k = konzern.daten && String(konzern.daten.id) === id ? konzern.daten : null;
  const eintraege = firmen.daten?.eintraege ?? [];

  return (
    <Stack gap="md" data-ansicht="konzern">
      <Seitenkopf titel={k ? k.name : t('ansichten.konzern.titel')} />
      <Fehlerhinweis fehler={konzern.fehler} />
      {konzern.laden && !k && <Loader aria-label={t('allgemein.laden')} />}
      {k && (
        <>
          {k.notiz && <Text>{k.notiz}</Text>}
          <Text size="sm" c="dimmed">
            {t('konzern.hinweis')}
          </Text>
          <Alert color="gray" variant="light" icon={<IconChartBar size={18} />} role="note" data-testid="konzernumsatz-hinweis">
            {t('konzern.umsatzFolgt')}
          </Alert>
          <Title order={2} size="h4">
            {t('konzern.gesellschaften', { count: k.anzahl_firmen })}
          </Title>
          <Fehlerhinweis fehler={firmen.fehler} />
          {firmen.daten && eintraege.length === 0 && <Text c="dimmed">{t('konzern.keineFirmen')}</Text>}
          <Stack gap="xs">
            {eintraege.map((f) => (
              <Card key={f.id} withBorder padding="sm" radius="md" data-testid="konzern-firma">
                <Group justify="space-between" wrap="wrap" gap="xs">
                  <Stack gap={0}>
                    <Anchor component={Link} to={`/firmen/${f.id}`} fw={600}>
                      {f.name}
                    </Anchor>
                    <Text size="sm" c="dimmed">
                      {[f.plz, f.ort].filter(Boolean).join(' ')}
                    </Text>
                  </Stack>
                  <Group gap={4}>
                    {f.klassifizierung && (
                      <Badge variant="outline" color="gray">
                        {f.klassifizierung.bezeichnung}
                      </Badge>
                    )}
                    <StatusBadge status={f.status} />
                    <Text size="xs" c="dimmed">
                      {t('firmen.naechsterKontaktAm', { datum: datumAnzeigen(f.naechster_kontakt, i18n.language) })}
                    </Text>
                  </Group>
                </Group>
              </Card>
            ))}
          </Stack>
          {firmen.daten && (
            <Seitenblaettern gesamt={firmen.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />
          )}
        </>
      )}
    </Stack>
  );
}

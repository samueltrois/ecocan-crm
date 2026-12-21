// [K-19] Werbeeinwilligung einer Person: Einwilligung erteilen oder Widerspruch eintragen
// (PATCH /personen/{id} mit werbung_erlaubt). Ohne Einwilligung oder nach Widerspruch keine Mailings.
import { Badge, Button, Card, Group, Stack, Text } from '@mantine/core';
import { IconMailCheck, IconMailOff } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { personAendern } from '../api/crm';
import type { PersonAusgabe } from '../api/typen';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { Fehlerhinweis } from './Fehlerhinweis';

export function Werbeeinwilligung({
  person,
  darfBearbeiten,
  geaendert,
}: {
  person: PersonAusgabe;
  darfBearbeiten: boolean;
  geaendert: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const erlaubt = person.werbung_erlaubt === true;

  async function setzen(wert: boolean) {
    setSendet(true);
    setFehler(null);
    try {
      await personAendern(person.id, { werbung_erlaubt: wert });
      geaendert();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid="werbeeinwilligung" data-erlaubt={String(erlaubt)}>
      <Stack gap="xs">
        <Group gap="xs" wrap="wrap">
          <Text fw={600}>{t('werbung.titel')}</Text>
          {erlaubt ? (
            <Badge color="green" variant="light">
              {t('werbung.erlaubt')}
            </Badge>
          ) : person.werbung_widerspruch_am ? (
            <Badge color="red" variant="light">
              {t('werbung.widerspruch')}
            </Badge>
          ) : (
            <Badge color="gray" variant="light">
              {t('werbung.keine')}
            </Badge>
          )}
        </Group>
        {erlaubt && person.werbung_einwilligung_am && (
          <Text size="sm" c="dimmed">
            {t('werbung.einwilligungAm', { zeitpunkt: zeitpunktAnzeigen(person.werbung_einwilligung_am, i18n.language) })}
          </Text>
        )}
        {!erlaubt && person.werbung_widerspruch_am && (
          <Text size="sm" c="dimmed">
            {t('werbung.widerspruchAm', { zeitpunkt: zeitpunktAnzeigen(person.werbung_widerspruch_am, i18n.language) })}
          </Text>
        )}
        <Text size="xs" c="dimmed">
          {t('werbung.hinweis')}
        </Text>
        <Fehlerhinweis fehler={fehler} />
        {darfBearbeiten && (
          <Group gap="xs">
            {erlaubt ? (
              <Button size="sm" variant="default" color="red" leftSection={<IconMailOff size={16} />} onClick={() => void setzen(false)} loading={sendet}>
                {t('werbung.widerspruchSetzen')}
              </Button>
            ) : (
              <Button size="sm" variant="light" leftSection={<IconMailCheck size={16} />} onClick={() => void setzen(true)} loading={sendet}>
                {t('werbung.erlaubtSetzen')}
              </Button>
            )}
          </Group>
        )}
      </Stack>
    </Card>
  );
}

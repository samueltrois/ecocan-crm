// [A-07] Angebotshistorie: gesendete Mails zum Angebot (Betreff, Zeitpunkt, Empfänger) aus GET /angebote/{id} `mails`.
// [A-08] Je Mail die Öffnungen „geöffnet (ungefähr)“ (erste_oeffnung_am, oeffnungen).
import { Card, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import type { Angebot } from '../../api/typenAngebot';
import { zeitpunktAnzeigen } from '../../werkzeuge/datum';

export function AngebotMails({ angebot }: { angebot: Angebot }) {
  const { t, i18n } = useTranslation();
  const mails = Array.isArray(angebot.mails) ? angebot.mails : [];
  if (mails.length === 0 && !angebot.versendet_am) return null;
  return (
    <Stack gap="xs" data-testid="angebot-mails">
      <Title order={2} size="h4">
        {t('angebote.mails.titel')}
      </Title>
      {angebot.versendet_am && (
        <Text size="sm" c="dimmed">
          {t('angebote.mails.versendetAm', { zeitpunkt: zeitpunktAnzeigen(angebot.versendet_am, i18n.language) })}
        </Text>
      )}
      {mails.map((m) => (
        <Card key={m.id} withBorder padding="xs" radius="sm" data-testid="angebot-mail">
          <Text size="sm" fw={600} style={{ wordBreak: 'break-word' }}>
            {m.betreff || t('angebote.mails.ohneBetreff')}
          </Text>
          <Text size="xs" c="dimmed" style={{ wordBreak: 'break-word' }}>
            {t('angebote.mails.zeile', {
              zeitpunkt: zeitpunktAnzeigen(m.gesendet_am, i18n.language),
              an: Array.isArray(m.empfaenger) ? m.empfaenger.join(', ') : '',
            })}
          </Text>
          {typeof m.oeffnungen === 'number' && (
            <Text size="xs" c={m.oeffnungen > 0 ? 'green.8' : 'dimmed'} data-testid="mail-oeffnung">
              {m.oeffnungen > 0
                ? t('angebote.oeffnung.geoeffnet', { count: m.oeffnungen, zeitpunkt: zeitpunktAnzeigen(m.erste_oeffnung_am, i18n.language) })
                : t('angebote.oeffnung.nichtGeoeffnet')}
            </Text>
          )}
        </Card>
      ))}
    </Stack>
  );
}

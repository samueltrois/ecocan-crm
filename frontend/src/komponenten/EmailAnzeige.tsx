// [K-14] Eine E-Mail aus Outlook bzw. aus dem CRM (GET /emails/{id}) im Dialog.
import { Anchor, Badge, Group, Loader, Modal, Stack, Text } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { emailLaden } from '../api/prio2';
import type { EmailAusgabe } from '../api/typen';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { Fehlerhinweis } from './Fehlerhinweis';

export function RichtungBadge({ e }: { e: Pick<EmailAusgabe, 'richtung'> }) {
  const { t } = useTranslation();
  return (
    <Badge variant="light" color={e.richtung === 'eingehend' ? 'blue' : 'teal'} size="sm">
      {e.richtung === 'eingehend' ? t('emails.eingehend') : t('emails.ausgehend')}
    </Badge>
  );
}

function Inhalt({ id }: { id: number }) {
  const { t, i18n } = useTranslation();
  const mail = useAnfrage(`email|${id}`, (signal) => emailLaden(id, signal));
  const m = mail.daten;
  if (!m) {
    return (
      <Stack>
        <Fehlerhinweis fehler={mail.fehler} />
        {mail.laden && <Loader aria-label={t('allgemein.laden')} />}
      </Stack>
    );
  }
  return (
    <Stack gap="xs" data-testid="email-detail">
      <Group gap="xs" wrap="wrap">
        <RichtungBadge e={m} />
        <Badge variant="outline" color="gray" size="sm">
          {m.herkunft === 'crm' ? t('emails.herkunftCrm') : t('emails.herkunftOutlook')}
        </Badge>
        <Text size="sm" c="dimmed">
          {zeitpunktAnzeigen(m.gesendet_am, i18n.language)}
        </Text>
      </Group>
      <Text size="sm">{t('emails.von', { adresse: m.absender })}</Text>
      <Text size="sm" style={{ wordBreak: 'break-word' }}>
        {t('emails.an', { adressen: m.empfaenger.join(', ') })}
      </Text>
      {m.firmen.length > 0 && (
        <Group gap="xs" wrap="wrap">
          <Text size="sm">{t('emails.firmen')}</Text>
          {m.firmen.map((f) => (
            <Anchor key={f.id} component={Link} to={`/firmen/${f.id}?abschnitt=emails`} size="sm">
              {f.name}
            </Anchor>
          ))}
        </Group>
      )}
      <Text fw={600}>{m.betreff ?? t('emails.ohneBetreff')}</Text>
      <Text size="sm" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
        {m.inhalt_text ?? ''}
      </Text>
    </Stack>
  );
}

export function EmailDialog({ id, schliessen }: { id: number | null; schliessen: () => void }) {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  return (
    <Modal opened={id !== null} onClose={schliessen} title={t('emails.detailTitel')} size="lg" fullScreen={istHandy}>
      {id !== null && <Inhalt id={id} />}
    </Modal>
  );
}

// Rückfrage vor dem Löschen (P-12, P-14, P-15) oder Versenden (W-05): Abbrechen oder bestätigen; Fehler bleiben im Dialog sichtbar.
import { Button, Group, Modal, Stack, Text } from '@mantine/core';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Fehlerhinweis } from './Fehlerhinweis';

export function Rueckfrage({
  offen,
  titel,
  frage,
  hinweis,
  knopf,
  farbe = 'red',
  laeuft,
  fehler,
  abbrechen,
  bestaetigen,
}: {
  offen: boolean;
  titel: string;
  frage: string;
  hinweis?: ReactNode;
  knopf: string;
  farbe?: string;
  laeuft: boolean;
  fehler: unknown;
  abbrechen: () => void;
  bestaetigen: () => void;
}) {
  const { t } = useTranslation();
  return (
    <Modal opened={offen} onClose={abbrechen} title={titel} centered>
      <Stack gap="sm">
        <Text style={{ wordBreak: 'break-word' }}>{frage}</Text>
        {hinweis && (
          <Text size="sm" c="dimmed">
            {hinweis}
          </Text>
        )}
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button color={farbe} loading={laeuft} onClick={bestaetigen}>
            {knopf}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

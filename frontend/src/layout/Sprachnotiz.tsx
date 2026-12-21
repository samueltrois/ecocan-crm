// [K-21] Knopf „Sprachnotiz“, am Handy immer sichtbar. Phase 3: nur Platzhalter-Dialog.
import { Alert, Button, Modal, Stack, Text } from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';
import { IconMicrophone, IconTools } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';

export function SprachnotizKnopf({ schwebend }: { schwebend: boolean }) {
  const { t } = useTranslation();
  const [offen, { open, close }] = useDisclosure(false);

  return (
    <>
      <Button
        leftSection={<IconMicrophone size={20} />}
        onClick={open}
        radius="xl"
        size={schwebend ? 'md' : 'sm'}
        variant={schwebend ? 'filled' : 'light'}
        data-testid="sprachnotiz-knopf"
        style={
          schwebend
            ? {
                position: 'fixed',
                right: 16,
                bottom: 'calc(var(--app-shell-footer-offset, 64px) + 16px + env(safe-area-inset-bottom))',
                zIndex: 200,
                boxShadow: 'var(--mantine-shadow-md)',
              }
            : undefined
        }
      >
        {t('sprachnotiz.knopf')}
      </Button>
      <Modal opened={offen} onClose={close} title={t('sprachnotiz.titel')} centered>
        <Stack gap="md">
          <Text>{t('sprachnotiz.text')}</Text>
          <Alert variant="light" color="gray" icon={<IconTools size={18} />}>
            {t('sprachnotiz.phase4')}
          </Alert>
          <Button onClick={close} variant="default">
            {t('allgemein.schliessen')}
          </Button>
        </Stack>
      </Modal>
    </>
  );
}

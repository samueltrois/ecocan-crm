// [K-21] Knopf „Sprachnotiz“, am Handy immer sichtbar (schwebend), am PC in der Kopfzeile.
// Auf einer Firmenseite (/firmen/:id) ist die Firma automatisch vorgewählt.
import { Button, Modal } from '@mantine/core';
import { useDisclosure, useMediaQuery } from '@mantine/hooks';
import { IconMicrophone } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { useLocation } from 'react-router';
import { SprachnotizDialog } from '../sprachnotiz/SprachnotizDialog';
import { HANDY_MEDIA_QUERY } from './navigation';

/** Firma aus der Adresse, nur numerische IDs (nicht /firmen/neu). */
function firmaAusPfad(pfad: string): number | null {
  const treffer = pfad.match(/^\/firmen\/(\d+)(?:\/|$)/);
  return treffer ? Number(treffer[1]) : null;
}

export function SprachnotizKnopf({ schwebend }: { schwebend: boolean }) {
  const { t } = useTranslation();
  const [offen, { open, close }] = useDisclosure(false);
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const { pathname } = useLocation();
  const firmaId = firmaAusPfad(pathname);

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
      <Modal
        opened={offen}
        onClose={close}
        title={t('sprachnotiz.titel')}
        fullScreen={istHandy}
        size="lg"
        closeOnClickOutside={false}
      >
        {offen && <SprachnotizDialog key={firmaId ?? 'ohne'} firmaVorgabeId={firmaId} schliessen={close} />}
      </Modal>
    </>
  );
}

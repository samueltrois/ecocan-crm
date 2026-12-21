import { Center, Loader } from '@mantine/core';
import { useTranslation } from 'react-i18next';

export function Laden() {
  const { t } = useTranslation();
  return (
    <Center h="100dvh" role="status" aria-label={t('allgemein.laden')}>
      <Loader />
    </Center>
  );
}

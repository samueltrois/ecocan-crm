// [B-01] [B-03] Seite „Bestellliste“ (/bestellungen): Geschäftsjahr, Filter, Vorjahresvergleich, Liste.
import { Stack } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { BestellListe } from './BestellListe';
import { BestellungAnlegenKnopf } from './BestellungAnlegen';

export function Bestellungen() {
  const { t } = useTranslation();
  return (
    <Stack gap="md" data-ansicht="bestellungen">
      <Seitenkopf titel={t('ansichten.bestellungen.titel')} />
      <BestellListe hauptseite aktionen={<BestellungAnlegenKnopf />} />
    </Stack>
  );
}

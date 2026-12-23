// [P-16] Referenzliste als eigene Ansicht für alle Angemeldeten. Seit Block R (R4) ist „Auswertungen“ nur mit
// auswertung.alle oder auswertung.eigene erreichbar; die Referenzliste (GET /referenzliste: angemeldet, R-02 filtert
// der Server) soll aber weiter für alle auf Knopfdruck abrufbar bleiben.
import { Stack } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { ReferenzlisteBereich } from './Referenzliste';

export function ReferenzlisteSeite() {
  const { t } = useTranslation();
  return (
    <Stack gap="md" data-ansicht="referenzliste">
      <Seitenkopf titel={t('ansichten.referenzliste.titel')} />
      <ReferenzlisteBereich />
    </Stack>
  );
}

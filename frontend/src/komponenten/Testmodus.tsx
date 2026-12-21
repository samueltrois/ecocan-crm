// Kennzeichnung des Testmodus von Fremdsystem-Adaptern (Adapter `test`, Beispieldaten ohne Netz).
// Der API-Vertrag liefert keinen Gesamtzustand aller Adapter; bekannt sind nur:
// GET /integrationen/outlook (adapter), GET /karte/einstellungen (geo_adapter, routing_adapter)
// und das Feld `adapter` in einzelnen Antworten (Recherche, UID-Prüfung, Wählen, Routenvorschlag).
import { Alert, Badge } from '@mantine/core';
import { IconFlask } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { karteEinstellungenLaden, outlookStatusLaden } from '../api/prio2';
import { useAnfrage } from '../werkzeuge/useAnfrage';

export const TEST_ADAPTER = 'test';

/** Kleines Kennzeichen neben einem Ergebnis, das von einem Test-Adapter stammt. */
export function TestmodusHinweis({ adapter }: { adapter: string | null | undefined }) {
  const { t } = useTranslation();
  if (adapter !== TEST_ADAPTER) return null;
  return (
    <Badge color="yellow" variant="filled" size="sm" leftSection={<IconFlask size={12} />} data-testid="testmodus-hinweis">
      {t('testmodus.kurz')}
    </Badge>
  );
}

/** Band oben auf jeder Seite, wenn ein bekannter Adapter im Testmodus läuft. Fehler bleiben still. */
export function TestmodusBand() {
  const { t } = useTranslation();
  const outlook = useAnfrage('outlook-status', (signal) => outlookStatusLaden(signal));
  const karte = useAnfrage('karte-einstellungen', (signal) => karteEinstellungenLaden(signal));
  const dienste: string[] = [];
  if (outlook.daten?.adapter === TEST_ADAPTER) dienste.push(t('testmodus.dienst.email'));
  if (karte.daten?.geo_adapter === TEST_ADAPTER) dienste.push(t('testmodus.dienst.geo'));
  if (karte.daten?.routing_adapter === TEST_ADAPTER) dienste.push(t('testmodus.dienst.routing'));
  if (dienste.length === 0) return null;
  return (
    <Alert color="yellow" variant="filled" icon={<IconFlask size={18} />} role="note" data-testid="testmodus-band" py={6} mb="sm">
      {t('testmodus.band', { dienste: dienste.join(', ') })}
    </Alert>
  );
}

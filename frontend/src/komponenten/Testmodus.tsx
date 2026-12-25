// [T-03] Kennzeichnung des Testmodus von Fremdsystem-Adaptern (Adapter `test`, Beispieldaten ohne Netz).
// Quelle für das Band ist GET /system/adapter (Block P, Scheibe C): eine Liste aller Dienste mit `testmodus`.
// Einzelne Ergebnisse tragen weiterhin ihr Feld `adapter` (Recherche, UID-Prüfung, Wählen, Routenvorschlag).
import { Alert, Badge, Button, Group, List, Text } from '@mantine/core';
import { IconFlask } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { adapterStatusLaden } from '../api/system';
import type { AdapterEintrag } from '../api/typen';
import { useAnfrage } from '../werkzeuge/useAnfrage';

export const TEST_ADAPTER = 'test';

/** Namen der Dienste aus der Sprachdatei (T-04); unbekannte Dienste mit der Bezeichnung des Servers. */
const DIENST_SCHLUESSEL: Readonly<Record<string, string>> = {
  m365: 'testmodus.dienst.m365',
  mailversand: 'testmodus.dienst.mailversand',
  ki: 'testmodus.dienst.ki',
  transkription: 'testmodus.dienst.transkription',
  telefon: 'testmodus.dienst.telefon',
  website: 'testmodus.dienst.website',
  vies: 'testmodus.dienst.vies',
  recherche: 'testmodus.dienst.recherche',
  geo: 'testmodus.dienst.geo',
  routing: 'testmodus.dienst.routing',
};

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

/** Lädt GET /system/adapter einmal je Seite; Fehler bleiben still (das Band ist Zusatz). */
export function useAdapterStatus() {
  return useAnfrage('system-adapter', (signal) => adapterStatusLaden(signal));
}

/** Läuft der Dienst (z. B. mailversand, telefon) gerade im Testmodus? Unbekannt = nein. */
export function useTestmodus(): (dienst: string) => boolean {
  const status = useAdapterStatus();
  return (dienst) => (status.daten?.adapter ?? []).some((a) => a.dienst === dienst && a.testmodus);
}

function DienstName({ a }: { a: AdapterEintrag }) {
  const { t } = useTranslation();
  const schluessel = DIENST_SCHLUESSEL[a.dienst];
  return <>{schluessel ? t(schluessel) : a.bezeichnung}</>;
}

/** Band oben auf jeder Seite, solange irgendein Adapter im Testmodus läuft. Antippen zeigt, welche. */
export function TestmodusBand() {
  const { t } = useTranslation();
  const status = useAdapterStatus();
  const [offen, setOffen] = useState(false);
  const imTest = (status.daten?.adapter ?? []).filter((a) => a.testmodus);
  if (imTest.length === 0) return null;
  return (
    <Alert color="yellow" variant="filled" icon={<IconFlask size={18} />} role="note" data-testid="testmodus-band" py={6} mb="sm">
      <Group justify="space-between" gap="xs" wrap="wrap">
        <Text size="sm" fw={600} c="inherit">
          {t('testmodus.bandKurz', { count: imTest.length })}
        </Text>
        <Button
          size="compact-sm"
          variant="white"
          color="dark"
          onClick={() => setOffen((o) => !o)}
          aria-expanded={offen}
          aria-controls="testmodus-liste"
        >
          {t('testmodus.welche')}
        </Button>
      </Group>
      {offen && (
        <List size="sm" mt={6} id="testmodus-liste" data-testid="testmodus-liste" c="inherit">
          {imTest.map((a) => (
            <List.Item key={a.dienst}>
              <DienstName a={a} />
              {a.kennungen ? ` (${a.kennungen})` : ''}
            </List.Item>
          ))}
        </List>
      )}
    </Alert>
  );
}

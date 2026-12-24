// Gemeinsame Bausteine der Monatsberichte [W-05] [R-02] [T-03]
import { Alert, Badge, Group, Stack, Text } from '@mantine/core';
import { IconFlask } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import type { BerichtKurz } from '../../api/auswertungen';
import { useAuth } from '../../auth/kontext';
import { useAdapterStatus } from '../../komponenten/Testmodus';
import { KeinZugriff } from '../auswertung/teile';

/** Reihenfolge wie im Vertrag W8 („das erste fehlende Recht“). Es braucht alle drei. */
export const BERICHT_RECHTE = ['bericht.empfangen', 'auswertung.alle', 'firma.lesen_alle'] as const;

/** Erstes fehlendes Recht für Monatsberichte oder null (berichtsberechtigt). Der Server prüft dasselbe. */
export function useFehlendesBerichtRecht(): string | null {
  const { hatEinesDerRechte } = useAuth();
  return BERICHT_RECHTE.find((r) => !hatEinesDerRechte([r])) ?? null;
}

/** [R-02] Hinweis statt Liste oder Bericht, wenn die volle Sicht fehlt (§15.10). */
export function OhneVolleSicht({ recht }: { recht: string }) {
  const { t } = useTranslation();
  return (
    <Stack gap="xs">
      <KeinZugriff recht={recht} />
      <Text size="sm" c="dimmed">
        {t('berichte.volleSicht')}
      </Text>
    </Stack>
  );
}

/** Läuft der Dienst (z. B. mailversand) gerade im Testmodus? Unbekannt = nein. */
export function useTestmodus(): (dienst: string) => boolean {
  const status = useAdapterStatus();
  return (dienst) => (status.daten?.adapter ?? []).some((a) => a.dienst === dienst && a.testmodus);
}

export function TestmodusText({ children, testId }: { children: ReactNode; testId: string }) {
  return (
    <Alert color="yellow" variant="light" p="xs" icon={<IconFlask size={16} />} role="note" data-testid={testId}>
      {children}
    </Alert>
  );
}

const KI_STATUS: Readonly<Record<BerichtKurz['ki_status'], { schluessel: string; farbe: string }>> = {
  ok: { schluessel: 'berichte.ki.ok', farbe: 'green' },
  fehler: { schluessel: 'berichte.ki.fehler', farbe: 'orange' },
  aus: { schluessel: 'berichte.ki.aus', farbe: 'gray' },
};

/** KI-Status des Berichts, dazu „Testmodus“, wenn er mit dem Test-Adapter erstellt wurde (§15.13). */
export function KiStatus({ b }: { b: BerichtKurz }) {
  const { t } = useTranslation();
  const s = KI_STATUS[b.ki_status];
  return (
    <Group gap={4} wrap="wrap" component="span">
      <Badge color={s.farbe} variant="light" style={{ textTransform: 'none' }}>
        {t(s.schluessel)}
      </Badge>
      {b.ki_adapter === 'test' && (
        <Badge color="yellow" variant="light" style={{ textTransform: 'none' }} data-testid="ki-testmodus-kurz">
          {t('testmodus.kurz')}
        </Badge>
      )}
    </Group>
  );
}

export function VersandZaehler({ b }: { b: BerichtKurz }) {
  const { t } = useTranslation();
  return (
    <Text span size="sm" c={b.anzahl_fehler > 0 ? 'red.7' : undefined}>
      {t('berichte.zaehler', { versendet: b.anzahl_versendet, ausgelassen: b.anzahl_ausgelassen, fehler: b.anzahl_fehler })}
    </Text>
  );
}

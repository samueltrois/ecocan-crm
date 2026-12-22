// [B-01] [B-02] Auswahl mit Suche für Lieferant (GET /lieferanten, §13.6) und Projekt (GET /projekte?suche=).
// Gleiche Bedienung wie die Firmenwahl (Sprachnotiz): tippen, Treffer antippen, „ändern“ zum Zurücksetzen. [T-01]
import { Button, Group, Loader, Stack, Text, TextInput, UnstyledButton } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { IconX } from '@tabler/icons-react';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { lieferantenLaden } from '../../api/bestellungen';
import { konzerneLaden } from '../../api/crm';
import { projekteLaden } from '../../api/projekte';
import type { ProjektKurz } from '../../api/typenBestellung';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

export interface WahlEintrag {
  id: number;
  titel: string;
  zusatz?: string | null;
}

interface SuchWahlProps {
  wert: WahlEintrag | null;
  aendern: (wert: WahlEintrag | null) => void;
  label: string;
  /** eindeutiger Teil des Cache-Schlüssels */
  art: string;
  laden: (suche: string, signal: AbortSignal) => Promise<WahlEintrag[]>;
  gesperrt?: boolean;
  beschreibung?: ReactNode;
  testId: string;
  error?: ReactNode;
}

function SuchWahl({ wert, aendern, label, art, laden, gesperrt = false, beschreibung, testId, error }: SuchWahlProps) {
  const { t } = useTranslation();
  const [suche, setSuche] = useState('');
  const [entprellt] = useDebouncedValue(suche.trim(), 300);
  const treffer = useAnfrage(!wert && entprellt.length >= 2 ? `wahl|${art}|${entprellt}` : null, (signal) => laden(entprellt, signal));
  const liste = entprellt.length >= 2 ? (treffer.daten ?? []) : [];

  if (wert) {
    return (
      <Stack gap={2}>
        <Text size="sm" fw={500}>
          {label}
        </Text>
        <Group gap="xs" wrap="nowrap" justify="space-between">
          <Text fw={600} data-testid={testId} style={{ wordBreak: 'break-word' }}>
            {wert.titel}
          </Text>
          {!gesperrt && (
            <Button
              size="xs"
              variant="subtle"
              leftSection={<IconX size={14} />}
              onClick={() => {
                setSuche('');
                aendern(null);
              }}
              aria-label={t('bestellungen.wahl.aendernFuer', { feld: label })}
            >
              {t('bestellungen.wahl.aendern')}
            </Button>
          )}
        </Group>
        {beschreibung && (
          <Text size="xs" c="dimmed">
            {beschreibung}
          </Text>
        )}
        {error && (
          <Text size="sm" c="red" role="alert">
            {error}
          </Text>
        )}
      </Stack>
    );
  }

  return (
    <Stack gap={4}>
      <TextInput
        type="search"
        label={label}
        description={beschreibung}
        value={suche}
        onChange={(e) => setSuche(e.currentTarget.value)}
        disabled={gesperrt}
        error={error}
      />
      {treffer.laden && <Loader size="xs" aria-label={t('allgemein.laden')} />}
      {entprellt.length >= 2 && !treffer.laden && liste.length === 0 && (
        <Text size="sm" c="dimmed">
          {t('bestellungen.wahl.keineTreffer')}
        </Text>
      )}
      {liste.length > 0 && (
        <Stack gap={0} role="list" aria-label={t('bestellungen.wahl.treffer', { feld: label })}>
          {liste.map((e) => (
            <UnstyledButton
              key={e.id}
              role="listitem"
              onClick={() => aendern(e)}
              py={8}
              px={4}
              style={{ borderBottom: '1px solid var(--mantine-color-gray-2)' }}
              aria-label={t('bestellungen.wahl.waehlen', { name: e.titel })}
            >
              <Text size="sm" fw={500}>
                {e.titel}
              </Text>
              {e.zusatz && (
                <Text size="xs" c="dimmed">
                  {e.zusatz}
                </Text>
              )}
            </UnstyledButton>
          ))}
        </Stack>
      )}
    </Stack>
  );
}

type WahlProps = Omit<SuchWahlProps, 'art' | 'laden' | 'testId'>;

/** Lieferant aus GET /lieferanten (alle Firmen mit Typ lieferant, ohne Zeilenfilter R-02). */
export function LieferantWahl(props: WahlProps) {
  return (
    <SuchWahl
      {...props}
      art="lieferant"
      testId="lieferant-wahl"
      laden={async (suche, signal) =>
        (await lieferantenLaden({ suche, limit: 20 }, signal)).map((l) => ({ id: l.id, titel: l.name, zusatz: l.ort }))
      }
    />
  );
}

export function projektTitel(p: ProjektKurz): string {
  return `${p.nummer} ${p.name}`;
}

/** Projekt über die Projektsuche (nur sichtbare Projekte, R-02). */
export function ProjektWahl(props: WahlProps) {
  return (
    <SuchWahl
      {...props}
      art="projekt"
      testId="projekt-wahl"
      laden={async (suche, signal) =>
        (await projekteLaden({ suche, pro_seite: 10 }, signal)).eintraege.map((p) => ({ id: p.id, titel: projektTitel(p), zusatz: p.phase.bezeichnung }))
      }
    />
  );
}

/** [B-03] Konzern des Kunden (Filter konzern_id, §13.7). */
export function KonzernWahl(props: WahlProps) {
  return (
    <SuchWahl
      {...props}
      art="konzern"
      testId="konzern-wahl"
      laden={async (suche, signal) => (await konzerneLaden({ suche, pro_seite: 10 }, signal)).eintraege.map((k) => ({ id: k.id, titel: k.name }))}
    />
  );
}

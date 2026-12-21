// [K-21] Firma für die Sprachnotiz wählen (Suche über GET /firmen, nur sichtbare Firmen nach R-02).
import { Button, Group, Loader, Stack, Text, TextInput, UnstyledButton } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { IconBuilding, IconX } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { firmenLaden } from '../api/crm';
import { useAnfrage } from '../werkzeuge/useAnfrage';

export interface FirmaKurz {
  id: number;
  name: string;
}

interface FirmaWahlProps {
  wert: FirmaKurz | null;
  aendern: (firma: FirmaKurz | null) => void;
  label: string;
  beschreibung?: string;
  gesperrt?: boolean;
}

export function FirmaWahl({ wert, aendern, label, beschreibung, gesperrt = false }: FirmaWahlProps) {
  const { t } = useTranslation();
  const [suche, setSuche] = useState('');
  const [entprellt] = useDebouncedValue(suche.trim(), 300);
  const treffer = useAnfrage(!wert && entprellt.length >= 2 ? `sn-firma|${entprellt}` : null, (signal) =>
    firmenLaden({ suche: entprellt, pro_seite: 8 }, signal),
  );
  const liste = entprellt.length >= 2 ? (treffer.daten?.eintraege ?? []) : [];

  if (wert) {
    return (
      <Stack gap={2}>
        <Text size="sm" fw={500}>
          {label}
        </Text>
        <Group gap="xs" wrap="nowrap" justify="space-between">
          <Group gap={6} wrap="nowrap">
            <IconBuilding size={18} />
            <Text fw={600} data-testid="sprachnotiz-firma" style={{ wordBreak: 'break-word' }}>
              {wert.name}
            </Text>
          </Group>
          <Button
            size="xs"
            variant="subtle"
            leftSection={<IconX size={14} />}
            onClick={() => {
              setSuche('');
              aendern(null);
            }}
            disabled={gesperrt}
          >
            {t('sprachnotiz.andereFirma')}
          </Button>
        </Group>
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
      />
      {treffer.laden && <Loader size="xs" />}
      {entprellt.length >= 2 && !treffer.laden && liste.length === 0 && (
        <Text size="sm" c="dimmed">
          {t('firmen.leer')}
        </Text>
      )}
      {liste.length > 0 && (
        <Stack gap={0} role="list" aria-label={t('sprachnotiz.firmenTreffer')}>
          {liste.map((f) => (
            <UnstyledButton
              key={f.id}
              role="listitem"
              onClick={() => aendern({ id: f.id, name: f.name })}
              py={8}
              px={4}
              style={{ borderBottom: '1px solid var(--mantine-color-gray-2)' }}
              aria-label={t('sprachnotiz.firmaWaehlen', { name: f.name })}
            >
              <Text size="sm" fw={500}>
                {f.name}
              </Text>
              <Text size="xs" c="dimmed">
                {[f.plz, f.ort].filter(Boolean).join(' ')}
              </Text>
            </UnstyledButton>
          ))}
        </Stack>
      )}
    </Stack>
  );
}

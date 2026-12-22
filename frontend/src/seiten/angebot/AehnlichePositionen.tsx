// [A-04] Beim Tippen eines Positionstexts: gleiche oder ähnliche Positionen aus früheren Angeboten mit Preis.
// [R-02] Nur Angebote sichtbarer Firmen (Server); EK, Faktor und Marge nur, wenn die API sie liefert UND die Person
// preise.ek_sehen hat.
import { Anchor, Badge, Button, Card, Group, Loader, Stack, Text } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { IconArrowDown } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { aehnlichePositionen } from '../../api/angebote';
import type { AehnlichePosition } from '../../api/typenAngebot';
import { datumAnzeigen } from '../../werkzeuge/datum';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen, zahlAnzeigen } from '../projekt/werkzeug';

export const AEHNLICHE_MIN_ZEICHEN = 3;

export function AehnlichePositionen({
  text,
  angebotId,
  ekSehen,
  uebernehmen,
}: {
  text: string;
  angebotId: number;
  ekSehen: boolean;
  uebernehmen: (a: AehnlichePosition) => void;
}) {
  const { t, i18n } = useTranslation();
  const [entprellt] = useDebouncedValue(text.trim(), 350);
  const aktiv = entprellt.length >= AEHNLICHE_MIN_ZEICHEN;
  const treffer = useAnfrage(aktiv ? `aehnliche-pos|${angebotId}|${entprellt}` : null, (signal) =>
    aehnlichePositionen({ text: entprellt, ohne_angebot_id: angebotId, limit: 5 }, signal),
  );
  if (!aktiv) return null;
  if (treffer.laden && !treffer.daten) return <Loader size="xs" aria-label={t('allgemein.laden')} />;
  const liste = treffer.daten ?? [];
  if (treffer.fehler || liste.length === 0) return null;
  return (
    <Stack gap={4} data-testid="aehnliche-positionen" aria-label={t('angebote.aehnliche.titel')} role="group">
      <Text size="xs" fw={600} c="blue.8">
        {t('angebote.aehnliche.titel')}
      </Text>
      {liste.map((a, i) => (
        <Card key={`${a.angebot.id}|${i}`} withBorder padding={6} radius="sm" data-testid="aehnliche-position">
          <Group justify="space-between" wrap="wrap" gap={6} align="flex-start">
            <Stack gap={0} style={{ flex: 1, minWidth: 180 }}>
              <Text size="sm" style={{ wordBreak: 'break-word' }}>
                {a.text}
              </Text>
              <Text size="xs" c="dimmed">
                <Anchor component={Link} to={`/angebote/${a.angebot.id}`} size="xs">
                  {a.angebot.nummer}
                </Anchor>{' '}
                · {a.firma.name} · {datumAnzeigen(a.angebot.datum, i18n.language)}
              </Text>
              <Text size="xs">
                {t('angebote.aehnliche.preis', {
                  menge: zahlAnzeigen(a.menge, i18n.language, 3),
                  einheit: a.einheit,
                  vk: betragAnzeigen(a.vk_einzel, i18n.language),
                })}
                {a.rabatt_pct > 0 &&
                  ` · ${t('angebote.aehnliche.rabatt', { rabatt: zahlAnzeigen(a.rabatt_pct, i18n.language), netto: betragAnzeigen(a.vk_einzel_netto, i18n.language) })}`}
              </Text>
              {ekSehen && (typeof a.ek_einzel === 'number' || typeof a.faktor === 'number' || typeof a.marge_pct === 'number') && (
                <Text size="xs" c="dimmed" data-testid="aehnliche-ek">
                  {[
                    typeof a.ek_einzel === 'number' ? t('angebote.aehnliche.ek', { ek: betragAnzeigen(a.ek_einzel, i18n.language) }) : null,
                    typeof a.faktor === 'number' ? t('angebote.aehnliche.faktor', { faktor: zahlAnzeigen(a.faktor, i18n.language, 3) }) : null,
                    typeof a.marge_pct === 'number' ? t('angebote.aehnliche.marge', { marge: zahlAnzeigen(a.marge_pct, i18n.language, 1) }) : null,
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </Text>
              )}
            </Stack>
            <Group gap={4}>
              {a.gleicher_artikel && (
                <Badge size="xs" color="teal" variant="light" style={{ textTransform: 'none' }}>
                  {t('angebote.aehnliche.gleicherArtikel')}
                </Badge>
              )}
              <Button size="compact-xs" variant="light" leftSection={<IconArrowDown size={12} />} onClick={() => uebernehmen(a)}>
                {t('angebote.aehnliche.uebernehmen')}
              </Button>
            </Group>
          </Group>
        </Card>
      ))}
    </Stack>
  );
}

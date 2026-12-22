// [A-04] Artikel aus dem Artikelstamm in eine Position übernehmen (GET /artikel?suche=, Recht angebot.bearbeiten).
// Eine eigene Artikelverwaltung gibt es nicht (§12.1/§12.9 sehen keine vor); neue Artikel entstehen über A-06.
// [R-02] ek_listenpreis nur mit preise.ek_sehen und nur, wenn die API ihn liefert.
import { Badge, Button, Card, Group, Loader, Modal, Stack, Text, TextInput } from '@mantine/core';
import { useDebouncedValue, useMediaQuery } from '@mantine/hooks';
import { IconLink, IconLinkOff, IconSearch } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { artikelSuchen } from '../../api/angebote';
import type { Artikel } from '../../api/typenAngebot';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen } from '../projekt/werkzeug';

function ArtikelSuche({ ekSehen, waehlen }: { ekSehen: boolean; waehlen: (a: Artikel) => void }) {
  const { t, i18n } = useTranslation();
  const [suche, setSuche] = useState('');
  const [entprellt] = useDebouncedValue(suche.trim(), 300);
  const treffer = useAnfrage(entprellt.length >= 2 ? `artikel|${entprellt}` : null, (signal) =>
    artikelSuchen({ suche: entprellt, aktiv: true, pro_seite: 20 }, signal),
  );
  const liste = treffer.daten?.eintraege ?? [];
  return (
    <Stack gap="sm" data-testid="artikel-suche">
      <TextInput
        label={t('angebote.artikel.suche')}
        description={t('angebote.artikel.sucheHinweis')}
        leftSection={<IconSearch size={16} />}
        value={suche}
        onChange={(e) => setSuche(e.currentTarget.value)}
        data-autofocus
      />
      <Fehlerhinweis fehler={treffer.fehler} />
      {treffer.laden && !treffer.daten && <Loader size="sm" aria-label={t('allgemein.laden')} />}
      {treffer.daten && liste.length === 0 && <Text c="dimmed">{t('angebote.artikel.keine')}</Text>}
      {liste.map((a) => (
        <Card key={a.id} withBorder padding="xs" radius="sm" data-testid="artikel-treffer">
          <Group justify="space-between" wrap="wrap" gap="xs" align="flex-start">
            <Stack gap={0} style={{ flex: 1, minWidth: 180 }}>
              <Text size="sm" fw={600} style={{ wordBreak: 'break-word' }}>
                {a.bezeichnung}
              </Text>
              <Text size="xs" c="dimmed">
                {[a.artikelnummer, a.hersteller, a.lieferant?.name, a.produktgruppe?.name, a.einheit].filter(Boolean).join(' · ')}
              </Text>
              {ekSehen && typeof a.ek_listenpreis === 'number' && (
                <Text size="xs" data-testid="artikel-ek">
                  {t('angebote.artikel.ekListe', { ek: betragAnzeigen(a.ek_listenpreis, i18n.language) })}
                </Text>
              )}
            </Stack>
            <Button size="compact-sm" variant="light" onClick={() => waehlen(a)} aria-label={t('angebote.artikel.uebernehmenVon', { name: a.bezeichnung })}>
              {t('angebote.artikel.uebernehmen')}
            </Button>
          </Group>
        </Card>
      ))}
    </Stack>
  );
}

export function ArtikelFeld({
  pos,
  anzeige,
  ekSehen,
  waehlen,
  loesen,
}: {
  pos: number;
  anzeige: { bezeichnung: string; artikelnummer: string | null } | null | undefined;
  ekSehen: boolean;
  waehlen: (a: Artikel) => void;
  loesen: () => void;
}) {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [offen, setOffen] = useState(false);
  return (
    <Group gap={4} wrap="wrap">
      {anzeige ? (
        <>
          <Badge variant="light" color="teal" leftSection={<IconLink size={12} />} style={{ textTransform: 'none' }} data-testid="artikel-verknuepft">
            {anzeige.artikelnummer ? `${anzeige.artikelnummer} · ${anzeige.bezeichnung}` : anzeige.bezeichnung}
          </Badge>
          <Button size="compact-xs" variant="subtle" color="gray" leftSection={<IconLinkOff size={12} />} onClick={loesen} aria-label={t('angebote.artikel.loesenVon', { pos })}>
            {t('angebote.artikel.loesen')}
          </Button>
        </>
      ) : (
        <Button size="compact-xs" variant="subtle" leftSection={<IconSearch size={12} />} onClick={() => setOffen(true)} aria-label={t('angebote.artikel.waehlenVon', { pos })}>
          {t('angebote.artikel.waehlen')}
        </Button>
      )}
      <Modal opened={offen} onClose={() => setOffen(false)} title={t('angebote.artikel.titel', { pos })} centered size="lg" fullScreen={istHandy}>
        {offen && (
          <ArtikelSuche
            ekSehen={ekSehen}
            waehlen={(a) => {
              waehlen(a);
              setOffen(false);
            }}
          />
        )}
      </Modal>
    </Group>
  );
}

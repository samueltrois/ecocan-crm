// [A-01] Angebote: Liste mit Filtern (Status, Suche, Sortierung), auch als Abschnitt im Firmen- und Projekt-Detail.
// [T-01] Am PC Tabelle, am Handy Karten. [R-02] Angebote sieht, wer die Firma sieht (Filter macht der Server).
import { Anchor, Button, Card, Group, Loader, NativeSelect, Stack, Table, Text, TextInput } from '@mantine/core';
import { useDebouncedValue, useMediaQuery } from '@mantine/hooks';
import { IconPlus } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { angeboteLaden } from '../../api/angebote';
import { ANGEBOT_STATUS, type AngebotKurz } from '../../api/typenAngebot';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { datumAnzeigen } from '../../werkzeuge/datum';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen } from '../projekt/werkzeug';
import { AngebotStatusBadge } from './AngebotStatusBadge';
import { SORTIERUNG_SCHLUESSEL, STATUS_SCHLUESSEL } from './schluessel';

const PRO_SEITE = 50;
const SORTIERUNGEN = ['-datum', 'datum', 'nummer', '-geaendert_am', 'gueltig_bis'] as const;

export interface AngebotBezug {
  firma?: { id: number; name: string } | null;
  projekt?: { id: number; nummer: string; name: string } | null;
}

function AngebotKarte({ a }: { a: AngebotKurz }) {
  const { t, i18n } = useTranslation();
  return (
    <Card withBorder padding="sm" radius="md" data-testid="angebot-karte">
      <Stack gap={4}>
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Anchor component={Link} to={`/angebote/${a.id}`} fw={600}>
            {a.nummer}
          </Anchor>
          <AngebotStatusBadge status={a.status} abgelaufen={a.abgelaufen} />
        </Group>
        <Text size="sm" style={{ wordBreak: 'break-word' }}>
          {a.firma.name}
          {a.projekt ? ` · ${a.projekt.name}` : ''}
        </Text>
        <Group justify="space-between" gap="xs" wrap="wrap">
          <Text size="sm" c="dimmed">
            {datumAnzeigen(a.datum, i18n.language)}
            {a.lexware_nummer ? ` · ${a.lexware_nummer}` : ''}
          </Text>
          <Text size="sm" fw={600}>
            {t('angebote.liste.netto', { betrag: betragAnzeigen(a.summe_netto, i18n.language) })}
          </Text>
        </Group>
      </Stack>
    </Card>
  );
}

function AngebotTabelle({ eintraege }: { eintraege: AngebotKurz[] }) {
  const { t, i18n } = useTranslation();
  return (
    <Table.ScrollContainer minWidth={760}>
      <Table striped highlightOnHover verticalSpacing="xs">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('angebote.felder.nummer')}</Table.Th>
            <Table.Th>{t('angebote.felder.firma')}</Table.Th>
            <Table.Th>{t('angebote.felder.projekt')}</Table.Th>
            <Table.Th>{t('angebote.felder.datum')}</Table.Th>
            <Table.Th>{t('angebote.felder.gueltigBis')}</Table.Th>
            <Table.Th>{t('angebote.felder.status')}</Table.Th>
            <Table.Th ta="right">{t('angebote.felder.summeNetto')}</Table.Th>
            <Table.Th>{t('angebote.felder.ersteller')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {eintraege.map((a) => (
            <Table.Tr key={a.id} data-testid="angebot-zeile">
              <Table.Td>
                <Anchor component={Link} to={`/angebote/${a.id}`} fw={600}>
                  {a.nummer}
                </Anchor>
                {a.lexware_nummer && (
                  <Text size="xs" c="dimmed">
                    {a.lexware_nummer}
                  </Text>
                )}
              </Table.Td>
              <Table.Td>
                <Anchor component={Link} to={`/firmen/${a.firma.id}`}>
                  {a.firma.name}
                </Anchor>
              </Table.Td>
              <Table.Td>
                {a.projekt && (
                  <Anchor component={Link} to={`/projekte/${a.projekt.id}`}>
                    {a.projekt.name}
                  </Anchor>
                )}
              </Table.Td>
              <Table.Td>{datumAnzeigen(a.datum, i18n.language)}</Table.Td>
              <Table.Td>{datumAnzeigen(a.gueltig_bis, i18n.language)}</Table.Td>
              <Table.Td>
                <AngebotStatusBadge status={a.status} abgelaufen={a.abgelaufen} />
              </Table.Td>
              <Table.Td ta="right">{betragAnzeigen(a.summe_netto, i18n.language)}</Table.Td>
              <Table.Td>{a.ersteller.kuerzel}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

/** Liste mit Filtern; `bezug` schränkt auf eine Firma oder ein Projekt ein (Abschnitt im Detail). */
export function AngebotListe({ bezug }: { bezug?: AngebotBezug }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [status, setStatus] = useState('');
  const [suche, setSuche] = useState('');
  const [sortierung, setSortierung] = useState<string>('-datum');
  const [seite, setSeite] = useState(1);
  const [entprellt] = useDebouncedValue(suche.trim(), 300);
  const parameter = {
    firma_id: bezug?.firma?.id,
    projekt_id: bezug?.projekt?.id,
    status: status || undefined,
    suche: entprellt || undefined,
    sortierung,
    seite,
    pro_seite: PRO_SEITE,
  };
  const liste = useAnfrage(`angebote|${JSON.stringify(parameter)}`, (signal) => angeboteLaden(parameter, signal));
  const eintraege = liste.daten?.eintraege ?? [];

  return (
    <Stack gap="sm">
      {hatEinesDerRechte(['angebot.bearbeiten']) && (
        <Button
          component={Link}
          to="/angebote/neu"
          state={{ firma: bezug?.firma ?? null, projekt: bezug?.projekt ?? null }}
          variant="light"
          leftSection={<IconPlus size={16} />}
          w="fit-content"
        >
          {t('angebote.anlegen')}
        </Button>
      )}
      <Group gap="sm" align="flex-end" wrap="wrap">
        <TextInput
          label={t('angebote.liste.suche')}
          value={suche}
          onChange={(e) => {
            setSuche(e.currentTarget.value);
            setSeite(1);
          }}
          maw={320}
        />
        <NativeSelect
          label={t('angebote.felder.status')}
          value={status}
          onChange={(e) => {
            setStatus(e.currentTarget.value);
            setSeite(1);
          }}
          data={[{ value: '', label: t('allgemein.alle') }, ...ANGEBOT_STATUS.map((s) => ({ value: s, label: t(STATUS_SCHLUESSEL[s]) }))]}
        />
        <NativeSelect
          label={t('angebote.liste.sortierung')}
          value={sortierung}
          onChange={(e) => setSortierung(e.currentTarget.value)}
          data={SORTIERUNGEN.map((s) => ({ value: s, label: t(SORTIERUNG_SCHLUESSEL[s] ?? 'angebote.liste.sortierung') }))}
        />
      </Group>
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('angebote.liste.leer')}</Text>}
      {eintraege.length > 0 &&
        (istHandy ? (
          <Stack gap="sm">
            {eintraege.map((a) => (
              <AngebotKarte key={a.id} a={a} />
            ))}
          </Stack>
        ) : (
          <AngebotTabelle eintraege={eintraege} />
        ))}
      {liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
    </Stack>
  );
}

export function Angebote() {
  const { t } = useTranslation();
  return (
    <Stack gap="md" data-ansicht="angebote">
      <Seitenkopf titel={t('ansichten.angebote.titel')} />
      <AngebotListe />
    </Stack>
  );
}

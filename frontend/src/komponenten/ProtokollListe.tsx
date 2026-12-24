// [T-06] [R-01] [R-02] Einträge des Änderungsprotokolls (architektur.md §14.6): am PC als Tabelle, am Handy als Karten (T-01).
// Je Eintrag Zeitpunkt, Person, Kanal, Aktion und nur die geänderten Felder als „alt → neu“, aufklappbar der ganze Stand.
// Von der API ausgeblendete Felder (R-02) fehlen in alt/neu und werden nicht als Fehler gezeigt.
import { Badge, Button, Card, Group, Stack, Table, Text } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { Protokolleintrag } from '../api/protokoll';
import { benutzerAuswahlLaden } from '../api/prio2';
import { felddefinitionenLaden } from '../api/verwaltung';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { feldText, kanalText, sichtbareAenderungen, standFelder, tabelleText, wertText, type Nachschlagen } from '../werkzeuge/protokoll';
import { useAnfrage } from '../werkzeuge/useAnfrage';

/** Auswahlwerte, Personen (auch inaktive) und eigene Felder zum Übersetzen von Ids; Fehler beim Laden ohne Folgen. */
export function useProtokollNachschlagen(): Nachschlagen {
  const { listen, erstLaden } = useAuswahl();
  const benutzer = useAnfrage('benutzer/auswahl|alle', (signal) => benutzerAuswahlLaden(true, signal));
  const felder = useAnfrage('felddefinitionen|alle|alle', (signal) => felddefinitionenLaden(null, false, signal));
  return {
    listen,
    benutzer: Array.isArray(benutzer.daten) ? benutzer.daten : [],
    felder: Array.isArray(felder.daten) ? felder.daten : [],
    felderLaden: felder.laden && felder.daten === null,
    listenLaden: erstLaden,
    benutzerLaden: benutzer.laden && benutzer.daten === null,
  };
}

const AKTION_FARBE: Record<string, string> = { INSERT: 'green', UPDATE: 'blue', DELETE: 'red' };
const AKTION_SCHLUESSEL: Record<string, string> = {
  INSERT: 'protokoll.aktionen.INSERT',
  UPDATE: 'protokoll.aktionen.UPDATE',
  DELETE: 'protokoll.aktionen.DELETE',
};

function Aenderungen({ e, n }: { e: Protokolleintrag; n: Nachschlagen }) {
  const { t, i18n } = useTranslation();
  const s = i18n.language;
  if (e.aktion === 'INSERT') return <Text size="sm">{t('protokoll.angelegt')}</Text>;
  if (e.aktion === 'DELETE') return <Text size="sm">{t('protokoll.geloescht')}</Text>;
  const liste = sichtbareAenderungen(e);
  if (liste.length === 0) {
    return (
      <Text size="sm" c="dimmed" data-testid="protokoll-keine-sichtbaren">
        {t('protokoll.keineSichtbaren')}
      </Text>
    );
  }
  return (
    <Stack gap={2}>
      {liste.map((a) => (
        <Text key={a.schluessel} size="sm" data-testid="protokoll-aenderung" data-feld={a.schluessel} style={{ overflowWrap: 'anywhere' }}>
          <Text span fw={600} size="sm">
            {feldText(t, s, e.tabelle, a.spalte, n, a.zusatz)}
          </Text>
          {': '}
          <Text span size="sm" c="dimmed" td="line-through">
            {wertText(t, s, e.tabelle, a.spalte, a.alt, n, a.zusatz)}
          </Text>{' '}
          {t('protokoll.pfeil')}{' '}
          <Text span size="sm">
            {wertText(t, s, e.tabelle, a.spalte, a.neu, n, a.zusatz)}
          </Text>
        </Text>
      ))}
    </Stack>
  );
}

function GanzerStand({ e, n }: { e: Protokolleintrag; n: Nachschlagen }) {
  const { t, i18n } = useTranslation();
  const s = i18n.language;
  const [offen, setOffen] = useState(false);
  const felder = standFelder(e);
  if (felder.length === 0) return null;
  const beide = e.aktion === 'UPDATE';
  return (
    <Stack gap={4}>
      <Button size="compact-xs" variant="subtle" w="fit-content" aria-expanded={offen} onClick={() => setOffen((o) => !o)}>
        {offen ? t('protokoll.standVerbergen') : t('protokoll.standZeigen')}
      </Button>
      {offen && (
        <Table.ScrollContainer minWidth={beide ? 360 : 240}>
          <Table verticalSpacing={2} fz="xs" data-testid="protokoll-stand">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('protokoll.standFeld')}</Table.Th>
                {beide ? (
                  <>
                    <Table.Th>{t('protokoll.standVorher')}</Table.Th>
                    <Table.Th>{t('protokoll.standNachher')}</Table.Th>
                  </>
                ) : (
                  <Table.Th>{t('protokoll.standWert')}</Table.Th>
                )}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {felder.map((f) => (
                <Table.Tr key={f}>
                  <Table.Td>{feldText(t, s, e.tabelle, f, n)}</Table.Td>
                  {beide ? (
                    <>
                      <Table.Td style={{ overflowWrap: 'anywhere' }}>{wertText(t, s, e.tabelle, f, e.alt?.[f], n)}</Table.Td>
                      <Table.Td style={{ overflowWrap: 'anywhere' }}>{wertText(t, s, e.tabelle, f, e.neu?.[f], n)}</Table.Td>
                    </>
                  ) : (
                    <Table.Td style={{ overflowWrap: 'anywhere' }}>{wertText(t, s, e.tabelle, f, (e.neu ?? e.alt)?.[f], n)}</Table.Td>
                  )}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
    </Stack>
  );
}

function Kopf({ e }: { e: Protokolleintrag }) {
  const { t } = useTranslation();
  return (
    <Group gap={6} wrap="wrap">
      <Badge color={AKTION_FARBE[e.aktion] ?? 'gray'} variant="light" style={{ textTransform: 'none' }}>
        {t(AKTION_SCHLUESSEL[e.aktion] ?? e.aktion)}
      </Badge>
      <Text size="sm" fw={500}>
        {tabelleText(t, e.tabelle)}
      </Text>
      {e.datensatz_id !== null && (
        <Text size="sm" c="dimmed">
          {t('protokoll.datensatzNr', { id: e.datensatz_id })}
        </Text>
      )}
    </Group>
  );
}

function personText(t: (k: string) => string, e: Protokolleintrag): string {
  return e.benutzer ? e.benutzer.name + ' (' + e.benutzer.kuerzel + ')' : t('protokoll.ohneBenutzer');
}

/** `alsKarten`: immer Karten, z. B. in einer schmalen Seitenleiste (Lead-Detail). */
export function ProtokollListe({ eintraege, alsKarten = false }: { eintraege: readonly Protokolleintrag[]; alsKarten?: boolean }) {
  const { t, i18n } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const n = useProtokollNachschlagen();
  const s = i18n.language;

  if (istHandy || alsKarten) {
    return (
      <Stack gap="sm" data-testid="protokoll-karten">
        {eintraege.map((e) => (
          <Card key={e.id} withBorder padding="sm" radius="md" data-testid="protokoll-eintrag" data-id={e.id}>
            <Stack gap={6}>
              <Kopf e={e} />
              <Text size="xs" c="dimmed">
                {zeitpunktAnzeigen(e.zeitpunkt, s)} · {personText(t, e)} · {kanalText(t, e.kanal)}
              </Text>
              <Aenderungen e={e} n={n} />
              <GanzerStand e={e} n={n} />
            </Stack>
          </Card>
        ))}
      </Stack>
    );
  }

  return (
    <Table.ScrollContainer minWidth={760}>
      <Table verticalSpacing="xs" striped data-testid="protokoll-tabelle">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('protokoll.spaltenKopf.zeitpunkt')}</Table.Th>
            <Table.Th>{t('protokoll.spaltenKopf.benutzer')}</Table.Th>
            <Table.Th>{t('protokoll.spaltenKopf.kanal')}</Table.Th>
            <Table.Th>{t('protokoll.spaltenKopf.datensatz')}</Table.Th>
            <Table.Th>{t('protokoll.spaltenKopf.aenderungen')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {eintraege.map((e) => (
            <Table.Tr key={e.id} data-testid="protokoll-eintrag" data-id={e.id} style={{ verticalAlign: 'top' }}>
              <Table.Td style={{ whiteSpace: 'nowrap' }}>{zeitpunktAnzeigen(e.zeitpunkt, s)}</Table.Td>
              <Table.Td>{personText(t, e)}</Table.Td>
              <Table.Td>{kanalText(t, e.kanal)}</Table.Td>
              <Table.Td>
                <Kopf e={e} />
              </Table.Td>
              <Table.Td>
                <Stack gap={4}>
                  <Aenderungen e={e} n={n} />
                  <GanzerStand e={e} n={n} />
                </Stack>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

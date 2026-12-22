// [K-04] [K-21] „Meine Vorschläge“: selbst beantragte Freigaben (GET /freigaben?meine=true)
// mit Status, Kommentar und wer entschieden hat. Für alle Angemeldeten, auch ohne Freigaberecht.
import { Anchor, Badge, Card, Group, Loader, NativeSelect, Stack, Text } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { meineFreigabenLaden } from '../api/prio2';
import type { FreigabeAusgabe, FreigabeStatus } from '../api/typen';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../komponenten/Seitenblaettern';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { LISTEN_SCHLUESSEL } from './FreigabeAuswahlwert';

const PRO_SEITE = 20;

const STATUS_SCHLUESSEL: Readonly<Record<FreigabeStatus, string>> = {
  offen: 'freigaben.status.offen',
  freigegeben: 'freigaben.status.freigegeben',
  abgelehnt: 'freigaben.status.abgelehnt',
  zurueckgezogen: 'freigaben.status.zurueckgezogen',
};
const STATUS_FARBE: Readonly<Record<FreigabeStatus, string>> = {
  offen: 'orange',
  freigegeben: 'green',
  abgelehnt: 'red',
  zurueckgezogen: 'gray',
};
const TYP_SCHLUESSEL: Readonly<Record<string, string>> = {
  firma_anlage: 'meineVorschlaege.typ.firma_anlage',
  person_anlage: 'meineVorschlaege.typ.person_anlage',
  person_aenderung: 'meineVorschlaege.typ.person_aenderung',
  mindestmarge: 'meineVorschlaege.typ.mindestmarge',
  ki_angebot: 'meineVorschlaege.typ.ki_angebot',
  auswahlwert_anlage: 'meineVorschlaege.typ.auswahlwert_anlage',
};

function ergebnisLink(f: FreigabeAusgabe): string | null {
  // [P-07] neuer Mitbewerber: zurück zum Projekt (auch solange die Freigabe offen ist)
  if (f.typ === 'auswahlwert_anlage' && f.bezug_tabelle === 'projekt' && f.bezug_id !== null) return `/projekte/${f.bezug_id}`;
  // [A-03] Mindestmarge: zum Angebot (auch solange offen)
  if (f.typ === 'mindestmarge') {
    const id = f.bezug?.id ?? (f.bezug_tabelle === 'angebot' ? f.bezug_id : null);
    return id ? `/angebote/${id}` : null;
  }
  if (f.status !== 'freigegeben' || f.ergebnis_id === null) return null;
  if (f.ergebnis_tabelle === 'firma') return `/firmen/${f.ergebnis_id}`;
  if (typeof f.daten.firma_id === 'number') return `/firmen/${f.daten.firma_id}?abschnitt=ansprechpartner`;
  return null;
}

export function MeineVorschlaege() {
  const { t, i18n } = useTranslation();
  const [status, setStatus] = useState('');
  const [seite, setSeite] = useState(1);
  const liste = useAnfrage(`meine-freigaben|${status}|${seite}`, (signal) =>
    meineFreigabenLaden({ status: status || undefined, seite, pro_seite: PRO_SEITE }, signal),
  );
  const eintraege = liste.daten?.eintraege ?? [];

  return (
    <Stack gap="md" data-ansicht="meineVorschlaege">
      <Seitenkopf titel={t('ansichten.meineVorschlaege.titel')} />
      <Text size="sm" c="dimmed">
        {t('meineVorschlaege.hinweis')}
      </Text>
      <NativeSelect
        label={t('freigaben.filter')}
        data={[
          { value: '', label: t('allgemein.alle') },
          ...(Object.keys(STATUS_SCHLUESSEL) as FreigabeStatus[]).map((s) => ({ value: s, label: t(STATUS_SCHLUESSEL[s]) })),
        ]}
        value={status}
        onChange={(e) => {
          setStatus(e.currentTarget.value);
          setSeite(1);
        }}
        maw={280}
      />
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('meineVorschlaege.leer')}</Text>}
      <Stack gap="sm">
        {eintraege.map((f) => {
          const name =
            typeof f.daten.name === 'string'
              ? f.daten.name
              : typeof f.daten.bezeichnung === 'string'
                ? f.daten.bezeichnung
                : f.bezug?.nummer ?? (typeof f.daten.angebot_nummer === 'string' ? f.daten.angebot_nummer : '');
          const firmaName = typeof f.daten.firma_name === 'string' ? f.daten.firma_name : (f.bezug?.firma?.name ?? null);
          const ziel = ergebnisLink(f);
          // [R-03] neuer Auswahlwert: zu welcher Liste (auch ohne Projektbezug)
          const liste = f.typ === 'auswahlwert_anlage' && typeof f.daten.liste === 'string' ? f.daten.liste : null;
          const listenName = liste ? (LISTEN_SCHLUESSEL[liste] ? t(LISTEN_SCHLUESSEL[liste] ?? '') : liste) : null;
          return (
            <Card key={f.id} withBorder padding="sm" radius="md" data-testid="mein-vorschlag" data-status={f.status}>
              <Stack gap={4}>
                <Group justify="space-between" wrap="nowrap" align="flex-start">
                  <Text fw={600} style={{ wordBreak: 'break-word' }}>
                    {name}
                    {firmaName ? ` · ${firmaName}` : ''}
                  </Text>
                  <Badge color={STATUS_FARBE[f.status] ?? 'gray'} variant="light">
                    {t(STATUS_SCHLUESSEL[f.status] ?? 'freigaben.status.offen')}
                  </Badge>
                </Group>
                <Text size="sm" c="dimmed">
                  {t(TYP_SCHLUESSEL[f.typ] ?? 'meineVorschlaege.typ.sonstige')}
                  {listenName ? ` (${listenName})` : ''} ·{' '}
                  {t('meineVorschlaege.am', { zeitpunkt: zeitpunktAnzeigen(f.beantragt_am, i18n.language) })}
                </Text>
                {f.entschieden_von && f.entschieden_am && (
                  <Text size="sm">
                    {t('freigaben.entschieden', {
                      name: f.entschieden_von.name,
                      zeitpunkt: zeitpunktAnzeigen(f.entschieden_am, i18n.language),
                    })}
                  </Text>
                )}
                {f.kommentar && (
                  <Text size="sm" style={{ whiteSpace: 'pre-wrap' }} data-testid="vorschlag-kommentar">
                    {t('meineVorschlaege.kommentar', { kommentar: f.kommentar })}
                  </Text>
                )}
                {ziel && (
                  <Anchor component={Link} to={ziel} size="sm">
                    {t('meineVorschlaege.oeffnen')}
                  </Anchor>
                )}
              </Stack>
            </Card>
          );
        })}
      </Stack>
      {liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
    </Stack>
  );
}

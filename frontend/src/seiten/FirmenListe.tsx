// Firmenliste mit Suche und Filtern: [K-01] Typ, [K-08] Status, [K-11] A/B/C, [K-12] Lead-Quelle,
// [K-06] Konzern, [K-09] [R-02] Betreuer (ich / jede Person aus GET /benutzer/auswahl).
// Filter stehen in der Adresse (Zurück am Handy).
import {
  Anchor,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
} from '@mantine/core';
import { useDebouncedValue, useMediaQuery } from '@mantine/hooks';
import { IconBuildingPlus, IconPhone, IconSearch } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useWaehlen } from '../telefon/kontext';
import { Link, useSearchParams } from 'react-router';
import { firmenLaden, konzerneLaden } from '../api/crm';
import { benutzerAuswahlLaden } from '../api/prio2';
import type { FirmaAusgabe } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { ListenSelect } from '../komponenten/ListenSelect';
import { Seitenblaettern } from '../komponenten/Seitenblaettern';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { StatusBadge } from '../komponenten/StatusBadge';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { datumAnzeigen } from '../werkzeuge/datum';
import { useAnfrage } from '../werkzeuge/useAnfrage';

const PRO_SEITE = 50;
const FILTER = ['typ', 'status', 'klassifizierung', 'lead_quelle', 'konzern_id', 'sortierung'] as const;

function Typen({ f }: { f: FirmaAusgabe }) {
  return (
    <Group gap={4}>
      {f.typen.map((typ) => (
        <Badge key={typ.code} size="sm" variant="outline" color="gray">
          {typ.bezeichnung}
        </Badge>
      ))}
    </Group>
  );
}

function FirmaKarte({ f }: { f: FirmaAusgabe }) {
  const { t, i18n } = useTranslation();
  const waehlen = useWaehlen();
  return (
    <Card withBorder padding="sm" radius="md" data-testid="firma-zeile">
      <Stack gap={4}>
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Anchor component={Link} to={`/firmen/${f.id}`} fw={600} style={{ wordBreak: 'break-word' }}>
            {f.name}
          </Anchor>
          <Group gap={4} wrap="nowrap">
            {f.klassifizierung && (
              <Badge variant="outline" color="gray">
                {f.klassifizierung.bezeichnung}
              </Badge>
            )}
            <StatusBadge status={f.status} />
          </Group>
        </Group>
        <Typen f={f} />
        <Text size="sm" c="dimmed">
          {[f.plz, f.ort].filter(Boolean).join(' ')}
          {f.konzern ? ` · ${t('firmen.konzernVon', { name: f.konzern.name })}` : ''}
        </Text>
        <Group justify="space-between">
          <Text size="sm">{t('firmen.naechsterKontaktAm', { datum: datumAnzeigen(f.naechster_kontakt, i18n.language) })}</Text>
          {f.telefon && (
            <Anchor href={`tel:${f.telefon}`} size="sm" onClick={(ev) => waehlen(ev, f.telefon ?? '', { firma_id: f.id, name: f.name })}>
              <Group gap={4} wrap="nowrap">
                <IconPhone size={16} />
                {f.telefon}
              </Group>
            </Anchor>
          )}
        </Group>
      </Stack>
    </Card>
  );
}

function FirmenTabelle({ firmen }: { firmen: FirmaAusgabe[] }) {
  const { t, i18n } = useTranslation();
  const waehlen = useWaehlen();
  return (
    <Table.ScrollContainer minWidth={760}>
      <Table striped highlightOnHover verticalSpacing="xs">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('firmen.spalten.name')}</Table.Th>
            <Table.Th>{t('firmen.spalten.typen')}</Table.Th>
            <Table.Th>{t('firmen.spalten.status')}</Table.Th>
            <Table.Th>{t('firmen.spalten.klassifizierung')}</Table.Th>
            <Table.Th>{t('firmen.spalten.naechsterKontakt')}</Table.Th>
            <Table.Th>{t('firmen.spalten.ort')}</Table.Th>
            <Table.Th>{t('firmen.spalten.konzern')}</Table.Th>
            <Table.Th>{t('firmen.spalten.telefon')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {firmen.map((f) => (
            <Table.Tr key={f.id} data-testid="firma-zeile">
              <Table.Td>
                <Anchor component={Link} to={`/firmen/${f.id}`} fw={600}>
                  {f.name}
                </Anchor>
              </Table.Td>
              <Table.Td>
                <Typen f={f} />
              </Table.Td>
              <Table.Td>
                <StatusBadge status={f.status} />
              </Table.Td>
              <Table.Td>{f.klassifizierung?.bezeichnung ?? ''}</Table.Td>
              <Table.Td>{datumAnzeigen(f.naechster_kontakt, i18n.language)}</Table.Td>
              <Table.Td>{[f.plz, f.ort].filter(Boolean).join(' ')}</Table.Td>
              <Table.Td>
                {f.konzern && (
                  <Anchor component={Link} to={`/konzerne/${f.konzern.id}`}>
                    {f.konzern.name}
                  </Anchor>
                )}
              </Table.Td>
              <Table.Td>{f.telefon && (
                  <Anchor href={`tel:${f.telefon}`} onClick={(ev) => waehlen(ev, f.telefon ?? '', { firma_id: f.id, name: f.name })}>
                    {f.telefon}
                  </Anchor>
                )}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

export function FirmenListe() {
  const { t } = useTranslation();
  const { benutzer, hatEinesDerRechte } = useAuth();
  const auswahl = useAuswahl();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [suchParameter, setSuchParameter] = useSearchParams();
  const [suche, setSuche] = useState(suchParameter.get('suche') ?? '');
  const [sucheEntprellt] = useDebouncedValue(suche.trim(), 350);
  const seite = Math.max(1, Number(suchParameter.get('seite') ?? '1') || 1);
  // „ich“ = eigene Firmen; ältere Adressen mit meine=1 bedeuten dasselbe.
  const betreuer = suchParameter.get('betreuer') ?? (suchParameter.get('meine') === '1' ? 'ich' : '');
  const betreuerId = betreuer === 'ich' ? benutzer?.id : betreuer ? Number(betreuer) : undefined;

  const konzerne = useAnfrage('konzerne-auswahl', (signal) => konzerneLaden({ pro_seite: 200 }, signal));
  const personen = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));

  const parameter: Record<string, string | number | undefined> = {
    suche: sucheEntprellt || undefined,
    seite,
    pro_seite: PRO_SEITE,
    betreuer_id: betreuerId,
  };
  for (const f of FILTER) {
    parameter[f] = suchParameter.get(f) ?? undefined;
  }
  const schluessel = JSON.stringify(parameter);
  const liste = useAnfrage(`firmen|${schluessel}`, (signal) => firmenLaden(parameter, signal));

  function filterSetzen(name: string, wert: string) {
    const neu = new URLSearchParams(suchParameter);
    if (wert) neu.set(name, wert);
    else neu.delete(name);
    neu.delete('seite');
    if (name === 'betreuer') neu.delete('meine');
    setSuchParameter(neu, { replace: true });
  }

  function sucheAendern(wert: string) {
    setSuche(wert);
    const neu = new URLSearchParams(suchParameter);
    if (wert.trim()) neu.set('suche', wert);
    else neu.delete('suche');
    neu.delete('seite');
    setSuchParameter(neu, { replace: true });
  }

  const alle = [{ value: '', label: t('allgemein.alle') }];
  const filterfeld = (name: (typeof FILTER)[number], schluesselLabel: string, daten: { value: string; label: string }[], laedt = false) => (
    <ListenSelect
      laedt={laedt}
      label={t(schluesselLabel)}
      data={daten}
      value={suchParameter.get(name) ?? ''}
      onChange={(e) => filterSetzen(name, e.currentTarget.value)}
    />
  );
  const darfAnlegen = hatEinesDerRechte(['firma.anlegen']);
  const darfVorschlagen = hatEinesDerRechte(['firma.vorschlagen']);
  const firmen = liste.daten?.eintraege ?? [];

  return (
    <Stack gap="md" data-ansicht="firmen">
      <Seitenkopf
        titel={t('ansichten.firmen.titel')}
        aktionen={
          (darfAnlegen || darfVorschlagen) && (
            <Button component={Link} to="/firmen/neu" leftSection={<IconBuildingPlus size={18} />}>
              {darfAnlegen ? t('firmaAnlegen.aktionAnlegen') : t('firmaAnlegen.aktionVorschlagen')}
            </Button>
          )
        }
      />
      <TextInput
        type="search"
        label={t('firmen.suche')}
        description={t('firmen.sucheHinweis')}
        leftSection={<IconSearch size={16} />}
        value={suche}
        onChange={(e) => sucheAendern(e.currentTarget.value)}
      />
      <SimpleGrid cols={{ base: 2, sm: 3, lg: 6 }} spacing="xs">
        {filterfeld('typ', 'firmen.filter.typ', [...alle, ...auswahl.optionen('firmentyp')], auswahl.erstLaden)}
        {filterfeld('status', 'firmen.filter.status', [...alle, ...auswahl.optionen('kundenstatus')], auswahl.erstLaden)}
        {filterfeld('klassifizierung', 'firmen.filter.klassifizierung', [...alle, ...auswahl.optionen('klassifizierung')], auswahl.erstLaden)}
        {filterfeld('lead_quelle', 'firmen.filter.leadQuelle', [...alle, ...auswahl.optionen('lead_quelle')], auswahl.erstLaden)}
        {filterfeld('konzern_id', 'firmen.filter.konzern', [
          ...alle,
          ...(konzerne.daten?.eintraege ?? []).map((k) => ({ value: String(k.id), label: k.name })),
        ], konzerne.laden && konzerne.daten === null)}
        {filterfeld('sortierung', 'firmen.filter.sortierung', [
          { value: '', label: t('firmen.sortierung.name') },
          { value: 'naechster_kontakt', label: t('firmen.sortierung.naechsterKontakt') },
          { value: '-geaendert_am', label: t('firmen.sortierung.geaendert') },
          { value: '-erstellt_am', label: t('firmen.sortierung.erstellt') },
        ])}
      </SimpleGrid>
      <ListenSelect
        // „Alle“ und „ich“ sind ohne Personenliste wählbar; nur eine bestimmte Person wartet auf ihren Namen.
        laedt={personen.laden && personen.daten === null && betreuer !== '' && betreuer !== 'ich'}
        label={t('firmen.filter.betreuer')}
        data={[
          ...alle,
          { value: 'ich', label: t('firmen.nurMeine') },
          ...(personen.daten ?? [])
            .filter((p) => p.id !== benutzer?.id)
            .map((p) => ({ value: String(p.id), label: `${p.name} (${p.kuerzel})` })),
        ]}
        value={betreuer}
        onChange={(e) => filterSetzen('betreuer', e.currentTarget.value)}
        maw={360}
      />
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && firmen.length === 0 && <Text c="dimmed">{t('firmen.leer')}</Text>}
      {firmen.length > 0 &&
        (istHandy ? (
          <Stack gap="xs">
            {firmen.map((f) => (
              <FirmaKarte key={f.id} f={f} />
            ))}
          </Stack>
        ) : (
          <FirmenTabelle firmen={firmen} />
        ))}
      {liste.daten && (
        <Seitenblaettern
          gesamt={liste.daten.gesamt}
          seite={seite}
          proSeite={PRO_SEITE}
          aendern={(s) => {
            const neu = new URLSearchParams(suchParameter);
            neu.set('seite', String(s));
            setSuchParameter(neu);
          }}
        />
      )}
    </Stack>
  );
}

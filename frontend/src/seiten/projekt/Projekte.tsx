// [P-03] Projektliste und Pipeline (Kanban nach Phase). Filter: Phase, Verantwortlich, offen/abgeschlossen, Suche.
// [R-02] Sichtbarkeit filtert der Server. [T-01] Am Handy Karten; Phasenwechsel über die Auswahl auf der Karte
// (kein Drag-and-Drop nötig). Filter stehen in der Adresse (Zurück am Handy).
import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  NativeSelect,
  Paper,
  ScrollArea,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
} from '@mantine/core';
import { useDebouncedValue, useMediaQuery } from '@mantine/hooks';
import { IconPlus, IconSearch } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useSearchParams } from 'react-router';
import { benutzerAuswahlLaden } from '../../api/prio2';
import { projekteLaden } from '../../api/projekte';
import type { ProjektAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { datumAnzeigen } from '../../werkzeuge/datum';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { PhasenAuswahl } from './PhasenWechsel';
import { betragAnzeigen, zahlAnzeigen } from './werkzeug';

const PRO_SEITE = 50;
/** Höchstwert laut Vertrag; die Pipeline lädt alle Projekte der Auswahl auf einmal. */
const PRO_SEITE_KANBAN = 200;

function auftraggeber(p: ProjektAusgabe): string {
  return p.beteiligte.find((b) => b.rolle.code === 'auftraggeber')?.firma.name ?? '';
}

function Wiedervorlage({ p }: { p: ProjektAusgabe }) {
  const { t, i18n } = useTranslation();
  if (!p.wiedervorlage_am) return null;
  return (
    <Text size="xs" c={p.wiedervorlage_ueberfaellig ? 'red.7' : 'dimmed'} fw={p.wiedervorlage_ueberfaellig ? 600 : undefined}>
      {t('projekte.wiedervorlageAm', { datum: datumAnzeigen(p.wiedervorlage_am, i18n.language) })}
      {p.wiedervorlage_ueberfaellig ? ` · ${t('projekte.ueberfaellig')}` : ''}
    </Text>
  );
}

function ProjektKarte({ p, geaendert }: { p: ProjektAusgabe; geaendert: () => void }) {
  const { i18n } = useTranslation();
  const kunde = auftraggeber(p);
  return (
    <Card withBorder padding="sm" radius="md" data-testid="projekt-karte" data-projekt-id={p.id}>
      <Stack gap={4}>
        <Anchor component={Link} to={`/projekte/${p.id}`} fw={600} style={{ wordBreak: 'break-word' }}>
          {p.name}
        </Anchor>
        {/* [T-01] Etiketten in eigener, umbrechender Zeile, damit sie am Handy nicht abgeschnitten werden */}
        {p.verantwortlich && (
          <Group gap={4} wrap="wrap" data-testid="karte-etiketten">
            <Badge variant="outline" color="gray" title={p.verantwortlich.name} style={{ flexShrink: 0, overflow: 'visible' }}>
              {p.verantwortlich.kuerzel}
            </Badge>
          </Group>
        )}
        <Text size="xs" c="dimmed">
          {[p.nummer, kunde].filter(Boolean).join(' · ')}
        </Text>
        {p.budgetpreis !== null && (
          <Text size="sm">
            {betragAnzeigen(p.budgetpreis, i18n.language)}
            {p.wahrscheinlichkeit_pct !== null ? ` · ${zahlAnzeigen(p.wahrscheinlichkeit_pct, i18n.language)} %` : ''}
          </Text>
        )}
        <Wiedervorlage p={p} />
        <PhasenAuswahl projekt={p} gespeichert={geaendert} kompakt />
      </Stack>
    </Card>
  );
}

function Kanban({ projekte, geaendert }: { projekte: ProjektAusgabe[]; geaendert: () => void }) {
  const { t, i18n } = useTranslation();
  const auswahl = useAuswahl();
  const phasen = auswahl.optionen('projektphase');
  // Ohne die Phasen gäbe es keine Spalten: Ladezustand statt eines leeren Bretts.
  if (auswahl.erstLaden) return <Loader aria-label={t('allgemein.laden')} data-testid="kanban-laden" />;
  return (
    <ScrollArea type="auto" offsetScrollbars>
      <Group align="flex-start" wrap="nowrap" gap="sm" data-testid="kanban">
        {phasen.map((phase) => {
          const inPhase = projekte.filter((p) => p.phase.code === phase.value);
          const summe = inPhase.reduce((s, p) => s + (p.gewichteter_umsatz ?? 0), 0);
          return (
            <Paper
              key={phase.value}
              withBorder
              p="xs"
              radius="md"
              w={260}
              style={{ flex: '0 0 260px' }}
              bg="gray.0"
              data-testid="kanban-spalte"
              data-phase={phase.value}
              aria-label={phase.label}
              role="region"
            >
              <Stack gap="xs">
                <Stack gap={0}>
                  <Text fw={700}>{phase.label}</Text>
                  <Text size="xs" c="dimmed">
                    {t('projekte.spalteAnzahl', { count: inPhase.length, anzahl: inPhase.length })}
                    {summe > 0 ? ` · ${t('projekte.spalteSumme', { betrag: betragAnzeigen(summe, i18n.language) })}` : ''}
                  </Text>
                </Stack>
                {inPhase.map((p) => (
                  <ProjektKarte key={p.id} p={p} geaendert={geaendert} />
                ))}
              </Stack>
            </Paper>
          );
        })}
      </Group>
    </ScrollArea>
  );
}

function ProjektTabelle({ projekte, geaendert }: { projekte: ProjektAusgabe[]; geaendert: () => void }) {
  const { t, i18n } = useTranslation();
  return (
    <Table.ScrollContainer minWidth={900}>
      <Table striped highlightOnHover verticalSpacing="xs">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('projekte.spalten.nummer')}</Table.Th>
            <Table.Th>{t('projekte.spalten.name')}</Table.Th>
            <Table.Th>{t('projekte.spalten.auftraggeber')}</Table.Th>
            <Table.Th>{t('projekte.spalten.phase')}</Table.Th>
            <Table.Th>{t('projekte.spalten.verantwortlich')}</Table.Th>
            <Table.Th>{t('projekte.spalten.budget')}</Table.Th>
            <Table.Th>{t('projekte.spalten.gewichtet')}</Table.Th>
            <Table.Th>{t('projekte.spalten.wiedervorlage')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {projekte.map((p) => (
            <Table.Tr key={p.id} data-testid="projekt-zeile">
              <Table.Td>{p.nummer}</Table.Td>
              <Table.Td>
                <Anchor component={Link} to={`/projekte/${p.id}`} fw={600}>
                  {p.name}
                </Anchor>
              </Table.Td>
              <Table.Td>{auftraggeber(p)}</Table.Td>
              <Table.Td miw={170}>
                <PhasenAuswahl projekt={p} gespeichert={geaendert} kompakt />
              </Table.Td>
              <Table.Td>{p.verantwortlich ? `${p.verantwortlich.name} (${p.verantwortlich.kuerzel})` : ''}</Table.Td>
              <Table.Td>{betragAnzeigen(p.budgetpreis, i18n.language)}</Table.Td>
              <Table.Td>{betragAnzeigen(p.gewichteter_umsatz, i18n.language)}</Table.Td>
              <Table.Td c={p.wiedervorlage_ueberfaellig ? 'red.7' : undefined}>
                {datumAnzeigen(p.wiedervorlage_am, i18n.language)}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

export function Projekte() {
  const { t } = useTranslation();
  const { benutzer, hatEinesDerRechte } = useAuth();
  const auswahl = useAuswahl();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [suchParameter, setSuchParameter] = useSearchParams();
  const [suche, setSuche] = useState(suchParameter.get('suche') ?? '');
  const [sucheEntprellt] = useDebouncedValue(suche.trim(), 350);
  const seite = Math.max(1, Number(suchParameter.get('seite') ?? '1') || 1);
  const darstellung = suchParameter.get('ansicht') ?? (istHandy ? 'liste' : 'kanban');
  const kanban = darstellung === 'kanban';
  const verantwortlich = suchParameter.get('verantwortlich') ?? '';
  const verantwortlichId = verantwortlich === 'ich' ? benutzer?.id : verantwortlich ? Number(verantwortlich) : undefined;
  const offen = suchParameter.get('offen') ?? '';
  const personen = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));

  const parameter: Record<string, string | number | undefined> = {
    suche: sucheEntprellt || undefined,
    phase: suchParameter.get('phase') ?? undefined,
    offen: offen || undefined,
    verantwortlich_id: verantwortlichId,
    sortierung: suchParameter.get('sortierung') ?? undefined,
    seite: kanban ? 1 : seite,
    pro_seite: kanban ? PRO_SEITE_KANBAN : PRO_SEITE,
  };
  const liste = useAnfrage(`projekte|${JSON.stringify(parameter)}`, (signal) => projekteLaden(parameter, signal));
  const projekte = liste.daten?.eintraege ?? [];

  function filterSetzen(name: string, wert: string) {
    const neu = new URLSearchParams(suchParameter);
    if (wert) neu.set(name, wert);
    else neu.delete(name);
    if (name !== 'seite') neu.delete('seite');
    setSuchParameter(neu, { replace: true });
  }

  const alle = [{ value: '', label: t('allgemein.alle') }];

  return (
    <Stack gap="md" data-ansicht="projekte">
      <Seitenkopf
        titel={t('ansichten.projekte.titel')}
        aktionen={
          hatEinesDerRechte(['projekt.bearbeiten']) && (
            <Button component={Link} to="/projekte/neu" leftSection={<IconPlus size={18} />}>
              {t('projekte.anlegen')}
            </Button>
          )
        }
      />
      <SegmentedControl
        value={darstellung}
        onChange={(v) => filterSetzen('ansicht', v)}
        data={[
          { value: 'kanban', label: t('projekte.kanban') },
          { value: 'liste', label: t('projekte.liste') },
        ]}
        aria-label={t('projekte.darstellung')}
        maw={320}
      />
      <TextInput
        type="search"
        label={t('projekte.suche')}
        description={t('projekte.sucheHinweis')}
        leftSection={<IconSearch size={16} />}
        value={suche}
        onChange={(e) => {
          setSuche(e.currentTarget.value);
          filterSetzen('suche', e.currentTarget.value.trim());
        }}
      />
      <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="xs">
        <ListenSelect
          laedt={auswahl.erstLaden}
          label={t('projekte.filter.phase')}
          data={[...alle, ...auswahl.optionen('projektphase')]}
          value={suchParameter.get('phase') ?? ''}
          onChange={(e) => filterSetzen('phase', e.currentTarget.value)}
        />
        <ListenSelect
          laedt={personen.laden && personen.daten === null && verantwortlich !== '' && verantwortlich !== 'ich'}
          label={t('projekte.filter.verantwortlich')}
          data={[
            ...alle,
            { value: 'ich', label: t('projekte.filter.ich') },
            ...(personen.daten ?? [])
              .filter((p) => p.id !== benutzer?.id)
              .map((p) => ({ value: String(p.id), label: `${p.name} (${p.kuerzel})` })),
          ]}
          value={verantwortlich}
          onChange={(e) => filterSetzen('verantwortlich', e.currentTarget.value)}
        />
        <NativeSelect
          label={t('projekte.filter.offen')}
          data={[
            { value: '', label: t('projekte.filter.alleOffen') },
            { value: 'true', label: t('projekte.filter.nurOffen') },
            { value: 'false', label: t('projekte.filter.nurGeschlossen') },
          ]}
          value={offen}
          onChange={(e) => filterSetzen('offen', e.currentTarget.value)}
        />
        <NativeSelect
          label={t('projekte.filter.sortierung')}
          data={[
            { value: '', label: t('projekte.sortierung.neu') },
            { value: 'name', label: t('projekte.sortierung.name') },
            { value: 'nummer', label: t('projekte.sortierung.nummer') },
            { value: 'wiedervorlage_am', label: t('projekte.sortierung.wiedervorlage') },
            { value: 'vergabemonat', label: t('projekte.sortierung.vergabemonat') },
            { value: '-geaendert_am', label: t('projekte.sortierung.geaendert') },
          ]}
          value={suchParameter.get('sortierung') ?? ''}
          onChange={(e) => filterSetzen('sortierung', e.currentTarget.value)}
        />
      </SimpleGrid>
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && projekte.length === 0 && <Text c="dimmed">{t('projekte.leer')}</Text>}
      {kanban && liste.daten && liste.daten.gesamt > projekte.length && (
        <Alert color="orange" variant="light" role="note">
          {t('projekte.mehrAlsGeladen', { geladen: projekte.length, gesamt: liste.daten.gesamt })}
        </Alert>
      )}
      {projekte.length > 0 &&
        (kanban ? (
          <Kanban projekte={projekte} geaendert={liste.neuLaden} />
        ) : istHandy ? (
          <Stack gap="xs">
            {projekte.map((p) => (
              <ProjektKarte key={p.id} p={p} geaendert={liste.neuLaden} />
            ))}
          </Stack>
        ) : (
          <ProjektTabelle projekte={projekte} geaendert={liste.neuLaden} />
        ))}
      {!kanban && liste.daten && (
        <Seitenblaettern
          gesamt={liste.daten.gesamt}
          seite={seite}
          proSeite={PRO_SEITE}
          aendern={(s) => filterSetzen('seite', String(s))}
        />
      )}
    </Stack>
  );
}

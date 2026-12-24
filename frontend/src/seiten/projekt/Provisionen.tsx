// [P-11] Mehrere Verkäufer oder Partnerfirmen je Projekt mit Provisionsaufteilung.
// Bearbeiten nur mit provision.bearbeiten; vor dem Senden wird die Summe = 100 % geprüft (in Hundertstel, ohne
// Rundungsfehler). Der Server prüft dasselbe (422 provision_summe_ungueltig); nichts wird dann gespeichert.
import { Alert, Anchor, Button, Card, Group, Paper, SegmentedControl, SimpleGrid, Stack, Table, Text, TextInput } from '@mantine/core';
import { IconPencil, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { benutzerAuswahlLaden } from '../../api/prio2';
import { provisionenSetzen } from '../../api/projekte';
import type { ProjektAusgabe, ProvisionEingabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { summeHundertstel, zahlAnzeigen, zahlFuerEingabe, zahlLesen } from './werkzeug';

interface Reihe {
  schluessel: number;
  art: 'verkaeufer' | 'partner';
  benutzer_id: string;
  benutzer_name: string;
  partner_firma: FirmaKurz | null;
  anteil: string;
}

let naechsterSchluessel = 1;

function reihenAusProjekt(p: ProjektAusgabe): Reihe[] {
  return p.provisionen.map((v) => ({
    schluessel: naechsterSchluessel++,
    art: v.partner_firma ? 'partner' : 'verkaeufer',
    benutzer_id: v.benutzer ? String(v.benutzer.id) : '',
    benutzer_name: v.benutzer ? `${v.benutzer.name} (${v.benutzer.kuerzel})` : '',
    partner_firma: v.partner_firma,
    anteil: zahlFuerEingabe(v.anteil_pct),
  }));
}

function anteilGueltig(a: number | null | undefined): a is number {
  return typeof a === 'number' && a > 0 && a <= 100;
}

function Bearbeiten({ p, fertig, abbrechen }: { p: ProjektAusgabe; fertig: () => void; abbrechen: () => void }) {
  const { t, i18n } = useTranslation();
  const personen = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));
  const [reihen, setReihen] = useState<Reihe[]>(() => reihenAusProjekt(p));
  const [pruefung, setPruefung] = useState<Record<number, string>>({});
  const [summenHinweis, setSummenHinweis] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  const anteile = reihen.map((r) => zahlLesen(r.anteil));
  const summe = summeHundertstel(anteile.map((a) => (typeof a === 'number' ? a : 0)));
  const summeText = zahlAnzeigen(summe / 100, i18n.language);
  const summeOk = reihen.length === 0 || summe === 10000;

  function aendern(schluessel: number, a: Partial<Reihe>) {
    setReihen((alt) => alt.map((r) => (r.schluessel === schluessel ? { ...r, ...a } : r)));
    setPruefung((alt) => Object.fromEntries(Object.entries(alt).filter(([k]) => k !== String(schluessel))));
    setSummenHinweis(false);
  }

  async function speichern() {
    const neu: Record<number, string> = {};
    const gesehen = new Set<string>();
    for (const r of reihen) {
      if (r.art === 'verkaeufer' && !r.benutzer_id) neu[r.schluessel] = 'projekte.provisionen.verkaeuferFehlt';
      else if (r.art === 'partner' && !r.partner_firma) neu[r.schluessel] = 'projekte.provisionen.partnerFehlt';
      else if (!anteilGueltig(zahlLesen(r.anteil))) neu[r.schluessel] = 'projekte.provisionen.anteilUngueltig';
      else {
        const k = r.art === 'verkaeufer' ? `b${r.benutzer_id}` : `f${r.partner_firma?.id}`;
        if (gesehen.has(k)) neu[r.schluessel] = 'projekte.provisionen.doppelt';
        gesehen.add(k);
      }
    }
    setPruefung(neu);
    setSummenHinweis(!summeOk);
    if (Object.keys(neu).length > 0 || !summeOk) return;
    const liste: ProvisionEingabe[] = reihen.map((r) => ({
      benutzer_id: r.art === 'verkaeufer' ? Number(r.benutzer_id) : null,
      partner_firma_id: r.art === 'partner' ? (r.partner_firma?.id ?? null) : null,
      anteil_pct: zahlLesen(r.anteil) ?? 0,
    }));
    setSendet(true);
    setFehler(null);
    try {
      await provisionenSetzen(p.id, liste);
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const personOptionen = (r: Reihe) => {
    const liste = (personen.daten ?? []).map((x) => ({ value: String(x.id), label: `${x.name} (${x.kuerzel})` }));
    if (r.benutzer_id && !liste.some((o) => o.value === r.benutzer_id)) liste.push({ value: r.benutzer_id, label: r.benutzer_name });
    return [{ value: '', label: t('allgemein.bitteWaehlen') }, ...liste];
  };

  return (
    <Stack gap="sm" data-testid="provisionen-bearbeiten">
      {reihen.map((r) => (
        <Paper key={r.schluessel} withBorder p="sm" radius="md" data-testid="provision-reihe">
          <Stack gap="xs">
            <SegmentedControl
              value={r.art}
              onChange={(v) => aendern(r.schluessel, { art: v === 'partner' ? 'partner' : 'verkaeufer' })}
              data={[
                { value: 'verkaeufer', label: t('projekte.provisionen.verkaeufer') },
                { value: 'partner', label: t('projekte.provisionen.partner') },
              ]}
              aria-label={t('projekte.provisionen.art')}
              maw={360}
            />
            <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
              {r.art === 'verkaeufer' ? (
                <ListenSelect
                  // Gespeicherte Personen bringen ihren Namen mit, nur die leere Auswahl wartet auf die Liste.
                  laedt={personen.laden && personen.daten === null && r.benutzer_id === ''}
                  label={t('projekte.provisionen.verkaeuferWahl')}
                  data={personOptionen(r)}
                  value={r.benutzer_id}
                  onChange={(e) => aendern(r.schluessel, { benutzer_id: e.currentTarget.value })}
                />
              ) : (
                <FirmaWahl
                  wert={r.partner_firma}
                  aendern={(f) => aendern(r.schluessel, { partner_firma: f })}
                  label={t('projekte.provisionen.partnerWahl')}
                />
              )}
              <TextInput
                label={t('projekte.provisionen.anteil')}
                inputMode="decimal"
                value={r.anteil}
                onChange={(e) => aendern(r.schluessel, { anteil: e.currentTarget.value })}
              />
            </SimpleGrid>
            {pruefung[r.schluessel] && (
              <Text size="sm" c="red.7" role="alert">
                {t(pruefung[r.schluessel] ?? '')}
              </Text>
            )}
            <Group justify="flex-end">
              <Button
                size="xs"
                variant="subtle"
                color="red"
                leftSection={<IconTrash size={14} />}
                onClick={() => {
                  setReihen((alt) => alt.filter((x) => x.schluessel !== r.schluessel));
                  setSummenHinweis(false);
                }}
              >
                {t('projekte.provisionen.entfernen')}
              </Button>
            </Group>
          </Stack>
        </Paper>
      ))}
      <Button
        variant="light"
        leftSection={<IconPlus size={16} />}
        w="fit-content"
        onClick={() =>
          setReihen((alt) => [
            ...alt,
            { schluessel: naechsterSchluessel++, art: 'verkaeufer', benutzer_id: '', benutzer_name: '', partner_firma: null, anteil: '' },
          ])
        }
      >
        {t('projekte.provisionen.hinzufuegen')}
      </Button>
      {reihen.length === 0 ? (
        <Text size="sm" c="dimmed">
          {t('projekte.provisionen.leer')}
        </Text>
      ) : (
        <Text fw={600} c={summeOk ? 'green.8' : 'red.7'} data-testid="provision-summe">
          {t('projekte.provisionen.summe', { summe: summeText })}
        </Text>
      )}
      {summenHinweis && (
        <Alert color="red" variant="light" role="alert" data-testid="provision-summe-hinweis">
          {t('projekte.provisionen.summeFalsch', { summe: summeText })}
        </Alert>
      )}
      <Fehlerhinweis fehler={fehler} />
      <Group justify="flex-end">
        <Button variant="default" onClick={abbrechen}>
          {t('allgemein.abbrechen')}
        </Button>
        <Button onClick={() => void speichern()} loading={sendet}>
          {t('projekte.speichern')}
        </Button>
      </Group>
    </Stack>
  );
}

export function Provisionen({ p, gespeichert }: { p: ProjektAusgabe; gespeichert: () => void }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const darf = hatEinesDerRechte(['provision.bearbeiten']);
  const [bearbeiten, setBearbeiten] = useState(false);

  if (bearbeiten && darf) {
    return (
      <Bearbeiten
        p={p}
        abbrechen={() => setBearbeiten(false)}
        fertig={() => {
          setBearbeiten(false);
          gespeichert();
        }}
      />
    );
  }

  const summe = summeHundertstel(p.provisionen.map((v) => v.anteil_pct));
  return (
    <Stack gap="sm">
      {darf ? (
        <Button variant="light" leftSection={<IconPencil size={16} />} w="fit-content" onClick={() => setBearbeiten(true)}>
          {t('projekte.provisionen.bearbeiten')}
        </Button>
      ) : (
        <Text size="sm" c="dimmed" data-testid="provisionen-nur-lesen">
          {t('projekte.provisionen.nurLesen')}
        </Text>
      )}
      {p.provisionen.length === 0 ? (
        <Text c="dimmed">{t('projekte.provisionen.leer')}</Text>
      ) : (
        <Card withBorder padding="xs" radius="md">
          <Table verticalSpacing={4}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('projekte.provisionen.art')}</Table.Th>
                <Table.Th ta="right">{t('projekte.provisionen.anteil')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {p.provisionen.map((v) => (
                <Table.Tr key={v.id} data-testid="provision">
                  <Table.Td>
                    {v.benutzer && `${v.benutzer.name} (${v.benutzer.kuerzel})`}
                    {v.partner_firma && (
                      <Anchor component={Link} to={`/firmen/${v.partner_firma.id}`}>
                        {v.partner_firma.name}
                      </Anchor>
                    )}
                  </Table.Td>
                  <Table.Td ta="right">{zahlAnzeigen(v.anteil_pct, i18n.language)} %</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Text size="sm" fw={600} ta="right" mt={4}>
            {t('projekte.provisionen.summe', { summe: zahlAnzeigen(summe / 100, i18n.language) })}
          </Text>
        </Card>
      )}
    </Stack>
  );
}

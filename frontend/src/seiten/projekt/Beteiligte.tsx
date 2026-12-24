// [P-01] Beteiligte mit Rollen (Liste projektrolle, erweiterbar) und Ansprechpartner,
// [P-04] höchstens ein Rechnungsempfänger (fakturiert über diese Firma).
// PUT /projekte/{id}/beteiligte ersetzt die ganze Liste.
import { Anchor, Badge, Button, Card, Checkbox, Group, NativeSelect, Paper, SimpleGrid, Stack, Text, TextInput } from '@mantine/core';
import { IconPencil, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ansprechpartnerLaden } from '../../api/crm';
import { beteiligteSetzen } from '../../api/projekte';
import type { BeteiligungEingabe, ProjektAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { NeuerAuswahlwert } from '../../komponenten/NeuerAuswahlwert';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

interface Reihe {
  schluessel: number;
  firma: FirmaKurz | null;
  rolle: string;
  /** beschaeftigung.id */
  ansprechpartner_id: string;
  /** Name, falls der Ansprechpartner nicht mehr aktuell bei der Firma ist */
  ansprechpartner_name: string;
  ist_rechnungsempfaenger: boolean;
  notiz: string;
}

let naechsterSchluessel = 1;

function reihenAusProjekt(p: ProjektAusgabe): Reihe[] {
  return p.beteiligte.map((b) => ({
    schluessel: naechsterSchluessel++,
    firma: b.firma,
    rolle: b.rolle.code,
    ansprechpartner_id: b.ansprechpartner ? String(b.ansprechpartner.id) : '',
    ansprechpartner_name: b.ansprechpartner?.name ?? '',
    ist_rechnungsempfaenger: b.ist_rechnungsempfaenger,
    notiz: b.notiz ?? '',
  }));
}

function ReiheBearbeiten({
  reihe,
  aendern,
  entfernen,
  fehler,
}: {
  reihe: Reihe;
  aendern: (a: Partial<Reihe>) => void;
  entfernen: () => void;
  fehler: string | undefined;
}) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const firmaId = reihe.firma?.id;
  const ansprechpartner = useAnfrage(firmaId ? `ansprechpartner|${firmaId}` : null, (signal) => ansprechpartnerLaden(firmaId ?? 0, signal));
  const optionen = (ansprechpartner.daten ?? [])
    .filter((a) => a.aktuell || String(a.beschaeftigung_id) === reihe.ansprechpartner_id)
    .map((a) => ({ value: String(a.beschaeftigung_id), label: a.person.name }));
  if (reihe.ansprechpartner_id && !optionen.some((o) => o.value === reihe.ansprechpartner_id)) {
    optionen.push({ value: reihe.ansprechpartner_id, label: reihe.ansprechpartner_name || reihe.ansprechpartner_id });
  }
  const rollen = auswahl.optionen('projektrolle');
  if (reihe.rolle && !rollen.some((r) => r.value === reihe.rolle)) {
    rollen.push({ value: reihe.rolle, label: auswahl.bezeichnung('projektrolle', reihe.rolle) });
  }

  return (
    <Paper withBorder p="sm" radius="md" data-testid="beteiligung-bearbeiten">
      <Stack gap="xs">
        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
          <FirmaWahl
            wert={reihe.firma}
            aendern={(f) => aendern({ firma: f, ansprechpartner_id: '', ansprechpartner_name: '' })}
            label={t('projekte.beteiligte.firma')}
          />
          <Stack gap={4}>
            <ListenSelect
              laedt={auswahl.erstLaden}
              label={t('projekte.beteiligte.rolle')}
              data={rollen}
              value={reihe.rolle}
              onChange={(e) => aendern({ rolle: e.currentTarget.value })}
            />
            <NeuerAuswahlwert liste="projektrolle" gewaehlt={(rolle) => aendern({ rolle })} />
          </Stack>
          {reihe.firma && (
            <NativeSelect
              label={t('projekte.beteiligte.ansprechpartner')}
              data={[{ value: '', label: t('allgemein.keineAngabe') }, ...optionen]}
              value={reihe.ansprechpartner_id}
              onChange={(e) => aendern({ ansprechpartner_id: e.currentTarget.value })}
            />
          )}
          <TextInput label={t('projekte.beteiligte.notiz')} value={reihe.notiz} onChange={(e) => aendern({ notiz: e.currentTarget.value })} />
        </SimpleGrid>
        <Checkbox
          label={t('projekte.beteiligte.rechnungsempfaenger')}
          checked={reihe.ist_rechnungsempfaenger}
          onChange={(e) => aendern({ ist_rechnungsempfaenger: e.currentTarget.checked })}
        />
        {fehler && (
          <Text size="sm" c="red.7" role="alert">
            {t(fehler)}
          </Text>
        )}
        <Group justify="flex-end">
          <Button size="xs" variant="subtle" color="red" leftSection={<IconTrash size={14} />} onClick={entfernen}>
            {t('projekte.beteiligte.entfernen')}
          </Button>
        </Group>
      </Stack>
    </Paper>
  );
}

function Bearbeiten({ p, fertig, abbrechen }: { p: ProjektAusgabe; fertig: () => void; abbrechen: () => void }) {
  const { t } = useTranslation();
  const [reihen, setReihen] = useState<Reihe[]>(() => reihenAusProjekt(p));
  const [pruefung, setPruefung] = useState<Record<number, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  function aendern(schluessel: number, a: Partial<Reihe>) {
    setReihen((alt) =>
      alt.map((r) => {
        if (r.schluessel === schluessel) return { ...r, ...a };
        // [P-04] höchstens ein Rechnungsempfänger: Häkchen bei einer anderen Zeile entfernt dieses hier.
        if (a.ist_rechnungsempfaenger) return { ...r, ist_rechnungsempfaenger: false };
        return r;
      }),
    );
    setPruefung((alt) => Object.fromEntries(Object.entries(alt).filter(([k]) => k !== String(schluessel))));
  }

  async function speichern() {
    const neu: Record<number, string> = {};
    const gesehen = new Set<string>();
    for (const r of reihen) {
      if (!r.firma) {
        neu[r.schluessel] = 'projekte.beteiligte.firmaFehlt';
        continue;
      }
      const k = `${r.firma.id}|${r.rolle}`;
      if (gesehen.has(k)) neu[r.schluessel] = 'projekte.beteiligte.doppelt';
      gesehen.add(k);
    }
    setPruefung(neu);
    if (Object.keys(neu).length > 0) return;
    const liste: BeteiligungEingabe[] = reihen.map((r) => ({
      firma_id: r.firma?.id ?? 0,
      rolle: r.rolle,
      ansprechpartner_id: r.ansprechpartner_id ? Number(r.ansprechpartner_id) : null,
      ist_rechnungsempfaenger: r.ist_rechnungsempfaenger,
      notiz: r.notiz.trim() || null,
    }));
    setSendet(true);
    setFehler(null);
    try {
      await beteiligteSetzen(p.id, liste);
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Stack gap="sm">
      {reihen.map((r) => (
        <ReiheBearbeiten
          key={r.schluessel}
          reihe={r}
          aendern={(a) => aendern(r.schluessel, a)}
          entfernen={() => setReihen((alt) => alt.filter((x) => x.schluessel !== r.schluessel))}
          fehler={pruefung[r.schluessel]}
        />
      ))}
      <Button
        variant="light"
        leftSection={<IconPlus size={16} />}
        w="fit-content"
        onClick={() =>
          setReihen((alt) => [
            ...alt,
            {
              schluessel: naechsterSchluessel++,
              firma: null,
              rolle: 'auftraggeber',
              ansprechpartner_id: '',
              ansprechpartner_name: '',
              ist_rechnungsempfaenger: false,
              notiz: '',
            },
          ])
        }
      >
        {t('projekte.beteiligte.hinzufuegen')}
      </Button>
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

export function Beteiligte({ p, gespeichert }: { p: ProjektAusgabe; gespeichert: () => void }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [bearbeiten, setBearbeiten] = useState(false);

  if (bearbeiten) {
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

  return (
    <Stack gap="sm">
      {hatEinesDerRechte(['projekt.bearbeiten']) && (
        <Button variant="light" leftSection={<IconPencil size={16} />} w="fit-content" onClick={() => setBearbeiten(true)}>
          {t('projekte.beteiligte.bearbeiten')}
        </Button>
      )}
      {p.beteiligte.length === 0 && <Text c="dimmed">{t('projekte.beteiligte.leer')}</Text>}
      {p.beteiligte.map((b) => (
        <Card key={b.id} withBorder padding="sm" radius="md" data-testid="beteiligung">
          <Stack gap={4}>
            <Group justify="space-between" wrap="wrap" gap="xs">
              <Anchor component={Link} to={`/firmen/${b.firma.id}`} fw={600}>
                {b.firma.name}
              </Anchor>
              <Group gap={4}>
                <Badge variant="outline" color="gray">
                  {b.rolle.bezeichnung}
                </Badge>
                {b.ist_rechnungsempfaenger && (
                  <Badge color="teal" variant="light">
                    {t('projekte.beteiligte.rechnungsempfaengerKurz')}
                  </Badge>
                )}
              </Group>
            </Group>
            {b.ansprechpartner && (
              <Text size="sm">
                {t('projekte.beteiligte.ansprechpartner')}:{' '}
                <Anchor component={Link} to={`/personen/${b.ansprechpartner.person_id}`}>
                  {b.ansprechpartner.name}
                </Anchor>
              </Text>
            )}
            {b.notiz && (
              <Text size="sm" c="dimmed">
                {b.notiz}
              </Text>
            )}
          </Stack>
        </Card>
      ))}
    </Stack>
  );
}

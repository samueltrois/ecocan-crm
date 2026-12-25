// [A-01] Lexware-Exportprofile pflegen (Recht einstellungen.verwalten, §12.1, §12.11): Name, Format (CSV/XLSX),
// Trennzeichen, Dezimaltrenner, Zeichensatz, Kopfzeile, Standardprofil und die geordnete Spaltenliste
// (Überschrift, Quelle aus GET /lexware-exportprofile/quellen, Format). Ein anderes Lexware-Format ist nur ein
// neues Profil. Fehler: 409 name_doppelt, 409 profil_benutzt (Löschen nach Export), 422 quelle_unbekannt/format_unbekannt.
import { Badge, Button, Card, Checkbox, Group, Loader, Modal, NativeSelect, Paper, SimpleGrid, Stack, Text, TextInput } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconArrowDown, IconArrowUp, IconPencil, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { exportprofilAendern, exportprofilAnlegen, exportprofileLaden, exportprofilLoeschen, exportQuellenLaden } from '../api/angebote';
import type { Exportprofil, ExportprofilEingabe, ExportQuelle, ExportSpalte } from '../api/typenAngebot';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { useAnfrage } from '../werkzeuge/useAnfrage';

/** Auswahlwerte laut Vertrag (Exportprofil). Vertragslücke: Wert für „Tab“ ist nicht genannt, hier das Tabulatorzeichen. */
const TRENNZEICHEN = [';', ',', '|', '\t'] as const;
const TRENNZEICHEN_SCHLUESSEL: Readonly<Record<string, string>> = {
  ';': 'exportprofile.trenn.semikolon',
  ',': 'exportprofile.trenn.komma',
  '|': 'exportprofile.trenn.strich',
  '\t': 'exportprofile.trenn.tab',
};
/** Vertragslücke: erlaubte Dezimaltrenner nennt der Vertrag nicht (Beispiel „,“). */
const DEZIMALTRENNER = [',', '.'] as const;
const ZEICHENSAETZE = ['windows-1252', 'utf-8', 'iso-8859-15'] as const;
const SPALTEN_FORMATE = ['text', 'zahl:0', 'zahl:1', 'zahl:2', 'zahl:3', 'zahl:4', 'datum', 'ja_nein'] as const;

function formatSchluessel(format: string): { schluessel: string; n?: string } {
  if (format.startsWith('zahl:')) return { schluessel: 'exportprofile.spaltenformat.zahl', n: format.slice(5) };
  return { schluessel: `exportprofile.spaltenformat.${format}` };
}

function leeresProfil(): ExportprofilEingabe {
  return {
    name: '',
    format: 'csv',
    trennzeichen: ';',
    dezimaltrenner: ',',
    zeichensatz: 'windows-1252',
    kopfzeile: true,
    ist_standard: false,
    spalten: [{ ueberschrift: '', quelle: '', format: 'text' }],
  };
}

function ProfilFormular({
  profil,
  quellen,
  fertig,
  abbrechen,
}: {
  profil: Exportprofil | null;
  quellen: ExportQuelle[];
  fertig: () => void;
  abbrechen: () => void;
}) {
  const { t } = useTranslation();
  const [w, setW] = useState<ExportprofilEingabe>(() => {
    if (!profil) return leeresProfil();
    return {
      name: profil.name,
      format: profil.format,
      trennzeichen: profil.trennzeichen,
      dezimaltrenner: profil.dezimaltrenner,
      zeichensatz: profil.zeichensatz,
      kopfzeile: profil.kopfzeile,
      ist_standard: profil.ist_standard,
      spalten: profil.spalten.map((s) => ({ ...s, format: s.format ?? 'text' })),
    };
  });
  const [pruef, setPruef] = useState<string | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  function spalteSetzen(i: number, neu: Partial<ExportSpalte>) {
    setW({ ...w, spalten: w.spalten.map((s, j) => (j === i ? { ...s, ...neu } : s)) });
  }

  function verschieben(i: number, r: -1 | 1) {
    const ziel = i + r;
    if (ziel < 0 || ziel >= w.spalten.length) return;
    const neu = [...w.spalten];
    const [s] = neu.splice(i, 1);
    if (s) neu.splice(ziel, 0, s);
    setW({ ...w, spalten: neu });
  }

  async function speichern() {
    if (!w.name.trim()) return setPruef(t('exportprofile.pruefung.name'));
    if (w.spalten.length === 0) return setPruef(t('exportprofile.pruefung.spalten'));
    if (w.spalten.some((s) => !s.ueberschrift.trim() || !s.quelle)) return setPruef(t('exportprofile.pruefung.spalte'));
    setPruef(null);
    setSendet(true);
    setFehler(null);
    // Vertragslücke: Ob PATCH `spalten` ganz ersetzt, nennt der Vertrag nicht; gesendet wird immer die ganze Liste.
    const daten: ExportprofilEingabe = {
      ...w,
      name: w.name.trim(),
      spalten: w.spalten.map((s) => ({ ueberschrift: s.ueberschrift.trim(), quelle: s.quelle, format: s.format || 'text' })),
    };
    try {
      if (profil) await exportprofilAendern(profil.id, daten);
      else await exportprofilAnlegen(daten);
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const quellenOptionen = [
    { value: '', label: t('exportprofile.quelleWaehlen') },
    ...quellen.map((q) => ({ value: q.quelle, label: q.ek ? `${q.bezeichnung} ${t('exportprofile.ekQuelle')}` : q.bezeichnung })),
  ];

  return (
    <Stack gap="sm" data-testid="exportprofil-formular">
      <TextInput label={t('exportprofile.felder.name')} value={w.name} onChange={(e) => setW({ ...w, name: e.currentTarget.value })} required />
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
        <NativeSelect
          label={t('exportprofile.felder.format')}
          data={[
            { value: 'csv', label: 'CSV' },
            { value: 'xlsx', label: 'Excel (XLSX)' },
          ]}
          value={w.format}
          onChange={(e) => setW({ ...w, format: e.currentTarget.value === 'xlsx' ? 'xlsx' : 'csv' })}
        />
        <NativeSelect
          label={t('exportprofile.felder.trennzeichen')}
          data={TRENNZEICHEN.map((z) => ({ value: z, label: t(TRENNZEICHEN_SCHLUESSEL[z] ?? z) }))}
          value={w.trennzeichen}
          disabled={w.format !== 'csv'}
          onChange={(e) => setW({ ...w, trennzeichen: e.currentTarget.value })}
        />
        <NativeSelect
          label={t('exportprofile.felder.dezimaltrenner')}
          data={DEZIMALTRENNER.map((z) => ({ value: z, label: t(z === ',' ? 'exportprofile.dezimal.komma' : 'exportprofile.dezimal.punkt') }))}
          value={w.dezimaltrenner}
          onChange={(e) => setW({ ...w, dezimaltrenner: e.currentTarget.value })}
        />
        <NativeSelect
          label={t('exportprofile.felder.zeichensatz')}
          data={[...ZEICHENSAETZE]}
          value={w.zeichensatz}
          onChange={(e) => setW({ ...w, zeichensatz: e.currentTarget.value })}
        />
      </SimpleGrid>
      <Group gap="lg" wrap="wrap">
        <Checkbox label={t('exportprofile.felder.kopfzeile')} checked={w.kopfzeile} onChange={(e) => setW({ ...w, kopfzeile: e.currentTarget.checked })} />
        <Checkbox
          label={t('exportprofile.felder.istStandard')}
          description={t('exportprofile.standardHinweis')}
          checked={w.ist_standard}
          onChange={(e) => setW({ ...w, ist_standard: e.currentTarget.checked })}
        />
      </Group>
      <Text fw={600}>{t('exportprofile.spalten')}</Text>
      <Stack gap="xs">
        {w.spalten.map((s, i) => {
          const nr = i + 1;
          return (
            <Paper key={i} withBorder p="xs" radius="sm" data-testid="exportprofil-spalte">
              <Stack gap={6}>
                <Group justify="space-between" wrap="nowrap">
                  <Text size="sm" fw={600}>
                    {t('exportprofile.spalteNr', { nr })}
                  </Text>
                  <Group gap={2} wrap="nowrap">
                    <Button size="compact-xs" variant="subtle" aria-label={t('exportprofile.nachOben', { nr })} disabled={i === 0} onClick={() => verschieben(i, -1)}>
                      <IconArrowUp size={14} />
                    </Button>
                    <Button
                      size="compact-xs"
                      variant="subtle"
                      aria-label={t('exportprofile.nachUnten', { nr })}
                      disabled={i === w.spalten.length - 1}
                      onClick={() => verschieben(i, 1)}
                    >
                      <IconArrowDown size={14} />
                    </Button>
                    <Button
                      size="compact-xs"
                      variant="subtle"
                      color="red"
                      aria-label={t('exportprofile.spalteEntfernen', { nr })}
                      onClick={() => setW({ ...w, spalten: w.spalten.filter((_, j) => j !== i) })}
                    >
                      <IconTrash size={14} />
                    </Button>
                  </Group>
                </Group>
                <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="xs">
                  <TextInput
                    label={t('exportprofile.felder.ueberschrift')}
                    aria-label={t('exportprofile.feldVon', { feld: t('exportprofile.felder.ueberschrift'), nr })}
                    value={s.ueberschrift}
                    onChange={(e) => spalteSetzen(i, { ueberschrift: e.currentTarget.value })}
                  />
                  <NativeSelect
                    label={t('exportprofile.felder.quelle')}
                    aria-label={t('exportprofile.feldVon', { feld: t('exportprofile.felder.quelle'), nr })}
                    data={quellenOptionen}
                    value={s.quelle}
                    onChange={(e) => spalteSetzen(i, { quelle: e.currentTarget.value })}
                  />
                  <NativeSelect
                    label={t('exportprofile.felder.spaltenformat')}
                    aria-label={t('exportprofile.feldVon', { feld: t('exportprofile.felder.spaltenformat'), nr })}
                    data={SPALTEN_FORMATE.map((f) => {
                      const { schluessel, n } = formatSchluessel(f);
                      return { value: f, label: t(schluessel, { count: Number(n ?? 0), n }) };
                    })}
                    value={s.format ?? 'text'}
                    onChange={(e) => spalteSetzen(i, { format: e.currentTarget.value })}
                  />
                </SimpleGrid>
              </Stack>
            </Paper>
          );
        })}
      </Stack>
      <Button
        variant="light"
        leftSection={<IconPlus size={16} />}
        w="fit-content"
        onClick={() => setW({ ...w, spalten: [...w.spalten, { ueberschrift: '', quelle: '', format: 'text' }] })}
      >
        {t('exportprofile.spalteHinzufuegen')}
      </Button>
      {pruef && (
        <Text size="sm" c="red.7" role="alert">
          {pruef}
        </Text>
      )}
      <Fehlerhinweis fehler={fehler} />
      <Group justify="flex-end">
        <Button variant="default" onClick={abbrechen}>
          {t('allgemein.abbrechen')}
        </Button>
        <Button onClick={() => void speichern()} loading={sendet}>
          {t('allgemein.speichern')}
        </Button>
      </Group>
    </Stack>
  );
}

export function Exportprofile() {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const liste = useAnfrage('lexware-exportprofile', (signal) => exportprofileLaden(signal));
  const quellen = useAnfrage('lexware-exportprofile-quellen', (signal) => exportQuellenLaden(signal));
  const [bearbeiten, setBearbeiten] = useState<Exportprofil | 'neu' | null>(null);
  const [loeschen, setLoeschen] = useState<Exportprofil | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const bezeichnung = (quelle: string) => quellen.daten?.find((q) => q.quelle === quelle)?.bezeichnung ?? quelle;

  async function loeschenBestaetigt(p: Exportprofil) {
    setSendet(true);
    setFehler(null);
    try {
      await exportprofilLoeschen(p.id);
      setLoeschen(null);
      liste.neuLaden();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Stack gap="md" data-ansicht="exportprofile">
      <Seitenkopf
        titel={t('ansichten.exportprofile.titel')}
        aktionen={
          <Button leftSection={<IconPlus size={16} />} onClick={() => setBearbeiten('neu')}>
            {t('exportprofile.neu')}
          </Button>
        }
      />
      <Text size="sm" c="dimmed">
        {t('exportprofile.hinweis')}
      </Text>
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && liste.daten.length === 0 && <Text c="dimmed">{t('exportprofile.leer')}</Text>}
      {(liste.daten ?? []).map((p) => (
        <Card key={p.id} withBorder padding="sm" radius="md" data-testid="exportprofil">
          <Stack gap={6}>
            <Group justify="space-between" wrap="wrap" gap="xs">
              <Group gap="xs">
                <Text fw={600}>{p.name}</Text>
                {p.ist_standard && (
                  <Badge color="green" variant="light" style={{ textTransform: 'none' }}>
                    {t('exportprofile.standard')}
                  </Badge>
                )}
                {p.enthaelt_ek && (
                  <Badge color="orange" variant="light" style={{ textTransform: 'none' }}>
                    {t('exportprofile.mitEk')}
                  </Badge>
                )}
              </Group>
              <Group gap={4}>
                <Button size="xs" variant="subtle" leftSection={<IconPencil size={14} />} onClick={() => setBearbeiten(p)} aria-label={t('exportprofile.bearbeitenVon', { name: p.name })}>
                  {t('exportprofile.bearbeiten')}
                </Button>
                <Button size="xs" variant="subtle" color="red" leftSection={<IconTrash size={14} />} onClick={() => {
                    setFehler(null);
                    setLoeschen(p);
                  }} aria-label={t('exportprofile.loeschenVon', { name: p.name })}>
                  {t('exportprofile.loeschen')}
                </Button>
              </Group>
            </Group>
            <Text size="sm" c="dimmed">
              {t('exportprofile.kurz', {
                format: p.format.toUpperCase(),
                trennzeichen: t(TRENNZEICHEN_SCHLUESSEL[p.trennzeichen] ?? p.trennzeichen),
                dezimal: p.dezimaltrenner,
                zeichensatz: p.zeichensatz,
              })}
            </Text>
            <Text size="sm" style={{ wordBreak: 'break-word' }}>
              {p.spalten.map((s) => `${s.ueberschrift} (${bezeichnung(s.quelle)})`).join(' · ')}
            </Text>
          </Stack>
        </Card>
      ))}
      <Modal
        opened={bearbeiten !== null}
        onClose={() => setBearbeiten(null)}
        title={bearbeiten === 'neu' ? t('exportprofile.neu') : t('exportprofile.bearbeiten')}
        size="xl"
        fullScreen={istHandy}
        centered
      >
        {bearbeiten !== null && (
          <ProfilFormular
            key={bearbeiten === 'neu' ? 'neu' : bearbeiten.id}
            profil={bearbeiten === 'neu' ? null : bearbeiten}
            quellen={quellen.daten ?? []}
            abbrechen={() => setBearbeiten(null)}
            fertig={() => {
              setBearbeiten(null);
              liste.neuLaden();
            }}
          />
        )}
      </Modal>
      <Modal opened={loeschen !== null} onClose={() => setLoeschen(null)} title={t('exportprofile.loeschen')} centered>
        {loeschen && (
          <Stack gap="sm">
            <Text size="sm">{t('exportprofile.loeschenFrage', { name: loeschen.name })}</Text>
            {/* 409 profil_benutzt: Profil wurde schon für einen Export verwendet */}
            <Fehlerhinweis fehler={fehler} />
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setLoeschen(null)}>
                {t('allgemein.abbrechen')}
              </Button>
              <Button color="red" loading={sendet} onClick={() => void loeschenBestaetigt(loeschen)}>
                {t('exportprofile.loeschen')}
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </Stack>
  );
}

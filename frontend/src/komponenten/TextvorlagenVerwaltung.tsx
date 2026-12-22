// [A-07] [K-19] Textvorlagen und Textbausteine an EINER Stelle: E-Mail-Vorlagen (Versand und Mailings), Nachfass-
// Vorlagen und Textbausteine für Einleitung/Schlusstext. Lesen darf jede Person mit angebot.bearbeiten,
// mailing.versenden oder textvorlagen.verwalten; anlegen und ändern nur mit textvorlagen.verwalten (§12.1).
// Dieselbe Komponente steht unter /verwaltung/textvorlagen und im Reiter „Vorlagen“ der Mailings (kein Doppelbau).
// Platzhalter je Art (§12.12): email = angebot ∪ mailing, nachfass und textbaustein = angebot.
import { Badge, Button, Card, Checkbox, Code, Group, NativeSelect, Paper, SimpleGrid, Stack, Text, TextInput, Textarea } from '@mantine/core';
import { IconPencil } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { textvorlageAendern, textvorlageAnlegen, textvorlagenLaden, textvorlagenPlatzhalter } from '../api/prio2';
import type { Textvorlage } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { Fehlerhinweis } from './Fehlerhinweis';
import { PlatzhalterFehler } from './PlatzhalterFehler';

type Art = Textvorlage['art'];

export const VORLAGE_ART_SCHLUESSEL: Readonly<Record<Art, string>> = {
  email: 'mailings.vorlagen.art.email',
  textbaustein: 'mailings.vorlagen.art.textbaustein',
  nachfass: 'mailings.vorlagen.art.nachfass',
};

function Platzhalter({ art }: { art: Art }) {
  const { t } = useTranslation();
  const angebot = useAnfrage('platzhalter|angebot', (signal) => textvorlagenPlatzhalter('angebot', signal));
  const mailing = useAnfrage(art === 'email' ? 'platzhalter|mailing' : null, (signal) => textvorlagenPlatzhalter('mailing', signal));
  const namen = new Map<string, string>();
  for (const quelle of [angebot.daten, art === 'email' ? mailing.daten : null]) {
    for (const [name, beispiel] of Object.entries(quelle ?? {})) namen.set(name, beispiel);
  }
  if (namen.size === 0) return null;
  return (
    <Stack gap={4} data-testid="platzhalter-hilfe">
      <Text size="xs" c="dimmed">
        {art === 'email' ? t('textvorlagen.platzhalterEmail') : t('textvorlagen.platzhalterAngebot')}
      </Text>
      <Group gap={4}>
        {[...namen.entries()].map(([name, beispiel]) => (
          <Code key={name} title={t('textvorlagen.beispiel', { beispiel })}>
            {`{{${name}}}`}
          </Code>
        ))}
      </Group>
    </Stack>
  );
}

interface FormWerte {
  name: string;
  betreff: string;
  inhalt: string;
  ist_standard: boolean;
  aktiv: boolean;
}

function VorlageFormular({ art, vorlage, fertig, abbrechen }: { art: Art; vorlage: Textvorlage | null; fertig: () => void; abbrechen?: () => void }) {
  const { t } = useTranslation();
  const leer: FormWerte = { name: '', betreff: '', inhalt: '', ist_standard: false, aktiv: true };
  const [w, setW] = useState<FormWerte>(
    vorlage
      ? { name: vorlage.name, betreff: vorlage.betreff ?? '', inhalt: vorlage.inhalt, ist_standard: vorlage.ist_standard === true, aktiv: vorlage.aktiv }
      : leer,
  );
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const mitBetreff = art !== 'textbaustein';

  async function speichern() {
    setSendet(true);
    setFehler(null);
    try {
      const betreff = mitBetreff ? w.betreff.trim() || null : null;
      if (vorlage) {
        await textvorlageAendern(vorlage.id, { name: w.name.trim(), betreff, inhalt: w.inhalt, ist_standard: w.ist_standard, aktiv: w.aktiv });
      } else {
        await textvorlageAnlegen({ art, name: w.name.trim(), betreff, inhalt: w.inhalt, sprache: 'de', ist_standard: w.ist_standard });
        setW(leer);
      }
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Stack gap="xs" data-testid={vorlage ? 'textvorlage-bearbeiten' : 'textvorlage-neu'}>
      <SimpleGrid cols={{ base: 1, sm: mitBetreff ? 2 : 1 }}>
        <TextInput label={t('mailings.vorlagen.name')} value={w.name} onChange={(e) => setW({ ...w, name: e.currentTarget.value })} />
        {mitBetreff && <TextInput label={t('mailings.felder.betreff')} value={w.betreff} onChange={(e) => setW({ ...w, betreff: e.currentTarget.value })} />}
      </SimpleGrid>
      <Textarea label={t('mailings.felder.inhalt')} autosize minRows={4} value={w.inhalt} onChange={(e) => setW({ ...w, inhalt: e.currentTarget.value })} />
      <Platzhalter art={art} />
      <Group gap="lg" wrap="wrap">
        <Checkbox
          label={t('textvorlagen.istStandard')}
          description={t('textvorlagen.standardHinweis')}
          checked={w.ist_standard}
          onChange={(e) => setW({ ...w, ist_standard: e.currentTarget.checked })}
        />
        {vorlage && <Checkbox label={t('textvorlagen.aktiv')} checked={w.aktiv} onChange={(e) => setW({ ...w, aktiv: e.currentTarget.checked })} />}
      </Group>
      <PlatzhalterFehler fehler={fehler} />
      <Group justify="flex-end">
        {abbrechen && (
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
        )}
        <Button onClick={() => void speichern()} loading={sendet} disabled={!w.name.trim() || !w.inhalt.trim()}>
          {vorlage ? t('allgemein.speichern') : t('mailings.vorlagen.anlegen')}
        </Button>
      </Group>
    </Stack>
  );
}

export function TextvorlagenVerwaltung({ startArt = 'email' }: { startArt?: Art }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const darfVerwalten = hatEinesDerRechte(['textvorlagen.verwalten']);
  const [art, setArt] = useState<Art>(startArt);
  // GET /textvorlagen liefert ohne aktiv= nur aktive (Ergänzung Scheibe B); zum Reaktivieren auch die inaktiven laden
  const liste = useAnfrage(`textvorlagen-liste|${art}|${darfVerwalten}`, async (signal) => {
    const aktive = await textvorlagenLaden(art, signal, true);
    return darfVerwalten ? [...aktive, ...(await textvorlagenLaden(art, signal, false))] : aktive;
  });
  const [bearbeiten, setBearbeiten] = useState<number | null>(null);

  return (
    <Stack gap="md" data-testid="textvorlagen-verwaltung">
      <NativeSelect
        label={t('mailings.vorlagen.artFilter')}
        data={(Object.keys(VORLAGE_ART_SCHLUESSEL) as Art[]).map((value) => ({ value, label: t(VORLAGE_ART_SCHLUESSEL[value]) }))}
        value={art}
        onChange={(e) => {
          setArt(e.currentTarget.value as Art);
          setBearbeiten(null);
        }}
        maw={280}
      />
      {!darfVerwalten && (
        <Text size="sm" c="dimmed">
          {t('textvorlagen.nurLesen')}
        </Text>
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.daten && liste.daten.length === 0 && <Text c="dimmed">{t('mailings.vorlagen.leer')}</Text>}
      <Stack gap="xs">
        {(liste.daten ?? []).map((v) => (
          <Card key={v.id} withBorder padding="sm" radius="md" data-testid="textvorlage">
            {bearbeiten === v.id ? (
              <VorlageFormular
                art={v.art}
                vorlage={v}
                abbrechen={() => setBearbeiten(null)}
                fertig={() => {
                  setBearbeiten(null);
                  liste.neuLaden();
                }}
              />
            ) : (
              <Stack gap={4}>
                <Group justify="space-between" wrap="wrap" gap="xs">
                  <Group gap="xs">
                    <Text fw={600}>{v.name}</Text>
                    {v.ist_standard && (
                      <Badge color="green" variant="light" style={{ textTransform: 'none' }}>
                        {t('textvorlagen.standard')}
                      </Badge>
                    )}
                    {!v.aktiv && <Badge color="gray">{t('mailings.vorlagen.inaktiv')}</Badge>}
                  </Group>
                  {darfVerwalten && (
                    <Button
                      size="xs"
                      variant="subtle"
                      leftSection={<IconPencil size={14} />}
                      onClick={() => setBearbeiten(v.id)}
                      aria-label={t('textvorlagen.bearbeitenVon', { name: v.name })}
                    >
                      {t('textvorlagen.bearbeiten')}
                    </Button>
                  )}
                </Group>
                {v.betreff && <Text size="sm">{v.betreff}</Text>}
                <Text size="sm" c="dimmed" lineClamp={3} style={{ whiteSpace: 'pre-wrap' }}>
                  {v.inhalt}
                </Text>
              </Stack>
            )}
          </Card>
        ))}
      </Stack>
      {darfVerwalten && (
        <Paper withBorder p="sm" radius="md">
          <Stack gap="xs">
            <Text fw={600}>{t('mailings.vorlagen.neu')}</Text>
            <VorlageFormular key={art} art={art} vorlage={null} fertig={liste.neuLaden} />
          </Stack>
        </Paper>
      )}
    </Stack>
  );
}

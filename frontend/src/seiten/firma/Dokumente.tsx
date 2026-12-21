// [K-13] Dokumentenablage je Firma: hochladen (multipart), Liste, herunterladen.
// Fehler 413 (zu groß) und 409 (gleiche Datei schon abgelegt) verständlich auf Deutsch.
import { Anchor, Badge, Button, Card, FileInput, Group, Loader, NativeSelect, Paper, SimpleGrid, Stack, Text, TextInput } from '@mantine/core';
import { IconDownload, IconUpload } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { dokumentDateiPfad, dokumenteLaden, dokumentHochladen } from '../../api/crm';
import { apiAdresse } from '../../api/client';
import type { FirmaAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

const PRO_SEITE = 20;

function groesseAnzeigen(bytes: number, sprache: string): string {
  const zahl = new Intl.NumberFormat(sprache, { maximumFractionDigits: 1 });
  if (bytes < 1024) return zahl.format(bytes) + ' B';
  if (bytes < 1024 * 1024) return zahl.format(bytes / 1024) + ' KB';
  return zahl.format(bytes / 1024 / 1024) + ' MB';
}

function Hochladen({ firma, fertig }: { firma: FirmaAusgabe; fertig: () => void }) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const [datei, setDatei] = useState<File | null>(null);
  const [kategorie, setKategorie] = useState('');
  const [beschreibung, setBeschreibung] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const doppelt = fehlerCode(fehler) === 'dokument_doppelt' ? fehlerDetails(fehler).dateiname : undefined;

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!datei) return;
    setSendet(true);
    setFehler(null);
    try {
      await dokumentHochladen({ datei, firma_id: firma.id, kategorie: kategorie || null, beschreibung: beschreibung.trim() || null });
      setDatei(null);
      setBeschreibung('');
      setKategorie('');
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Paper withBorder p="sm" radius="md">
      <form onSubmit={(e) => void absenden(e)} noValidate>
        <Stack gap="sm">
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <FileInput
              label={t('dokumente.datei')}
              value={datei}
              onChange={(d) => {
                setDatei(d);
                setFehler(null);
              }}
              clearable
              leftSection={<IconUpload size={16} />}
            />
            <NativeSelect
              label={t('dokumente.kategorie')}
              data={[{ value: '', label: t('allgemein.keineAngabe') }, ...auswahl.optionen('dokumentkategorie')]}
              value={kategorie}
              onChange={(e) => setKategorie(e.currentTarget.value)}
            />
            <TextInput label={t('dokumente.beschreibung')} value={beschreibung} onChange={(e) => setBeschreibung(e.currentTarget.value)} />
          </SimpleGrid>
          <Fehlerhinweis fehler={fehler}>
            {typeof doppelt === 'string' && <Text size="sm">{t('dokumente.schonAbgelegtAls', { dateiname: doppelt })}</Text>}
          </Fehlerhinweis>
          <Group justify="flex-end">
            <Button type="submit" disabled={!datei} loading={sendet} leftSection={<IconUpload size={18} />}>
              {t('dokumente.hochladen')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}

export function DokumenteAbschnitt({ firma }: { firma: FirmaAusgabe }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [seite, setSeite] = useState(1);
  const liste = useAnfrage(`dokumente|${firma.id}|${seite}`, (signal) =>
    dokumenteLaden(firma.id, { seite, pro_seite: PRO_SEITE }, signal),
  );
  const dokumente = liste.daten?.eintraege ?? [];

  return (
    <Stack gap="md">
      {hatEinesDerRechte(['firma.bearbeiten']) && (
        <Hochladen
          firma={firma}
          fertig={() => {
            if (seite === 1) liste.neuLaden();
            else setSeite(1);
          }}
        />
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && dokumente.length === 0 && <Text c="dimmed">{t('dokumente.leer')}</Text>}
      <Stack gap="xs">
        {dokumente.map((d) => {
          const adresse = apiAdresse(dokumentDateiPfad(d.id));
          const info = [groesseAnzeigen(d.groesse_bytes, i18n.language), zeitpunktAnzeigen(d.hochgeladen_am, i18n.language), d.hochgeladen_von?.kuerzel]
            .filter(Boolean)
            .join(' · ');
          return (
            <Card key={d.id} withBorder padding="sm" radius="md" data-testid="dokument">
              <Group justify="space-between" wrap="wrap" gap="xs">
                <Stack gap={2} style={{ minWidth: 0, flex: 1 }}>
                  <Anchor href={adresse} download={d.dateiname} fw={600} style={{ wordBreak: 'break-all' }}>
                    {d.dateiname}
                  </Anchor>
                  <Group gap="xs" wrap="wrap">
                    {d.kategorie && (
                      <Badge size="sm" variant="light">
                        {d.kategorie.bezeichnung}
                      </Badge>
                    )}
                    <Text size="xs" c="dimmed">
                      {info}
                    </Text>
                  </Group>
                  {d.beschreibung && <Text size="sm">{d.beschreibung}</Text>}
                </Stack>
                <Button
                  component="a"
                  href={adresse}
                  download={d.dateiname}
                  variant="light"
                  size="sm"
                  leftSection={<IconDownload size={16} />}
                  aria-label={t('dokumente.herunterladenDatei', { dateiname: d.dateiname })}
                >
                  {t('dokumente.herunterladen')}
                </Button>
              </Group>
            </Card>
          );
        })}
      </Stack>
      {liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
    </Stack>
  );
}

// [K-13] Dokumentenablage je Firma, [P-13] je Projekt, [P-18] je Reklamation: hochladen (multipart), Liste, herunterladen.
// [T-01] Am Handy „Foto aufnehmen“ direkt mit der Kamera (accept image/*, capture).
// Fehler 413 (zu groß) und 409 (gleiche Datei schon abgelegt) verständlich auf Deutsch.
import { Anchor, Badge, Button, Card, FileButton, FileInput, Group, Loader, Paper, SimpleGrid, Stack, Text, TextInput } from '@mantine/core';
import { IconCamera, IconDownload, IconUpload } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { dokumentDateiPfad, dokumenteLaden, dokumentHochladen } from '../../api/crm';
import { bestellungDokumenteLaden, projektDokumenteLaden, reklamationDokumenteLaden } from '../../api/projektarbeit';
import { apiAdresse } from '../../api/client';
import type { FirmaAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { ListenSelect } from '../../komponenten/ListenSelect';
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

/**
 * Bezug der Ablage: Firma (K-13), nur Projekt (P-13) oder Reklamation (P-18). Eine Reklamation wird zusätzlich mit
 * ihrem Projekt (Recht projekt.bearbeiten) oder, ohne Projekt, mit ihrer Firma (firma.bearbeiten) hochgeladen.
 */
export type DokumentBezug =
  | { firma_id: number }
  | { projekt_id: number }
  | { reklamation_id: number; projekt_id: number | null; firma_id: number }
  /** [B-01] Dokumente zur Bestellung (dokument.bestellung_id), Recht bestellung.bearbeiten */
  | { bestellung_id: number };

/** Felder für POST /dokumente je Bezug. */
function hochladeBezug(bezug: DokumentBezug): { firma_id?: number; projekt_id?: number; reklamation_id?: number; bestellung_id?: number } {
  if ('bestellung_id' in bezug) {
    return { bestellung_id: bezug.bestellung_id };
  }
  if ('reklamation_id' in bezug) {
    return bezug.projekt_id
      ? { reklamation_id: bezug.reklamation_id, projekt_id: bezug.projekt_id }
      : { reklamation_id: bezug.reklamation_id, firma_id: bezug.firma_id };
  }
  return bezug;
}

/** Recht zum Hochladen laut Vertrag: mit Firma firma.bearbeiten, sonst projekt.bearbeiten. */
export function dokumentRecht(bezug: DokumentBezug): string {
  if ('bestellung_id' in bezug) return 'bestellung.bearbeiten';
  return 'firma_id' in hochladeBezug(bezug) ? 'firma.bearbeiten' : 'projekt.bearbeiten';
}

function Hochladen({ bezug, fertig }: { bezug: DokumentBezug; fertig: () => void }) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const [datei, setDatei] = useState<File | null>(null);
  const [kategorie, setKategorie] = useState('');
  const [beschreibung, setBeschreibung] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  // „Foto aufnehmen“ wählt die Kategorie auch vor dem Laden der Liste; gibt es sie dann nicht, bleibt sie leer.
  const kategorieGueltig =
    auswahl.erstLaden || auswahl.optionen('dokumentkategorie').some((o) => o.value === kategorie) ? kategorie : '';
  const kategorieOffen = auswahl.erstLaden && kategorie !== '';
  const doppelt = fehlerCode(fehler) === 'dokument_doppelt' ? fehlerDetails(fehler).dateiname : undefined;

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!datei) return;
    setSendet(true);
    setFehler(null);
    try {
      await dokumentHochladen({ datei, ...hochladeBezug(bezug), kategorie: kategorieGueltig || null, beschreibung: beschreibung.trim() || null });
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
            <ListenSelect
              laedt={auswahl.erstLaden}
              label={t('dokumente.kategorie')}
              data={[{ value: '', label: t('allgemein.keineAngabe') }, ...auswahl.optionen('dokumentkategorie')]}
              value={kategorieGueltig}
              onChange={(e) => setKategorie(e.currentTarget.value)}
            />
            <TextInput label={t('dokumente.beschreibung')} value={beschreibung} onChange={(e) => setBeschreibung(e.currentTarget.value)} />
          </SimpleGrid>
          <FileButton
            accept="image/*"
            capture="environment"
            onChange={(d) => {
              setDatei(d);
              setFehler(null);
              if (d) setKategorie('foto');
            }}
          >
            {(props) => (
              <Button {...props} variant="light" leftSection={<IconCamera size={18} />} w="fit-content">
                {t('dokumente.fotoAufnehmen')}
              </Button>
            )}
          </FileButton>
          <Fehlerhinweis fehler={fehler}>
            {typeof doppelt === 'string' && <Text size="sm">{t('dokumente.schonAbgelegtAls', { dateiname: doppelt })}</Text>}
          </Fehlerhinweis>
          <Group justify="flex-end">
            <Button type="submit" disabled={!datei || kategorieOffen} loading={sendet} leftSection={<IconUpload size={18} />}>
              {t('dokumente.hochladen')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}

export function DokumenteAbschnitt({ firma }: { firma: FirmaAusgabe }) {
  return <DokumentAblage bezug={{ firma_id: firma.id }} recht="firma.bearbeiten" />;
}

/** [K-13] [P-13] Ablage mit Upload (nur mit `recht`), Liste und Download. */
export function DokumentAblage({ bezug, recht, geaendert }: { bezug: DokumentBezug; recht: string; geaendert?: () => void }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [seite, setSeite] = useState(1);
  const schluessel = 'bestellung_id' in bezug ? `b${bezug.bestellung_id}` : 'reklamation_id' in bezug ? `r${bezug.reklamation_id}` : 'firma_id' in bezug ? `f${bezug.firma_id}` : `p${bezug.projekt_id}`;
  const liste = useAnfrage(`dokumente|${schluessel}|${seite}`, (signal) =>
    'bestellung_id' in bezug
      ? bestellungDokumenteLaden(bezug.bestellung_id, { seite, pro_seite: PRO_SEITE }, signal)
      : 'reklamation_id' in bezug
      ? reklamationDokumenteLaden(bezug.reklamation_id, { seite, pro_seite: PRO_SEITE }, signal)
      : 'firma_id' in bezug
        ? dokumenteLaden(bezug.firma_id, { seite, pro_seite: PRO_SEITE }, signal)
        : projektDokumenteLaden(bezug.projekt_id, { seite, pro_seite: PRO_SEITE }, signal),
  );
  const dokumente = liste.daten?.eintraege ?? [];

  return (
    <Stack gap="md">
      {hatEinesDerRechte([recht]) && (
        <Hochladen
          bezug={bezug}
          fertig={() => {
            if (seite === 1) liste.neuLaden();
            else setSeite(1);
            geaendert?.();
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

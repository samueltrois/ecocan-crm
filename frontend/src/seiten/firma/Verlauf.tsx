// [K-10] Kontaktverlauf je Firma (neueste zuerst) mit manuellen Notizen (POST /verlauf).
// [K-07] Einträge früherer Ansprechpartner bleiben hier sichtbar.
// [K-15] „Zusammenfassen“ (POST /verlauf/{id}/zusammenfassen) zeigt die KI-Zusammenfassung; sensible Angaben
//        entfernt der Server, angezeigt wird nur die Kategorie. [K-14] Mails im Verlauf öffnen den Mailtext.
// [K-17] Telefonnotizen sind mit dem Anruf verknüpft.
// [K-14] [A-08] Quelle je Eintrag (§12.16): Einträge, die nicht von Hand erfasst sind, tragen ein Kennzeichen.
//        `system` (z. B. Nachfass-Mail aus dem Worker-Job) zeigt „automatisch“ mit eigenem Symbol und
//        „im Namen von {Kürzel}“ statt „erfasst von“, damit sie nicht wie eine manuelle Notiz (K-10) aussieht.
import { Alert, Badge, Button, Card, Group, Loader, NativeSelect, Paper, SimpleGrid, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { IconMail, IconPhoneCall, IconRobot, IconSparkles } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { ansprechpartnerLaden, verlaufAnlegen, verlaufLaden } from '../../api/crm';
import { verlaufZusammenfassen } from '../../api/prio2';
import type { EntferntHinweis, FirmaAusgabe, VerlaufAusgabe } from '../../api/typen';
import { EmailDialog } from '../../komponenten/EmailAnzeige';
import { Entfernt } from '../../sprachnotiz/SprachnotizDialog';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

const PRO_SEITE = 20;

/** [K-14] [A-08] Bekannte Werte von verlaufseintrag.quelle (CHECK in Migration 0005/0006) mit Text in de.json. */
const QUELLEN: Readonly<Record<string, string>> = {
  manuell: 'verlauf.quelle.manuell',
  import: 'verlauf.quelle.import',
  outlook: 'verlauf.quelle.outlook',
  telefonanlage: 'verlauf.quelle.telefonanlage',
  website: 'verlauf.quelle.website',
  sprachnotiz: 'verlauf.quelle.sprachnotiz',
  mcp: 'verlauf.quelle.mcp',
  kunde: 'verlauf.quelle.kunde',
  system: 'verlauf.quelle.system',
};

function NeueNotiz({ firma, fertig }: { firma: FirmaAusgabe; fertig: () => void }) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const personen = useAnfrage(`ansprechpartner|${firma.id}`, (signal) => ansprechpartnerLaden(firma.id, signal));
  const [art, setArt] = useState('notiz');
  const [personId, setPersonId] = useState('');
  const [betreff, setBetreff] = useState('');
  const [text, setText] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [leerHinweis, setLeerHinweis] = useState(false);
  const [sendet, setSendet] = useState(false);

  // Händisch wählbare Arten: ohne „import“ (nur Datenübernahme).
  const arten = auswahl.optionen('verlaufsart').filter((o) => o.value !== 'import');

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!text.trim() && !betreff.trim()) {
      setLeerHinweis(true);
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      await verlaufAnlegen({
        firma_id: firma.id,
        person_id: personId ? Number(personId) : null,
        art,
        betreff: betreff.trim() || null,
        text: text.trim() || null,
      });
      setBetreff('');
      setText('');
      setPersonId('');
      setLeerHinweis(false);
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
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <NativeSelect
              label={t('verlauf.art')}
              data={arten.length > 0 ? arten : [{ value: 'notiz', label: t('verlauf.notiz') }]}
              value={art}
              onChange={(e) => setArt(e.currentTarget.value)}
            />
            <NativeSelect
              label={t('verlauf.person')}
              data={[
                { value: '', label: t('allgemein.keineAngabe') },
                ...(personen.daten ?? [])
                  .filter((p) => p.aktuell)
                  .map((p) => ({ value: String(p.person.id), label: p.person.name })),
              ]}
              value={personId}
              onChange={(e) => setPersonId(e.currentTarget.value)}
            />
          </SimpleGrid>
          <TextInput label={t('verlauf.betreff')} value={betreff} onChange={(e) => setBetreff(e.currentTarget.value)} />
          <Textarea
            label={t('verlauf.text')}
            autosize
            minRows={3}
            value={text}
            onChange={(e) => {
              setText(e.currentTarget.value);
              setLeerHinweis(false);
            }}
            error={leerHinweis ? t('fehler.api.inhalt_fehlt') : undefined}
          />
          <Fehlerhinweis fehler={fehler} />
          <Group justify="flex-end">
            <Button type="submit" loading={sendet}>
              {t('verlauf.speichern')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}

export function VerlaufEintrag({
  v,
  darfZusammenfassen,
  mailOeffnen,
}: {
  v: VerlaufAusgabe;
  darfZusammenfassen: boolean;
  mailOeffnen: (id: number) => void;
}) {
  const { t, i18n } = useTranslation();
  const [eintrag, setEintrag] = useState(v);
  const [entfernt, setEntfernt] = useState<EntferntHinweis[]>([]);
  const [fehler, setFehler] = useState<unknown>(null);
  const [laeuft, setLaeuft] = useState(false);

  async function zusammenfassen() {
    setLaeuft(true);
    setFehler(null);
    try {
      const neu = await verlaufZusammenfassen(eintrag.id);
      setEintrag(neu);
      setEntfernt(neu.entfernt ?? []);
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(false);
    }
  }

  const automatisch = eintrag.quelle === 'system';
  // Manuelle Einträge (K-10) ohne Kennzeichen; unbekannte Quellen ebenfalls ohne (kein fest eingebauter Text, T-04).
  const quelleSchluessel = eintrag.quelle !== 'manuell' ? QUELLEN[eintrag.quelle] : undefined;
  const quelleText = quelleSchluessel ? t(quelleSchluessel) : null;

  return (
    <Card withBorder padding="sm" radius="md" data-testid="verlauf-eintrag" data-verlauf-id={eintrag.id} data-quelle={eintrag.quelle}>
      <Stack gap={4}>
        <Group gap="xs" wrap="wrap">
          <Badge variant="light" size="sm">
            {eintrag.art.bezeichnung}
          </Badge>
          <Text size="sm" c="dimmed">
            {zeitpunktAnzeigen(eintrag.zeitpunkt, i18n.language)}
          </Text>
          {automatisch && (
            <Badge variant="outline" color="grape" size="sm" leftSection={<IconRobot size={12} />} data-testid="verlauf-quelle" data-quelle="system">
              {t('verlauf.quelle.system')}
            </Badge>
          )}
          {!automatisch && quelleText && (
            <Badge variant="outline" color="gray" size="sm" data-testid="verlauf-quelle" data-quelle={eintrag.quelle}>
              {quelleText}
            </Badge>
          )}
          {eintrag.erfasst_von && (
            <Text size="sm" c="dimmed">
              {t(automatisch ? 'verlauf.imNamenVon' : 'verlauf.von', { kuerzel: eintrag.erfasst_von.kuerzel })}
            </Text>
          )}
          {eintrag.person && <Text size="sm">{t('verlauf.mit', { name: eintrag.person.name })}</Text>}
          {eintrag.anruf_id != null && (
            <Badge variant="outline" color="gray" size="sm" leftSection={<IconPhoneCall size={12} />} data-testid="verlauf-anruf">
              {t('verlauf.telefonnotiz')}
            </Badge>
          )}
        </Group>
        {eintrag.betreff && <Text fw={600}>{eintrag.betreff}</Text>}
        {eintrag.text && (
          <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
            {eintrag.text}
          </Text>
        )}
        {eintrag.ki_zusammenfassung && (
          <Alert
            color="violet"
            variant="light"
            icon={<IconSparkles size={16} />}
            title={t('verlauf.kiZusammenfassung')}
            data-testid="ki-zusammenfassung"
            p="xs"
          >
            <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
              {eintrag.ki_zusammenfassung}
            </Text>
          </Alert>
        )}
        <Entfernt entfernt={entfernt} testId="verlauf-entfernt" />
        <Fehlerhinweis fehler={fehler} />
        {(eintrag.email_nachricht_id != null || darfZusammenfassen) && (
          <Group gap="xs" wrap="wrap">
            {eintrag.email_nachricht_id != null && (
              <Button
                size="xs"
                variant="default"
                leftSection={<IconMail size={14} />}
                onClick={() => mailOeffnen(eintrag.email_nachricht_id as number)}
              >
                {t('emails.anzeigen')}
              </Button>
            )}
            {darfZusammenfassen && (
              <Button size="xs" variant="light" leftSection={<IconSparkles size={14} />} onClick={() => void zusammenfassen()} loading={laeuft}>
                {eintrag.ki_zusammenfassung ? t('verlauf.neuZusammenfassen') : t('verlauf.zusammenfassen')}
              </Button>
            )}
          </Group>
        )}
      </Stack>
    </Card>
  );
}

export function VerlaufAbschnitt({ firma }: { firma: FirmaAusgabe }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [seite, setSeite] = useState(1);
  const [mail, setMail] = useState<number | null>(null);
  const liste = useAnfrage(`verlauf|${firma.id}|${seite}`, (signal) =>
    verlaufLaden(firma.id, { seite, pro_seite: PRO_SEITE }, signal),
  );
  const eintraege = liste.daten?.eintraege ?? [];
  const darfBearbeiten = hatEinesDerRechte(['firma.bearbeiten']);

  return (
    <Stack gap="md">
      {darfBearbeiten && (
        <NeueNotiz
          firma={firma}
          fertig={() => {
            if (seite === 1) liste.neuLaden();
            else setSeite(1);
          }}
        />
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('verlauf.leer')}</Text>}
      <Stack gap="xs" data-testid="verlauf-liste">
        {eintraege.map((v) => (
          <VerlaufEintrag key={`${v.id}|${v.geaendert_am ?? ''}`} v={v} darfZusammenfassen={darfBearbeiten} mailOeffnen={setMail} />
        ))}
      </Stack>
      {liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
      <EmailDialog id={mail} schliessen={() => setMail(null)} />
    </Stack>
  );
}

// [K-19] Mailings und Serien-E-Mails an Zielgruppen: Liste mit Status, anlegen/ändern, Empfänger-Vorschau
// (ausgeschlossen ohne Einwilligung bzw. nach Widerspruch), fertige Beispiel-Mail, Senden mit Bestätigung,
// Abbrechen. Textvorlagen anlegen. Recht mailing.versenden (Ansicht).
import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Drawer,
  Group,
  Loader,
  Modal,
  NativeSelect,
  Paper,
  SimpleGrid,
  Stack,
  Table,
  Tabs,
  Text,
  Textarea,
  TextInput,
} from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconMailPlus, IconSend } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useSearchParams } from 'react-router';
import {
  mailingAbbrechen,
  mailingLaden,
  mailingSenden,
  mailingsLaden,
  mailingVorschau,
  textvorlageAnlegen,
  textvorlagenLaden,
} from '../../api/prio2';
import type { MailingAusgabe, MailingStatus, MailingVorschau, Textvorlage } from '../../api/typen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { MailingFormular } from './MailingFormular';

const PRO_SEITE = 20;

const STATUS_SCHLUESSEL: Readonly<Record<MailingStatus, string>> = {
  entwurf: 'mailings.status.entwurf',
  geplant: 'mailings.status.geplant',
  versendet: 'mailings.status.versendet',
  abgebrochen: 'mailings.status.abgebrochen',
};
const STATUS_FARBE: Readonly<Record<MailingStatus, string>> = { entwurf: 'gray', geplant: 'blue', versendet: 'green', abgebrochen: 'red' };
const EMPFAENGER_SCHLUESSEL: Readonly<Record<string, string>> = {
  offen: 'mailings.empfaenger.offen',
  gesendet: 'mailings.empfaenger.gesendet',
  fehler: 'mailings.empfaenger.fehler',
  ausgeschlossen: 'mailings.empfaenger.ausgeschlossen',
};
const GRUND_SCHLUESSEL: Readonly<Record<string, string>> = {
  kein_einverstaendnis: 'mailings.grund.kein_einverstaendnis',
  widerspruch: 'mailings.grund.widerspruch',
};
const VORLAGE_ART_SCHLUESSEL: Readonly<Record<string, string>> = {
  email: 'mailings.vorlagen.art.email',
  textbaustein: 'mailings.vorlagen.art.textbaustein',
  nachfass: 'mailings.vorlagen.art.nachfass',
};

const offen = (m: MailingAusgabe) => m.status === 'entwurf' || m.status === 'geplant';

function StatusBadge({ status }: { status: MailingStatus }) {
  const { t } = useTranslation();
  return (
    <Badge color={STATUS_FARBE[status] ?? 'gray'} variant="light">
      {t(STATUS_SCHLUESSEL[status] ?? 'mailings.status.entwurf')}
    </Badge>
  );
}

function Zaehler({ m }: { m: MailingAusgabe }) {
  const { t } = useTranslation();
  return (
    <Text size="sm" data-testid="mailing-zaehler">
      {t('mailings.zaehler', {
        gesendet: m.zaehler.gesendet,
        offen: m.zaehler.offen,
        fehler: m.zaehler.fehler,
        ausgeschlossen: m.zaehler.ausgeschlossen,
      })}
    </Text>
  );
}

function Vorschau({ v }: { v: MailingVorschau }) {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  return (
    <Stack gap="sm" data-testid="mailing-vorschau">
      <Text fw={600}>
        {t('mailings.vorschau.zahlen', { empfaenger: v.anzahl_empfaenger, ausgeschlossen: v.anzahl_ausgeschlossen, gesamt: v.gesamt })}
      </Text>
      {v.beispiel && (
        <Paper withBorder p="sm" radius="md" data-testid="mailing-beispiel">
          <Text size="xs" c="dimmed">
            {t('mailings.vorschau.beispiel', { an: v.beispiel.an })}
          </Text>
          <Text fw={600}>{v.beispiel.betreff}</Text>
          <Text size="sm" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
            {v.beispiel.text}
          </Text>
        </Paper>
      )}
      {istHandy ? (
        <Stack gap={4}>
          {v.empfaenger.map((e) => (
            <Card key={e.person.id} withBorder padding="xs" data-testid="mailing-empfaenger" data-status={e.status}>
              <Text size="sm" fw={600}>
                {e.person.name} · {e.firma.name}
              </Text>
              <Text size="xs" style={{ wordBreak: 'break-all' }}>
                {e.email}
              </Text>
              <Text size="xs" c={e.status === 'ausgeschlossen' ? 'red.7' : 'dimmed'}>
                {t(EMPFAENGER_SCHLUESSEL[e.status] ?? 'mailings.empfaenger.offen')}
                {e.grund ? ` – ${t(GRUND_SCHLUESSEL[e.grund] ?? 'mailings.grund.kein_einverstaendnis')}` : ''}
              </Text>
            </Card>
          ))}
        </Stack>
      ) : (
        <Table.ScrollContainer minWidth={600}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('mailings.vorschau.person')}</Table.Th>
                <Table.Th>{t('mailings.vorschau.firma')}</Table.Th>
                <Table.Th>{t('mailings.vorschau.email')}</Table.Th>
                <Table.Th>{t('mailings.vorschau.status')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {v.empfaenger.map((e) => (
                <Table.Tr key={e.person.id} data-testid="mailing-empfaenger" data-status={e.status}>
                  <Table.Td>
                    <Anchor component={Link} to={`/personen/${e.person.id}`}>
                      {e.person.name}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>{e.firma.name}</Table.Td>
                  <Table.Td>{e.email}</Table.Td>
                  <Table.Td>
                    <Text size="sm" c={e.status === 'ausgeschlossen' ? 'red.7' : undefined}>
                      {t(EMPFAENGER_SCHLUESSEL[e.status] ?? 'mailings.empfaenger.offen')}
                      {e.grund ? ` – ${t(GRUND_SCHLUESSEL[e.grund] ?? 'mailings.grund.kein_einverstaendnis')}` : ''}
                    </Text>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
    </Stack>
  );
}

function MailingDetail({ id, geaendert }: { id: string; geaendert: () => void }) {
  const { t, i18n } = useTranslation();
  const mailing = useAnfrage(`mailing|${id}`, (signal) => mailingLaden(id, signal));
  const [bearbeiten, setBearbeiten] = useState(false);
  const [vorschau, setVorschau] = useState<MailingVorschau | null>(null);
  const [bestaetigen, setBestaetigen] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [laeuft, setLaeuft] = useState<'vorschau' | 'senden' | 'abbrechen' | null>(null);
  const [aktuell, setAktuell] = useState<MailingAusgabe | null>(null);
  const geladen = mailing.daten && String(mailing.daten.id) === id ? mailing.daten : null;
  const m = aktuell && String(aktuell.id) === id ? aktuell : geladen;

  if (!m) {
    return (
      <Stack>
        <Fehlerhinweis fehler={mailing.fehler} />
        {mailing.laden && <Loader aria-label={t('allgemein.laden')} />}
      </Stack>
    );
  }
  const mm = m;

  async function aktion(art: 'vorschau' | 'senden' | 'abbrechen') {
    setLaeuft(art);
    setFehler(null);
    try {
      if (art === 'vorschau') setVorschau(await mailingVorschau(mm.id));
      if (art === 'senden') {
        setBestaetigen(false);
        setAktuell(await mailingSenden(mm.id));
        setVorschau(null);
        geaendert();
      }
      if (art === 'abbrechen') {
        setAktuell(await mailingAbbrechen(mm.id));
        geaendert();
      }
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(null);
    }
  }

  if (bearbeiten) {
    return (
      <MailingFormular
        mailing={mm}
        abbrechen={() => setBearbeiten(false)}
        gespeichert={(neu) => {
          setAktuell(neu);
          setBearbeiten(false);
          setVorschau(null);
          geaendert();
        }}
      />
    );
  }

  return (
    <Stack gap="sm" data-testid="mailing-detail">
      <Group gap="xs" wrap="wrap">
        <StatusBadge status={mm.status} />
        {mm.geplant_fuer && mm.status === 'geplant' && (
          <Text size="sm">{t('mailings.geplantAm', { zeitpunkt: zeitpunktAnzeigen(mm.geplant_fuer, i18n.language) })}</Text>
        )}
        {mm.versendet_am && <Text size="sm">{t('mailings.versendetAm', { zeitpunkt: zeitpunktAnzeigen(mm.versendet_am, i18n.language) })}</Text>}
      </Group>
      <Zaehler m={mm} />
      <Paper withBorder p="sm" radius="md">
        <Text fw={600}>{mm.betreff}</Text>
        <Text size="sm" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
          {mm.inhalt}
        </Text>
      </Paper>
      <Fehlerhinweis fehler={fehler} />
      {mm.status === 'versendet' && (
        <Alert color="green" variant="light" role="status">
          {t('mailings.versendet')}
        </Alert>
      )}
      <Group gap="xs" wrap="wrap">
        <Button variant="light" onClick={() => void aktion('vorschau')} loading={laeuft === 'vorschau'}>
          {t('mailings.vorschauLaden')}
        </Button>
        {offen(mm) && (
          <>
            <Button variant="default" onClick={() => setBearbeiten(true)}>
              {t('allgemein.bearbeiten')}
            </Button>
            <Button leftSection={<IconSend size={16} />} onClick={() => setBestaetigen(true)} loading={laeuft === 'senden'}>
              {t('mailings.senden')}
            </Button>
            <Button variant="subtle" color="red" onClick={() => void aktion('abbrechen')} loading={laeuft === 'abbrechen'}>
              {t('mailings.abbrechen')}
            </Button>
          </>
        )}
      </Group>
      {vorschau && <Vorschau v={vorschau} />}
      <Modal opened={bestaetigen} onClose={() => setBestaetigen(false)} title={t('mailings.sendenTitel')} centered>
        <Stack gap="sm">
          <Text>{t('mailings.sendenFrage', { name: mm.name })}</Text>
          {vorschau && (
            <Text size="sm">
              {t('mailings.vorschau.zahlen', {
                empfaenger: vorschau.anzahl_empfaenger,
                ausgeschlossen: vorschau.anzahl_ausgeschlossen,
                gesamt: vorschau.gesamt,
              })}
            </Text>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setBestaetigen(false)}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button onClick={() => void aktion('senden')} loading={laeuft === 'senden'}>
              {t('mailings.jetztSenden')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  );
}

function Textvorlagen() {
  const { t } = useTranslation();
  const [art, setArt] = useState('email');
  const liste = useAnfrage(`textvorlagen-liste|${art}`, (signal) => textvorlagenLaden(art || undefined, signal));
  const [neu, setNeu] = useState({ name: '', betreff: '', inhalt: '' });
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function anlegen(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSendet(true);
    setFehler(null);
    try {
      await textvorlageAnlegen({
        art: (art || 'email') as Textvorlage['art'],
        name: neu.name.trim(),
        betreff: neu.betreff.trim() || null,
        inhalt: neu.inhalt,
        sprache: 'de',
      });
      setNeu({ name: '', betreff: '', inhalt: '' });
      liste.neuLaden();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Stack gap="md">
      <NativeSelect
        label={t('mailings.vorlagen.artFilter')}
        data={Object.entries(VORLAGE_ART_SCHLUESSEL).map(([value, s]) => ({ value, label: t(s) }))}
        value={art}
        onChange={(e) => setArt(e.currentTarget.value)}
        maw={280}
      />
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.daten && liste.daten.length === 0 && <Text c="dimmed">{t('mailings.vorlagen.leer')}</Text>}
      <Stack gap="xs">
        {(liste.daten ?? []).map((v) => (
          <Card key={v.id} withBorder padding="sm" radius="md" data-testid="textvorlage">
            <Group gap="xs">
              <Text fw={600}>{v.name}</Text>
              {!v.aktiv && <Badge color="gray">{t('mailings.vorlagen.inaktiv')}</Badge>}
            </Group>
            {v.betreff && <Text size="sm">{v.betreff}</Text>}
            <Text size="sm" c="dimmed" lineClamp={3} style={{ whiteSpace: 'pre-wrap' }}>
              {v.inhalt}
            </Text>
          </Card>
        ))}
      </Stack>
      <Paper withBorder p="sm" radius="md">
        <form onSubmit={(e) => void anlegen(e)} noValidate>
          <Stack gap="xs">
            <Text fw={600}>{t('mailings.vorlagen.neu')}</Text>
            <SimpleGrid cols={{ base: 1, sm: 2 }}>
              <TextInput label={t('mailings.vorlagen.name')} value={neu.name} onChange={(e) => setNeu({ ...neu, name: e.currentTarget.value })} />
              <TextInput label={t('mailings.felder.betreff')} value={neu.betreff} onChange={(e) => setNeu({ ...neu, betreff: e.currentTarget.value })} />
            </SimpleGrid>
            <Textarea
              label={t('mailings.felder.inhalt')}
              autosize
              minRows={4}
              value={neu.inhalt}
              onChange={(e) => setNeu({ ...neu, inhalt: e.currentTarget.value })}
              description={t('mailings.platzhalterHinweis', { beispiel: '{{briefanrede}}' })}
            />
            <Fehlerhinweis fehler={fehler} />
            <Group justify="flex-end">
              <Button type="submit" loading={sendet} disabled={!neu.name.trim() || !neu.inhalt.trim()}>
                {t('mailings.vorlagen.anlegen')}
              </Button>
            </Group>
          </Stack>
        </form>
      </Paper>
    </Stack>
  );
}

export function Mailings() {
  const { t, i18n } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [suchParameter, setSuchParameter] = useSearchParams();
  const status = suchParameter.get('status') ?? '';
  const seite = Number(suchParameter.get('seite') ?? '1') || 1;
  const detailId = suchParameter.get('mailing');
  const neuOffen = suchParameter.get('neu') === '1';
  const reiter = suchParameter.get('reiter') === 'vorlagen' ? 'vorlagen' : 'mailings';
  const liste = useAnfrage(`mailings|${status}|${seite}`, (signal) =>
    mailingsLaden({ status: status || undefined, seite, pro_seite: PRO_SEITE }, signal),
  );
  const eintraege = liste.daten?.eintraege ?? [];

  function setzen(werte: Record<string, string | null>) {
    const neu = new URLSearchParams(suchParameter);
    for (const [k, v] of Object.entries(werte)) {
      if (v === null || v === '') neu.delete(k);
      else neu.set(k, v);
    }
    setSuchParameter(neu, { replace: true });
  }

  return (
    <Stack gap="md" data-ansicht="mailings">
      <Seitenkopf
        titel={t('ansichten.mailings.titel')}
        aktionen={
          <Button leftSection={<IconMailPlus size={18} />} onClick={() => setzen({ neu: '1', mailing: null })}>
            {t('mailings.neu')}
          </Button>
        }
      />
      <Tabs value={reiter} onChange={(v) => setzen({ reiter: v === 'vorlagen' ? 'vorlagen' : null })} keepMounted={false}>
        <Tabs.List>
          <Tabs.Tab value="mailings">{t('mailings.reiter.mailings')}</Tabs.Tab>
          <Tabs.Tab value="vorlagen">{t('mailings.reiter.vorlagen')}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="mailings" pt="md">
          <Stack gap="md">
            <NativeSelect
              label={t('mailings.statusFilter')}
              data={[
                { value: '', label: t('allgemein.alle') },
                ...(Object.keys(STATUS_SCHLUESSEL) as MailingStatus[]).map((s) => ({ value: s, label: t(STATUS_SCHLUESSEL[s]) })),
              ]}
              value={status}
              onChange={(e) => setzen({ status: e.currentTarget.value, seite: null })}
              maw={280}
            />
            <Fehlerhinweis fehler={liste.fehler} />
            {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
            {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('mailings.leer')}</Text>}
            <Stack gap="xs">
              {eintraege.map((m) => (
                <Card
                  key={m.id}
                  withBorder
                  padding="sm"
                  radius="md"
                  component="button"
                  type="button"
                  onClick={() => setzen({ mailing: String(m.id), neu: null })}
                  style={{ textAlign: 'left', cursor: 'pointer' }}
                  data-testid="mailing"
                  aria-label={t('mailings.oeffnen', { name: m.name })}
                >
                  <Stack gap={2}>
                    <Group justify="space-between" wrap="nowrap">
                      <Text fw={600}>{m.name}</Text>
                      <StatusBadge status={m.status} />
                    </Group>
                    <Text size="sm" c="dimmed">
                      {m.betreff}
                    </Text>
                    <Text size="xs" c="dimmed">
                      {m.erstellt_von ? `${m.erstellt_von.kuerzel} · ` : ''}
                      {zeitpunktAnzeigen(m.erstellt_am, i18n.language)}
                    </Text>
                    <Zaehler m={m} />
                  </Stack>
                </Card>
              ))}
            </Stack>
            {liste.daten && (
              <Seitenblaettern
                gesamt={liste.daten.gesamt}
                seite={seite}
                proSeite={PRO_SEITE}
                aendern={(s) => setzen({ seite: s === 1 ? null : String(s) })}
              />
            )}
          </Stack>
        </Tabs.Panel>
        <Tabs.Panel value="vorlagen" pt="md">
          <Textvorlagen />
        </Tabs.Panel>
      </Tabs>
      <Drawer
        opened={detailId !== null || neuOffen}
        onClose={() => setzen({ mailing: null, neu: null })}
        position={istHandy ? 'bottom' : 'right'}
        size={istHandy ? '95%' : 'xl'}
        title={neuOffen ? t('mailings.neu') : t('mailings.detailTitel')}
      >
        {neuOffen && (
          <MailingFormular
            mailing={null}
            abbrechen={() => setzen({ neu: null })}
            gespeichert={(m) => {
              liste.neuLaden();
              setzen({ neu: null, mailing: String(m.id) });
            }}
          />
        )}
        {!neuOffen && detailId !== null && <MailingDetail key={detailId} id={detailId} geaendert={liste.neuLaden} />}
      </Drawer>
    </Stack>
  );
}

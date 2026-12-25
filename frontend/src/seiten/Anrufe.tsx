// [K-17] Anrufliste (GET /anrufe, neueste zuerst), Anrufer erkennen (GET /telefon/erkennen),
// Telefonnotiz nachtragen, Testanruf im Testmodus (POST /telefon/testanruf).
import { Anchor, Badge, Button, Card, Checkbox, Group, Loader, Paper, SegmentedControl, Stack, Text, TextInput } from '@mantine/core';
import { IconPhoneIncoming, IconPhoneOutgoing, IconSearch } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { anrufeLaden, telefonErkennen, testanruf } from '../api/prio2';
import type { AnrufAusgabe, ErkennenAntwort, TelefonTreffer } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../komponenten/Seitenblaettern';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { useTestmodus } from '../komponenten/Testmodus';
import { useTelefon, useWaehlen } from '../telefon/kontext';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { useAnfrage } from '../werkzeuge/useAnfrage';

const PRO_SEITE = 20;

const HERKUNFT_SCHLUESSEL: Readonly<Record<string, string>> = {
  ereignis: 'anrufe.herkunft.ereignis',
  waehlen: 'anrufe.herkunft.waehlen',
  testanruf: 'anrufe.herkunft.testanruf',
};

const TREFFER_SCHLUESSEL: Readonly<Record<string, string>> = {
  person: 'anrufe.treffer.person',
  firma: 'anrufe.treffer.firma',
  zentrale: 'anrufe.treffer.zentrale',
};

function TrefferZeile({ tr }: { tr: TelefonTreffer }) {
  const { t } = useTranslation();
  return (
    <Group gap="xs" wrap="wrap" data-testid="erkannt-treffer">
      <Badge variant="light" size="sm">
        {t(TREFFER_SCHLUESSEL[tr.art] ?? 'anrufe.treffer.firma')}
      </Badge>
      {tr.person && (
        <Anchor component={Link} to={`/personen/${tr.person.id}`} size="sm">
          {tr.person.name}
        </Anchor>
      )}
      {tr.firma && (
        <Anchor component={Link} to={`/firmen/${tr.firma.id}`} size="sm">
          {tr.firma.name}
        </Anchor>
      )}
    </Group>
  );
}

function Erkennen() {
  const { t } = useTranslation();
  const [nummer, setNummer] = useState('');
  const [antwort, setAntwort] = useState<ErkennenAntwort | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [laeuft, setLaeuft] = useState(false);

  async function pruefen(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!nummer.trim()) return;
    setLaeuft(true);
    setFehler(null);
    try {
      setAntwort(await telefonErkennen(nummer.trim()));
    } catch (err) {
      setFehler(err);
      setAntwort(null);
    } finally {
      setLaeuft(false);
    }
  }

  return (
    <Paper withBorder p="sm" radius="md" data-testid="anrufer-erkennen">
      <form onSubmit={(e) => void pruefen(e)} noValidate>
        <Stack gap="xs">
          <Group align="flex-end" gap="xs" wrap="nowrap">
            <TextInput
              type="tel"
              label={t('anrufe.erkennen')}
              placeholder={t('anrufe.erkennenBeispiel')}
              value={nummer}
              onChange={(ev) => setNummer(ev.currentTarget.value)}
              style={{ flex: 1 }}
            />
            <Button type="submit" leftSection={<IconSearch size={16} />} loading={laeuft} disabled={!nummer.trim()}>
              {t('anrufe.pruefen')}
            </Button>
          </Group>
          <Fehlerhinweis fehler={fehler} />
          {antwort && (
            <Stack gap={4} data-testid="erkennen-ergebnis">
              <Text size="sm">{t('anrufe.normalisiert', { nummer: antwort.nummer })}</Text>
              {antwort.treffer.length === 0 ? (
                <Text size="sm" c="dimmed">
                  {t('anrufe.nichtErkannt')}
                </Text>
              ) : (
                antwort.treffer.map((tr, i) => <TrefferZeile key={i} tr={tr} />)
              )}
            </Stack>
          )}
        </Stack>
      </form>
    </Paper>
  );
}

function AnrufKarte({ a }: { a: AnrufAusgabe }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const telefon = useTelefon();
  const waehlen = useWaehlen();
  const verpasst = a.richtung === 'eingehend' && a.angenommen === false;
  return (
    <Card withBorder padding="sm" radius="md" data-testid="anruf" data-anruf-id={a.id}>
      <Stack gap={4}>
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Group gap="xs" wrap="nowrap">
            {a.richtung === 'eingehend' ? (
              <IconPhoneIncoming size={18} aria-label={t('anrufe.eingehend')} />
            ) : (
              <IconPhoneOutgoing size={18} aria-label={t('anrufe.ausgehend')} />
            )}
            <Anchor
              href={`tel:${a.rufnummer}`}
              fw={600}
              onClick={(ev) => waehlen(ev, a.rufnummer, { firma_id: a.erkannt_firma?.id, person_id: a.erkannt_person?.id })}
              aria-label={t('anrufe.zurueckrufen', { nummer: a.rufnummer })}
            >
              {a.rufnummer}
            </Anchor>
          </Group>
          <Group gap={4} wrap="nowrap">
            {verpasst && (
              <Badge color="red" variant="light">
                {t('anrufe.verpasst')}
              </Badge>
            )}
            <Badge
              color={a.herkunft === 'testanruf' ? 'yellow' : 'gray'}
              variant="outline"
              size="sm"
              data-testid="anruf-herkunft"
              title={t('anrufe.herkunftTitel')}
            >
              {t(HERKUNFT_SCHLUESSEL[a.herkunft] ?? 'anrufe.herkunft.ereignis')}
            </Badge>
          </Group>
        </Group>
        {(a.erkannt_person || a.erkannt_firma) && (
          <Group gap="xs" wrap="wrap">
            {a.erkannt_person && <Text size="sm">{a.erkannt_person.name}</Text>}
            {a.erkannt_firma && (
              <Anchor component={Link} to={`/firmen/${a.erkannt_firma.id}`} size="sm">
                {a.erkannt_firma.name}
              </Anchor>
            )}
          </Group>
        )}
        <Text size="xs" c="dimmed">
          {zeitpunktAnzeigen(a.beginn, i18n.language)}
          {a.dauer_sekunden !== null ? ` · ${t('anrufe.dauer', { minuten: Math.floor(a.dauer_sekunden / 60), sekunden: String(a.dauer_sekunden % 60).padStart(2, '0') })}` : ''}
          {a.benutzer ? ` · ${a.benutzer.kuerzel}` : ''}
        </Text>
        <Group gap="xs">
          {a.verlauf_ids.length > 0 && (
            <Badge variant="outline" color="green" size="sm">
              {t('anrufe.notizVorhanden')}
            </Badge>
          )}
          {telefon && hatEinesDerRechte(['firma.bearbeiten']) && (
            <Button size="xs" variant="light" onClick={() => telefon.notizErfassen(a)}>
              {t('anrufe.notizErfassen')}
            </Button>
          )}
        </Group>
      </Stack>
    </Card>
  );
}

export function Anrufe() {
  const { t } = useTranslation();
  const telefon = useTelefon();
  // [K-17] Testanrufe gibt es nur mit dem Test-Adapter (sonst 409 nur_im_testmodus); solange der Stand unbekannt ist, kein Block.
  const telefonTest = useTestmodus()('telefon');
  const [richtung, setRichtung] = useState('');
  const [alle, setAlle] = useState(false);
  const [seite, setSeite] = useState(1);
  const [testNummer, setTestNummer] = useState('');
  const [testFehler, setTestFehler] = useState<unknown>(null);
  const liste = useAnfrage(`anrufe|${richtung}|${alle}|${seite}`, (signal) =>
    anrufeLaden({ richtung: richtung || undefined, alle, seite, pro_seite: PRO_SEITE }, signal),
  );
  const eintraege = liste.daten?.eintraege ?? [];

  async function testanrufAusloesen(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setTestFehler(null);
    try {
      const anruf = await testanruf(testNummer.trim());
      liste.neuLaden();
      telefon?.notizErfassen(anruf);
    } catch (err) {
      setTestFehler(err);
    }
  }

  return (
    <Stack gap="md" data-ansicht="anrufe">
      <Seitenkopf titel={t('ansichten.anrufe.titel')} />
      <Erkennen />
      <Group gap="md" wrap="wrap" align="center">
        <SegmentedControl
          value={richtung}
          onChange={(v) => {
            setRichtung(v);
            setSeite(1);
          }}
          data={[
            { value: '', label: t('allgemein.alle') },
            { value: 'eingehend', label: t('anrufe.eingehend') },
            { value: 'ausgehend', label: t('anrufe.ausgehend') },
          ]}
          aria-label={t('anrufe.richtung')}
        />
        <Checkbox
          label={t('anrufe.alleAnrufe')}
          checked={alle}
          onChange={(e) => {
            setAlle(e.currentTarget.checked);
            setSeite(1);
          }}
        />
      </Group>
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('anrufe.leer')}</Text>}
      <Stack gap="xs">
        {eintraege.map((a) => (
          <AnrufKarte key={a.id} a={a} />
        ))}
      </Stack>
      {liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
      {telefonTest && (
        <Paper withBorder p="sm" radius="md" data-testid="testanruf">
          <form onSubmit={(e) => void testanrufAusloesen(e)} noValidate>
            <Stack gap="xs">
              <Text size="sm" c="dimmed">
                {t('anrufe.testanrufHinweis')}
              </Text>
              <Group align="flex-end" gap="xs" wrap="nowrap">
                <TextInput
                  type="tel"
                  label={t('anrufe.testanrufNummer')}
                  value={testNummer}
                  onChange={(ev) => setTestNummer(ev.currentTarget.value)}
                  style={{ flex: 1 }}
                />
                <Button type="submit" variant="default" disabled={!testNummer.trim()}>
                  {t('anrufe.testanruf')}
                </Button>
              </Group>
              <Fehlerhinweis fehler={testFehler} />
            </Stack>
          </form>
        </Paper>
      )}
    </Stack>
  );
}

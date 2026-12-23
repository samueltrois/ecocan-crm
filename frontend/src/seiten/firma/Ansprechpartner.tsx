// [K-05] Beliebig viele Ansprechpartner je Firma, auch ehemalige (ehemalige=true).
// [K-07] Firmenwechsel: dieselbe Person geht zur neuen Firma, der Verlauf bleibt bei der alten.
// [R-03] Eigene Felder: beim Anlegen für Person und Beschäftigung, beim Firmenwechsel für die neue Beschäftigung.
import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Checkbox,
  Group,
  Loader,
  Modal,
  Radio,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { IconArrowsExchange, IconCheck, IconDeviceMobile, IconMail, IconPhone, IconUserPlus } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useWaehlen } from '../../telefon/kontext';
import { Link } from 'react-router';
import { ansprechpartnerLaden, firmenLaden, firmenwechsel, personAnlegen } from '../../api/crm';
import type { AnsprechpartnerAusgabe, FirmaAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { ZusatzfelderEingabe } from '../../komponenten/Zusatzfelder';
import { useZusatzfelderFormular } from '../../werkzeuge/zusatzfelder';
import { datumAnzeigen, lokalesDatum } from '../../werkzeuge/datum';
import { feldFehler } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

const leer = (s: string): string | null => (s.trim() === '' ? null : s.trim());

function Karte({
  a,
  darfBearbeiten,
  wechseln,
}: {
  a: AnsprechpartnerAusgabe;
  darfBearbeiten: boolean;
  wechseln: (a: AnsprechpartnerAusgabe) => void;
}) {
  const { t, i18n } = useTranslation();
  const waehlen = useWaehlen();
  const funktion = [a.funktion, a.abteilung].filter(Boolean).join(', ');
  return (
    <Card withBorder padding="sm" radius="md" data-testid="ansprechpartner" data-aktuell={a.aktuell}>
      <Stack gap={4}>
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Anchor component={Link} to={`/personen/${a.person.id}`} fw={600}>
            {a.person.name}
          </Anchor>
          {a.ist_hauptkontakt && a.aktuell && (
            <Badge size="sm" color="ecocan">
              {t('ansprechpartner.hauptkontakt')}
            </Badge>
          )}
        </Group>
        {funktion && <Text size="sm">{funktion}</Text>}
        {!a.aktuell && (
          <Text size="sm" c="dimmed">
            {t('ansprechpartner.zeitraum', {
              von: a.von ? datumAnzeigen(a.von, i18n.language) : '…',
              bis: datumAnzeigen(a.bis, i18n.language),
            })}
          </Text>
        )}
        <Group gap="xs" wrap="wrap">
          {a.telefon && (
            <Anchor href={`tel:${a.telefon}`} size="sm" onClick={(ev) => waehlen(ev, a.telefon ?? '', { person_id: a.person.id, name: a.person.name })} aria-label={t('ansprechpartner.telefonVon', { name: a.person.name })}>
              <Group gap={4} wrap="nowrap">
                <IconPhone size={16} />
                {a.telefon}
              </Group>
            </Anchor>
          )}
          {a.mobil && (
            <Anchor href={`tel:${a.mobil}`} size="sm" onClick={(ev) => waehlen(ev, a.mobil ?? '', { person_id: a.person.id, name: a.person.name })} aria-label={t('ansprechpartner.mobilVon', { name: a.person.name })}>
              <Group gap={4} wrap="nowrap">
                <IconDeviceMobile size={16} />
                {a.mobil}
              </Group>
            </Anchor>
          )}
          {a.email && (
            <Anchor href={`mailto:${a.email}`} size="sm">
              <Group gap={4} wrap="nowrap">
                <IconMail size={16} />
                {a.email}
              </Group>
            </Anchor>
          )}
        </Group>
        {darfBearbeiten && a.aktuell && (
          <Button
            size="xs"
            variant="subtle"
            leftSection={<IconArrowsExchange size={16} />}
            w="fit-content"
            onClick={() => wechseln(a)}
            aria-label={t('ansprechpartner.wechselFuer', { name: a.person.name })}
          >
            {t('ansprechpartner.wechsel')}
          </Button>
        )}
      </Stack>
    </Card>
  );
}

const LEERE_PERSON = {
  anrede: '',
  titel: '',
  vorname: '',
  nachname: '',
  funktion: '',
  abteilung: '',
  telefon: '',
  email: '',
  mobil: '',
  ist_hauptkontakt: false,
};

function PersonAnlegenDialog({ firma, offen, schliessen, fertig }: { firma: FirmaAusgabe; offen: boolean; schliessen: () => void; fertig: () => void }) {
  const { t } = useTranslation();
  const [w, setW] = useState(LEERE_PERSON);
  const [fehler, setFehler] = useState<unknown>(null);
  const [pflicht, setPflicht] = useState(false);
  const [sendet, setSendet] = useState(false);
  const zusatzPerson = useZusatzfelderFormular('person');
  const zusatzBeschaeftigung = useZusatzfelderFormular('beschaeftigung');
  const ff = feldFehler(fehler);

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const zfPerson = zusatzPerson.fuerNeu();
    const zfBeschaeftigung = zusatzBeschaeftigung.fuerNeu();
    if (!w.nachname.trim()) {
      setPflicht(true);
      return;
    }
    if (zfPerson === null || zfBeschaeftigung === null) return;
    setSendet(true);
    setFehler(null);
    try {
      await personAnlegen({
        anrede: leer(w.anrede),
        titel: leer(w.titel),
        vorname: leer(w.vorname),
        nachname: w.nachname.trim(),
        mobil: leer(w.mobil),
        notiz: null,
        ...(Object.keys(zfPerson).length > 0 ? { zusatzfelder: zfPerson } : {}),
        beschaeftigung: {
          firma_id: firma.id,
          funktion: leer(w.funktion),
          abteilung: leer(w.abteilung),
          telefon: leer(w.telefon),
          email: leer(w.email),
          ist_hauptkontakt: w.ist_hauptkontakt,
          von: null,
          ...(Object.keys(zfBeschaeftigung).length > 0 ? { zusatzfelder: zfBeschaeftigung } : {}),
        },
      });
      setW(LEERE_PERSON);
      setPflicht(false);
      zusatzPerson.zuruecksetzen();
      zusatzBeschaeftigung.zuruecksetzen();
      fertig();
    } catch (err) {
      // Fehler am Feld: details.feld nennt nur den Code; Person und Beschäftigung haben eigene Felder
      zusatzPerson.serverFehler(t, err);
      zusatzBeschaeftigung.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const feld = (name: keyof typeof LEERE_PERSON, schluessel: string, extra: Record<string, unknown> = {}) => (
    <TextInput
      label={t(schluessel)}
      value={w[name] as string}
      onChange={(e) => setW({ ...w, [name]: e.currentTarget.value })}
      error={ff[name]}
      {...extra}
    />
  );

  return (
    <Modal opened={offen} onClose={schliessen} title={t('ansprechpartner.anlegenTitel', { firma: firma.name })} size="lg">
      <form onSubmit={(e) => void absenden(e)} noValidate>
        <Stack gap="sm">
          <SimpleGrid cols={{ base: 2, sm: 4 }}>
            {feld('anrede', 'ansprechpartner.felder.anrede')}
            {feld('titel', 'ansprechpartner.felder.titel')}
            {feld('vorname', 'ansprechpartner.felder.vorname')}
            {feld('nachname', 'ansprechpartner.felder.nachname', {
              required: true,
              error: pflicht && !w.nachname.trim() ? t('firmaFormular.pflicht') : ff.nachname,
            })}
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            {feld('funktion', 'ansprechpartner.felder.funktion')}
            {feld('abteilung', 'ansprechpartner.felder.abteilung')}
            {feld('telefon', 'ansprechpartner.felder.telefon', { type: 'tel' })}
            {feld('mobil', 'ansprechpartner.felder.mobil', { type: 'tel', description: t('ansprechpartner.felder.mobilHinweis') })}
            {feld('email', 'ansprechpartner.felder.email', { type: 'email' })}
          </SimpleGrid>
          <Checkbox
            label={t('ansprechpartner.hauptkontakt')}
            checked={w.ist_hauptkontakt}
            onChange={(e) => setW({ ...w, ist_hauptkontakt: e.currentTarget.checked })}
          />
          <ZusatzfelderEingabe definitionen={zusatzPerson.definitionen} eingabe={zusatzPerson.eingabe} setzen={zusatzPerson.setzen} fehler={zusatzPerson.fehler} />
          <ZusatzfelderEingabe
            definitionen={zusatzBeschaeftigung.definitionen}
            eingabe={zusatzBeschaeftigung.eingabe}
            setzen={zusatzBeschaeftigung.setzen}
            fehler={zusatzBeschaeftigung.fehler}
            titel={t('ansprechpartner.zusatzBeschaeftigung')}
          />
          <Fehlerhinweis fehler={fehler} />
          <Group justify="flex-end">
            <Button variant="default" onClick={schliessen}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button type="submit" loading={sendet}>
              {t('allgemein.speichern')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function FirmenwechselDialog({
  firma,
  ansprechpartner,
  schliessen,
  fertig,
}: {
  firma: FirmaAusgabe;
  ansprechpartner: AnsprechpartnerAusgabe | null;
  schliessen: () => void;
  fertig: (name: string, neueFirma: { id: number; name: string }) => void;
}) {
  const { t } = useTranslation();
  const [suche, setSuche] = useState('');
  const [sucheEntprellt] = useDebouncedValue(suche.trim(), 300);
  const [zielId, setZielId] = useState('');
  const [datum, setDatum] = useState(lokalesDatum());
  const [funktion, setFunktion] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const zusatz = useZusatzfelderFormular('beschaeftigung');

  const kandidaten = useAnfrage(sucheEntprellt.length >= 2 ? `wechsel|${sucheEntprellt}` : null, (signal) =>
    firmenLaden({ suche: sucheEntprellt, pro_seite: 10 }, signal),
  );
  const liste = sucheEntprellt.length >= 2 ? (kandidaten.daten?.eintraege ?? []).filter((x) => x.id !== firma.id) : [];

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!ansprechpartner || !zielId) return;
    const zusatzfelder = zusatz.fuerNeu();
    if (zusatzfelder === null) return;
    const ziel = liste.find((x) => String(x.id) === zielId);
    setSendet(true);
    setFehler(null);
    try {
      await firmenwechsel(ansprechpartner.person.id, {
        neue_firma_id: Number(zielId),
        beschaeftigung_id: ansprechpartner.beschaeftigung_id,
        datum: datum || null,
        funktion: leer(funktion),
        // POST: ohne Werte nichts senden (Standard {})
        ...(Object.keys(zusatzfelder).length > 0 ? { zusatzfelder } : {}),
      });
      zusatz.zuruecksetzen();
      setSuche('');
      setZielId('');
      setFunktion('');
      fertig(ansprechpartner.person.name, { id: Number(zielId), name: ziel?.name ?? '' });
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Modal
      opened={ansprechpartner !== null}
      onClose={schliessen}
      title={ansprechpartner ? t('ansprechpartner.wechselTitel', { name: ansprechpartner.person.name }) : ''}
      size="lg"
    >
      <form onSubmit={(e) => void absenden(e)} noValidate>
        <Stack gap="sm">
          <Text size="sm">{t('ansprechpartner.wechselHinweis', { firma: firma.name })}</Text>
          <TextInput
            type="search"
            label={t('ansprechpartner.neueFirmaSuchen')}
            value={suche}
            onChange={(e) => {
              setSuche(e.currentTarget.value);
              setZielId('');
            }}
            data-autofocus
          />
          {kandidaten.laden && <Loader size="xs" />}
          {sucheEntprellt.length >= 2 && !kandidaten.laden && liste.length === 0 && (
            <Text size="sm" c="dimmed">
              {t('firmen.leer')}
            </Text>
          )}
          {liste.length > 0 && (
            <Radio.Group value={zielId} onChange={setZielId} label={t('ansprechpartner.neueFirma')}>
              <Stack gap={6} mt={6}>
                {liste.map((x) => (
                  <Radio key={x.id} value={String(x.id)} label={[x.name, [x.plz, x.ort].filter(Boolean).join(' ')].filter(Boolean).join(' · ')} />
                ))}
              </Stack>
            </Radio.Group>
          )}
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <TextInput type="date" label={t('ansprechpartner.wechselDatum')} value={datum} onChange={(e) => setDatum(e.currentTarget.value)} />
            <TextInput label={t('ansprechpartner.neueFunktion')} value={funktion} onChange={(e) => setFunktion(e.currentTarget.value)} />
          </SimpleGrid>
          <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} titel={t('ansprechpartner.zusatzBeschaeftigung')} />
          <Fehlerhinweis fehler={fehler} />
          <Group justify="flex-end">
            <Button variant="default" onClick={schliessen}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button type="submit" disabled={!zielId} loading={sendet}>
              {t('ansprechpartner.wechselBestaetigen')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

export function AnsprechpartnerAbschnitt({ firma }: { firma: FirmaAusgabe }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const darfBearbeiten = hatEinesDerRechte(['firma.bearbeiten']);
  const liste = useAnfrage(`ansprechpartner|${firma.id}`, (signal) => ansprechpartnerLaden(firma.id, signal));
  const [anlegenOffen, setAnlegenOffen] = useState(false);
  const [wechsel, setWechsel] = useState<AnsprechpartnerAusgabe | null>(null);
  const [meldung, setMeldung] = useState<{ name: string; firma: { id: number; name: string } } | null>(null);

  const alle = liste.daten ?? [];
  const aktuelle = alle.filter((a) => a.aktuell);
  const ehemalige = alle.filter((a) => !a.aktuell);

  return (
    <Stack gap="md">
      {darfBearbeiten && (
        <Button leftSection={<IconUserPlus size={18} />} variant="light" w="fit-content" onClick={() => setAnlegenOffen(true)}>
          {t('ansprechpartner.anlegen')}
        </Button>
      )}
      {meldung && (
        <Alert color="green" variant="light" icon={<IconCheck size={18} />} role="status" withCloseButton onClose={() => setMeldung(null)}>
          {t('ansprechpartner.gewechselt', { name: meldung.name })}{' '}
          <Anchor component={Link} to={`/firmen/${meldung.firma.id}?abschnitt=ansprechpartner`}>
            {meldung.firma.name || t('ansprechpartner.zurNeuenFirma')}
          </Anchor>
        </Alert>
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && aktuelle.length === 0 && <Text c="dimmed">{t('ansprechpartner.keine')}</Text>}
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="sm" data-testid="aktuelle-ansprechpartner">
        {aktuelle.map((a) => (
          <Karte key={a.beschaeftigung_id} a={a} darfBearbeiten={darfBearbeiten} wechseln={setWechsel} />
        ))}
      </SimpleGrid>
      {ehemalige.length > 0 && (
        <Stack gap="xs">
          <Title order={2} size="h5">
            {t('ansprechpartner.ehemalige', { count: ehemalige.length })}
          </Title>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="sm" data-testid="ehemalige-ansprechpartner">
            {ehemalige.map((a) => (
              <Karte key={a.beschaeftigung_id} a={a} darfBearbeiten={false} wechseln={setWechsel} />
            ))}
          </SimpleGrid>
        </Stack>
      )}
      <PersonAnlegenDialog
        firma={firma}
        offen={anlegenOffen}
        schliessen={() => setAnlegenOffen(false)}
        fertig={() => {
          setAnlegenOffen(false);
          liste.neuLaden();
        }}
      />
      <FirmenwechselDialog
        firma={firma}
        ansprechpartner={wechsel}
        schliessen={() => setWechsel(null)}
        fertig={(name, neueFirma) => {
          setWechsel(null);
          setMeldung({ name, firma: neueFirma });
          liste.neuLaden();
        }}
      />
    </Stack>
  );
}

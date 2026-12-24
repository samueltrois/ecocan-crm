// [K-05] [K-07] Personenseite: Stammdaten der Person und alle Beschäftigungen, auch ehemalige.
// Ein Mensch = eine Person; firmenbezogene Daten stehen in der Beschäftigung. Bearbeiten nur mit
// firma.bearbeiten (PATCH /personen/{id}).
// [R-03] Eigene Felder der Person (Anzeige, Bearbeiten im Dialog) und je Beschäftigung (Anzeige, Bearbeiten per
// PATCH /beschaeftigungen/{id}); nur geänderte Schlüssel werden gesendet.
// [T-06] Abschnitt „Datenschutz“ (Auskunft, Anonymisieren) nur mit dsgvo.ausfuehren.
import { Alert, Anchor, Badge, Button, Card, Group, Loader, Modal, SimpleGrid, Stack, Text, Textarea, TextInput, Title } from '@mantine/core';
import { IconDeviceMobile, IconEdit, IconMail, IconPhone } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useWaehlen } from '../telefon/kontext';
import { Link, useParams } from 'react-router';
import { beschaeftigungAendern, personAendern, personLaden } from '../api/crm';
import type { FeldDefinition } from '../api/verwaltung';
import type { BeschaeftigungAusgabe, PersonAusgabe } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { AenderungenAbschnitt } from '../komponenten/Aenderungen';
import { DsgvoAbschnitt } from '../komponenten/Dsgvo';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Werbeeinwilligung } from '../komponenten/Werbeeinwilligung';
import { ZusatzfelderAnzeige, ZusatzfelderEingabe } from '../komponenten/Zusatzfelder';
import { aktiveFelder, useFelddefinitionen, useZusatzfelderFormular } from '../werkzeuge/zusatzfelder';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { datumAnzeigen } from '../werkzeuge/datum';
import { feldFehler, fehlerCode } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';

const leer = (s: string): string | null => (s.trim() === '' ? null : s.trim());

/** [R-03] Eigene Felder einer Beschäftigung bearbeiten (PATCH /beschaeftigungen/{id}, nur geänderte Schlüssel). */
function BeschaeftigungZusatzDialog({ b, schliessen, gespeichert }: { b: BeschaeftigungAusgabe; schliessen: () => void; gespeichert: () => void }) {
  const { t } = useTranslation();
  const zusatz = useZusatzfelderFormular('beschaeftigung', b.zusatzfelder);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const zf = zusatz.fuerAenderung(b.zusatzfelder);
    if (!zf.ok) return;
    if (!zf.diff) {
      schliessen();
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      await beschaeftigungAendern(b.id, { zusatzfelder: zf.diff });
      gespeichert();
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Modal opened onClose={schliessen} title={t('person.zusatzBeschaeftigung', { firma: b.firma.name })} size="lg">
      <form onSubmit={(e) => void absenden(e)} noValidate>
        <Stack gap="sm">
          <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} mitTitel={false} />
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

function BeschaeftigungKarte({
  b,
  definitionen,
  felderLaden,
  darfBearbeiten,
  geaendert,
}: {
  b: BeschaeftigungAusgabe;
  definitionen: readonly FeldDefinition[];
  felderLaden: boolean;
  darfBearbeiten: boolean;
  geaendert: () => void;
}) {
  const { t, i18n } = useTranslation();
  const waehlen = useWaehlen();
  const [zusatz, setZusatz] = useState(false);
  const funktion = [b.funktion, b.abteilung].filter(Boolean).join(', ');
  return (
    <Card withBorder padding="sm" radius="md" data-testid="beschaeftigung" data-aktuell={b.aktuell}>
      <Stack gap={4}>
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Anchor component={Link} to={`/firmen/${b.firma.id}?abschnitt=ansprechpartner`} fw={600}>
            {b.firma.name}
          </Anchor>
          {b.ist_hauptkontakt && b.aktuell && (
            <Badge size="sm" color="ecocan">
              {t('ansprechpartner.hauptkontakt')}
            </Badge>
          )}
        </Group>
        {funktion && <Text size="sm">{funktion}</Text>}
        <Text size="sm" c="dimmed">
          {b.aktuell
            ? b.von
              ? t('person.seit', { von: datumAnzeigen(b.von, i18n.language) })
              : t('person.aktuell')
            : t('ansprechpartner.zeitraum', {
                von: b.von ? datumAnzeigen(b.von, i18n.language) : '…',
                bis: datumAnzeigen(b.bis, i18n.language),
              })}
        </Text>
        <Group gap="xs" wrap="wrap">
          {b.telefon && (
            <Anchor href={`tel:${b.telefon}`} size="sm" onClick={(ev) => waehlen(ev, b.telefon ?? '', { person_id: b.person_id, firma_id: b.firma.id, name: b.firma.name })}>
              <Group gap={4} wrap="nowrap">
                <IconPhone size={16} />
                {b.telefon}
              </Group>
            </Anchor>
          )}
          {b.email && (
            <Anchor href={`mailto:${b.email}`} size="sm">
              <Group gap={4} wrap="nowrap">
                <IconMail size={16} />
                {b.email}
              </Group>
            </Anchor>
          )}
        </Group>
        <ZusatzfelderAnzeige definitionen={definitionen} laden={felderLaden} werte={b.zusatzfelder} inaktiv={b.zusatzfelder_inaktiv} fehlend={b.zusatzfelder_fehlend} />
        {darfBearbeiten && aktiveFelder(definitionen).length > 0 && (
          <Button size="xs" variant="subtle" w="fit-content" px={0} onClick={() => setZusatz(true)}>
            {t('person.zusatzBearbeiten')}
          </Button>
        )}
      </Stack>
      {zusatz && (
        <BeschaeftigungZusatzDialog
          b={b}
          schliessen={() => setZusatz(false)}
          gespeichert={() => {
            setZusatz(false);
            geaendert();
          }}
        />
      )}
    </Card>
  );
}

function felderAus(p: PersonAusgabe) {
  return {
    anrede: p.anrede ?? '',
    titel: p.titel ?? '',
    vorname: p.vorname ?? '',
    nachname: p.nachname,
    mobil: p.mobil ?? '',
    notiz: p.notiz ?? '',
  };
}

function BearbeitenDialog({
  person,
  offen,
  schliessen,
  gespeichert,
}: {
  person: PersonAusgabe;
  offen: boolean;
  schliessen: () => void;
  gespeichert: (p: PersonAusgabe) => void;
}) {
  const { t } = useTranslation();
  const [w, setW] = useState(() => felderAus(person));
  const zusatz = useZusatzfelderFormular('person', person.zusatzfelder);
  const [fehler, setFehler] = useState<unknown>(null);
  const [pflicht, setPflicht] = useState(false);
  const [sendet, setSendet] = useState(false);
  const ff = feldFehler(fehler);
  const setze = (feld: keyof typeof w) => (wert: string) => setW((alt) => ({ ...alt, [feld]: wert }));

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const zf = zusatz.fuerAenderung(person.zusatzfelder);
    if (!w.nachname.trim()) {
      setPflicht(true);
      return;
    }
    if (!zf.ok) return;
    setSendet(true);
    setFehler(null);
    try {
      const ergebnis = await personAendern(person.id, {
        ...(zf.diff ? { zusatzfelder: zf.diff } : {}),
        anrede: leer(w.anrede),
        titel: leer(w.titel),
        vorname: leer(w.vorname),
        nachname: w.nachname.trim(),
        mobil: leer(w.mobil),
        notiz: leer(w.notiz),
      });
      gespeichert(ergebnis);
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Modal opened={offen} onClose={schliessen} title={t('person.bearbeitenTitel', { name: person.name })} size="lg">
      <form onSubmit={(e) => void absenden(e)} noValidate>
        <Stack gap="sm">
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <TextInput label={t('ansprechpartner.felder.anrede')} value={w.anrede} onChange={(e) => setze('anrede')(e.currentTarget.value)} error={ff.anrede} />
            <TextInput label={t('ansprechpartner.felder.titel')} value={w.titel} onChange={(e) => setze('titel')(e.currentTarget.value)} error={ff.titel} />
            <TextInput label={t('ansprechpartner.felder.vorname')} value={w.vorname} onChange={(e) => setze('vorname')(e.currentTarget.value)} error={ff.vorname} />
            <TextInput
              label={t('ansprechpartner.felder.nachname')}
              required
              value={w.nachname}
              onChange={(e) => setze('nachname')(e.currentTarget.value)}
              error={pflicht && !w.nachname.trim() ? t('firmaFormular.pflicht') : ff.nachname}
            />
          </SimpleGrid>
          <TextInput
            type="tel"
            label={t('ansprechpartner.felder.mobil')}
            description={t('ansprechpartner.felder.mobilHinweis')}
            value={w.mobil}
            onChange={(e) => setze('mobil')(e.currentTarget.value)}
            error={ff.mobil}
          />
          <Textarea
            label={t('person.notiz')}
            description={t('person.notizHinweis')}
            autosize
            minRows={2}
            value={w.notiz}
            onChange={(e) => setze('notiz')(e.currentTarget.value)}
            error={ff.notiz}
          />
          <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} />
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

export function PersonDetail() {
  const { t } = useTranslation();
  const waehlen = useWaehlen();
  const { id = '' } = useParams();
  const { hatEinesDerRechte } = useAuth();
  const darfBearbeiten = hatEinesDerRechte(['firma.bearbeiten']);
  const person = useAnfrage(`person|${id}`, (signal) => personLaden(id, signal));
  const [bearbeiten, setBearbeiten] = useState(false);
  const [meldung, setMeldung] = useState(false);
  const { definitionen: personFelder, laden: personFelderLaden } = useFelddefinitionen('person');
  const { definitionen: beschaeftigungFelder, laden: beschaeftigungFelderLaden } = useFelddefinitionen('beschaeftigung');
  const p = person.daten && String(person.daten.id) === id ? person.daten : null;

  if (!p) {
    return (
      <Stack gap="md">
        <Seitenkopf titel={t('ansichten.personDetail.titel')} />
        <Fehlerhinweis fehler={person.fehler} />
        {fehlerCode(person.fehler) !== 'nicht_gefunden' && person.laden && <Loader aria-label={t('allgemein.laden')} />}
      </Stack>
    );
  }

  const aktuelle = p.beschaeftigungen.filter((b) => b.aktuell);
  const ehemalige = p.beschaeftigungen.filter((b) => !b.aktuell);

  return (
    <Stack gap="md" data-ansicht="personDetail">
      <Seitenkopf titel={p.name} />
      {meldung && (
        <Alert color="green" variant="light" role="status" withCloseButton onClose={() => setMeldung(false)}>
          {t('firmaDetail.gespeichert')}
        </Alert>
      )}
      {person.fehler !== null && <Fehlerhinweis fehler={person.fehler} />}
      <Card withBorder padding="sm" radius="md">
        <Stack gap="xs">
          <Group gap="xs" wrap="wrap">
            {p.mobil && (
              <Button component="a" href={`tel:${p.mobil}`} onClick={(ev) => waehlen(ev, p.mobil ?? '', { person_id: p.id, name: p.name })} leftSection={<IconDeviceMobile size={18} />} variant="light">
                {p.mobil}
              </Button>
            )}
            {!p.mobil && (
              <Text size="sm" c="dimmed">
                {t('person.keinMobil')}
              </Text>
            )}
          </Group>
          {p.notiz && (
            <Stack gap={0}>
              <Text size="sm" c="dimmed">
                {t('person.notiz')}
              </Text>
              <Text size="sm" style={{ whiteSpace: 'pre-line' }}>
                {p.notiz}
              </Text>
            </Stack>
          )}
          <ZusatzfelderAnzeige definitionen={personFelder} laden={personFelderLaden} werte={p.zusatzfelder} inaktiv={p.zusatzfelder_inaktiv} fehlend={p.zusatzfelder_fehlend} />
          {darfBearbeiten && (
            <Button
              variant="default"
              leftSection={<IconEdit size={18} />}
              w="fit-content"
              onClick={() => {
                setMeldung(false);
                setBearbeiten(true);
              }}
            >
              {t('person.bearbeiten')}
            </Button>
          )}
        </Stack>
      </Card>

      {!p.anonymisiert_am && <Werbeeinwilligung person={p} darfBearbeiten={darfBearbeiten} geaendert={person.neuLaden} />}

      <Title order={3} size="h4">
        {t('person.aktuelleFirmen', { count: aktuelle.length })}
      </Title>
      {aktuelle.length === 0 && <Text c="dimmed">{t('person.keineAktuelle')}</Text>}
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {aktuelle.map((b) => (
          <BeschaeftigungKarte key={b.id} b={b} definitionen={beschaeftigungFelder} felderLaden={beschaeftigungFelderLaden} darfBearbeiten={darfBearbeiten} geaendert={person.neuLaden} />
        ))}
      </SimpleGrid>

      {ehemalige.length > 0 && (
        <>
          <Title order={3} size="h4">
            {t('person.frueher', { count: ehemalige.length })}
          </Title>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            {ehemalige.map((b) => (
              <BeschaeftigungKarte key={b.id} b={b} definitionen={beschaeftigungFelder} felderLaden={beschaeftigungFelderLaden} darfBearbeiten={darfBearbeiten} geaendert={person.neuLaden} />
            ))}
          </SimpleGrid>
        </>
      )}

      {/* [T-06] Auskunft und Anonymisieren, nur mit dsgvo.ausfuehren */}
      <DsgvoAbschnitt key={`dsgvo-${p.id}`} person={p} geaendert={person.neuLaden} />

      {/* [T-06] [R-01] Änderungen an Person und Beschäftigungen, nur mit protokoll.lesen */}
      <AenderungenAbschnitt key={p.id} objekt="person" objektId={p.id} />

      {bearbeiten && (
        <BearbeitenDialog
          person={p}
          offen={bearbeiten}
          schliessen={() => setBearbeiten(false)}
          gespeichert={() => {
            setBearbeiten(false);
            setMeldung(true);
            person.neuLaden();
          }}
        />
      )}
    </Stack>
  );
}

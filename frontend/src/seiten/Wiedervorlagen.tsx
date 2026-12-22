// [P-08] Meine Wiedervorlagen: tägliche Liste (fällig bis heute, überfällige zuerst und rot), Reihenfolge wie vom
// Server. Wiedervorlage direkt verschieben (Datum + Notiz, PATCH /projekte/{id}) und zum Projekt springen.
// Mit firma.lesen_alle Filter nach Person bzw. alle. Darunter [P-14] Meine Aufgaben und Termine.
import { Alert, Anchor, Badge, Button, Card, Divider, Group, Loader, Modal, NativeSelect, SegmentedControl, Stack, Text, TextInput, Textarea, Title } from '@mantine/core';
import { IconArrowRight, IconCalendarDue, IconCheck } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { benutzerAuswahlLaden } from '../api/prio2';
import { projektAendern } from '../api/projekte';
import { wiedervorlagenLaden } from '../api/projektarbeit';
import type { WiedervorlageEintrag } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../komponenten/Seitenblaettern';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { datumAnzeigen, lokalesDatum } from '../werkzeuge/datum';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { AufgabenListe } from './aufgaben/AufgabenListe';
import { betragAnzeigen } from './projekt/werkzeug';

const PRO_SEITE = 100;
const ICH = 'ich';
const ALLE = 'alle';

function Faelligkeit({ e }: { e: WiedervorlageEintrag }) {
  const { t, i18n } = useTranslation();
  const datum = datumAnzeigen(e.wiedervorlage_am, i18n.language);
  if (e.ueberfaellig) {
    return (
      <Text size="sm" c="red.7" fw={600}>
        {t('wiedervorlagen.ueberfaellig', { datum, count: e.ueberfaellig_tage })}
      </Text>
    );
  }
  return (
    <Text size="sm" c="dimmed">
      {e.ueberfaellig_tage === 0 ? t('wiedervorlagen.heuteFaellig', { datum }) : t('wiedervorlagen.faelligAm', { datum })}
    </Text>
  );
}

function Eintrag({
  e,
  mitVerantwortlichem,
  darfVerschieben,
  verschieben,
}: {
  e: WiedervorlageEintrag;
  mitVerantwortlichem: boolean;
  darfVerschieben: boolean;
  verschieben: (e: WiedervorlageEintrag) => void;
}) {
  const { t, i18n } = useTranslation();
  return (
    <Card
      withBorder
      padding="sm"
      radius="md"
      data-testid="wiedervorlage"
      data-ueberfaellig={e.ueberfaellig ? 'true' : 'false'}
      style={e.ueberfaellig ? { borderColor: 'var(--mantine-color-red-6)', borderLeftWidth: 4 } : undefined}
    >
      <Stack gap={6}>
        <Stack gap={0} style={{ minWidth: 0 }}>
          <Anchor component={Link} to={`/projekte/${e.projekt_id}`} fw={600} size="lg" style={{ wordBreak: 'break-word' }}>
            {e.name}
          </Anchor>
          <Text size="xs" c="dimmed">
            {[e.nummer, e.auftraggeber?.name, e.budgetpreis !== null ? betragAnzeigen(e.budgetpreis, i18n.language) : null]
              .filter(Boolean)
              .join(' · ')}
          </Text>
        </Stack>
        {/* [T-01] Etiketten in eigener, umbrechender Zeile, damit sie am Handy nicht abgeschnitten werden */}
        <Group gap={4} wrap="wrap" data-testid="karte-etiketten">
          {mitVerantwortlichem && e.verantwortlich && (
            <Badge variant="outline" color="gray" title={e.verantwortlich.name} style={{ flexShrink: 0, overflow: 'visible' }}>
              {e.verantwortlich.kuerzel}
            </Badge>
          )}
          <Badge variant="light" style={{ flexShrink: 0, overflow: 'visible' }}>
            {e.phase.bezeichnung}
          </Badge>
        </Group>
        <Faelligkeit e={e} />
        {e.wiedervorlage_notiz && <Text size="sm">{e.wiedervorlage_notiz}</Text>}
        <Group gap="xs" wrap="wrap">
          {darfVerschieben && (
            <Button
              variant="light"
              leftSection={<IconCalendarDue size={18} />}
              onClick={() => verschieben(e)}
              aria-label={t('wiedervorlagen.verschiebenFuer', { name: e.name })}
            >
              {t('wiedervorlagen.verschieben')}
            </Button>
          )}
          <Button
            component={Link}
            to={`/projekte/${e.projekt_id}`}
            variant="default"
            rightSection={<IconArrowRight size={16} />}
            aria-label={t('wiedervorlagen.zumProjektFuer', { name: e.name })}
          >
            {t('wiedervorlagen.zumProjekt')}
          </Button>
        </Group>
      </Stack>
    </Card>
  );
}

function VerschiebenDialog({
  eintrag,
  schliessen,
  erledigt,
}: {
  eintrag: WiedervorlageEintrag | null;
  schliessen: () => void;
  erledigt: (e: WiedervorlageEintrag, datum: string) => void;
}) {
  const { t } = useTranslation();
  return (
    <Modal opened={eintrag !== null} onClose={schliessen} title={eintrag ? t('wiedervorlagen.verschiebenTitel', { name: eintrag.name }) : ''} centered>
      {eintrag && <VerschiebenFormular key={eintrag.projekt_id} eintrag={eintrag} erledigt={erledigt} />}
    </Modal>
  );
}

function VerschiebenFormular({
  eintrag,
  erledigt,
}: {
  eintrag: WiedervorlageEintrag;
  erledigt: (e: WiedervorlageEintrag, datum: string) => void;
}) {
  const { t } = useTranslation();
  const [datum, setDatum] = useState('');
  const [notiz, setNotiz] = useState(eintrag.wiedervorlage_notiz ?? '');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function setzen(neu: string) {
    if (!neu) return;
    setSendet(true);
    setFehler(null);
    try {
      await projektAendern(eintrag.projekt_id, { wiedervorlage_am: neu, wiedervorlage_notiz: notiz.trim() || null });
      erledigt(eintrag, neu);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const schnell: { schluessel: string; datum: string }[] = [
    { schluessel: 'heute.morgen', datum: lokalesDatum(1) },
    { schluessel: 'heute.inEinerWoche', datum: lokalesDatum(7) },
    { schluessel: 'heute.inZweiWochen', datum: lokalesDatum(14) },
    { schluessel: 'heute.inEinemMonat', datum: lokalesDatum(0, 1) },
  ];

  return (
    <Stack gap="sm">
      <Textarea label={t('wiedervorlagen.notiz')} value={notiz} onChange={(e) => setNotiz(e.currentTarget.value)} autosize minRows={2} />
      <Fehlerhinweis fehler={fehler} />
      {schnell.map((s) => (
        <Button key={s.schluessel} variant="light" onClick={() => void setzen(s.datum)} loading={sendet} fullWidth>
          {t(s.schluessel)}
        </Button>
      ))}
      <Divider />
      <TextInput type="date" label={t('heute.datumWaehlen')} value={datum} min={lokalesDatum(1)} onChange={(e) => setDatum(e.currentTarget.value)} />
      <Button onClick={() => void setzen(datum)} disabled={!datum} loading={sendet}>
        {t('heute.datumSetzen')}
      </Button>
    </Stack>
  );
}

export function Wiedervorlagen() {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const darfFiltern = hatEinesDerRechte(['firma.lesen_alle']);
  const darfVerschieben = hatEinesDerRechte(['projekt.bearbeiten']);
  const [person, setPerson] = useState(ICH);
  const [zeitraum, setZeitraum] = useState<'heute' | 'woche'>('heute');
  const [seite, setSeite] = useState(1);
  const [offen, setOffen] = useState<WiedervorlageEintrag | null>(null);
  const [verschoben, setVerschoben] = useState<{ neu: Record<number, string>; meldung: string | null }>({ neu: {}, meldung: null });

  const personen = useAnfrage(darfFiltern ? 'benutzer-auswahl' : null, (signal) => benutzerAuswahlLaden(false, signal));
  const faelligBis = zeitraum === 'woche' ? lokalesDatum(7) : lokalesDatum();
  const parameter = {
    ...(person === ALLE ? { alle: true } : person !== ICH ? { benutzer: person } : {}),
    faellig_bis: faelligBis,
    seite,
    pro_seite: PRO_SEITE,
  };
  const liste = useAnfrage(`wiedervorlagen|${person}|${faelligBis}|${seite}`, (signal) => wiedervorlagenLaden(parameter, signal));
  // Reihenfolge exakt wie vom Server (überfällige zuerst), verschobene ausblenden.
  const eintraege = (liste.daten?.eintraege ?? []).filter((e) => !((verschoben.neu[e.projekt_id] ?? '') > faelligBis));

  const aufgabenParameter: Record<string, string | boolean> =
    person === ALLE ? {} : person === ICH ? { meine: true } : { verantwortlich_id: person };

  return (
    <Stack gap="md" data-ansicht="wiedervorlagen">
      <Seitenkopf titel={t('ansichten.wiedervorlagen.titel')} />
      {darfFiltern && (
        <NativeSelect
          label={t('wiedervorlagen.person')}
          value={person}
          onChange={(e) => {
            setPerson(e.currentTarget.value);
            setSeite(1);
          }}
          data={[
            { value: ICH, label: t('wiedervorlagen.ich') },
            { value: ALLE, label: t('wiedervorlagen.alle') },
            ...(personen.daten ?? []).map((b) => ({ value: String(b.id), label: `${b.name} (${b.kuerzel})` })),
          ]}
          maw={360}
        />
      )}

      <Title order={2} size="h3">
        {t('wiedervorlagen.titel')}
        {liste.daten ? ` (${liste.daten.gesamt - (liste.daten.eintraege.length - eintraege.length)})` : ''}
      </Title>
      <SegmentedControl
        value={zeitraum}
        onChange={(v) => {
          setZeitraum(v === 'woche' ? 'woche' : 'heute');
          setSeite(1);
        }}
        data={[
          { value: 'heute', label: t('wiedervorlagen.bisHeute') },
          { value: 'woche', label: t('wiedervorlagen.naechsteWoche') },
        ]}
        aria-label={t('wiedervorlagen.zeitraum')}
        maw={420}
      />
      {verschoben.meldung && (
        <Alert color="green" variant="light" icon={<IconCheck size={18} />} role="status">
          {verschoben.meldung}
        </Alert>
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('wiedervorlagen.leer')}</Text>}
      <Stack gap="sm" data-testid="wiedervorlagen-liste">
        {eintraege.map((e) => (
          <Eintrag key={e.projekt_id} e={e} mitVerantwortlichem={person !== ICH} darfVerschieben={darfVerschieben} verschieben={setOffen} />
        ))}
      </Stack>
      {liste.daten && liste.daten.gesamt > PRO_SEITE && (
        <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />
      )}

      <Divider />
      <Title order={2} size="h3">
        {t('wiedervorlagen.aufgabenTitel')}
      </Title>
      <AufgabenListe bezug={null} parameter={aufgabenParameter} schluessel={`meine-${person}`} />

      <VerschiebenDialog
        eintrag={offen}
        schliessen={() => setOffen(null)}
        erledigt={(e, datum) => {
          setOffen(null);
          // neu laden, damit ein Eintrag, der im Zeitraum bleibt, Datum und Notiz aktuell zeigt
          liste.neuLaden();
          setVerschoben((alt) => ({
            neu: { ...alt.neu, [e.projekt_id]: datum },
            meldung: t('wiedervorlagen.verschobenAuf', { name: e.name, datum: datumAnzeigen(datum, i18n.language) }),
          }));
        }}
      />
    </Stack>
  );
}

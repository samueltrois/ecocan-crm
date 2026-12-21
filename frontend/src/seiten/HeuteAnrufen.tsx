// [K-09] „Heute anrufen“: fällige Firmen in der Reihenfolge des Servers (Status, Angebote zuerst,
// dann Datum). [K-08] „nächster Kontakt“ direkt verschieben. [K-17] Klick zum Wählen (tel:-Link bzw. Anlage).
import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Divider,
  Modal,
  SegmentedControl,
  Stack,
  Text,
  TextInput,
} from '@mantine/core';
import { IconCalendarDue, IconCheck, IconPhone } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useWaehlen } from '../telefon/kontext';
import { Link } from 'react-router';
import { firmaAendern, heuteAnrufenLaden } from '../api/crm';
import type { HeuteAnrufenEintrag } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { datumAnzeigen, lokalesDatum } from '../werkzeuge/datum';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../komponenten/Seitenblaettern';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { StatusBadge } from '../komponenten/StatusBadge';

const PRO_SEITE = 100;

function Eintrag({
  e,
  darfVerschieben,
  verschieben,
}: {
  e: HeuteAnrufenEintrag;
  darfVerschieben: boolean;
  verschieben: (e: HeuteAnrufenEintrag) => void;
}) {
  const { t, i18n } = useTranslation();
  const waehlen = useWaehlen();
  return (
    <Card withBorder padding="sm" radius="md" data-testid="heute-eintrag" data-firma-id={e.firma_id}>
      <Stack gap={6}>
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Anchor component={Link} to={`/firmen/${e.firma_id}`} fw={600} size="lg" style={{ wordBreak: 'break-word' }}>
            {e.name}
          </Anchor>
          <Group gap={4} wrap="nowrap">
            {e.klassifizierung && (
              <Badge variant="outline" color="gray" title={t('heute.klassifizierung')}>
                {e.klassifizierung.bezeichnung}
              </Badge>
            )}
            <StatusBadge status={e.status} />
          </Group>
        </Group>
        <Text size="sm" c={e.ueberfaellig_tage > 0 ? 'red.7' : 'dimmed'}>
          {e.ueberfaellig_tage > 0
            ? t('heute.ueberfaellig', { datum: datumAnzeigen(e.naechster_kontakt, i18n.language), count: e.ueberfaellig_tage })
            : t('heute.faelligHeute', { datum: datumAnzeigen(e.naechster_kontakt, i18n.language) })}
        </Text>
        <Group gap="xs" wrap="wrap">
          {e.telefon ? (
            <Button
              component="a"
              href={`tel:${e.telefon}`}
              onClick={(ev) => waehlen(ev, e.telefon ?? '', { firma_id: e.firma_id, name: e.name })}
              leftSection={<IconPhone size={18} />}
              variant="light"
              aria-label={t('heute.anrufen', { name: e.name, telefon: e.telefon })}
            >
              {e.telefon}
            </Button>
          ) : (
            <Text size="sm" c="dimmed">
              {t('heute.keinTelefon')}
            </Text>
          )}
          {darfVerschieben && (
            <Button
              variant="default"
              leftSection={<IconCalendarDue size={18} />}
              onClick={() => verschieben(e)}
              aria-label={t('heute.verschiebenFuer', { name: e.name })}
            >
              {t('heute.verschieben')}
            </Button>
          )}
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
  eintrag: HeuteAnrufenEintrag | null;
  schliessen: () => void;
  erledigt: (e: HeuteAnrufenEintrag, datum: string) => void;
}) {
  const { t } = useTranslation();
  const [datum, setDatum] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function setzen(neu: string) {
    if (!eintrag || !neu) return;
    setSendet(true);
    setFehler(null);
    try {
      await firmaAendern(eintrag.firma_id, { naechster_kontakt: neu });
      setDatum('');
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
    <Modal
      opened={eintrag !== null}
      onClose={() => {
        setFehler(null);
        schliessen();
      }}
      title={eintrag ? t('heute.verschiebenTitel', { name: eintrag.name }) : ''}
      centered
    >
      <Stack gap="sm">
        <Fehlerhinweis fehler={fehler} />
        {schnell.map((s) => (
          <Button key={s.schluessel} variant="light" onClick={() => void setzen(s.datum)} loading={sendet} fullWidth>
            {t(s.schluessel)}
          </Button>
        ))}
        <Divider />
        <TextInput
          type="date"
          label={t('heute.datumWaehlen')}
          value={datum}
          min={lokalesDatum(1)}
          onChange={(ev) => setDatum(ev.currentTarget.value)}
        />
        <Button onClick={() => void setzen(datum)} disabled={!datum} loading={sendet}>
          {t('heute.datumSetzen')}
        </Button>
      </Stack>
    </Modal>
  );
}

export function HeuteAnrufen() {
  const { t, i18n } = useTranslation();
  const { benutzer, hatEinesDerRechte } = useAuth();
  const [nurMeine, setNurMeine] = useState<'alle' | 'meine'>('alle');
  const [seite, setSeite] = useState(1);
  const [offen, setOffen] = useState<HeuteAnrufenEintrag | null>(null);
  const [verschoben, setVerschoben] = useState<{ ids: number[]; meldung: string | null }>({ ids: [], meldung: null });
  const benutzerId = nurMeine === 'meine' ? benutzer?.id : undefined;
  const darfVerschieben = hatEinesDerRechte(['firma.bearbeiten']);

  const liste = useAnfrage(`heute|${benutzerId ?? ''}|${seite}`, (signal) =>
    heuteAnrufenLaden({ benutzer: benutzerId, seite, pro_seite: PRO_SEITE }, signal),
  );
  // Reihenfolge exakt wie vom Server (K-09), nur verschobene Einträge ausblenden.
  const eintraege = (liste.daten?.eintraege ?? []).filter((e) => !verschoben.ids.includes(e.firma_id));

  return (
    <Stack gap="md" data-ansicht="heute">
      <Seitenkopf titel={t('ansichten.heute.titel')} />
      <SegmentedControl
        value={nurMeine}
        onChange={(v) => {
          setNurMeine(v === 'meine' ? 'meine' : 'alle');
          setSeite(1);
        }}
        data={[
          { value: 'alle', label: t('heute.alle') },
          { value: 'meine', label: t('heute.nurMeine') },
        ]}
        aria-label={t('heute.auswahl')}
        maw={360}
      />
      {verschoben.meldung && (
        <Alert color="green" variant="light" icon={<IconCheck size={18} />} role="status">
          {verschoben.meldung}
        </Alert>
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('heute.leer')}</Text>}
      <Stack gap="sm" data-testid="heute-liste">
        {eintraege.map((e) => (
          <Eintrag key={e.firma_id} e={e} darfVerschieben={darfVerschieben} verschieben={setOffen} />
        ))}
      </Stack>
      {liste.daten && (
        <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />
      )}
      <VerschiebenDialog
        eintrag={offen}
        schliessen={() => setOffen(null)}
        erledigt={(e, datum) => {
          setOffen(null);
          setVerschoben((alt) => ({
            ids: [...alt.ids, e.firma_id],
            meldung: t('heute.verschobenAuf', { name: e.name, datum: datumAnzeigen(datum, i18n.language) }),
          }));
        }}
      />
    </Stack>
  );
}

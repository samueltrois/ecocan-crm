// Projekt-Detail: Kopf mit Nummer, Phase (Wechsel mit Pflichtdialog [P-03] [P-07] [P-08]), Verantwortlichem und
// Wiedervorlage; Abschnitte Übersicht (Stammdaten, Forecast [P-05] [P-06], Verlust [P-07]), Beteiligte [P-01] [P-04],
// Provisionen [P-11], Rechnungen und Nachkalkulation [P-10], Ausschreibungen [P-12], Förderungen [P-17], Reklamationen [P-18], Bestellungen & Lieferungen [B-02], Dokumente [P-13],
// Aufgaben und Termine [P-14] [P-15], Verlauf, Änderungen [T-06] (nur mit protokoll.lesen). Nicht sichtbar nach R-02 -> 404 „nicht gefunden“.
import { Alert, Badge, Button, Group, Loader, Stack, Tabs, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useParams, useSearchParams } from 'react-router';
import { projektLaden } from '../../api/projekte';
import { Aenderungen, useDarfAenderungenSehen } from '../../komponenten/Aenderungen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { datumAnzeigen } from '../../werkzeuge/datum';
import { fehlerCode } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { AufgabenListe } from '../aufgaben/AufgabenListe';
import { Reklamationen } from '../reklamationen/Reklamationen';
import { DokumentAblage } from '../firma/Dokumente';
import { Ausschreibungen } from './Ausschreibungen';
import { Beteiligte } from './Beteiligte';
import { Foerderungen } from './Foerderungen';
import { PhasenAuswahl } from './PhasenWechsel';
import { ProjektVerlauf } from './ProjektVerlauf';
import { Provisionen } from './Provisionen';
import { Rechnungen } from './Rechnungen';
import { Uebersicht } from './Uebersicht';
import { AngebotListe } from '../angebot/AngeboteListe';
import { Faktoren } from './Faktoren';
import { ProjektBestellungen } from '../bestellung/ProjektBestellungen';
import { useAuth } from '../../auth/kontext';

const ABSCHNITTE = ['uebersicht', 'beteiligte', 'angebote', 'faktoren', 'provisionen', 'bestellungen', 'rechnungen', 'ausschreibungen', 'foerderungen', 'reklamationen', 'dokumente', 'aufgaben', 'verlauf', 'aenderungen'] as const;
type Abschnitt = (typeof ABSCHNITTE)[number];

export function ProjektDetail() {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  // [A-02] [R-02] Reiter „Faktoren“ nur mit preise.ek_sehen
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const { id = '' } = useParams();
  const location = useLocation();
  const angelegt = (location.state as { angelegt?: string } | null)?.angelegt;
  const [suchParameter, setSuchParameter] = useSearchParams();
  const projekt = useAnfrage(`projekt|${id}`, (signal) => projektLaden(id, signal));
  const p = projekt.daten && String(projekt.daten.id) === id ? projekt.daten : null;
  const gewaehlt = suchParameter.get('abschnitt');
  // [T-06] [R-01] Reiter „Änderungen“ nur mit protokoll.lesen
  const aenderungenSehen = useDarfAenderungenSehen();
  const abschnitte = ABSCHNITTE.filter((a) => (a !== 'faktoren' || ekSehen) && (a !== 'aenderungen' || aenderungenSehen));
  const abschnitt: Abschnitt = abschnitte.includes(gewaehlt as Abschnitt) ? (gewaehlt as Abschnitt) : 'uebersicht';

  if (!p) {
    return (
      <Stack gap="md">
        <Seitenkopf titel={t('ansichten.projektDetail.titel')} />
        <Fehlerhinweis fehler={projekt.fehler} />
        {projekt.laden && <Loader aria-label={t('allgemein.laden')} />}
        {fehlerCode(projekt.fehler) === 'nicht_gefunden' && (
          <Button component={Link} to="/projekte" variant="light" w="fit-content">
            {t('projekte.zurListe')}
          </Button>
        )}
      </Stack>
    );
  }

  return (
    <Stack gap="md" data-ansicht="projektDetail">
      <Seitenkopf titel={p.name} />
      {angelegt && (
        <Alert color="green" variant="light" role="status">
          {t('projekte.angelegt', { nummer: angelegt })}
        </Alert>
      )}
      <Group gap="xs" wrap="wrap">
        <Badge variant="outline" color="gray" size="lg" data-testid="projekt-nummer" style={{ textTransform: 'none' }}>
          {p.nummer}
        </Badge>
        <Badge color={p.phase.code === 'verloren' ? 'red' : p.ist_offen ? 'blue' : 'green'} variant="light" size="lg">
          {p.phase.bezeichnung}
        </Badge>
        {p.vertriebsweg && (
          <Badge variant="outline" color="gray" style={{ textTransform: 'none' }}>
            {p.vertriebsweg.bezeichnung}
          </Badge>
        )}
      </Group>
      <Group gap="md" wrap="wrap" align="flex-end">
        <Stack gap={2} miw={220}>
          <PhasenAuswahl projekt={p} gespeichert={projekt.neuLaden} />
          {p.phase_seit && (
            <Text size="xs" c="dimmed">
              {t('projekte.felder.phaseSeit', { datum: datumAnzeigen(p.phase_seit, i18n.language) })}
            </Text>
          )}
        </Stack>
        <Stack gap={2}>
          <Text size="sm">
            {t('projekte.felder.verantwortlich')}: {p.verantwortlich ? `${p.verantwortlich.name} (${p.verantwortlich.kuerzel})` : '–'}
          </Text>
          {p.wiedervorlage_am && (
            <Text size="sm" c={p.wiedervorlage_ueberfaellig ? 'red.7' : undefined} fw={p.wiedervorlage_ueberfaellig ? 600 : undefined}>
              {t('projekte.wiedervorlageAm', { datum: datumAnzeigen(p.wiedervorlage_am, i18n.language) })}
              {p.wiedervorlage_ueberfaellig ? ` · ${t('projekte.ueberfaellig')}` : ''}
            </Text>
          )}
        </Stack>
      </Group>

      <Tabs
        key={p.id}
        value={abschnitt}
        onChange={(wert) => {
          const neu = new URLSearchParams(suchParameter);
          neu.set('abschnitt', wert ?? 'uebersicht');
          setSuchParameter(neu, { replace: true });
        }}
        keepMounted={false}
      >
        <Tabs.List style={{ overflowX: 'auto', flexWrap: 'nowrap' }}>
          {abschnitte.map((a) => (
            <Tabs.Tab key={a} value={a}>
              {t(ABSCHNITT_SCHLUESSEL[a])}
            </Tabs.Tab>
          ))}
        </Tabs.List>
        <Tabs.Panel value="uebersicht" pt="md">
          <Uebersicht p={p} gespeichert={projekt.neuLaden} />
        </Tabs.Panel>
        <Tabs.Panel value="beteiligte" pt="md">
          <Beteiligte p={p} gespeichert={projekt.neuLaden} />
        </Tabs.Panel>
        <Tabs.Panel value="angebote" pt="md">
          <AngebotListe
            bezug={{
              projekt: { id: p.id, nummer: p.nummer, name: p.name },
              firma: p.beteiligte.find((b) => b.rolle.code === 'auftraggeber')?.firma ?? null,
            }}
          />
        </Tabs.Panel>
        {ekSehen && (
          <Tabs.Panel value="faktoren" pt="md">
            <Faktoren p={p} />
          </Tabs.Panel>
        )}
        <Tabs.Panel value="provisionen" pt="md">
          <Provisionen p={p} gespeichert={projekt.neuLaden} />
        </Tabs.Panel>
        <Tabs.Panel value="bestellungen" pt="md">
          <ProjektBestellungen p={p} />
        </Tabs.Panel>
        <Tabs.Panel value="rechnungen" pt="md">
          <Rechnungen p={p} />
        </Tabs.Panel>
        <Tabs.Panel value="ausschreibungen" pt="md">
          <Ausschreibungen p={p} />
        </Tabs.Panel>
        <Tabs.Panel value="foerderungen" pt="md">
          <Foerderungen p={p} />
        </Tabs.Panel>
        <Tabs.Panel value="reklamationen" pt="md">
          <Reklamationen
            bezug={{
              projekt: { id: p.id, nummer: p.nummer, name: p.name },
              kunde: p.beteiligte.find((b) => b.rolle.code === 'auftraggeber')?.firma ?? null,
            }}
          />
        </Tabs.Panel>
        <Tabs.Panel value="dokumente" pt="md">
          <DokumentAblage bezug={{ projekt_id: p.id }} recht="projekt.bearbeiten" />
        </Tabs.Panel>
        <Tabs.Panel value="aufgaben" pt="md">
          <AufgabenListe
            bezug={{ projekt_id: p.id }}
            schluessel={`projekt-${p.id}`}
            personen={p.beteiligte.flatMap((b) => (b.ansprechpartner ? [{ id: b.ansprechpartner.person_id, name: b.ansprechpartner.name }] : []))}
          />
        </Tabs.Panel>
        <Tabs.Panel value="verlauf" pt="md">
          <ProjektVerlauf p={p} />
        </Tabs.Panel>
        {aenderungenSehen && (
          <Tabs.Panel value="aenderungen" pt="md">
            <Aenderungen objekt="projekt" objektId={p.id} />
          </Tabs.Panel>
        )}
      </Tabs>
    </Stack>
  );
}

const ABSCHNITT_SCHLUESSEL: Readonly<Record<Abschnitt, string>> = {
  uebersicht: 'projekte.abschnitte.uebersicht',
  beteiligte: 'projekte.abschnitte.beteiligte',
  angebote: 'projekte.abschnitte.angebote',
  faktoren: 'projekte.abschnitte.faktoren',
  provisionen: 'projekte.abschnitte.provisionen',
  bestellungen: 'projekte.abschnitte.bestellungen',
  rechnungen: 'projekte.abschnitte.rechnungen',
  ausschreibungen: 'projekte.abschnitte.ausschreibungen',
  foerderungen: 'projekte.abschnitte.foerderungen',
  reklamationen: 'projekte.abschnitte.reklamationen',
  dokumente: 'projekte.abschnitte.dokumente',
  aufgaben: 'projekte.abschnitte.aufgaben',
  verlauf: 'projekte.abschnitte.verlauf',
  aenderungen: 'protokoll.reiter',
};

// Firmendetail: Kopf mit Status, nächstem Kontakt, Telefon; Abschnitte Stammdaten [K-01] [K-06] [K-08]
// [K-11] [K-12], Ansprechpartner [K-05] [K-07], Projekte mit Rolle [P-02], Angebote [A-01], Bestellungen als Kunde oder Lieferant [B-01], Aufgaben und Termine [P-14], Reklamationen [P-18],
// Verlauf [K-10] [K-15], E-Mails [K-14], Dokumente [K-13], Änderungen [T-06] (nur mit protokoll.lesen).
import { Alert, Anchor, Badge, Button, Group, Loader, Stack, Tabs, Text } from '@mantine/core';
import { IconMail, IconPhone } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { useWaehlen } from '../../telefon/kontext';
import { Link, useParams, useSearchParams } from 'react-router';
import { firmaLaden } from '../../api/crm';
import { Aenderungen, useDarfAenderungenSehen } from '../../komponenten/Aenderungen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { StatusBadge } from '../../komponenten/StatusBadge';
import { datumAnzeigen, lokalesDatum } from '../../werkzeuge/datum';
import { fehlerCode } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { AngebotListe } from '../angebot/AngeboteListe';
import { AufgabenListe } from '../aufgaben/AufgabenListe';
import { BestellListe } from '../bestellung/BestellListe';
import { BestellungAnlegenKnopf } from '../bestellung/BestellungAnlegen';
import { Reklamationen } from '../reklamationen/Reklamationen';
import { AnsprechpartnerAbschnitt } from './Ansprechpartner';
import { DokumenteAbschnitt } from './Dokumente';
import { EmailsAbschnitt } from './Emails';
import { ProjekteAbschnitt } from './Projekte';
import { Stammdaten } from './Stammdaten';
import { VerlaufAbschnitt } from './Verlauf';

const ABSCHNITTE = ['stammdaten', 'ansprechpartner', 'projekte', 'angebote', 'bestellungen', 'aufgaben', 'reklamationen', 'verlauf', 'emails', 'dokumente', 'aenderungen'] as const;
type Abschnitt = (typeof ABSCHNITTE)[number];

export function FirmaDetail() {
  const { t, i18n } = useTranslation();
  const waehlen = useWaehlen();
  const { id = '' } = useParams();
  const [suchParameter, setSuchParameter] = useSearchParams();
  const firma = useAnfrage(`firma|${id}`, (signal) => firmaLaden(id, signal));
  const f = firma.daten && String(firma.daten.id) === id ? firma.daten : null;

  // [T-06] [R-01] Reiter „Änderungen“ nur mit protokoll.lesen
  const aenderungenSehen = useDarfAenderungenSehen();
  const abschnitte = ABSCHNITTE.filter((a) => a !== 'aenderungen' || aenderungenSehen);
  const gewaehlt = suchParameter.get('abschnitt');
  const abschnitt: Abschnitt = abschnitte.includes(gewaehlt as Abschnitt) ? (gewaehlt as Abschnitt) : 'stammdaten';

  if (fehlerCode(firma.fehler) === 'nicht_gefunden') {
    return (
      <Stack gap="md">
        <Seitenkopf titel={t('ansichten.firmaDetail.titel')} />
        <Fehlerhinweis fehler={firma.fehler} />
        <Button component={Link} to="/firmen" variant="light" w="fit-content">
          {t('firmaDetail.zurListe')}
        </Button>
      </Stack>
    );
  }

  if (!f) {
    return (
      <Stack gap="md">
        <Seitenkopf titel={t('ansichten.firmaDetail.titel')} />
        <Fehlerhinweis fehler={firma.fehler} />
        {firma.laden && <Loader aria-label={t('allgemein.laden')} />}
      </Stack>
    );
  }

  const faellig = f.naechster_kontakt <= lokalesDatum();

  return (
    <Stack gap="md" data-ansicht="firmaDetail">
      <Seitenkopf titel={f.name} />
      <Group gap="xs" wrap="wrap">
        <StatusBadge status={f.status} />
        {f.klassifizierung && (
          <Badge variant="outline" color="gray">
            {t('firmaDetail.klasse', { klasse: f.klassifizierung.bezeichnung })}
          </Badge>
        )}
        {f.typen.map((typ) => (
          <Badge key={typ.code} variant="outline" color="gray">
            {typ.bezeichnung}
          </Badge>
        ))}
        {!f.aktiv && <Badge color="red">{t('firmaDetail.inaktiv')}</Badge>}
      </Group>
      <Group gap="md" wrap="wrap">
        <Text size="sm" c={faellig ? 'red.7' : undefined} fw={faellig ? 600 : undefined}>
          {t('firmen.naechsterKontaktAm', { datum: datumAnzeigen(f.naechster_kontakt, i18n.language) })}
        </Text>
        {f.konzern && (
          <Text size="sm">
            {t('firmaDetail.konzern')}{' '}
            <Anchor component={Link} to={`/konzerne/${f.konzern.id}`}>
              {f.konzern.name}
            </Anchor>
          </Text>
        )}
      </Group>
      <Group gap="xs" wrap="wrap">
        {f.telefon && (
          <Button
            component="a"
            href={`tel:${f.telefon}`}
            onClick={(ev) => waehlen(ev, f.telefon ?? '', { firma_id: f.id, name: f.name })}
            leftSection={<IconPhone size={18} />} variant="light">
            {f.telefon}
          </Button>
        )}
        {f.email && (
          <Button component="a" href={`mailto:${f.email}`} leftSection={<IconMail size={18} />} variant="default">
            {f.email}
          </Button>
        )}
      </Group>
      {firma.fehler !== null && <Fehlerhinweis fehler={firma.fehler} />}
      {f.aehnliche_bestaetigt_am && (
        <Alert color="gray" variant="light" role="note">
          {t('firmaDetail.aehnlicheBestaetigt', { datum: datumAnzeigen(f.aehnliche_bestaetigt_am, i18n.language) })}
        </Alert>
      )}

      <Tabs
        key={f.id}
        value={abschnitt}
        onChange={(wert) => {
          const neu = new URLSearchParams(suchParameter);
          neu.set('abschnitt', wert ?? 'stammdaten');
          setSuchParameter(neu, { replace: true });
        }}
        keepMounted={false}
      >
        <Tabs.List style={{ overflowX: 'auto', flexWrap: 'nowrap' }}>
          <Tabs.Tab value="stammdaten">{t('firmaDetail.abschnitte.stammdaten')}</Tabs.Tab>
          <Tabs.Tab value="ansprechpartner">{t('firmaDetail.abschnitte.ansprechpartner')}</Tabs.Tab>
          <Tabs.Tab value="projekte">{t('firmaDetail.abschnitte.projekte')}</Tabs.Tab>
          <Tabs.Tab value="angebote">{t('firmaDetail.abschnitte.angebote')}</Tabs.Tab>
          <Tabs.Tab value="bestellungen">{t('firmaDetail.abschnitte.bestellungen')}</Tabs.Tab>
          <Tabs.Tab value="aufgaben">{t('firmaDetail.abschnitte.aufgaben')}</Tabs.Tab>
          <Tabs.Tab value="reklamationen">{t('firmaDetail.abschnitte.reklamationen')}</Tabs.Tab>
          <Tabs.Tab value="verlauf">{t('firmaDetail.abschnitte.verlauf')}</Tabs.Tab>
          <Tabs.Tab value="emails">{t('firmaDetail.abschnitte.emails')}</Tabs.Tab>
          <Tabs.Tab value="dokumente">{t('firmaDetail.abschnitte.dokumente')}</Tabs.Tab>
          {aenderungenSehen && <Tabs.Tab value="aenderungen">{t('protokoll.reiter')}</Tabs.Tab>}
        </Tabs.List>
        <Tabs.Panel value="stammdaten" pt="md">
          <Stammdaten firma={f} gespeichert={firma.neuLaden} />
        </Tabs.Panel>
        <Tabs.Panel value="ansprechpartner" pt="md">
          <AnsprechpartnerAbschnitt firma={f} />
        </Tabs.Panel>
        <Tabs.Panel value="projekte" pt="md">
          <ProjekteAbschnitt firma={f} />
        </Tabs.Panel>
        <Tabs.Panel value="angebote" pt="md">
          <AngebotListe bezug={{ firma: { id: f.id, name: f.name } }} />
        </Tabs.Panel>
        <Tabs.Panel value="bestellungen" pt="md">
          <BestellListe bezug={{ firma: { id: f.id, name: f.name } }} aktionen={<BestellungAnlegenKnopf vorlage={{ kunde: { id: f.id, name: f.name } }} />} />
        </Tabs.Panel>
        <Tabs.Panel value="aufgaben" pt="md">
          <AufgabenListe bezug={{ firma_id: f.id }} schluessel={`firma-${f.id}`} />
        </Tabs.Panel>
        <Tabs.Panel value="reklamationen" pt="md">
          <Reklamationen bezug={{ firma: { id: f.id, name: f.name } }} />
        </Tabs.Panel>
        <Tabs.Panel value="verlauf" pt="md">
          <VerlaufAbschnitt firma={f} />
        </Tabs.Panel>
        <Tabs.Panel value="emails" pt="md">
          <EmailsAbschnitt firma={f} />
        </Tabs.Panel>
        <Tabs.Panel value="dokumente" pt="md">
          <DokumenteAbschnitt firma={f} />
        </Tabs.Panel>
        {aenderungenSehen && (
          <Tabs.Panel value="aenderungen" pt="md">
            <Aenderungen objekt="firma" objektId={f.id} />
          </Tabs.Panel>
        )}
      </Tabs>
    </Stack>
  );
}

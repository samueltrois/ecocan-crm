// [K-12] [K-21] Leads-Eingang: Liste mit Filter nach Status und Lead-Quelle, Detail mit Verweis auf den
// Tippgeber (Kundentipp aus der Sprachnotiz), Status ändern mit firma.bearbeiten (PATCH /leads/{id}).
// [K-20] Website-Anfragen mit Dublettenhinweis (mögliche vorhandene Firmen) und „Umwandeln“.
// [R-03] Eigene Felder des Leads: Anzeige und Bearbeiten (PATCH /leads/{id}, nur geänderte Schlüssel);
// umgewandelte Leads nur lesend (PATCH ergäbe 409 lead_umgewandelt).
import { Alert, Anchor, Badge, Button, Card, Drawer, Group, Loader, NativeSelect, SimpleGrid, Stack, Text } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useWaehlen } from '../telefon/kontext';
import { Link, useSearchParams } from 'react-router';
import { leadAendern, leadLaden, leadsLaden } from '../api/crm';
import type { DublettenHinweis, LeadAusgabe, LeadStatus, UmwandlungAntwort } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { AenderungenAbschnitt } from '../komponenten/Aenderungen';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../komponenten/Seitenblaettern';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { ZusatzfelderAnzeige, ZusatzfelderEingabe } from '../komponenten/Zusatzfelder';
import { aktiveFelder, useZusatzfelderFormular } from '../werkzeuge/zusatzfelder';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { ListenSelect } from '../komponenten/ListenSelect';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import type { FirmaKurz } from '../sprachnotiz/FirmaWahl';
import { LeadUmwandeln, UmwandlungErgebnis } from './LeadUmwandeln';

const PRO_SEITE = 20;

export const LEAD_STATUS_SCHLUESSEL: Readonly<Record<LeadStatus, string>> = {
  neu: 'leads.status.neu',
  in_bearbeitung: 'leads.status.in_bearbeitung',
  umgewandelt: 'leads.status.umgewandelt',
  verworfen: 'leads.status.verworfen',
};

const STATUS_FARBE: Readonly<Record<LeadStatus, string>> = {
  neu: 'orange',
  in_bearbeitung: 'blue',
  umgewandelt: 'green',
  verworfen: 'gray',
};

const KANAL_SCHLUESSEL: Readonly<Record<string, string>> = {
  sprachnotiz: 'leads.kanal.sprachnotiz',
  mcp: 'leads.kanal.mcp',
  manuell: 'leads.kanal.manuell',
  website: 'leads.kanal.website',
  veranstaltung: 'leads.kanal.veranstaltung',
};

/** Per PATCH erlaubte Status (umgewandelt nur über Umwandeln). */
const AENDERBAR: readonly LeadStatus[] = ['neu', 'in_bearbeitung', 'verworfen'];

function leadTitel(l: LeadAusgabe): string {
  return l.firma?.name ?? l.firmenname ?? l.kontaktname ?? '';
}

function Zeile({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Stack gap={0}>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text size="sm" component="div" style={{ wordBreak: 'break-word', whiteSpace: 'pre-line' }}>
        {children}
      </Text>
    </Stack>
  );
}

const GRUND_SCHLUESSEL: Readonly<Record<string, string>> = {
  email_ansprechpartner: 'leads.dubletten.grund.email_ansprechpartner',
  email_firma: 'leads.dubletten.grund.email_firma',
  email_domain: 'leads.dubletten.grund.email_domain',
  name: 'leads.dubletten.grund.name',
};

function Dublettenhinweis({ hinweise, waehlen }: { hinweise: DublettenHinweis[]; waehlen?: (f: FirmaKurz) => void }) {
  const { t } = useTranslation();
  if (hinweise.length === 0) return null;
  return (
    <Alert color="orange" variant="light" data-testid="lead-dubletten" title={t('leads.dubletten.titel')}>
      <Stack gap={6}>
        {hinweise.map((h, i) => (
          <Group key={h.id ?? `n${i}`} gap="xs" wrap="wrap" data-testid="lead-dublette">
            {h.sichtbar && h.id !== null ? (
              <Anchor component={Link} to={`/firmen/${h.id}`} fw={600} size="sm">
                {h.name}
              </Anchor>
            ) : (
              <Text fw={600} size="sm">
                {h.name}
              </Text>
            )}
            <Text size="sm" c="dimmed">
              {[h.plz, h.ort].filter(Boolean).join(' ')}
            </Text>
            <Badge size="xs" variant="outline" color="gray">
              {t(GRUND_SCHLUESSEL[h.grund] ?? 'leads.dubletten.grund.name')}
              {h.aehnlichkeit !== null ? ` ${Math.round(h.aehnlichkeit * 100)} %` : ''}
            </Badge>
            {!h.sichtbar && (
              <Text size="xs" c="dimmed">
                {t('treffer.nichtSichtbar')}
              </Text>
            )}
            {waehlen && h.sichtbar && h.id !== null && (
              <Button size="compact-xs" variant="light" onClick={() => waehlen({ id: h.id as number, name: h.name })}>
                {t('leads.dubletten.verwenden')}
              </Button>
            )}
          </Group>
        ))}
      </Stack>
    </Alert>
  );
}

function StatusBadge({ status }: { status: LeadStatus }) {
  const { t } = useTranslation();
  return (
    <Badge variant="light" color={STATUS_FARBE[status] ?? 'gray'}>
      {t(LEAD_STATUS_SCHLUESSEL[status] ?? 'leads.status.neu')}
    </Badge>
  );
}

/** [R-03] Eigene Felder eines Leads anzeigen und (mit firma.bearbeiten) bearbeiten. */
function LeadZusatzfelder({ l, darfAendern, geaendert }: { l: LeadAusgabe; darfAendern: boolean; geaendert: () => void }) {
  const { t } = useTranslation();
  const zusatz = useZusatzfelderFormular('lead', l.zusatzfelder);
  const [offen, setOffen] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function speichern() {
    const zf = zusatz.fuerAenderung(l.zusatzfelder);
    if (!zf.ok) return;
    if (!zf.diff) {
      setOffen(false);
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      await leadAendern(l.id, { zusatzfelder: zf.diff });
      setOffen(false);
      zusatz.zuruecksetzen();
      geaendert();
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  if (offen) {
    return (
      <Stack gap="xs" data-testid="lead-zusatz-bearbeiten">
        <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} />
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end" gap="xs">
          <Button
            variant="default"
            onClick={() => {
              setOffen(false);
              zusatz.zuruecksetzen();
              setFehler(null);
            }}
          >
            {t('allgemein.abbrechen')}
          </Button>
          <Button onClick={() => void speichern()} loading={sendet}>
            {t('allgemein.speichern')}
          </Button>
        </Group>
      </Stack>
    );
  }
  return (
    <Stack gap="xs">
      <ZusatzfelderAnzeige definitionen={zusatz.definitionen} laden={zusatz.laden} werte={l.zusatzfelder} inaktiv={l.zusatzfelder_inaktiv} fehlend={l.zusatzfelder_fehlend} />
      {darfAendern && aktiveFelder(zusatz.definitionen).length > 0 && (
        <Button size="xs" variant="subtle" w="fit-content" px={0} onClick={() => setOffen(true)}>
          {t('zusatzfelder.bearbeiten')}
        </Button>
      )}
    </Stack>
  );
}

function LeadDetail({ id, geaendert }: { id: string; geaendert: () => void }) {
  const { t, i18n } = useTranslation();
  const waehlen = useWaehlen();
  const { hatEinesDerRechte } = useAuth();
  const darfAendern = hatEinesDerRechte(['firma.bearbeiten']);
  const lead = useAnfrage(`lead|${id}`, (signal) => leadLaden(id, signal));
  const [status, setStatus] = useState<string | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const [gespeichert, setGespeichert] = useState(false);
  const [umwandeln, setUmwandeln] = useState<{ firma: FirmaKurz | null } | null>(null);
  const [umgewandelt, setUmgewandelt] = useState<UmwandlungAntwort | null>(null);
  const l = lead.daten && String(lead.daten.id) === id ? lead.daten : null;

  if (!l) {
    return (
      <Stack>
        <Fehlerhinweis fehler={lead.fehler} />
        {lead.laden && <Loader aria-label={t('allgemein.laden')} />}
      </Stack>
    );
  }

  const gewaehlt = status ?? l.status;
  const darfUmwandeln = darfAendern && (l.status === 'neu' || l.status === 'in_bearbeitung');

  async function speichern(lead: LeadAusgabe) {
    if (!AENDERBAR.includes(gewaehlt as LeadStatus)) return;
    setSendet(true);
    setFehler(null);
    setGespeichert(false);
    try {
      await leadAendern(lead.id, { status: gewaehlt as 'neu' | 'in_bearbeitung' | 'verworfen' });
      setStatus(null);
      setGespeichert(true);
      geaendert();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Stack gap="sm" data-testid="lead-detail">
      <Group gap="xs" wrap="wrap">
        <StatusBadge status={l.status} />
        <Badge variant="outline" color="gray">
          {l.quelle.bezeichnung}
        </Badge>
        <Badge variant="outline" color="gray">
          {t(KANAL_SCHLUESSEL[l.kanal] ?? 'leads.kanal.sonstiger')}
        </Badge>
      </Group>
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
        {(l.firma || l.firmenname) && (
          <Zeile label={t('leads.felder.firma')}>
            {l.firma ? (
              <Anchor component={Link} to={`/firmen/${l.firma.id}`}>
                {l.firma.name}
              </Anchor>
            ) : (
              l.firmenname
            )}
          </Zeile>
        )}
        {l.kontaktname && <Zeile label={t('leads.felder.kontakt')}>{l.kontaktname}</Zeile>}
        {l.telefon && (
          <Zeile label={t('leads.felder.telefon')}>
            <Anchor href={`tel:${l.telefon}`} onClick={(ev) => waehlen(ev, l.telefon ?? '', { firma_id: l.firma?.id, name: l.firma?.name ?? l.firmenname ?? undefined })}>
              {l.telefon}
            </Anchor>
          </Zeile>
        )}
        {l.email && (
          <Zeile label={t('leads.felder.email')}>
            <Anchor href={`mailto:${l.email}`}>{l.email}</Anchor>
          </Zeile>
        )}
        {(l.tippgeber_firma || l.tippgeber_person) && (
          <Zeile label={t('leads.felder.tippgeber')}>
            <Group gap="xs" wrap="wrap">
              {l.tippgeber_firma && (
                <Anchor component={Link} to={`/firmen/${l.tippgeber_firma.id}`} data-testid="tippgeber-firma">
                  {l.tippgeber_firma.name}
                </Anchor>
              )}
              {l.tippgeber_person && (
                <Anchor component={Link} to={`/personen/${l.tippgeber_person.id}`} data-testid="tippgeber-person">
                  {l.tippgeber_person.name}
                </Anchor>
              )}
            </Group>
          </Zeile>
        )}
        <Zeile label={t('leads.felder.eingang')}>{zeitpunktAnzeigen(l.eingang_am, i18n.language)}</Zeile>
        {l.erstellt_von && <Zeile label={t('leads.felder.erfasstVon')}>{l.erstellt_von.name}</Zeile>}
        {l.zugewiesen_an && <Zeile label={t('leads.felder.zugewiesen')}>{l.zugewiesen_an.name}</Zeile>}
      </SimpleGrid>
      {l.nachricht && <Zeile label={t('leads.felder.nachricht')}>{l.nachricht}</Zeile>}
      <LeadZusatzfelder
        key={l.geaendert_am}
        l={l}
        darfAendern={darfAendern && l.status !== 'umgewandelt'}
        geaendert={() => {
          lead.neuLaden();
          geaendert();
        }}
      />
      <Dublettenhinweis
        hinweise={l.dubletten_hinweis ?? []}
        waehlen={darfUmwandeln ? (f) => setUmwandeln({ firma: f }) : undefined}
      />
      {umgewandelt && <UmwandlungErgebnis antwort={umgewandelt} />}
      {darfUmwandeln && !umwandeln && (
        <Group>
          <Button onClick={() => setUmwandeln({ firma: null })}>{t('leads.umwandeln.knopf')}</Button>
        </Group>
      )}
      {darfUmwandeln && umwandeln && (
        <LeadUmwandeln
          key={umwandeln.firma?.id ?? 'neu'}
          lead={l}
          vorgewaehlt={umwandeln.firma}
          fertig={(antwort) => {
            setUmwandeln(null);
            setUmgewandelt(antwort);
            lead.neuLaden();
            geaendert();
          }}
        />
      )}

      {gespeichert && (
        <Alert color="green" variant="light" role="status">
          {t('leads.statusGespeichert')}
        </Alert>
      )}
      <Fehlerhinweis fehler={fehler} />
      {darfAendern && l.status !== 'umgewandelt' && (
        <Group align="flex-end" gap="xs" wrap="wrap">
          <NativeSelect
            label={t('leads.statusAendern')}
            data={AENDERBAR.map((s) => ({ value: s, label: t(LEAD_STATUS_SCHLUESSEL[s]) }))}
            value={gewaehlt}
            onChange={(e) => {
              setStatus(e.currentTarget.value);
              setGespeichert(false);
            }}
            w={220}
          />
          <Button onClick={() => void speichern(l)} loading={sendet} disabled={gewaehlt === l.status}>
            {t('allgemein.speichern')}
          </Button>
        </Group>
      )}
      {/* [T-06] [R-01] Änderungen am Lead, nur mit protokoll.lesen; in der Seitenleiste als Karten */}
      <AenderungenAbschnitt key={l.id} objekt="lead" objektId={l.id} alsKarten />
    </Stack>
  );
}

export function Leads() {
  const { t, i18n } = useTranslation();
  const auswahl = useAuswahl();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [suchParameter, setSuchParameter] = useSearchParams();
  const status = suchParameter.get('status') ?? 'neu';
  const quelle = suchParameter.get('quelle') ?? '';
  const seite = Number(suchParameter.get('seite') ?? '1') || 1;
  const detailId = suchParameter.get('lead');

  const serverStatus = status === 'alle' ? undefined : status;
  const liste = useAnfrage(`leads|${serverStatus ?? ''}|${quelle}|${seite}`, (signal) =>
    leadsLaden({ status: serverStatus, quelle: quelle || undefined, seite, pro_seite: PRO_SEITE }, signal),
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

  const statusOptionen = [
    { value: 'neu', label: t('leads.status.neu') },
    { value: 'in_bearbeitung', label: t('leads.status.in_bearbeitung') },
    { value: 'umgewandelt', label: t('leads.status.umgewandelt') },
    { value: 'verworfen', label: t('leads.status.verworfen') },
    { value: 'alle', label: t('allgemein.alle') },
  ];

  return (
    <Stack gap="md" data-ansicht="leads">
      <Seitenkopf titel={t('ansichten.leads.titel')} />
      <Text size="sm" c="dimmed">
        {t('leads.hinweis')}
      </Text>
      <SimpleGrid cols={{ base: 1, sm: 2 }} maw={560}>
        <NativeSelect
          label={t('leads.filter.status')}
          data={statusOptionen}
          value={status}
          onChange={(e) => setzen({ status: e.currentTarget.value === 'neu' ? null : e.currentTarget.value, seite: null })}
        />
        <ListenSelect
          laedt={auswahl.erstLaden}
          label={t('leads.filter.quelle')}
          data={[{ value: '', label: t('allgemein.alle') }, ...auswahl.optionen('lead_quelle')]}
          value={quelle}
          onChange={(e) => setzen({ quelle: e.currentTarget.value, seite: null })}
        />
      </SimpleGrid>
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('leads.leer')}</Text>}
      <Stack gap="sm">
        {eintraege.map((l) => (
          <Card
            key={l.id}
            withBorder
            padding="sm"
            radius="md"
            data-testid="lead"
            component="button"
            type="button"
            onClick={() => setzen({ lead: String(l.id) })}
            style={{ textAlign: 'left', cursor: 'pointer' }}
            aria-label={t('leads.oeffnen', { name: leadTitel(l) })}
          >
            <Stack gap={4}>
              <Group justify="space-between" wrap="nowrap" align="flex-start">
                <Text fw={600} style={{ wordBreak: 'break-word' }}>
                  {leadTitel(l)}
                </Text>
                <StatusBadge status={l.status} />
              </Group>
              <Group gap="xs" wrap="wrap">
                <Badge variant="outline" color="gray" size="sm">
                  {l.quelle.bezeichnung}
                </Badge>
                <Text size="xs" c="dimmed">
                  {zeitpunktAnzeigen(l.eingang_am, i18n.language)}
                </Text>
              </Group>
              {l.tippgeber_firma && (
                <Text size="sm">{t('leads.tippVon', { name: l.tippgeber_firma.name })}</Text>
              )}
              {l.nachricht && (
                <Text size="sm" c="dimmed" lineClamp={2}>
                  {l.nachricht}
                </Text>
              )}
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
      <Drawer
        opened={detailId !== null}
        onClose={() => setzen({ lead: null })}
        position={istHandy ? 'bottom' : 'right'}
        size={istHandy ? '90%' : 'lg'}
        title={t('leads.detailTitel')}
      >
        {detailId !== null && <LeadDetail key={detailId} id={detailId} geaendert={liste.neuLaden} />}
      </Drawer>
    </Stack>
  );
}

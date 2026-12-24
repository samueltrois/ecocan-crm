// [B-01] [B-02] Bestellung-Detail (§13.13): Kopf mit Nummer, Kunde, Lieferant, Projekt (oder „ohne Projekt“), Herkunft
// „aus Angebot A-…“, Verkäufer, Datum, Konditionen, VK, EK/Marge (nur preise.ek_sehen, R-02), Wert je Projekt,
// Lieferungen, Rechnungen, Dokumente. Bearbeiten, „Stornieren“ mit Pflicht-Grund (nur ohne Lieferungen),
// Status „vollständig geliefert“ / „wieder offen“. Hinweise der API: typ_kunde_ergaenzt, projekt_phase_pruefen.
import { Alert, Anchor, Badge, Button, Card, Group, Loader, Modal, SimpleGrid, Stack, Table, Text, Textarea, Title } from '@mantine/core';
import { IconBan, IconCheck, IconPencil, IconRotate } from '@tabler/icons-react';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useParams } from 'react-router';
import { bestellungAendern, bestellungLaden, bestellungStornieren } from '../../api/bestellungen';
import type { Bestellung } from '../../api/typenBestellung';
import { useAuth } from '../../auth/kontext';
import { AenderungenAbschnitt } from '../../komponenten/Aenderungen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { datumAnzeigen } from '../../werkzeuge/datum';
import { fehlerCode } from '../../werkzeuge/fehler';
import { geschaeftsjahrKurz } from '../../werkzeuge/geschaeftsjahr';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { DokumentAblage } from '../firma/Dokumente';
import { PhaseSetzenDialog } from '../projekt/PhasenWechsel';
import { betragAnzeigen, PHASE_AUFTRAG } from '../projekt/werkzeug';
import type { AngelegtZustand } from './BestellungAnlegen';
import { BestellungFormular } from './BestellungFormular';
import { ZusatzfelderAnzeige } from '../../komponenten/Zusatzfelder';
import { useFelddefinitionen } from '../../werkzeuge/zusatzfelder';
import { Lieferungen } from './Lieferungen';
import { EkBetrag, LieferantName, LieferstatusBadge, margeText } from './teile';

const HINWEIS_SCHLUESSEL: Readonly<Record<string, string>> = {
  typ_kunde_ergaenzt: 'bestellungen.hinweise.typ_kunde_ergaenzt',
  projekt_phase_pruefen: 'bestellungen.hinweise.projekt_phase_pruefen',
};

function Zeile({ titel, children }: { titel: string; children: ReactNode }) {
  return (
    <Stack gap={0}>
      <Text size="xs" c="dimmed">
        {titel}
      </Text>
      <Text size="sm" component="div" style={{ wordBreak: 'break-word' }}>
        {children}
      </Text>
    </Stack>
  );
}

function StornoDialog({ b, schliessen, fertig }: { b: Bestellung; schliessen: () => void; fertig: (b: Bestellung) => void }) {
  const { t } = useTranslation();
  const [grund, setGrund] = useState('');
  const [pflicht, setPflicht] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  async function stornieren() {
    if (!grund.trim()) {
      setPflicht(true);
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      fertig(await bestellungStornieren(b.id, grund.trim()));
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }
  return (
    <Modal opened onClose={schliessen} title={t('bestellungen.storno.titel', { nummer: b.nummer })} centered>
      <Stack gap="sm" data-testid="storno-dialog">
        <Text size="sm">{t('bestellungen.storno.erklaerung')}</Text>
        <Textarea
          label={t('bestellungen.storno.grund')}
          autosize
          minRows={2}
          value={grund}
          onChange={(e) => {
            setGrund(e.currentTarget.value);
            setPflicht(false);
          }}
          error={pflicht ? t('bestellungen.storno.grundPflicht') : undefined}
          withAsterisk
        />
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={schliessen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button color="red" loading={sendet} onClick={() => void stornieren()}>
            {t('bestellungen.storno.bestaetigen')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

export function BestellungDetail() {
  const { t, i18n } = useTranslation();
  const s = i18n.language;
  const { id = '' } = useParams();
  const location = useLocation();
  const angelegt = location.state as AngelegtZustand | null;
  const { hatEinesDerRechte } = useAuth();
  const darf = hatEinesDerRechte(['bestellung.bearbeiten']);
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const darfProjekt = hatEinesDerRechte(['projekt.bearbeiten']);
  const geladen = useAnfrage(`bestellung|${id}`, (signal) => bestellungLaden(id, signal));
  const [neu, setNeu] = useState<Bestellung | null>(null);
  const [hinweise, setHinweise] = useState<string[]>(angelegt?.hinweise ?? []);
  const [bearbeiten, setBearbeiten] = useState(false);
  const [storno, setStorno] = useState(false);
  const [statusFehler, setStatusFehler] = useState<unknown>(null);
  const [phaseOffen, setPhaseOffen] = useState(false);
  const [phaseGesetzt, setPhaseGesetzt] = useState(false);
  const { definitionen: zusatzFelder, laden: felderLaden } = useFelddefinitionen('bestellung');

  const kandidat = neu && String(neu.id) === id && (!geladen.daten || neu.geaendert_am >= geladen.daten.geaendert_am) ? neu : geladen.daten;
  const b = kandidat && String(kandidat.id) === id ? kandidat : null;

  if (!b) {
    return (
      <Stack gap="md">
        <Seitenkopf titel={t('ansichten.bestellungDetail.titel')} />
        <Fehlerhinweis fehler={geladen.fehler} />
        {geladen.laden && <Loader aria-label={t('allgemein.laden')} />}
        {fehlerCode(geladen.fehler) === 'nicht_gefunden' && (
          <Button component={Link} to="/bestellungen" variant="light" w="fit-content">
            {t('bestellungen.zurListe')}
          </Button>
        )}
      </Stack>
    );
  }

  function uebernehmen(x: Bestellung) {
    setNeu(x);
    if (x.hinweise && x.hinweise.length > 0) setHinweise(x.hinweise);
  }

  async function statusSetzen(status: 'offen' | 'geliefert') {
    if (!b) return;
    setStatusFehler(null);
    try {
      uebernehmen(await bestellungAendern(b.id, { status }));
    } catch (err) {
      setStatusFehler(err);
    }
  }

  const storniert = b.status === 'storniert';
  const mitLieferungen = b.anzahl_lieferungen > 0;

  return (
    <Stack gap="md" data-ansicht="bestellungDetail">
      <Seitenkopf
        titel={t('bestellungen.titelMitNummer', { nummer: b.nummer })}
        aktionen={
          darf ? (
            <Group gap="xs" wrap="wrap">
              <Button variant="light" leftSection={<IconPencil size={16} />} onClick={() => setBearbeiten(true)}>
                {storniert ? t('bestellungen.notizBearbeiten') : t('allgemein.bearbeiten')}
              </Button>
              {b.status === 'offen' && mitLieferungen && (
                <Button variant="light" color="green" leftSection={<IconCheck size={16} />} onClick={() => void statusSetzen('geliefert')}>
                  {t('bestellungen.status.alsGeliefert')}
                </Button>
              )}
              {b.status === 'geliefert' && (
                <Button variant="light" leftSection={<IconRotate size={16} />} onClick={() => void statusSetzen('offen')}>
                  {t('bestellungen.status.wiederOffen')}
                </Button>
              )}
              {b.status === 'offen' && (
                <Button variant="light" color="red" leftSection={<IconBan size={16} />} onClick={() => setStorno(true)} disabled={mitLieferungen}>
                  {t('bestellungen.storno.knopf')}
                </Button>
              )}
            </Group>
          ) : undefined
        }
      />
      {angelegt?.angelegt === b.nummer && (
        <Alert color="green" variant="light" role="status">
          {t('bestellungen.angelegt', { nummer: b.nummer })}
        </Alert>
      )}
      {hinweise.map((h) => (
        <Alert key={h} color="blue" variant="light" role="status" data-testid={`hinweis-${h}`} withCloseButton onClose={() => setHinweise((alt) => alt.filter((x) => x !== h))}>
          <Stack gap="xs">
            <Text size="sm">{t(HINWEIS_SCHLUESSEL[h] ?? 'bestellungen.hinweise.allgemein', { kunde: b.kunde.name, projekt: b.projekt?.name ?? '' })}</Text>
            {h === 'projekt_phase_pruefen' && b.projekt && darfProjekt && !phaseGesetzt && (
              <Button size="xs" variant="light" w="fit-content" onClick={() => setPhaseOffen(true)}>
                {t('bestellungen.hinweise.aufAuftrag')}
              </Button>
            )}
            {h === 'projekt_phase_pruefen' && phaseGesetzt && <Text size="sm">{t('bestellungen.hinweise.aufAuftragGesetzt')}</Text>}
          </Stack>
        </Alert>
      ))}
      {mitLieferungen && b.status === 'offen' && darf && (
        <Text size="xs" c="dimmed">
          {t('bestellungen.storno.nurOhneLieferungen')}
        </Text>
      )}
      <Fehlerhinweis fehler={statusFehler} />
      {storniert && (
        <Alert color="gray" variant="light" role="note" data-testid="storniert">
          {t('bestellungen.storno.storniertMitGrund', { grund: b.storno_grund ?? '' })}
        </Alert>
      )}
      <Group gap="xs" wrap="wrap">
        <Badge variant="outline" color="gray" size="lg" style={{ textTransform: 'none' }} data-testid="bestellnummer">
          {b.nummer}
        </Badge>
        <LieferstatusBadge status={b.lieferstatus} />
        <Badge variant="outline" color="gray" style={{ textTransform: 'none' }}>
          {t('bestellungen.gj', { gj: geschaeftsjahrKurz(b.geschaeftsjahr) })}
        </Badge>
        {b.angebot && (
          <Text size="sm">
            {t('bestellungen.ausAngebot')}{' '}
            <Anchor component={Link} to={`/angebote/${b.angebot.id}`}>
              {b.angebot.nummer}
            </Anchor>
          </Text>
        )}
      </Group>
      <Card withBorder padding="sm" radius="md">
        <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }} spacing="sm">
          <Zeile titel={t('bestellungen.felder.kunde')}>
            <Anchor component={Link} to={`/firmen/${b.kunde.id}`}>
              {b.kunde.name}
            </Anchor>
          </Zeile>
          <Zeile titel={t('bestellungen.felder.lieferant')}>
            <LieferantName lieferant={b.lieferant} />
          </Zeile>
          <Zeile titel={t('bestellungen.felder.projekt')}>
            {b.projekt ? (
              <Anchor component={Link} to={`/projekte/${b.projekt.id}`}>
                {b.projekt.nummer} {b.projekt.name}
              </Anchor>
            ) : (
              t('bestellungen.ohneProjekt')
            )}
          </Zeile>
          <Zeile titel={t('bestellungen.felder.verkaeufer')}>{b.verkaeufer ? `${b.verkaeufer.name} (${b.verkaeufer.kuerzel})` : '–'}</Zeile>
          <Zeile titel={t('bestellungen.felder.bestelldatum')}>{datumAnzeigen(b.bestelldatum, s)}</Zeile>
          <Zeile titel={t('bestellungen.felder.liefertermin')}>{datumAnzeigen(b.liefertermin, s) || '–'}</Zeile>
          <Zeile titel={t('bestellungen.felder.konditionen')}>{b.konditionen || '–'}</Zeile>
          <Zeile titel={t('bestellungen.felder.vk')}>{betragAnzeigen(b.vk_netto, s) || '–'}</Zeile>
          {ekSehen && (
            <Zeile titel={t('bestellungen.felder.ek')}>
              <EkBetrag wert={b.ek_netto} />
            </Zeile>
          )}
          {ekSehen && <Zeile titel={t('bestellungen.felder.marge')}>{margeText(b.marge_eur, b.marge_pct, s)}</Zeile>}
          <Zeile titel={t('bestellungen.felder.aufgeteilt')}>
            {t('bestellungen.aufgeteiltVk', { betrag: betragAnzeigen(b.vk_aufgeteilt, s) })}
            {ekSehen && b.ek_aufgeteilt !== undefined ? ` · ${t('bestellungen.aufgeteiltEk', { betrag: betragAnzeigen(b.ek_aufgeteilt, s) })}` : ''}
          </Zeile>
          {b.letzte_lieferung && <Zeile titel={t('bestellungen.felder.letzteLieferung')}>{datumAnzeigen(b.letzte_lieferung, s)}</Zeile>}
        </SimpleGrid>
        {b.notiz && (
          <Text size="sm" mt="sm" style={{ whiteSpace: 'pre-wrap' }} data-testid="bestellung-notiz">
            {b.notiz}
          </Text>
        )}
        {/* [R-03] eigene Felder */}
        <Stack mt="sm" gap={0}>
          <ZusatzfelderAnzeige definitionen={zusatzFelder} laden={felderLaden} werte={b.zusatzfelder} inaktiv={b.zusatzfelder_inaktiv} fehlend={b.zusatzfelder_fehlend} />
        </Stack>
      </Card>

      {b.projektwerte.length > 0 && (
        <Stack gap="xs" data-testid="projektwerte">
          <Title order={2} size="h5">
            {t('bestellungen.projektwerte.titel')}
          </Title>
          {b.projektwerte.map((w, i) => (
            <Group key={`${w.projekt?.id ?? 'ohne'}-${w.herkunft}-${i}`} justify="space-between" gap="xs" wrap="wrap" data-testid="projektwert">
              <Text size="sm">
                {w.projekt ? `${w.projekt.nummer} ${w.projekt.name}` : t('bestellungen.ohneProjekt')}{' '}
                <Text span size="xs" c="dimmed">
                  {w.herkunft === 'anteil' ? t('bestellungen.projektwerte.anteil') : t('bestellungen.projektwerte.rest')}
                </Text>
              </Text>
              <Text size="sm" fw={600}>
                {betragAnzeigen(w.vk_netto, s) || '–'}
                {ekSehen && w.ek_netto !== undefined && w.ek_netto !== null ? ` · ${t('bestellungen.projektwerte.ek', { betrag: betragAnzeigen(w.ek_netto, s) })}` : ''}
              </Text>
            </Group>
          ))}
        </Stack>
      )}

      <Lieferungen bestellung={b} geaendert={() => {
        setNeu(null);
        geladen.neuLaden();
      }} />

      <Stack gap="xs" data-testid="bestellung-rechnungen">
        <Title order={2} size="h5">
          {t('bestellungen.rechnungen.titel')}
        </Title>
        {b.rechnungen.length === 0 ? (
          <Text size="sm" c="dimmed">
            {t('bestellungen.rechnungen.leer')}
          </Text>
        ) : (
          <Table.ScrollContainer minWidth={420}>
            <Table verticalSpacing="xs">
              <Table.Tbody>
                {b.rechnungen.map((r) => (
                  <Table.Tr key={r.id}>
                    <Table.Td>{r.art === 'eingang' ? t('bestellungen.rechnungen.eingang') : t('bestellungen.rechnungen.ausgang')}</Table.Td>
                    <Table.Td>{r.nummer}</Table.Td>
                    <Table.Td>{datumAnzeigen(r.rechnungsdatum, s)}</Table.Td>
                    <Table.Td ta="right">{betragAnzeigen(r.betrag_netto, s)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Stack>

      <Stack gap="xs">
        <Title order={2} size="h5">
          {t('bestellungen.dokumente', { anzahl: b.dokumente })}
        </Title>
        <DokumentAblage bezug={{ bestellung_id: b.id }} recht="bestellung.bearbeiten" />
      </Stack>

      {/* [T-06] [R-01] [R-02] Änderungen an Bestellung und Lieferungen, nur mit protokoll.lesen; ek_netto ohne preise.ek_sehen fehlt */}
      <AenderungenAbschnitt key={b.id} objekt="bestellung" objektId={b.id} />

      <Modal opened={bearbeiten} onClose={() => setBearbeiten(false)} title={t('bestellungen.bearbeitenTitel', { nummer: b.nummer })} size="lg" centered>
        {bearbeiten && (
          <BestellungFormular
            bestellung={b}
            abbrechen={() => setBearbeiten(false)}
            fertig={(x) => {
              setBearbeiten(false);
              uebernehmen(x);
            }}
          />
        )}
      </Modal>
      {storno && (
        <StornoDialog
          b={b}
          schliessen={() => setStorno(false)}
          fertig={(x) => {
            setStorno(false);
            uebernehmen(x);
          }}
        />
      )}
      {phaseOffen && b.projekt && (
        <PhaseSetzenDialog
          projektId={b.projekt.id}
          ziel={PHASE_AUFTRAG}
          schliessen={() => setPhaseOffen(false)}
          gespeichert={() => {
            setPhaseOffen(false);
            setPhaseGesetzt(true);
          }}
        />
      )}
    </Stack>
  );
}

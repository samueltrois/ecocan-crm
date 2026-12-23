// [R-01] [R-02] [R-03] Benutzer-Detail (§14.1, §14.2): Stammdaten, Zugang (deaktivieren, Passwort setzen, Login
// entfernen), Rollenvorlage wechseln mit Vorschau, oben „Sichtbarkeit und Sonderrechte“ (firma.lesen_alle,
// preise.ek_sehen, felder.verwalten), darunter alle Rechte als Akkordeon mit drei Stufen (wie Vorlage / zusätzlich /
// entzogen). Gespeichert wird immer die vollständige Liste der Abweichungen (PUT ersetzt alle).
// 409 letzter_admin erscheint an dem Bedienelement, das ihn ausgelöst hat (details.grund).
import {
  Accordion,
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Modal,
  NativeSelect,
  PasswordInput,
  SegmentedControl,
  Stack,
  Switch,
  Text,
  Title,
} from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconAlertTriangle, IconArrowLeft, IconInfoCircle, IconPencil } from '@tabler/icons-react';
import type { TFunction } from 'i18next';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import {
  benutzerAendern,
  benutzerLaden,
  benutzerRechteSetzen,
  rollenvorlagenLaden,
  type BenutzerAenderung,
  type BenutzerAusgabe,
  type RechtDetail,
} from '../../api/verwaltung';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { BenutzerFormular } from './BenutzerFormular';
import {
  abweichungenAusZustand,
  istAn,
  rechtGruppe,
  SONDERRECHTE,
  vorschauVorlagenwechsel,
  zustaendeAusDetail,
  zustandFuerSchalter,
  type RechtZustand,
} from './rechteZustand';

/** Namen der Rechte-Gruppen (Vorsilbe vor dem Punkt); unbekannte Vorsilben erscheinen wie sie sind. */
const GRUPPEN: Readonly<Record<string, string>> = {
  firma: 'verwaltung.rechte.gruppen.firma',
  person: 'verwaltung.rechte.gruppen.person',
  projekt: 'verwaltung.rechte.gruppen.projekt',
  angebot: 'verwaltung.rechte.gruppen.angebot',
  bestellung: 'verwaltung.rechte.gruppen.bestellung',
  preise: 'verwaltung.rechte.gruppen.preise',
  auswertung: 'verwaltung.rechte.gruppen.auswertung',
  bericht: 'verwaltung.rechte.gruppen.bericht',
  mailing: 'verwaltung.rechte.gruppen.mailing',
  textvorlagen: 'verwaltung.rechte.gruppen.textvorlagen',
  benutzer: 'verwaltung.rechte.gruppen.benutzer',
  einstellungen: 'verwaltung.rechte.gruppen.einstellungen',
  felder: 'verwaltung.rechte.gruppen.felder',
  protokoll: 'verwaltung.rechte.gruppen.protokoll',
  dsgvo: 'verwaltung.rechte.gruppen.dsgvo',
  import: 'verwaltung.rechte.gruppen.import',
};

/** Eigene Bezeichnungen der drei Schalter (§14.1). */
const SONDER_TEXT: Readonly<Record<string, string>> = {
  'firma.lesen_alle': 'verwaltung.rechte.sonder.firma_lesen_alle',
  'preise.ek_sehen': 'verwaltung.rechte.sonder.preise_ek_sehen',
  'felder.verwalten': 'verwaltung.rechte.sonder.felder_verwalten',
};

/** Hinweise der API (Feld `hinweise`) -> Text. */
function hinweisText(t: TFunction, h: string): string {
  const [art, rest = ''] = h.split(':');
  if (art === 'abweichung_ueberfluessig') return t('verwaltung.rechte.hinweisUeberfluessig', { recht: rest });
  if (art === 'abweichungen_bereinigt') return t('verwaltung.rechte.hinweisBereinigt', { rechte: rest.split(',').join(', ') });
  return h;
}

/**
 * 409 letzter_admin (§14.2): Jede Aktion hat ihren eigenen Fehlerzustand, der Fehler erscheint also an ihrem
 * Bedienelement. details.grund (deaktivieren, login_entfernen, rollenvorlage, recht_entzogen) ergänzt den Text.
 */
function LetzterAdminFehler({ fehler }: { fehler: unknown }) {
  const { t } = useTranslation();
  if (fehlerCode(fehler) !== 'letzter_admin') return <Fehlerhinweis fehler={fehler} />;
  const grund = fehlerDetails(fehler).grund;
  const schluessel = typeof grund === 'string' ? GRUND[grund] : undefined;
  return (
    <Fehlerhinweis fehler={fehler}>
      {schluessel && (
        <Text size="sm" mt={4} data-testid="letzter-admin-grund">
          {t(schluessel)}
        </Text>
      )}
    </Fehlerhinweis>
  );
}

const GRUND: Readonly<Record<string, string>> = {
  deaktivieren: 'verwaltung.benutzer.grund.deaktivieren',
  login_entfernen: 'verwaltung.benutzer.grund.login_entfernen',
  rollenvorlage: 'verwaltung.benutzer.grund.rollenvorlage',
  recht_entzogen: 'verwaltung.benutzer.grund.recht_entzogen',
};

function LetzterAdmin({ b }: { b: BenutzerAusgabe }) {
  const { t } = useTranslation();
  if (!b.ist_letzter_admin) return null;
  return (
    <Text size="xs" c="orange.8" data-testid="letzter-admin-hinweis">
      {t('verwaltung.benutzer.letzterAdminHinweis')}
    </Text>
  );
}

function Abschnitt({ titel, children, testId }: { titel: string; children: ReactNode; testId?: string }) {
  return (
    <Card withBorder padding="md" radius="md" data-testid={testId}>
      <Stack gap="sm">
        <Title order={2} size="h4">
          {titel}
        </Title>
        {children}
      </Stack>
    </Card>
  );
}

function RechtZeile({
  d,
  zustand,
  setzen,
  geaendert,
}: {
  d: RechtDetail;
  zustand: RechtZustand;
  setzen: (z: RechtZustand) => void;
  geaendert: boolean;
}) {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const optionen = [
    { value: 'vorlage', label: t('verwaltung.rechte.wieVorlage') },
    ...(d.vorlage ? [{ value: 'entzogen', label: t('verwaltung.rechte.entzogen') }] : [{ value: 'zusaetzlich', label: t('verwaltung.rechte.zusaetzlich') }]),
  ];
  const abweichend = zustand !== 'vorlage';
  const an = istAn(d, zustand);
  return (
    <Stack
      gap={4}
      p="xs"
      data-testid={`recht-${d.code}`}
      data-abweichung={abweichend ? zustand : 'keine'}
      style={{
        borderLeft: `4px solid var(--mantine-color-${abweichend ? (zustand === 'zusaetzlich' ? 'teal' : 'red') : 'gray'}-${abweichend ? 6 : 2})`,
      }}
    >
      <Group justify="space-between" gap="xs" wrap="wrap">
        <Stack gap={0}>
          <Text size="sm" fw={500}>
            {d.bezeichnung}
          </Text>
          <Text size="xs" c="dimmed">
            {d.code} · {d.kennungen}
          </Text>
        </Stack>
        <SegmentedControl
          size="xs"
          value={zustand}
          onChange={(v) => setzen(v as RechtZustand)}
          data={optionen}
          aria-label={t('verwaltung.rechte.zustandVon', { recht: d.bezeichnung })}
          fullWidth={istHandy}
        />
      </Group>
      <Group gap="xs">
        <Text size="xs">{t(d.vorlage ? 'verwaltung.rechte.ausVorlageJa' : 'verwaltung.rechte.ausVorlageNein')}</Text>
        <Badge size="sm" variant="light" color={an ? 'green' : 'gray'} style={{ textTransform: 'none' }} data-testid="wirksam">
          {t(an ? 'verwaltung.rechte.wirksamJa' : 'verwaltung.rechte.wirksamNein')}
        </Badge>
        {abweichend && (
          <Badge size="sm" variant="light" color={zustand === 'zusaetzlich' ? 'teal' : 'red'} style={{ textTransform: 'none' }}>
            {t(zustand === 'zusaetzlich' ? 'verwaltung.rechte.zusaetzlich' : 'verwaltung.rechte.entzogen')}
          </Badge>
        )}
        {geaendert && (
          <Badge size="sm" variant="outline" color="orange" style={{ textTransform: 'none' }}>
            {t('verwaltung.rechte.ungespeichert')}
          </Badge>
        )}
      </Group>
    </Stack>
  );
}

function Rechte({ b, aktualisiert }: { b: BenutzerAusgabe; aktualisiert: (neu: BenutzerAusgabe) => void }) {
  const { t } = useTranslation();
  const detail = b.rechte_detail ?? [];
  const gespeichert = zustaendeAusDetail(detail);
  const [entwurf, setEntwurf] = useState<Record<string, RechtZustand> | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const zustand = entwurf ?? gespeichert;
  const geaendert = (code: string) => (zustand[code] ?? 'vorlage') !== (gespeichert[code] ?? 'vorlage');
  const dirty = detail.some((d) => geaendert(d.code));

  const setzen = (code: string, z: RechtZustand) => {
    setEntwurf({ ...zustand, [code]: z });
  };

  async function speichern() {
    setSendet(true);
    setFehler(null);
    try {
      const neu = await benutzerRechteSetzen(b.id, abweichungenAusZustand(detail, zustand));
      setEntwurf(null);
      aktualisiert(neu);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const gruppen = new Map<string, RechtDetail[]>();
  for (const d of detail) {
    const g = rechtGruppe(d.code);
    gruppen.set(g, [...(gruppen.get(g) ?? []), d]);
  }

  // Eine Speicherleiste für Schalter und Liste (gleicher Zustand), am Handy unten fest sichtbar (T-01).
  const speicherLeiste = (dirty || fehler !== null) && (
    <Card withBorder padding="sm" radius="md" shadow="sm" style={{ position: 'sticky', bottom: 8, zIndex: 5 }} data-testid="rechte-speichern">
    <Stack gap="xs">
      <LetzterAdminFehler fehler={fehler} />
      {dirty && (
        <Group justify="flex-end">
          <Button
            variant="default"
            onClick={() => {
              setEntwurf(null);
              setFehler(null);
            }}
          >
            {t('verwaltung.rechte.verwerfen')}
          </Button>
          <Button onClick={() => void speichern()} loading={sendet}>
            {t('verwaltung.rechte.speichern')}
          </Button>
        </Group>
      )}
    </Stack>
    </Card>
  );

  return (
    <Stack gap="md">
      <Abschnitt titel={t('verwaltung.rechte.sonderTitel')} testId="sonderrechte">
        <Text size="sm" c="dimmed">
          {t('verwaltung.rechte.sonderHinweis')}
        </Text>
        {SONDERRECHTE.map((code) => {
          const d = detail.find((x) => x.code === code);
          if (!d) return null;
          const an = istAn(d, zustand[code]);
          return (
            <Stack key={code} gap={2}>
              <Switch
                checked={an}
                onChange={(e) => setzen(code, zustandFuerSchalter(d, e.currentTarget.checked))}
                label={t(SONDER_TEXT[code] ?? code)}
                data-testid={`schalter-${code}`}
              />
              {/* Schalter mit Text, nicht nur Farbe (§14.8) */}
              <Text size="xs" c="dimmed" pl={54}>
                {t(an ? 'verwaltung.rechte.schalterAn' : 'verwaltung.rechte.schalterAus')} · {t(d.vorlage ? 'verwaltung.rechte.ausVorlageJa' : 'verwaltung.rechte.ausVorlageNein')}
              </Text>
              {geaendert(code) && (
                <Text size="xs" c="orange.8">
                  {t('verwaltung.rechte.ungespeichert')}
                </Text>
              )}
            </Stack>
          );
        })}
        <LetzterAdmin b={b} />
      </Abschnitt>
      <Abschnitt titel={t('verwaltung.rechte.alleTitel')} testId="rechte-liste">
        <Accordion multiple variant="separated">
          {[...gruppen.entries()].map(([g, rechte]) => {
            const abw = rechte.filter((d) => (zustand[d.code] ?? 'vorlage') !== 'vorlage').length;
            return (
              <Accordion.Item key={g} value={g}>
                <Accordion.Control>
                  <Group gap="xs">
                    <Text fw={500}>{GRUPPEN[g] ? t(GRUPPEN[g] ?? '') : g}</Text>
                    {abw > 0 && (
                      <Badge size="sm" color="orange" variant="light" style={{ textTransform: 'none' }}>
                        {t('verwaltung.benutzer.abweichungen', { count: abw })}
                      </Badge>
                    )}
                  </Group>
                </Accordion.Control>
                <Accordion.Panel>
                  <Stack gap="xs">
                    {rechte.map((d) => (
                      <RechtZeile key={d.code} d={d} zustand={zustand[d.code] ?? 'vorlage'} setzen={(z) => setzen(d.code, z)} geaendert={geaendert(d.code)} />
                    ))}
                  </Stack>
                </Accordion.Panel>
              </Accordion.Item>
            );
          })}
        </Accordion>
      </Abschnitt>
      {speicherLeiste}
    </Stack>
  );
}

function Rollenvorlage({ b, aktualisiert }: { b: BenutzerAusgabe; aktualisiert: (neu: BenutzerAusgabe) => void }) {
  const { t } = useTranslation();
  const vorlagen = useAnfrage('rollenvorlagen', (signal) => rollenvorlagenLaden(signal));
  const [wahl, setWahl] = useState(b.rollenvorlage.code);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const neue = vorlagen.daten?.find((v) => v.code === wahl);
  const detail = b.rechte_detail ?? [];
  const vorschau = neue && wahl !== b.rollenvorlage.code ? vorschauVorlagenwechsel(detail, neue) : null;
  const name = (code: string) => detail.find((d) => d.code === code)?.bezeichnung ?? code;

  async function wechseln() {
    setSendet(true);
    setFehler(null);
    try {
      aktualisiert(await benutzerAendern(b.id, { rollenvorlage: wahl }));
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Abschnitt titel={t('verwaltung.benutzer.rollenvorlage')} testId="rollenvorlage">
      <NativeSelect
        label={t('verwaltung.benutzer.rollenvorlageWaehlen')}
        value={wahl}
        onChange={(e) => {
          setWahl(e.currentTarget.value);
          setFehler(null);
        }}
        data={(vorlagen.daten ?? [{ id: 0, code: b.rollenvorlage.code, bezeichnung: b.rollenvorlage.bezeichnung, rechte: [] }]).map((v) => ({ value: v.code, label: v.bezeichnung }))}
      />
      {vorschau && (
        <Stack gap={4} data-testid="vorlage-vorschau">
          <Text size="sm">{t('verwaltung.benutzer.vorschauTitel')}</Text>
          {vorschau.dazu.length === 0 && vorschau.weg.length === 0 && (
            <Text size="sm" c="dimmed">
              {t('verwaltung.benutzer.vorschauGleich')}
            </Text>
          )}
          {vorschau.dazu.length > 0 && (
            <Text size="sm" c="green.8">
              {t('verwaltung.benutzer.vorschauDazu', { rechte: vorschau.dazu.map(name).join(', ') })}
            </Text>
          )}
          {vorschau.weg.length > 0 && (
            <Text size="sm" c="red.8">
              {t('verwaltung.benutzer.vorschauWeg', { rechte: vorschau.weg.map(name).join(', ') })}
            </Text>
          )}
          <Text size="xs" c="dimmed">
            {t('verwaltung.benutzer.vorschauAbweichungen')}
          </Text>
          <Group justify="flex-end">
            <Button onClick={() => void wechseln()} loading={sendet}>
              {t('verwaltung.benutzer.vorlageWechseln')}
            </Button>
          </Group>
        </Stack>
      )}
      <LetzterAdmin b={b} />
      <LetzterAdminFehler fehler={fehler} />
    </Abschnitt>
  );
}

function Zugang({ b, aktualisiert }: { b: BenutzerAusgabe; aktualisiert: (neu: BenutzerAusgabe) => void }) {
  const { t } = useTranslation();
  const [aktion, setAktion] = useState<'aktiv' | 'passwort' | 'login' | null>(null);
  const [fehler, setFehler] = useState<{ aktion: string; fehler: unknown } | null>(null);
  const [sendet, setSendet] = useState(false);
  const [dialog, setDialog] = useState<'passwort' | 'login' | null>(null);
  const [passwort, setPasswort] = useState('');
  const [pruef, setPruef] = useState<string | null>(null);
  const [erfolg, setErfolg] = useState<string | null>(null);

  async function senden(art: 'aktiv' | 'passwort' | 'login', daten: BenutzerAenderung, erfolgSchluessel: string) {
    setAktion(art);
    setSendet(true);
    setFehler(null);
    setErfolg(null);
    try {
      aktualisiert(await benutzerAendern(b.id, daten));
      setDialog(null);
      setPasswort('');
      setErfolg(erfolgSchluessel);
    } catch (err) {
      setFehler({ aktion: art, fehler: err });
      setDialog(null);
    } finally {
      setSendet(false);
    }
  }

  const fehlerVon = (art: string) => (fehler?.aktion === art ? fehler.fehler : null);
  return (
    <Abschnitt titel={t('verwaltung.benutzer.zugang')} testId="zugang">
      <Group gap="xs">
        <Badge variant="light" color={b.aktiv ? 'green' : 'gray'} style={{ textTransform: 'none' }}>
          {b.aktiv ? t('verwaltung.benutzer.aktiv') : t('verwaltung.benutzer.inaktiv')}
        </Badge>
        <Badge variant="light" color={b.hat_login ? 'blue' : 'gray'} style={{ textTransform: 'none' }}>
          {b.hat_login ? t('verwaltung.benutzer.mitLogin') : t('verwaltung.benutzer.ohneLogin')}
        </Badge>
      </Group>
      <LetzterAdmin b={b} />
      {erfolg && (
        <Alert color="green" variant="light" role="status" withCloseButton onClose={() => setErfolg(null)}>
          {t(erfolg)}
        </Alert>
      )}
      <Group gap="xs" wrap="wrap">
        <Button
          variant="light"
          color={b.aktiv ? 'red' : 'green'}
          loading={sendet && aktion === 'aktiv'}
          onClick={() => void senden('aktiv', { aktiv: !b.aktiv }, b.aktiv ? 'verwaltung.benutzer.deaktiviert' : 'verwaltung.benutzer.aktiviert')}
        >
          {b.aktiv ? t('verwaltung.benutzer.deaktivieren') : t('verwaltung.benutzer.aktivieren')}
        </Button>
        <Button
          variant="light"
          onClick={() => {
            setPasswort('');
            setPruef(null);
            setDialog('passwort');
          }}
        >
          {t('verwaltung.benutzer.passwortSetzen')}
        </Button>
        {b.hat_login && (
          <Button variant="light" color="red" onClick={() => setDialog('login')}>
            {t('verwaltung.benutzer.loginEntfernen')}
          </Button>
        )}
      </Group>
      <LetzterAdminFehler fehler={fehlerVon('aktiv')} />
      <LetzterAdminFehler fehler={fehlerVon('passwort')} />
      <LetzterAdminFehler fehler={fehlerVon('login')} />
      <Text size="xs" c="dimmed">
        {t('verwaltung.benutzer.tokenHinweis')}
      </Text>
      <Modal opened={dialog === 'passwort'} onClose={() => setDialog(null)} title={t('verwaltung.benutzer.passwortSetzen')} centered>
        <Stack gap="sm">
          <Text size="sm">{t('verwaltung.benutzer.passwortSetzenHinweis', { name: b.name })}</Text>
          <PasswordInput
            label={t('verwaltung.passwort.neu')}
            value={passwort}
            onChange={(e) => setPasswort(e.currentTarget.value)}
            error={pruef}
            autoComplete="new-password"
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setDialog(null)}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button
              loading={sendet && aktion === 'passwort'}
              onClick={() => {
                if (passwort.length < 8) {
                  setPruef(t('verwaltung.passwort.zuKurz'));
                  return;
                }
                void senden('passwort', { passwort }, 'verwaltung.benutzer.passwortGesetzt');
              }}
            >
              {t('verwaltung.benutzer.passwortSetzen')}
            </Button>
          </Group>
        </Stack>
      </Modal>
      <Modal opened={dialog === 'login'} onClose={() => setDialog(null)} title={t('verwaltung.benutzer.loginEntfernen')} centered>
        <Stack gap="sm">
          <Text size="sm">{t('verwaltung.benutzer.loginEntfernenFrage', { name: b.name })}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setDialog(null)}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button color="red" loading={sendet && aktion === 'login'} onClick={() => void senden('login', { passwort: null }, 'verwaltung.benutzer.loginEntfernt')}>
              {t('verwaltung.benutzer.loginEntfernen')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Abschnitt>
  );
}

export function BenutzerDetail() {
  const { t } = useTranslation();
  const { id = '' } = useParams();
  const { benutzer: ich } = useAuth();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const anfrage = useAnfrage(`benutzer/${id}`, (signal) => benutzerLaden(id, signal));
  const [stand, setStand] = useState<BenutzerAusgabe | null>(null);
  const [bearbeiten, setBearbeiten] = useState(false);
  const b = stand && String(stand.id) === id ? stand : anfrage.daten;

  return (
    <Stack gap="md" data-ansicht="verwaltungBenutzerDetail">
      <Anchor component={Link} to="/verwaltung/benutzer" size="sm">
        <Group gap={4}>
          <IconArrowLeft size={14} />
          {t('verwaltung.benutzer.zurListe')}
        </Group>
      </Anchor>
      <Fehlerhinweis fehler={anfrage.fehler} />
      {!b && anfrage.laden && <Loader aria-label={t('allgemein.laden')} />}
      {b && (
        <>
          <Group justify="space-between" align="center" gap="sm">
            <Title order={1} size="h2" style={{ wordBreak: 'break-word' }}>
              {b.name} ({b.kuerzel})
            </Title>
            <Button variant="light" leftSection={<IconPencil size={16} />} onClick={() => setBearbeiten(true)}>
              {t('verwaltung.benutzer.stammdatenBearbeiten')}
            </Button>
          </Group>
          <Text c="dimmed" size="sm" style={{ wordBreak: 'break-word' }}>
            {[b.rollenvorlage.bezeichnung, b.email, b.nebenstelle ? t('verwaltung.benutzer.nebenstelleText', { nebenstelle: b.nebenstelle }) : null, b.ist_verkaeufer ? t('verwaltung.benutzer.istVerkaeufer') : null]
              .filter(Boolean)
              .join(' · ')}
          </Text>
          {ich && String(ich.id) === String(b.id) && (
            <Alert color="yellow" variant="light" icon={<IconAlertTriangle size={18} />}>
              {t('verwaltung.benutzer.selbstHinweis')}
            </Alert>
          )}
          {stand && stand.hinweise && stand.hinweise.length > 0 && (
            <Alert color="blue" variant="light" icon={<IconInfoCircle size={18} />} data-testid="rechte-hinweise" withCloseButton onClose={() => setStand({ ...stand, hinweise: [] })}>
              <Stack gap={2}>
                {stand.hinweise.map((h) => (
                  <Text key={h} size="sm">
                    {hinweisText(t, h)}
                  </Text>
                ))}
              </Stack>
            </Alert>
          )}
          <Zugang b={b} aktualisiert={setStand} />
          <Rollenvorlage key={`v-${b.rollenvorlage.code}`} b={b} aktualisiert={setStand} />
          <Rechte key={`r-${b.rollenvorlage.code}`} b={b} aktualisiert={setStand} />
          <Modal opened={bearbeiten} onClose={() => setBearbeiten(false)} title={t('verwaltung.benutzer.stammdatenBearbeiten')} size="lg" fullScreen={istHandy} centered>
            {bearbeiten && (
              <BenutzerFormular
                benutzer={b}
                abbrechen={() => setBearbeiten(false)}
                gespeichert={(neu) => {
                  setBearbeiten(false);
                  setStand(neu);
                }}
              />
            )}
          </Modal>
        </>
      )}
    </Stack>
  );
}

// [T-06] Datenschutz an der Person (architektur.md §14.11, Vertrag R6), nur mit dsgvo.ausfuehren:
// - „Auskunft“: lädt die Auskunft genau einmal auf Klick (jeder Aufruf legt einen DSGVO-Vorgang an) und bietet daraus
//   „Herunterladen (JSON)“ und eine Druckansicht (PDF über den Druckdialog des Browsers).
// - „Anonymisieren“: Vorschau der betroffenen Daten, Freitext-Treffer zum Auswählen, Warnung „nicht rückgängig“ und
//   Bestätigung mit dem bisherigen Nachnamen. 409 bereits_anonymisiert und 422 bestaetigung_falsch verständlich.
import {
  Alert,
  Badge,
  Button,
  Card,
  Checkbox,
  Group,
  List,
  Loader,
  Modal,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconAlertTriangle, IconDownload, IconFileSearch, IconPrinter, IconUserOff } from '@tabler/icons-react';
import i18next, { type TFunction } from 'i18next';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import {
  anonymisieren,
  anonymisierungVorschau,
  AUSKUNFT_BEREICHE,
  auskunftLaden,
  type Auskunft,
  type DsgvoVorgang,
  type FreitextAuswahl,
  type FreitextTreffer,
} from '../api/dsgvo';
import type { PersonAusgabe } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode } from '../werkzeuge/fehler';
import { dateiSpeichern } from '../werkzeuge/herunterladen';
import { tabelleText } from '../werkzeuge/protokoll';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { Fehlerhinweis } from './Fehlerhinweis';
import { ProtokollListe } from './ProtokollListe';

/** Bezeichnung aus der Sprachdatei, sonst der Code selbst (neue Bereiche der API bleiben lesbar). */
export function textOderCode(t: TFunction, schluessel: string, code: string): string {
  return i18next.exists(schluessel) ? t(schluessel) : code;
}

function wertText(t: TFunction, wert: unknown): string {
  if (wert === null || wert === undefined || wert === '') return t('dsgvo.leer');
  if (typeof wert === 'boolean') return wert ? t('allgemein.ja') : t('allgemein.nein');
  if (typeof wert === 'object') return JSON.stringify(wert);
  return String(wert);
}

function feldName(t: TFunction, feld: string): string {
  return textOderCode(t, 'protokoll.spalten.allgemein.' + feld, feld);
}

/** Ein Datensatz der Auskunft als Liste „Feld: Wert“ (Aufbau der Bereiche ist im Vertrag offen). */
function Datensatz({ daten }: { daten: Record<string, unknown> }) {
  const { t } = useTranslation();
  return (
    <Card withBorder padding="xs" radius="sm" data-testid="auskunft-datensatz" style={{ breakInside: 'avoid' }}>
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing={4} verticalSpacing={2}>
        {Object.entries(daten).map(([feld, wert]) => (
          <Text key={feld} size="sm" style={{ overflowWrap: 'anywhere' }}>
            <Text span fw={600} size="sm">
              {feldName(t, feld)}
            </Text>
            {': '}
            {wertText(t, wert)}
          </Text>
        ))}
      </SimpleGrid>
    </Card>
  );
}

/** Druckt nur die Auskunft: Anwendung dahinter und Knöpfe ausblenden, Dialog in voller Länge. */
const DRUCK_CSS = `@media print {
  body > #root { display: none !important; }
  [data-druck-aus] { display: none !important; }
  .mantine-Modal-root, .mantine-Modal-inner, .mantine-Modal-content, .mantine-Modal-body {
    position: static !important; overflow: visible !important; height: auto !important; max-height: none !important;
  }
}`;

function AuskunftAnsicht({ auskunft, personId, schliessen }: { auskunft: Auskunft; personId: number; schliessen: () => void }) {
  const { t, i18n } = useTranslation();
  const person = auskunft.person;

  function herunterladen() {
    const blob = new Blob([JSON.stringify(auskunft, null, 2)], { type: 'application/json' });
    const datum = (auskunft.erstellt_am || new Date().toISOString()).slice(0, 10);
    dateiSpeichern(blob, `auskunft-person-${personId}-${datum}.json`);
  }

  return (
    <Stack gap="md" data-testid="auskunft">
      <style>{DRUCK_CSS}</style>
      <Group gap="xs" wrap="wrap" data-druck-aus>
        <Button leftSection={<IconDownload size={18} />} onClick={herunterladen}>
          {t('dsgvo.auskunft.herunterladen')}
        </Button>
        <Button variant="default" leftSection={<IconPrinter size={18} />} onClick={() => window.print()}>
          {t('dsgvo.auskunft.drucken')}
        </Button>
        <Button variant="subtle" onClick={schliessen}>
          {t('allgemein.schliessen')}
        </Button>
      </Group>
      <Text size="sm" c="dimmed">
        {t('dsgvo.auskunft.erstellt', { zeitpunkt: zeitpunktAnzeigen(auskunft.erstellt_am, i18n.language) })}
      </Text>
      <Title order={3} size="h4">
        {t('dsgvo.auskunft.stammdaten')}
      </Title>
      <Datensatz daten={person} />
      {AUSKUNFT_BEREICHE.map((bereich) => {
        const liste = Array.isArray(auskunft[bereich]) ? (auskunft[bereich] as Record<string, unknown>[]) : [];
        return (
          <Stack key={bereich} gap={4} data-testid={`auskunft-bereich-${bereich}`}>
            <Title order={3} size="h5">
              {t('dsgvo.auskunft.bereichAnzahl', { bereich: textOderCode(t, 'dsgvo.auskunft.bereiche.' + bereich, bereich), anzahl: liste.length })}
            </Title>
            {liste.length === 0 ? (
              <Text size="sm" c="dimmed">
                {t('dsgvo.auskunft.keineEintraege')}
              </Text>
            ) : (
              liste.map((d, i) => <Datensatz key={i} daten={d} />)
            )}
          </Stack>
        );
      })}
      <Stack gap={4} data-testid="auskunft-bereich-protokoll">
        <Title order={3} size="h5">
          {t('dsgvo.auskunft.bereichAnzahl', { bereich: t('dsgvo.auskunft.bereiche.protokoll'), anzahl: auskunft.protokoll?.length ?? 0 })}
        </Title>
        {auskunft.protokoll && auskunft.protokoll.length > 0 ? (
          <ProtokollListe eintraege={auskunft.protokoll} />
        ) : (
          <Text size="sm" c="dimmed">
            {t('dsgvo.auskunft.keineEintraege')}
          </Text>
        )}
      </Stack>
      {auskunft.hinweis_backups && (
        <Alert color="gray" variant="light" data-testid="auskunft-backups">
          {auskunft.hinweis_backups}
        </Alert>
      )}
    </Stack>
  );
}

/** Freitext-Treffer je Feld zusammenfassen: ein Feld kann zu Name, E-Mail und Rufnummer passen (POST ohne Doppel). */
export interface TrefferFeld extends FreitextAuswahl {
  schluessel: string;
  ausschnitte: string[];
  treffer: string[];
}

export function trefferZusammenfassen(liste: readonly FreitextTreffer[]): TrefferFeld[] {
  const felder = new Map<string, TrefferFeld>();
  for (const x of liste) {
    const schluessel = `${x.tabelle}|${x.id}|${x.feld}`;
    const vorhanden = felder.get(schluessel);
    if (vorhanden) {
      felder.set(schluessel, {
        ...vorhanden,
        ausschnitte: vorhanden.ausschnitte.includes(x.ausschnitt) ? vorhanden.ausschnitte : [...vorhanden.ausschnitte, x.ausschnitt],
        treffer: vorhanden.treffer.includes(x.treffer) ? vorhanden.treffer : [...vorhanden.treffer, x.treffer],
      });
    } else {
      felder.set(schluessel, { schluessel, tabelle: x.tabelle, id: x.id, feld: x.feld, ausschnitte: [x.ausschnitt], treffer: [x.treffer] });
    }
  }
  return [...felder.values()];
}

function BereitsAnonymisiert() {
  const { t } = useTranslation();
  return (
    <Alert color="yellow" variant="light" data-testid="dsgvo-bereits-anonymisiert">
      {t('dsgvo.anonymisieren.bereits')}
    </Alert>
  );
}

function AnonymisierenDialog({
  person,
  schliessen,
  fertig,
}: {
  person: PersonAusgabe;
  schliessen: () => void;
  fertig: (v: DsgvoVorgang | null) => void;
}) {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY) ?? false;
  const vorschau = useAnfrage(`dsgvo/vorschau|${person.id}`, (signal) => anonymisierungVorschau(person.id, signal));
  const felder = vorschau.daten ? trefferZusammenfassen(vorschau.daten.freitext_treffer) : [];
  // Standard: alle Treffer schwärzen; abwählen ist möglich. Abgewählte Felder bleiben unverändert.
  const [abgewaehlt, setAbgewaehlt] = useState<ReadonlySet<string>>(new Set());
  const [bestaetigung, setBestaetigung] = useState('');
  const [notiz, setNotiz] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const passt = bestaetigung.trim() !== '' && bestaetigung.trim() === person.nachname.trim();
  const bereits = fehlerCode(vorschau.fehler) === 'bereits_anonymisiert' || fehlerCode(fehler) === 'bereits_anonymisiert';

  function umschalten(schluessel: string, an: boolean) {
    setAbgewaehlt((alt) => {
      const neu = new Set(alt);
      if (an) neu.delete(schluessel);
      else neu.add(schluessel);
      return neu;
    });
  }

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!passt || sendet) return;
    setSendet(true);
    setFehler(null);
    try {
      const ergebnis = await anonymisieren(person.id, {
        bestaetigung: bestaetigung.trim(),
        freitext_schwaerzen: felder.filter((f) => !abgewaehlt.has(f.schluessel)).map(({ tabelle, id, feld }) => ({ tabelle, id, feld })),
        notiz: notiz.trim() === '' ? null : notiz.trim(),
      });
      fertig(ergebnis);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const v = vorschau.daten;
  return (
    <Modal opened onClose={schliessen} title={t('dsgvo.anonymisieren.titel', { name: person.name })} size="xl" fullScreen={istHandy}>
      {bereits ? (
        <Stack gap="sm">
          <BereitsAnonymisiert />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => fertig(null)}>
              {t('allgemein.schliessen')}
            </Button>
          </Group>
        </Stack>
      ) : !v ? (
        <Stack gap="sm">
          <Fehlerhinweis fehler={vorschau.fehler} />
          {!vorschau.fehler && <Loader aria-label={t('allgemein.laden')} />}
        </Stack>
      ) : (
        <form onSubmit={(e) => void absenden(e)} noValidate>
          <Stack gap="md" data-testid="anonymisieren-vorschau">
            <Alert color="red" variant="light" icon={<IconAlertTriangle size={18} />} title={t('dsgvo.anonymisieren.warnungTitel')} data-testid="anonymisieren-warnung">
              {t('dsgvo.anonymisieren.warnung')}
            </Alert>
            <Stack gap={4}>
              <Title order={3} size="h5">
                {t('dsgvo.anonymisieren.betroffen')}
              </Title>
              <List size="sm" data-testid="anonymisieren-aenderungen">
                {Object.entries(v.aenderungen).map(([bereich, anzahl]) => (
                  <List.Item key={bereich} data-bereich={bereich}>
                    {t('dsgvo.anonymisieren.anzahl', { bereich: textOderCode(t, 'dsgvo.anonymisieren.bereiche.' + bereich, bereich), anzahl })}
                  </List.Item>
                ))}
              </List>
              <Text size="sm" c="dimmed">
                {t('dsgvo.anonymisieren.wasPassiert')}
              </Text>
            </Stack>
            {v.bleibt_unveraendert.length > 0 && (
              <Stack gap={4}>
                <Title order={3} size="h5">
                  {t('dsgvo.anonymisieren.bleibt')}
                </Title>
                <List size="sm" data-testid="anonymisieren-bleibt">
                  {v.bleibt_unveraendert.map((b) => (
                    <List.Item key={b}>{textOderCode(t, 'dsgvo.anonymisieren.bleibtBereiche.' + b, b)}</List.Item>
                  ))}
                </List>
                <Text size="sm" c="dimmed">
                  {t('dsgvo.anonymisieren.bleibtHinweis')}
                </Text>
              </Stack>
            )}
            <Stack gap={6}>
              <Title order={3} size="h5">
                {t('dsgvo.anonymisieren.freitexte', { anzahl: felder.length })}
              </Title>
              {felder.length === 0 ? (
                <Text size="sm" c="dimmed">
                  {t('dsgvo.anonymisieren.keineFreitexte')}
                </Text>
              ) : (
                <>
                  <Text size="sm" c="dimmed">
                    {t('dsgvo.anonymisieren.freitexteHinweis')}
                  </Text>
                  <Group gap="xs">
                    <Button size="xs" variant="subtle" onClick={() => setAbgewaehlt(new Set())}>
                      {t('dsgvo.anonymisieren.alleWaehlen')}
                    </Button>
                    <Button size="xs" variant="subtle" onClick={() => setAbgewaehlt(new Set(felder.map((f) => f.schluessel)))}>
                      {t('dsgvo.anonymisieren.keineWaehlen')}
                    </Button>
                  </Group>
                  {felder.map((f) => (
                    <Card key={f.schluessel} withBorder padding="xs" radius="sm" data-testid="freitext-treffer">
                      <Checkbox
                        checked={!abgewaehlt.has(f.schluessel)}
                        onChange={(e) => umschalten(f.schluessel, e.currentTarget.checked)}
                        label={t('dsgvo.anonymisieren.trefferOrt', { tabelle: tabelleText(t, f.tabelle), id: f.id, feld: feldName(t, f.feld) })}
                        description={
                          <Stack gap={2} component="span">
                            {f.ausschnitte.map((a) => (
                              <Text key={a} span size="sm" style={{ overflowWrap: 'anywhere' }}>
                                {a}
                              </Text>
                            ))}
                            <Group gap={4} component="span">
                              {f.treffer.map((x) => (
                                <Badge key={x} size="xs" variant="light" component="span">
                                  {textOderCode(t, 'dsgvo.anonymisieren.trefferArt.' + x, x)}
                                </Badge>
                              ))}
                            </Group>
                          </Stack>
                        }
                      />
                    </Card>
                  ))}
                </>
              )}
            </Stack>
            <Textarea label={t('dsgvo.anonymisieren.notiz')} description={t('dsgvo.anonymisieren.notizHinweis')} autosize minRows={2} value={notiz} onChange={(e) => setNotiz(e.currentTarget.value)} />
            <TextInput
              label={t('dsgvo.anonymisieren.bestaetigung', { nachname: person.nachname })}
              description={t('dsgvo.anonymisieren.bestaetigungHinweis')}
              value={bestaetigung}
              autoComplete="off"
              onChange={(e) => setBestaetigung(e.currentTarget.value)}
              error={fehlerCode(fehler) === 'bestaetigung_falsch' ? t('fehler.api.bestaetigung_falsch') : undefined}
            />
            {fehlerCode(fehler) !== 'bestaetigung_falsch' && <Fehlerhinweis fehler={fehler} />}
            <Group justify="flex-end">
              <Button variant="default" onClick={schliessen}>
                {t('allgemein.abbrechen')}
              </Button>
              <Button type="submit" color="red" leftSection={<IconUserOff size={18} />} disabled={!passt} loading={sendet}>
                {t('dsgvo.anonymisieren.ausfuehren')}
              </Button>
            </Group>
          </Stack>
        </form>
      )}
    </Modal>
  );
}

/** Abschnitt „Datenschutz“ der Personenseite. Ohne dsgvo.ausfuehren erscheint nichts und es gibt keine Anfrage. */
export function DsgvoAbschnitt({ person, geaendert }: { person: PersonAusgabe; geaendert: () => void }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY) ?? false;
  const [auskunft, setAuskunft] = useState<Auskunft | null>(null);
  const [auskunftFehler, setAuskunftFehler] = useState<unknown>(null);
  const [laedt, setLaedt] = useState(false);
  const [anonym, setAnonym] = useState(false);
  const [ergebnis, setErgebnis] = useState<DsgvoVorgang | null>(null);

  if (!hatEinesDerRechte(['dsgvo.ausfuehren'])) return null;

  async function auskunftHolen() {
    if (laedt) return;
    setLaedt(true);
    setAuskunftFehler(null);
    try {
      setAuskunft(await auskunftLaden(person.id));
    } catch (err) {
      setAuskunftFehler(err);
    } finally {
      setLaedt(false);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid="dsgvo-abschnitt">
      <Stack gap="xs">
        <Title order={3} size="h5">
          {t('dsgvo.titel')}
        </Title>
        {person.anonymisiert_am && (
          <Badge color="gray" variant="light" w="fit-content" data-testid="person-anonymisiert">
            {t('dsgvo.anonymisiertAm', { zeitpunkt: zeitpunktAnzeigen(person.anonymisiert_am, i18n.language) })}
          </Badge>
        )}
        {ergebnis && (
          <Alert color="green" variant="light" role="status" withCloseButton onClose={() => setErgebnis(null)} data-testid="anonymisieren-ergebnis">
            {t('dsgvo.anonymisieren.erledigt')}
            {ergebnis.ergebnis ? ` ${ergebnis.ergebnis}` : ''}
          </Alert>
        )}
        <Group gap="xs" wrap="wrap">
          <Button variant="default" leftSection={<IconFileSearch size={18} />} loading={laedt} onClick={() => void auskunftHolen()}>
            {t('dsgvo.auskunft.knopf')}
          </Button>
          {!person.anonymisiert_am && (
            <Button
              variant="outline"
              color="red"
              leftSection={<IconUserOff size={18} />}
              onClick={() => {
                setErgebnis(null);
                setAnonym(true);
              }}
            >
              {t('dsgvo.anonymisieren.knopf')}
            </Button>
          )}
        </Group>
        <Text size="xs" c="dimmed">
          {t('dsgvo.auskunft.hinweis')}
        </Text>
        <Fehlerhinweis fehler={auskunftFehler} />
      </Stack>
      {auskunft && (
        <Modal opened onClose={() => setAuskunft(null)} title={t('dsgvo.auskunft.titel', { name: person.name })} size="xl" fullScreen={istHandy}>
          <AuskunftAnsicht auskunft={auskunft} personId={person.id} schliessen={() => setAuskunft(null)} />
        </Modal>
      )}
      {anonym && (
        <AnonymisierenDialog
          person={person}
          schliessen={() => setAnonym(false)}
          fertig={(v) => {
            setAnonym(false);
            setErgebnis(v);
            geaendert();
          }}
        />
      )}
    </Card>
  );
}

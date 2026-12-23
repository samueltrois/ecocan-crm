// [K-21] Sprachnotiz: sprechen (MediaRecorder, Audio nur an den CRM-Server) oder Text eintippen ->
// Entwurf mit Zusammenfassung -> einzeln korrigieren/abwählen (PATCH) -> erst „Bestätigen und speichern“
// speichert. Sensible Angaben entfernt der Server; angezeigt wird nur die Kategorie (DSGVO).
import { Alert, Anchor, Badge, Button, Group, List, Loader, Stack, Text, Textarea, Title } from '@mantine/core';
import {
  IconAlertTriangle,
  IconCheck,
  IconMicrophone,
  IconPlayerStopFilled,
  IconShieldLock,
  IconTrash,
  IconVolume,
} from '@tabler/icons-react';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ApiFehler } from '../api/client';
import { entwurfBestaetigen, entwurfKorrigieren, entwurfLaden, entwurfVerwerfen, firmaLaden, sprachnotizSenden } from '../api/crm';
import type { Aktion, AktionAusgabe, EntferntHinweis, EntwurfAusgabe, EntwurfErgebnis, EntwurfKorrektur } from '../api/typen';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { datumAnzeigen, zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode, fehlerDetails } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { AktionKarte } from './AktionKarte';
import { zumSenden } from './aktionen';
import { aufnahmeMoeglich, dauerAnzeigen, useAufnahme, type AufnahmeFehler } from './aufnahme';
import { FirmaWahl, type FirmaKurz } from './FirmaWahl';
import { useVorlesen } from './vorlesen';

const MIKROFON_SCHLUESSEL: Readonly<Record<AufnahmeFehler, string>> = {
  nicht_verfuegbar: 'sprachnotiz.mikrofon.nicht_verfuegbar',
  verweigert: 'sprachnotiz.mikrofon.verweigert',
  kein_mikrofon: 'sprachnotiz.mikrofon.kein_mikrofon',
  fehler: 'sprachnotiz.mikrofon.fehler',
};

/** Bekannte Kategorien des Datenschutz-Filters; unbekannte zeigen den Hinweis des Servers. */
const KATEGORIE_SCHLUESSEL: Readonly<Record<string, string>> = {
  gesundheit: 'sprachnotiz.kategorie.gesundheit',
  religion: 'sprachnotiz.kategorie.religion',
  politik: 'sprachnotiz.kategorie.politik',
  gewerkschaft: 'sprachnotiz.kategorie.gewerkschaft',
  sexualleben: 'sprachnotiz.kategorie.sexualleben',
  herkunft: 'sprachnotiz.kategorie.herkunft',
  genetik: 'sprachnotiz.kategorie.genetik',
  strafrecht: 'sprachnotiz.kategorie.strafrecht',
};

/** Fehler, nach denen der Entwurf nicht mehr bestätigt werden kann -> neu beginnen. */
const ENTWURF_VORBEI = new Set(['entwurf_abgelaufen', 'entwurf_nicht_offen']);

export function Entfernt({ entfernt, testId = 'sprachnotiz-entfernt' }: { entfernt: EntferntHinweis[]; testId?: string }) {
  const { t } = useTranslation();
  if (entfernt.length === 0) return null;
  return (
    <Alert color="grape" variant="light" role="note" icon={<IconShieldLock size={18} />} data-testid={testId} title={t('sprachnotiz.entferntTitel')}>
      <List size="sm" spacing={2}>
        {entfernt.map((e) => (
          <List.Item key={e.kategorie}>
            {t('sprachnotiz.entferntEintrag', {
              kategorie: KATEGORIE_SCHLUESSEL[e.kategorie] ? t(KATEGORIE_SCHLUESSEL[e.kategorie] ?? '') : e.hinweis,
              count: e.anzahl,
            })}
          </List.Item>
        ))}
      </List>
      <Text size="xs" mt={4}>
        {t('sprachnotiz.entferntHinweis')}
      </Text>
    </Alert>
  );
}

function ErgebnisZeile({ e, firma }: { e: EntwurfErgebnis; firma: FirmaKurz | null }) {
  const { t, i18n } = useTranslation();
  switch (e.typ) {
    case 'notiz':
      return (
        <List.Item>
          {t('sprachnotiz.ergebnis.notiz')}{' '}
          {firma && (
            <Anchor component={Link} to={`/firmen/${firma.id}?abschnitt=verlauf`}>
              {t('sprachnotiz.ergebnis.zumVerlauf', { name: firma.name })}
            </Anchor>
          )}
        </List.Item>
      );
    case 'naechster_kontakt':
      return (
        <List.Item>
          <Anchor component={Link} to={`/firmen/${e.id}`}>
            {t('sprachnotiz.ergebnis.naechsterKontakt', { datum: datumAnzeigen(e.datum ?? '', i18n.language) })}
          </Anchor>
        </List.Item>
      );
    case 'person_vorschlag':
    case 'person_aenderung_vorschlag':
      return <List.Item>{e.bereits_offen ? t('sprachnotiz.ergebnis.freigabeBereitsOffen') : t('sprachnotiz.ergebnis.freigabe')}</List.Item>;
    case 'lead':
      return (
        <List.Item>
          <Anchor component={Link} to={`/leads?lead=${e.id}`}>
            {e.bereits_offen ? t('sprachnotiz.ergebnis.leadBereitsOffen') : t('sprachnotiz.ergebnis.lead')}
          </Anchor>
        </List.Item>
      );
    default:
      return <List.Item>{t('sprachnotiz.ergebnis.sonstiges')}</List.Item>;
  }
}

interface SprachnotizDialogProps {
  /** [K-21] auf der Firmenseite automatisch vorgewählt */
  firmaVorgabeId: number | null;
  schliessen: () => void;
}

export function SprachnotizDialog({ firmaVorgabeId, schliessen }: SprachnotizDialogProps) {
  const { t, i18n } = useTranslation();
  const aufnahme = useAufnahme();
  const vorlesen = useVorlesen(i18n.language);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const vorgabe = useAnfrage(firmaVorgabeId ? `sn-vorgabe|${firmaVorgabeId}` : null, (signal) =>
    firmaLaden(firmaVorgabeId ?? 0, signal),
  );
  // undefined = Vorgabe der Firmenseite übernehmen; null = bewusst keine Firma
  const [firmaWahl, setFirmaWahl] = useState<FirmaKurz | null | undefined>(undefined);
  const vorgabeFirma = vorgabe.daten && vorgabe.daten.id === firmaVorgabeId ? { id: vorgabe.daten.id, name: vorgabe.daten.name } : null;
  const firma = firmaWahl === undefined ? vorgabeFirma : firmaWahl;

  const [text, setText] = useState('');
  const [entwurf, setEntwurf] = useState<EntwurfAusgabe | null>(null);
  const [abgewaehlt, setAbgewaehlt] = useState<AktionAusgabe[]>([]);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState<'auswerten' | 'korrigieren' | 'bestaetigen' | 'verwerfen' | null>(null);
  const [firmaAendern, setFirmaAendern] = useState(false);
  const [verworfen, setVerworfen] = useState(false);

  const mikrofonMoeglich = aufnahmeMoeglich();
  const code = fehlerCode(fehler);
  const entwurfVorbei = code !== null && ENTWURF_VORBEI.has(code);

  function mitFehler(err: unknown) {
    setFehler(err);
    const c = fehlerCode(err);
    // Ohne Transkription bzw. bei zu großer Aufnahme: Audio verwerfen, Texteingabe anbieten.
    // datei_zu_gross: 413 vom Proxy ohne JSON-Antwort
    // audio_format_unbekannt: 415, Aufnahmeformat des Browsers wird nicht angenommen
    if (
      c === 'transkription_nicht_konfiguriert' ||
      c === 'audio_zu_gross' ||
      c === 'datei_zu_gross' ||
      c === 'audio_format_unbekannt'
    ) {
      aufnahme.verwerfen();
      textRef.current?.focus();
    }
    if (c === 'firma_fehlt') {
      setFirmaAendern(true);
    }
  }

  async function auswerten() {
    setSendet('auswerten');
    setFehler(null);
    setVerworfen(false);
    try {
      const neu = await sprachnotizSenden({
        text: text.trim() || undefined,
        audio: aufnahme.aufnahme ?? undefined,
        firma_id: firma?.id ?? null,
      });
      setEntwurf(neu);
      setAbgewaehlt([]);
      setFirmaAendern(false);
    } catch (err) {
      mitFehler(err);
    } finally {
      setSendet(null);
    }
  }

  async function patchen(korrektur: EntwurfKorrektur): Promise<EntwurfAusgabe> {
    if (!entwurf) throw new Error('kein Entwurf');
    vorlesen.stoppen();
    const neu = await entwurfKorrigieren(entwurf.id, korrektur);
    setEntwurf(neu);
    return neu;
  }

  async function aktionenSetzen(aktionen: Aktion[], neuAbgewaehlt: AktionAusgabe[]) {
    setSendet('korrigieren');
    setFehler(null);
    try {
      await patchen({ aktionen });
      setAbgewaehlt(neuAbgewaehlt);
    } catch (err) {
      mitFehler(err);
    } finally {
      setSendet(null);
    }
  }

  function abwaehlen(index: number) {
    if (!entwurf) return;
    const weg = entwurf.aktionen[index];
    if (!weg) return;
    const rest = entwurf.aktionen.filter((_, i) => i !== index).map(zumSenden);
    void aktionenSetzen(rest, [...abgewaehlt, weg]);
  }

  function wiederAufnehmen(index: number) {
    if (!entwurf) return;
    const zurueck = abgewaehlt[index];
    if (!zurueck) return;
    void aktionenSetzen(
      [...entwurf.aktionen.map(zumSenden), zumSenden(zurueck)],
      abgewaehlt.filter((_, i) => i !== index),
    );
  }

  async function korrigieren(index: number, neu: Aktion) {
    if (!entwurf) return;
    setFehler(null);
    // Fehler der Korrektur zeigt die Aktionskarte selbst an.
    await patchen({ aktionen: entwurf.aktionen.map((a, i) => (i === index ? neu : zumSenden(a))) });
  }

  async function firmaSetzen(f: FirmaKurz | null) {
    if (!f || !entwurf) return;
    setSendet('korrigieren');
    setFehler(null);
    try {
      await patchen({ firma_id: f.id });
      // Der Server ordnet Text-Entwürfe mit der Firma neu zu und liefert alle Aktionen neu.
      setAbgewaehlt([]);
      setFirmaAendern(false);
    } catch (err) {
      mitFehler(err);
    } finally {
      setSendet(null);
    }
  }

  async function bestaetigen() {
    if (!entwurf) return;
    vorlesen.stoppen();
    setSendet('bestaetigen');
    setFehler(null);
    try {
      setEntwurf(await entwurfBestaetigen(entwurf.id));
    } catch (err) {
      // Schon ausgeführt (z. B. Antwort bei schlechtem Netz verloren)? Dann Stand vom Server holen,
      // statt „Neu beginnen“ anzubieten – sonst entstünden doppelte Einträge.
      if (fehlerCode(err) === 'entwurf_nicht_offen' || !(err instanceof ApiFehler)) {
        try {
          const stand = await entwurfLaden(entwurf.id);
          if (stand.status === 'ausgefuehrt') {
            setEntwurf(stand);
            return;
          }
          if (stand.status === 'verworfen') {
            neuBeginnen('');
            setVerworfen(true);
            return;
          }
        } catch {
          // Stand nicht ermittelbar: ursprünglichen Fehler zeigen
        }
      }
      mitFehler(err);
    } finally {
      setSendet(null);
    }
  }

  async function verwerfen() {
    if (!entwurf) return;
    vorlesen.stoppen();
    setSendet('verwerfen');
    setFehler(null);
    try {
      await entwurfVerwerfen(entwurf.id);
    } catch (err) {
      // abgelaufen oder schon erledigt: gespeichert wurde ohnehin nichts
      if (!ENTWURF_VORBEI.has(fehlerCode(err) ?? '')) {
        setFehler(err);
        setSendet(null);
        return;
      }
    }
    setSendet(null);
    neuBeginnen('');
    setVerworfen(true);
  }

  function neuBeginnen(vorbelegt: string) {
    vorlesen.stoppen();
    aufnahme.verwerfen();
    setEntwurf(null);
    setAbgewaehlt([]);
    setFehler(null);
    setFirmaAendern(false);
    setVerworfen(false);
    setText(vorbelegt);
  }

  // ---------------------------------------------------------------- Ausgeblendet [R-02] B-R1
  // Der Entwurf nennt eine Firma oder Person, die die Person nicht (mehr) sehen darf: nur Hinweis und „Verwerfen“.
  if (entwurf && entwurf.ausgeblendet === true) {
    const offen = entwurf.status === 'entwurf';
    return (
      <Stack gap="md" data-testid="sprachnotiz-ausgeblendet">
        <Alert color="orange" variant="light" role="note" icon={<IconAlertTriangle size={18} />}>
          {t('sprachnotiz.ausgeblendet')}
        </Alert>
        <Fehlerhinweis fehler={fehler} />
        <Group gap="xs" grow>
          {offen ? (
            <Button
              variant="default"
              color="red"
              leftSection={<IconTrash size={18} />}
              onClick={() => void verwerfen()}
              loading={sendet === 'verwerfen'}
              disabled={sendet !== null && sendet !== 'verwerfen'}
            >
              {t('sprachnotiz.verwerfen')}
            </Button>
          ) : (
            <Button variant="default" onClick={() => neuBeginnen('')}>
              {t('sprachnotiz.neueNotiz')}
            </Button>
          )}
        </Group>
      </Stack>
    );
  }

  // ---------------------------------------------------------------- Ergebnis
  if (entwurf && entwurf.status === 'ausgefuehrt') {
    return (
      <Stack gap="md" data-testid="sprachnotiz-ergebnis">
        <Alert color="green" variant="light" icon={<IconCheck size={18} />} role="status" title={t('sprachnotiz.gespeichert')}>
          <List size="sm" spacing={4}>
            {(entwurf.ergebnis ?? []).map((e) => (
              <ErgebnisZeile key={`${e.typ}-${e.tabelle}-${e.id}`} e={e} firma={entwurf.erkannte_firma} />
            ))}
          </List>
        </Alert>
        <Group gap="xs" grow>
          <Button variant="default" onClick={() => neuBeginnen('')}>
            {t('sprachnotiz.neueNotiz')}
          </Button>
          <Button onClick={schliessen}>{t('allgemein.schliessen')}</Button>
        </Group>
      </Stack>
    );
  }

  // ---------------------------------------------------------------- Entwurf
  if (entwurf) {
    const gesperrt = sendet !== null || entwurfVorbei;
    const nichtsAusgewaehlt = entwurf.aktionen.length === 0;
    return (
      <Stack gap="md" data-testid="sprachnotiz-entwurf">
        <Stack gap={4}>
          <Group justify="space-between" wrap="nowrap" align="flex-start">
            <Title order={3} size="h4">
              {t('sprachnotiz.zusammenfassung')}
            </Title>
            {vorlesen.verfuegbar && (
              <Button
                size="xs"
                variant="light"
                leftSection={vorlesen.liest ? <IconPlayerStopFilled size={14} /> : <IconVolume size={14} />}
                onClick={() => (vorlesen.liest ? vorlesen.stoppen() : vorlesen.vorlesen(entwurf.zusammenfassung))}
              >
                {vorlesen.liest ? t('sprachnotiz.vorlesenStopp') : t('sprachnotiz.vorlesen')}
              </Button>
            )}
          </Group>
          <Text size="lg" style={{ whiteSpace: 'pre-line', wordBreak: 'break-word' }} data-testid="sprachnotiz-zusammenfassung">
            {entwurf.zusammenfassung}
          </Text>
          <Text size="xs" c="dimmed">
            {t('sprachnotiz.ablauf', { zeitpunkt: zeitpunktAnzeigen(entwurf.ablauf_am, i18n.language) })}
          </Text>
        </Stack>

        <Entfernt entfernt={entwurf.entfernt} />

        {entwurf.hinweise.length > 0 && (
          <Alert color="orange" variant="light" role="note" icon={<IconAlertTriangle size={18} />} data-testid="sprachnotiz-hinweise">
            <Stack gap={2}>
              {entwurf.hinweise.map((h) => (
                <Text key={h} size="sm">
                  {h}
                </Text>
              ))}
            </Stack>
          </Alert>
        )}

        {entwurf.erkannte_firma && !firmaAendern ? (
          <FirmaWahl
            label={t('sprachnotiz.erkannteFirma')}
            wert={entwurf.erkannte_firma}
            aendern={() => setFirmaAendern(true)}
            gesperrt={gesperrt}
          />
        ) : (
          <Stack gap={4}>
            {!entwurf.erkannte_firma && (
              <Text size="sm" c="orange.8" fw={600}>
                {t('sprachnotiz.keineFirma')}
              </Text>
            )}
            <FirmaWahl label={t('sprachnotiz.firmaSuchen')} wert={null} aendern={(f) => void firmaSetzen(f)} gesperrt={gesperrt} />
            {entwurf.erkannte_firma && (
              <Button size="xs" variant="subtle" w="fit-content" onClick={() => setFirmaAendern(false)}>
                {t('allgemein.abbrechen')}
              </Button>
            )}
          </Stack>
        )}

        <Stack gap="xs">
          <Text fw={600}>{t('sprachnotiz.aktionen')}</Text>
          {entwurf.aktionen.length === 0 && abgewaehlt.length === 0 && (
            <Text size="sm" c="dimmed">
              {t('sprachnotiz.keineAktionen')}
            </Text>
          )}
          {entwurf.aktionen.map((a, i) => (
            <AktionKarte
              key={`a-${entwurf.id}-${i}-${a.typ}`}
              aktion={a}
              aktiv
              gesperrt={gesperrt}
              umschalten={() => abwaehlen(i)}
              korrigieren={(neu) => korrigieren(i, neu)}
            />
          ))}
          {abgewaehlt.map((a, i) => (
            <AktionKarte
              key={`w-${entwurf.id}-${i}-${a.typ}`}
              aktion={a}
              aktiv={false}
              gesperrt={gesperrt}
              umschalten={() => wiederAufnehmen(i)}
              korrigieren={() => Promise.resolve()}
            />
          ))}
        </Stack>

        {fehler !== null && (
          <Fehlerhinweis fehler={fehler}>
            {code === 'keine_berechtigung' && typeof fehlerDetails(fehler).recht === 'string' && (
              <Text size="sm" mt={4}>
                {t('sprachnotiz.fehlendesRecht', { recht: String(fehlerDetails(fehler).recht) })}
              </Text>
            )}
            {entwurfVorbei && (
              <Button size="xs" mt="xs" variant="white" onClick={() => neuBeginnen(code === 'entwurf_abgelaufen' ? (entwurf.eingabe_text ?? text) : '')}>
                {t('sprachnotiz.neuBeginnen')}
              </Button>
            )}
          </Fehlerhinweis>
        )}
        {nichtsAusgewaehlt && !entwurfVorbei && (
          <Text size="sm" c="dimmed">
            {t('sprachnotiz.nichtsAusgewaehlt')}
          </Text>
        )}

        <Group gap="xs" grow>
          <Button
            variant="default"
            color="red"
            leftSection={<IconTrash size={18} />}
            onClick={() => void verwerfen()}
            loading={sendet === 'verwerfen'}
            disabled={sendet !== null && sendet !== 'verwerfen'}
          >
            {t('sprachnotiz.verwerfen')}
          </Button>
          <Button
            color="green"
            leftSection={<IconCheck size={18} />}
            onClick={() => void bestaetigen()}
            loading={sendet === 'bestaetigen'}
            disabled={gesperrt || nichtsAusgewaehlt}
          >
            {t('sprachnotiz.bestaetigen')}
          </Button>
        </Group>
        {sendet === 'korrigieren' && <Loader size="xs" aria-label={t('allgemein.laden')} />}
      </Stack>
    );
  }

  // ---------------------------------------------------------------- Eingabe
  const nimmtAuf = aufnahme.zustand === 'laeuft';
  const hatEingabe = text.trim() !== '' || aufnahme.aufnahme !== null;
  return (
    <Stack gap="md" data-testid="sprachnotiz-eingabe">
      <Text size="sm">{t('sprachnotiz.text')}</Text>
      {verworfen && (
        <Alert color="gray" variant="light" role="status" withCloseButton onClose={() => setVerworfen(false)}>
          {t('sprachnotiz.verworfenMeldung')}
        </Alert>
      )}
      <FirmaWahl
        label={t('sprachnotiz.firma')}
        beschreibung={t('sprachnotiz.firmaHinweis')}
        wert={firma}
        aendern={(f) => setFirmaWahl(f)}
        gesperrt={sendet !== null}
      />

      {mikrofonMoeglich ? (
        <Stack gap="xs" align="stretch">
          {aufnahme.aufnahme && !nimmtAuf ? (
            <Group justify="space-between" wrap="nowrap" data-testid="sprachnotiz-aufnahme">
              <Badge color="green" variant="light" size="lg" leftSection={<IconMicrophone size={14} />}>
                {t('sprachnotiz.aufnahmeBereit', { dauer: dauerAnzeigen(aufnahme.sekunden) })}
              </Badge>
              <Button size="xs" variant="subtle" color="red" onClick={aufnahme.verwerfen} disabled={sendet !== null}>
                {t('sprachnotiz.aufnahmeVerwerfen')}
              </Button>
            </Group>
          ) : (
            <Button
              size="xl"
              radius="xl"
              color={nimmtAuf ? 'red' : 'ecocan'}
              leftSection={nimmtAuf ? <IconPlayerStopFilled size={26} /> : <IconMicrophone size={26} />}
              onClick={() => (nimmtAuf ? aufnahme.stoppen() : void aufnahme.starten())}
              disabled={sendet !== null}
              aria-pressed={nimmtAuf}
            >
              {nimmtAuf
                ? t('sprachnotiz.aufnahmeStoppen', { dauer: dauerAnzeigen(aufnahme.sekunden) })
                : t('sprachnotiz.aufnahmeStarten')}
            </Button>
          )}
          <Text size="xs" c="dimmed">
            {t('sprachnotiz.audioHinweis')}
          </Text>
        </Stack>
      ) : null}
      {(aufnahme.fehler || !mikrofonMoeglich) && (
        <Alert color="orange" variant="light" role="note" data-testid="sprachnotiz-mikrofon">
          {t(MIKROFON_SCHLUESSEL[aufnahme.fehler ?? 'nicht_verfuegbar'])}
        </Alert>
      )}

      <Textarea
        ref={textRef}
        label={mikrofonMoeglich && !aufnahme.fehler ? t('sprachnotiz.textOder') : t('sprachnotiz.textEingeben')}
        description={t('sprachnotiz.textBeispiel')}
        autosize
        minRows={3}
        value={text}
        onChange={(e) => setText(e.currentTarget.value)}
        disabled={sendet !== null || nimmtAuf}
      />

      <Fehlerhinweis fehler={fehler} />

      <Group gap="xs" grow>
        <Button variant="default" onClick={schliessen}>
          {t('allgemein.abbrechen')}
        </Button>
        <Button onClick={() => void auswerten()} loading={sendet === 'auswerten'} disabled={!hatEingabe || nimmtAuf}>
          {t('sprachnotiz.auswerten')}
        </Button>
      </Group>
    </Stack>
  );
}

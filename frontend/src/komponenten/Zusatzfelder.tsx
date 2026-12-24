// [R-03] [T-04] [T-01] Komponente „Zusatzfelder“ (§14.8) für alle sieben Objekte: Eingabe je Datentyp (Text, Zahl,
// Datum, Ja/Nein, Auswahl, Mehrfachauswahl) mit Pflicht-Markierung und Fehler am Feld, Anzeige mit inaktiven Werten
// (grau, nur lesend) und „Pflichtangabe fehlt: …“. Ohne definierte Felder erscheint nichts.
import { Alert, Checkbox, Group, NativeSelect, SimpleGrid, Stack, Text, Textarea, TextInput, Title } from '@mantine/core';
import { IconAlertTriangle } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import type { FeldDefinition } from '../api/verwaltung';
import { zahlAnzeigen } from '../seiten/projekt/werkzeug';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { datumAnzeigen } from '../werkzeuge/datum';
import { aktiveFelder, feldName, type ZusatzEingabe, type ZusatzWerte } from '../werkzeuge/zusatzfelder';

interface EingabeProps {
  definitionen: readonly FeldDefinition[];
  eingabe: ZusatzEingabe;
  setzen: (code: string, wert: string | string[]) => void;
  /** Fehler je Code (aus eingabePruefen oder zusatzFehlerAusApi) */
  fehler?: Readonly<Record<string, string>>;
  /** Überschrift „Weitere Angaben“ zeigen (Standard ja) */
  mitTitel?: boolean;
  /** eigene Überschrift (z. B. für die Beschäftigung im selben Formular) */
  titel?: string;
}

/** Auswahl-Optionen: aktive Werte der Liste; ein gespeicherter, inzwischen inaktiver Wert bleibt sichtbar. */
function useOptionen(liste: string | null, aktuell: readonly string[]) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  if (!liste) return [];
  const aktiv = auswahl.optionen(liste);
  const fehlend = aktuell.filter((c) => c && !aktiv.some((o) => o.value === c));
  return [...aktiv, ...fehlend.map((c) => ({ value: c, label: t('zusatzfelder.inaktivWert', { wert: auswahl.bezeichnung(liste, c) }) }))];
}

function Eingabefeld({ d, wert, setzen, fehler }: { d: FeldDefinition; wert: string | string[] | undefined; setzen: (w: string | string[]) => void; fehler?: string }) {
  const { t, i18n } = useTranslation();
  const label = feldName(d, i18n.language);
  const text = typeof wert === 'string' ? wert : '';
  const liste = Array.isArray(wert) ? wert : [];
  const optionen = useOptionen(d.auswahlliste, d.datentyp === 'mehrfachauswahl' ? liste : text ? [text] : []);
  const gemeinsam = { label, required: d.pflicht, error: fehler, 'data-testid': `zusatzfeld-${d.code}` };
  switch (d.datentyp) {
    case 'zahl':
      return <TextInput {...gemeinsam} inputMode="decimal" value={text} onChange={(e) => setzen(e.currentTarget.value)} />;
    case 'datum':
      return <TextInput {...gemeinsam} type="date" min="1900-01-01" max="2099-12-31" value={text} onChange={(e) => setzen(e.currentTarget.value)} />;
    case 'ja_nein':
      return (
        <NativeSelect
          {...gemeinsam}
          value={text}
          onChange={(e) => setzen(e.currentTarget.value)}
          data={[
            { value: '', label: t('allgemein.keineAngabe') },
            { value: 'true', label: t('allgemein.ja') },
            { value: 'false', label: t('allgemein.nein') },
          ]}
        />
      );
    case 'auswahl':
      return (
        <NativeSelect
          {...gemeinsam}
          value={text}
          onChange={(e) => setzen(e.currentTarget.value)}
          data={[{ value: '', label: t('allgemein.keineAngabe') }, ...optionen]}
        />
      );
    case 'mehrfachauswahl':
      return (
        <Checkbox.Group {...gemeinsam} value={liste} onChange={(v) => setzen(v)}>
          <Group gap="sm" mt={4}>
            {optionen.map((o) => (
              <Checkbox key={o.value} value={o.value} label={o.label} />
            ))}
          </Group>
        </Checkbox.Group>
      );
    default:
      return <Textarea {...gemeinsam} autosize minRows={1} maxRows={6} maxLength={2000} value={text} onChange={(e) => setzen(e.currentTarget.value)} />;
  }
}

/** Eingabe der aktiven Zusatzfelder eines Objekts. */
export function ZusatzfelderEingabe({ definitionen, eingabe, setzen, fehler = {}, mitTitel = true, titel }: EingabeProps) {
  const { t } = useTranslation();
  const felder = aktiveFelder(definitionen);
  if (felder.length === 0) return null;
  return (
    <Stack gap="xs" data-testid="zusatzfelder-eingabe">
      {mitTitel && (
        <Title order={3} size="h5">
          {titel ?? t('zusatzfelder.titel')}
        </Title>
      )}
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
        {felder.map((d) => (
          <Eingabefeld key={d.code} d={d} wert={eingabe[d.code]} setzen={(w) => setzen(d.code, w)} fehler={fehler[d.code]} />
        ))}
      </SimpleGrid>
    </Stack>
  );
}

function wertText(d: FeldDefinition | undefined, wert: unknown, sprache: string, ja: string, nein: string, bezeichnung: (l: string, c: string) => string): string {
  if (wert === null || wert === undefined || wert === '') return '';
  if (!d) return Array.isArray(wert) ? wert.join(', ') : String(wert);
  switch (d.datentyp) {
    case 'zahl':
      return typeof wert === 'number' ? zahlAnzeigen(wert, sprache, 10) : String(wert);
    case 'datum':
      return datumAnzeigen(String(wert), sprache);
    case 'ja_nein':
      return wert === true ? ja : wert === false ? nein : String(wert);
    case 'auswahl':
      return d.auswahlliste ? bezeichnung(d.auswahlliste, String(wert)) : String(wert);
    case 'mehrfachauswahl':
      return (Array.isArray(wert) ? wert : [wert]).map((c) => (d.auswahlliste ? bezeichnung(d.auswahlliste, String(c)) : String(c))).join(', ');
    default:
      return String(wert);
  }
}

interface AnzeigeProps {
  definitionen: readonly FeldDefinition[];
  /** Felddefinitionen noch unterwegs: neutraler Ladezustand statt Feldcodes */
  laden: boolean;
  werte: ZusatzWerte | null | undefined;
  inaktiv?: ZusatzWerte | null;
  fehlend?: readonly string[] | null;
}

/** Anzeige der Zusatzfelder: aktive Felder, darunter Werte deaktivierter Felder grau (nur lesend). */
export function ZusatzfelderAnzeige({ definitionen, laden, werte, inaktiv, fehlend }: AnzeigeProps) {
  const { t, i18n } = useTranslation();
  const auswahl = useAuswahl();
  if (laden) {
    // Ohne Werte erscheint nichts, damit bei Datensätzen ohne eigene Felder kein Text aufblitzt.
    const hatInhalt = Object.keys(werte ?? {}).length > 0 || Object.keys(inaktiv ?? {}).length > 0 || (fehlend ?? []).length > 0;
    return hatInhalt ? (
      <Text size="sm" c="dimmed" aria-busy data-testid="zusatzfelder-laden">
        {t('allgemein.laden')}
      </Text>
    ) : null;
  }
  const aktiv = aktiveFelder(definitionen);
  const inaktivEintraege = Object.entries(inaktiv ?? {});
  const fehlendNamen = (fehlend ?? []).map((c) => {
    const d = definitionen.find((x) => x.code === c);
    return d ? feldName(d, i18n.language) : c;
  });
  if (aktiv.length === 0 && inaktivEintraege.length === 0 && fehlendNamen.length === 0) return null;
  const text = (d: FeldDefinition | undefined, w: unknown) => {
    const s = wertText(d, w, i18n.language, t('allgemein.ja'), t('allgemein.nein'), (l, c) => {
      const name = auswahl.bezeichnung(l, c);
      const istAktiv = auswahl.listen.find((x) => x.code === l)?.werte.find((x) => x.code === c)?.aktiv !== false;
      return istAktiv ? name : t('zusatzfelder.inaktivWert', { wert: name });
    });
    return s || '–';
  };
  return (
    <Stack gap="xs" data-testid="zusatzfelder-anzeige">
      {fehlendNamen.length > 0 && (
        <Alert color="orange" variant="light" icon={<IconAlertTriangle size={16} />} data-testid="zusatzfelder-fehlend" p="xs">
          {t('zusatzfelder.pflichtFehlt', { felder: fehlendNamen.join(', ') })}
        </Alert>
      )}
      {aktiv.length > 0 && (
        <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="md">
          {aktiv.map((d) => (
            <Stack key={d.code} gap={0} data-testid={`zusatzwert-${d.code}`}>
              <Text size="xs" c="dimmed">
                {feldName(d, i18n.language)}
              </Text>
              <Text size="sm" style={{ wordBreak: 'break-word', whiteSpace: 'pre-wrap' }}>
                {text(d, werte?.[d.code])}
              </Text>
            </Stack>
          ))}
        </SimpleGrid>
      )}
      {inaktivEintraege.length > 0 && (
        <Stack gap={2} data-testid="zusatzfelder-inaktiv">
          <Text size="xs" c="dimmed">
            {t('zusatzfelder.inaktivTitel')}
          </Text>
          {inaktivEintraege.map(([code, w]) => {
            const d = definitionen.find((x) => x.code === code);
            return (
              <Text key={code} size="sm" c="dimmed" data-testid={`zusatzwert-inaktiv-${code}`}>
                {d ? feldName(d, i18n.language) : code}: {text(d, w)}
              </Text>
            );
          })}
        </Stack>
      )}
    </Stack>
  );
}

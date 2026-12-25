// [P-08] [P-09] Einstellungen bearbeiten (Recht einstellungen.verwalten), z. B. Ampel rot ab N überfälligen
// Wiedervorlagen und Warnfrist für die Geschäftsführung. Startwerte, die noch niemand gespeichert hat
// (startwert_unbestaetigt), sind deutlich markiert und lassen sich mit „Bestätigen“ unverändert speichern (§11.2).
// Eingabeart und Grenzen kommen aus `typ`, `min`, `max` von GET /einstellungen (Scheibe C), keine eigene Typtabelle.
import { Alert, Badge, Button, Card, Group, Loader, NativeSelect, Stack, Text, TextInput } from '@mantine/core';
import { IconCheck } from '@tabler/icons-react';
import { useState } from 'react';
import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';
import { einstellungAendern, einstellungenLaden } from '../api/projektarbeit';
import type { Einstellung } from '../api/typen';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode, fehlerDetails, feldFehler } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { zahlFuerEingabe, zahlLesen } from './projekt/werkzeug';

/** Typ und Grenzen (einschließlich) liefert GET /einstellungen (Block P, Scheibe C). */
type Typ = Pick<Einstellung, 'typ' | 'min' | 'max'> & { werte?: string[] };

/** Bekannte Schlüssel mit Namen aus der Sprachdatei. */
const NAMEN: Readonly<Record<string, string>> = {
  ampel_rot_ab_ueberfaellig: 'einstellungen.namen.ampel_rot_ab_ueberfaellig',
  wiedervorlage_warnung_tage: 'einstellungen.namen.wiedervorlage_warnung_tage',
  garantie_monate_standard: 'einstellungen.namen.garantie_monate_standard',
  nachfass_tage: 'einstellungen.namen.nachfass_tage',
  backup_aufbewahrung_tage: 'einstellungen.namen.backup_aufbewahrung_tage',
  mindestmarge_pct: 'einstellungen.namen.mindestmarge_pct',
  co2_faktor_g_kwh_standard: 'einstellungen.namen.co2_faktor_g_kwh_standard',
  ki_bewertung_nachts: 'einstellungen.namen.ki_bewertung_nachts',
  foerderung_erinnerung_tage: 'einstellungen.namen.foerderung_erinnerung_tage',
  garantie_erinnerung_tage: 'einstellungen.namen.garantie_erinnerung_tage',
  // Block A [A-03] [A-08]
  angebot_gueltig_tage: 'einstellungen.namen.angebot_gueltig_tage',
  angebot_oeffnung_verfolgen: 'einstellungen.namen.angebot_oeffnung_verfolgen',
  // Block W [W-01] [W-02]
  auswertung_ist_basis: 'einstellungen.namen.auswertung_ist_basis',
};

/** [W-01] Texte der Werte bei typ auswahl (Wert -> Schlüssel); unbekannte Werte erscheinen roh. */
const AUSWAHL_WERTE: Readonly<Record<string, string>> = {
  auftragseingang: 'einstellungen.auswahlWerte.auftragseingang',
  rechnung: 'einstellungen.auswahlWerte.rechnung',
};

/** Zusätzliche Hinweise je Schlüssel (z. B. Datenschutz beim Öffnungspixel, A-08). */
const HINWEISE: Readonly<Record<string, string>> = {
  angebot_oeffnung_verfolgen: 'einstellungen.hinweise.angebot_oeffnung_verfolgen',
  auswertung_ist_basis: 'einstellungen.hinweise.auswertung_ist_basis',
};

function textAusWert(typ: Typ, wert: unknown): string {
  if (wert === null || wert === undefined) return '';
  if (typ.typ === 'bool') return wert === true ? 'true' : wert === false ? 'false' : '';
  if (typ.typ === 'text' || typ.typ === 'auswahl') return String(wert);
  if (typ.typ === 'liste_ganzzahl') return Array.isArray(wert) ? wert.join(', ') : String(wert);
  return typeof wert === 'number' ? zahlFuerEingabe(wert) : String(wert);
}

/** Eingabe -> Wert für PATCH; undefined = ungültig (Fehlertext-Schlüssel im zweiten Element). */
export function wertLesen(typ: Typ, text: string, schluessel = ''): [unknown, string | null] {
  // Listen dürfen nicht leer sein (Vertrag), daher vor „leer = nicht festgelegt“
  if (typ.typ === 'liste_ganzzahl') return listeLesen(typ, text, AUFSTEIGEND.has(schluessel));
  // [W-01] auswahl: nie null (422 wert_pflicht), nur Werte aus der Liste
  if (typ.typ === 'auswahl') return typ.werte?.includes(text) ? [text, null] : [undefined, 'einstellungen.ungueltig.auswahl'];
  if (text.trim() === '') return [null, null];
  if (typ.typ === 'bool') return [text === 'true', null];
  if (typ.typ === 'text') return [text.trim(), null];
  const zahl = zahlLesen(text);
  if (zahl === null || zahl === undefined) return [undefined, 'einstellungen.ungueltig.zahl'];
  if (typ.typ === 'ganzzahl' && !Number.isInteger(zahl)) return [undefined, 'einstellungen.ungueltig.ganz'];
  if ((typ.min !== null && zahl < typ.min) || (typ.max !== null && zahl > typ.max)) {
    return [undefined, 'einstellungen.ungueltig.bereich'];
  }
  return [zahl, null];
}

/**
 * Schlüssel, deren Liste der Server AUFSTEIGEND speichert und sortiert (Vertrag Block A: nachfass_tage [A-08]).
 * Alle übrigen Listen (z. B. foerderung_erinnerung_tage, P-17) speichert er absteigend.
 */
const AUFSTEIGEND: ReadonlySet<string> = new Set(['nachfass_tage']);

/**
 * [P-17] [P-18] [A-08] Liste ganzer Zahlen („7, 2“): nicht leer, ohne Doppelte, jede innerhalb min/max; sortiert in
 * der Reihenfolge, in der der Server speichert. Angezeigt wird nach dem Speichern immer der Wert aus der Antwort.
 */
function listeLesen(typ: Typ, text: string, aufsteigend = false): [unknown, string | null] {
  const teile = text.split(/[\s,;]+/).filter(Boolean);
  if (teile.length === 0) return [undefined, 'einstellungen.ungueltig.listeLeer'];
  const zahlen: number[] = [];
  for (const teil of teile) {
    if (!/^-?\d+$/.test(teil)) return [undefined, 'einstellungen.ungueltig.liste'];
    const zahl = Number(teil);
    if ((typ.min !== null && zahl < typ.min) || (typ.max !== null && zahl > typ.max)) return [undefined, 'einstellungen.ungueltig.bereich'];
    zahlen.push(zahl);
  }
  if (new Set(zahlen).size !== zahlen.length) return [undefined, 'einstellungen.ungueltig.listeDoppelt'];
  return [zahlen.sort((a, b) => (aufsteigend ? a - b : b - a)), null];
}

function bereichText(typ: Typ, t: TFunction): string {
  if (typ.typ === 'bool' || typ.typ === 'auswahl') return '';
  if (typ.typ === 'text') return t('einstellungen.bereichText');
  if (typ.typ === 'liste_ganzzahl') {
    return typ.min !== null && typ.max !== null
      ? t('einstellungen.bereichListeVonBis', { min: typ.min, max: typ.max })
      : t('einstellungen.bereichListe');
  }
  if (typ.min !== null && typ.max !== null) return t('einstellungen.bereichVonBis', { min: typ.min, max: typ.max });
  const ganz = typ.typ === 'ganzzahl';
  if (typ.min !== null) return t(ganz ? 'einstellungen.bereichGanz' : 'einstellungen.bereichAb', { min: typ.min });
  if (typ.max !== null) return t(ganz ? 'einstellungen.bereichGanzBis' : 'einstellungen.bereichBis', { max: typ.max });
  return t(ganz ? 'einstellungen.bereichGanzFrei' : 'einstellungen.bereichFrei');
}

/** Bekannte Typen laut Vertrag; ein unbekannter `typ` wird nur angezeigt. */
const TYPEN: ReadonlySet<string> = new Set(['ganzzahl', 'dezimal', 'bool', 'liste_ganzzahl', 'text', 'auswahl']);

function Zeile({ e, gespeichert }: { e: Einstellung; gespeichert: (neu: Einstellung) => void }) {
  const { t, i18n } = useTranslation();
  const typ: Typ | null = TYPEN.has(e.typ) ? { typ: e.typ, min: e.min ?? null, max: e.max ?? null, werte: e.werte } : null;
  const [text, setText] = useState(() => (typ ? textAusWert(typ, e.wert) : ''));
  const [pruef, setPruef] = useState<string | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const name = NAMEN[e.schluessel] ? t(NAMEN[e.schluessel] ?? '') : e.schluessel;
  // 422 validierung mit details {feld: "wert", schluessel} (Vertrag) oder [{feld, hinweis}]
  const server =
    fehlerCode(fehler) === 'validierung' && fehlerDetails(fehler).feld === 'wert'
      ? t('einstellungen.ungueltig.bereich')
      : feldFehler(fehler).wert;

  async function speichern(wert: unknown) {
    setSendet(true);
    setFehler(null);
    try {
      const neu = await einstellungAendern(e.schluessel, wert);
      // [A-08] Immer den Wert zeigen, den der Server zurückgibt (z. B. nachfass_tage aufsteigend sortiert)
      if (typ) setText(textAusWert(typ, neu.wert));
      gespeichert(neu);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  function speichernAusEingabe() {
    if (!typ) return;
    const [wert, problem] = wertLesen(typ, text, e.schluessel);
    setPruef(problem);
    if (problem === null) void speichern(wert);
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid="einstellung" data-schluessel={e.schluessel}
      style={e.startwert_unbestaetigt ? { borderColor: 'var(--mantine-color-orange-6)', borderLeftWidth: 4 } : undefined}>
      <Stack gap="xs">
        <Group justify="space-between" wrap="wrap" gap="xs">
          <Text fw={600}>{name}</Text>
          <Group gap={4}>
            {e.kennungen && (
              <Badge variant="outline" color="gray" style={{ textTransform: 'none' }}>
                {e.kennungen}
              </Badge>
            )}
            {e.startwert_unbestaetigt && (
              <Badge color="orange" variant="filled" style={{ textTransform: 'none' }}>
                {t('einstellungen.startwertUnbestaetigt')}
              </Badge>
            )}
          </Group>
        </Group>
        {e.beschreibung && (
          <Text size="sm" c="dimmed">
            {e.beschreibung}
          </Text>
        )}
        {HINWEISE[e.schluessel] && (
          <Alert color="blue" variant="light" role="note" data-testid="einstellung-hinweis" p="xs">
            <Text size="sm">{t(HINWEISE[e.schluessel] ?? '')}</Text>
          </Alert>
        )}
        {typ ? (
          <Group align="flex-end" gap="xs" wrap="wrap">
            {typ.typ === 'auswahl' ? (
              <NativeSelect
                label={t('einstellungen.wert')}
                value={text}
                onChange={(ev) => {
                  setText(ev.currentTarget.value);
                  setPruef(null);
                }}
                data={(typ.werte ?? []).map((w) => ({ value: w, label: AUSWAHL_WERTE[w] ? t(AUSWAHL_WERTE[w] ?? '') : w }))}
                error={pruef ? t(pruef) : server}
              />
            ) : typ.typ === 'bool' ? (
              <NativeSelect
                label={t('einstellungen.wert')}
                value={text}
                onChange={(ev) => setText(ev.currentTarget.value)}
                data={[
                  { value: '', label: t('einstellungen.nichtFestgelegt') },
                  { value: 'true', label: t('einstellungen.ja') },
                  { value: 'false', label: t('einstellungen.nein') },
                ]}
                error={server}
              />
            ) : (
              <TextInput
                label={t('einstellungen.wert')}
                description={bereichText(typ, t)}
                placeholder={typ.typ === 'liste_ganzzahl' ? t('einstellungen.listeBeispiel') : t('einstellungen.nichtFestgelegt')}
                inputMode={typ.typ === 'text' || typ.typ === 'liste_ganzzahl' ? 'text' : 'decimal'}
                value={text}
                onChange={(ev) => {
                  setText(ev.currentTarget.value);
                  setPruef(null);
                }}
                error={pruef ? t(pruef) : server}
                maw={typ.typ === 'text' ? 420 : 220}
              />
            )}
            <Button onClick={speichernAusEingabe} loading={sendet} variant="light" aria-label={t('einstellungen.speichernFuer', { name })}>
              {t('einstellungen.speichern')}
            </Button>
            {e.startwert_unbestaetigt && (
              <Button
                color="orange"
                leftSection={<IconCheck size={16} />}
                onClick={() => void speichern(e.wert)}
                loading={sendet}
                aria-label={t('einstellungen.bestaetigenFuer', { name })}
              >
                {t('einstellungen.bestaetigen')}
              </Button>
            )}
          </Group>
        ) : (
          <Text size="sm">{t('einstellungen.nurAnzeige', { wert: JSON.stringify(e.wert) })}</Text>
        )}
        {e.startwert_unbestaetigt && (
          <Text size="xs" c="orange.8">
            {t('einstellungen.startwertHinweis')}
          </Text>
        )}
        {e.geaendert_von && (
          <Text size="xs" c="dimmed">
            {t('einstellungen.geaendert', { name: e.geaendert_von.name, zeitpunkt: zeitpunktAnzeigen(e.geaendert_am, i18n.language) })}
          </Text>
        )}
        {!server && <Fehlerhinweis fehler={fehler} />}
      </Stack>
    </Card>
  );
}

export function Einstellungen() {
  const { t } = useTranslation();
  const liste = useAnfrage('einstellungen', (signal) => einstellungenLaden(signal));
  const [neu, setNeu] = useState<Record<string, Einstellung>>({});
  const eintraege = (liste.daten ?? []).map((e) => neu[e.schluessel] ?? e);
  const offen = eintraege.filter((e) => e.startwert_unbestaetigt).length;
  return (
    <Stack gap="md" data-ansicht="einstellungen">
      <Seitenkopf titel={t('ansichten.einstellungen.titel')} />
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {offen > 0 && (
        <Alert color="orange" variant="light" role="note">
          {t('einstellungen.offeneStartwerte', { count: offen, anzahl: offen })}
        </Alert>
      )}
      {eintraege.map((e) => (
        <Zeile key={`${e.schluessel}|${e.geaendert_am ?? ''}|${JSON.stringify(e.wert)}`} e={e} gespeichert={(x) => setNeu((alt) => ({ ...alt, [x.schluessel]: x }))} />
      ))}
    </Stack>
  );
}

// Gemeinsame Bausteine der Auswertungen (Block W) [W-01] [W-02] [W-03] [W-04] [K-06] [R-02] [T-01] [T-04]
// - Kennzahl-Kachel, Hinweise aus dem Antwortkopf (nur eigene Zahlen, nur sichtbare Firmen, Ist-Basis),
// - 403 keine_berechtigung als neutraler Hinweis (z. B. auswertung.eigene fragt eine Team-Ansicht an),
// - Tabelle am PC, Karten am Handy (T-01),
// - Geschäftsjahr-Wahl wie in der Bestellliste.
import { Alert, Badge, Card, Group, NativeSelect, Progress, SimpleGrid, Stack, Table, Text } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconInfoCircle, IconLock } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import type { AuswertungKopf } from '../../api/auswertungen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { datumAnzeigen, datumSprache } from '../../werkzeuge/datum';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { geschaeftsjahrAuswahl, geschaeftsjahrBegrenzt, geschaeftsjahrKurz, geschaeftsjahrVon } from '../../werkzeuge/geschaeftsjahr';
import { betragAnzeigen, zahlAnzeigen } from '../projekt/werkzeug';

/** Rechte für die Auswertungen (W0). */
export function useAuswertungRechte(): { alle: boolean; eigene: boolean; irgendeins: boolean } {
  const { hatEinesDerRechte } = useAuth();
  const alle = hatEinesDerRechte(['auswertung.alle']);
  const eigene = hatEinesDerRechte(['auswertung.eigene']);
  return { alle, eigene, irgendeins: alle || eigene };
}

export function useHandy(): boolean {
  return useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
}

export function laufendesGj(): number {
  return geschaeftsjahrBegrenzt(geschaeftsjahrVon(new Date()));
}

export function useFormat(): { euro: (n: number | null | undefined) => string; pct: (n: number | null | undefined) => string; zahl: (n: number | null | undefined) => string } {
  const { i18n } = useTranslation();
  const s = i18n.language;
  return {
    euro: (n) => (n === null || n === undefined ? '–' : betragAnzeigen(n, s)),
    pct: (n) => (n === null || n === undefined ? '–' : `${zahlAnzeigen(n, s, 2)} %`),
    zahl: (n) => (n === null || n === undefined ? '–' : zahlAnzeigen(n, s, 0)),
  };
}

/** „2027-01“ -> „Jänner 2027“ (kurz: „Jän. 27“). */
export function monatText(monat: string, sprache: string, kurz = false): string {
  const [j, m] = monat.split('-').map(Number);
  if (!j || !m) return monat;
  return new Date(j, m - 1, 1).toLocaleDateString(datumSprache(sprache), kurz ? { month: 'short', year: '2-digit' } : { month: 'long', year: 'numeric' });
}

/** Schlüssel der Ist-Basis (Einstellung auswertung_ist_basis). */
export const IST_BASIS_SCHLUESSEL: Readonly<Record<string, string>> = {
  auftragseingang: 'auswertung.istBasis.auftragseingang',
  rechnung: 'auswertung.istBasis.rechnung',
};

export function GjWahl({ gj, aendern, label }: { gj: number; aendern: (gj: number) => void; label?: string }) {
  const { t } = useTranslation();
  return (
    <NativeSelect
      size="xs"
      label={label ?? t('auswertung.geschaeftsjahr')}
      value={String(gj)}
      onChange={(e) => aendern(Number(e.currentTarget.value))}
      data={geschaeftsjahrAuswahl(new Date()).map((g) => ({ value: String(g), label: geschaeftsjahrKurz(g) }))}
      w={130}
    />
  );
}

interface KennzahlProps {
  titel: string;
  wert: string;
  zusatz?: ReactNode;
  testId: string;
  /** 0–100 für einen schlichten Balken (z. B. Erreichung) */
  balken?: number | null;
  farbe?: string;
}

export function Kennzahl({ titel, wert, zusatz, testId, balken, farbe }: KennzahlProps) {
  return (
    <Card withBorder padding="sm" radius="md" data-testid={testId}>
      <Stack gap={2}>
        <Text size="sm" c="dimmed">
          {titel}
        </Text>
        <Text fw={700} size="xl" c={farbe} data-testid={`${testId}-wert`}>
          {wert}
        </Text>
        {balken !== undefined && balken !== null && <Progress value={Math.max(0, Math.min(100, balken))} size="sm" color={balken >= 100 ? 'green' : 'blue'} aria-hidden />}
        {zusatz && (
          <Text size="sm" component="div">
            {zusatz}
          </Text>
        )}
      </Stack>
    </Card>
  );
}

/** Kacheln: am Handy einspaltig (T-01). */
export function Kacheln({ children, spalten = 4 }: { children: ReactNode; spalten?: number }) {
  return (
    <SimpleGrid cols={{ base: 1, sm: 2, lg: spalten }} spacing="sm">
      {children}
    </SimpleGrid>
  );
}

/** Hinweise aus dem Antwortkopf (W0) [R-02]. */
export function KopfHinweise({ kopf, mitBasis = true }: { kopf: AuswertungKopf; mitBasis?: boolean }) {
  const { t, i18n } = useTranslation();
  return (
    <Stack gap={4}>
      <Group gap="xs" wrap="wrap">
        {mitBasis && (
          <Badge variant="light" style={{ textTransform: 'none' }} data-testid="ist-basis">
            {t('auswertung.istBasisLabel', { basis: t(IST_BASIS_SCHLUESSEL[kopf.ist_basis] ?? 'auswertung.istBasis.auftragseingang') })}
          </Badge>
        )}
        <Text size="xs" c="dimmed">
          {t('auswertung.stichtag', { datum: datumAnzeigen(kopf.stichtag, i18n.language) })}
        </Text>
      </Group>
      {kopf.nur_eigene && (
        <Alert color="blue" variant="light" p="xs" icon={<IconInfoCircle size={16} />} role="note" data-testid="hinweis-nur-eigene">
          {t('auswertung.nurEigene')}
        </Alert>
      )}
      {kopf.nur_sichtbare_firmen && (
        <Alert color="gray" variant="light" p="xs" icon={<IconInfoCircle size={16} />} role="note" data-testid="hinweis-nur-sichtbare">
          {t('auswertung.nurSichtbareFirmen')}
        </Alert>
      )}
    </Stack>
  );
}

/** [R-02] Neutraler Hinweis: Für diese Ansicht fehlt ein Recht. */
export function KeinZugriff({ recht }: { recht?: string }) {
  const { t } = useTranslation();
  return (
    <Alert color="gray" variant="light" icon={<IconLock size={16} />} role="note" data-testid="hinweis-kein-zugriff">
      {recht ? t('auswertung.keinZugriffRecht', { recht }) : t('auswertung.keinZugriff')}
    </Alert>
  );
}

/** [R-02] 403 keine_berechtigung als neutraler Hinweis mit dem fehlenden Recht; andere Fehler wie üblich. */
export function AuswertungFehler({ fehler }: { fehler: unknown }) {
  if (!fehler) return null;
  if (fehlerCode(fehler) === 'keine_berechtigung') {
    const recht = fehlerDetails(fehler).recht;
    return <KeinZugriff recht={typeof recht === 'string' ? recht : undefined} />;
  }
  return <Fehlerhinweis fehler={fehler} />;
}

/** Schlichte waagrechte Balken (keine Diagramm-Abhängigkeit, §15.10). */
export function Balken({ zeilen, testId }: { zeilen: readonly { schluessel: string; name: string; wert: number; text: string; label: string; farbe?: string }[]; testId: string }) {
  const max = Math.max(1, ...zeilen.map((z) => z.wert));
  return (
    <Stack gap={6} data-testid={testId}>
      {zeilen.map((z) => (
        <Stack key={z.schluessel} gap={1}>
          <Group justify="space-between" gap="xs" wrap="wrap">
            <Text size="sm">{z.name}</Text>
            <Text size="xs" c="dimmed">
              {z.text}
            </Text>
          </Group>
          <Progress value={Math.max(0, (z.wert / max) * 100)} size="sm" color={z.farbe ?? 'blue'} aria-label={z.label} />
        </Stack>
      ))}
    </Stack>
  );
}

export interface Spalte<Z> {
  schluessel: string;
  titel: ReactNode;
  wert: (z: Z) => ReactNode;
  rechts?: boolean;
  /** hervorgehobene Hauptgröße (Ist-Basis) */
  haupt?: boolean;
}

interface TabelleProps<Z> {
  spalten: readonly Spalte<Z>[];
  zeilen: readonly Z[];
  schluessel: (z: Z, i: number) => string;
  /** erste Spalte = Bezeichnung der Zeile (am Handy Kartentitel) */
  zeilenTestId: string;
  summe?: Z | null;
  summeTitel?: string;
  minBreite?: number;
}

/** [T-01] Tabelle am PC, Karten am Handy. Die erste Spalte ist die Bezeichnung der Zeile. */
export function AuswertungTabelle<Z>({ spalten, zeilen, schluessel, zeilenTestId, summe, summeTitel, minBreite = 640 }: TabelleProps<Z>) {
  const handy = useHandy();
  const [kopfSpalte, ...werte] = spalten;
  if (!kopfSpalte) return null;
  if (handy) {
    const karte = (z: Z, key: string, testId: string, titel?: ReactNode) => (
      <Card key={key} withBorder padding="sm" radius="md" data-testid={testId}>
        <Stack gap={4}>
          <Text fw={600}>{titel ?? kopfSpalte.wert(z)}</Text>
          {werte.map((s) => (
            <Group key={s.schluessel} justify="space-between" gap="xs" wrap="nowrap">
              <Text size="sm" c="dimmed" component="div">
                {s.titel}
              </Text>
              <Text size="sm" fw={s.haupt ? 700 : undefined} ta="right" component="div">
                {s.wert(z)}
              </Text>
            </Group>
          ))}
        </Stack>
      </Card>
    );
    return (
      <Stack gap="xs" data-testid="auswertung-karten">
        {zeilen.map((z, i) => karte(z, schluessel(z, i), zeilenTestId))}
        {summe && karte(summe, 'summe', `${zeilenTestId}-summe`, summeTitel)}
      </Stack>
    );
  }
  return (
    <Table.ScrollContainer minWidth={minBreite}>
      <Table striped fz="sm" verticalSpacing={4} data-testid="auswertung-tabelle">
        <Table.Thead>
          <Table.Tr>
            {spalten.map((s) => (
              <Table.Th key={s.schluessel} ta={s.rechts ? 'right' : undefined} data-spalte={s.schluessel} style={s.haupt ? { fontWeight: 800 } : undefined}>
                {s.titel}
              </Table.Th>
            ))}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {zeilen.map((z, i) => (
            <Table.Tr key={schluessel(z, i)} data-testid={zeilenTestId}>
              {spalten.map((s) => (
                <Table.Td key={s.schluessel} ta={s.rechts ? 'right' : undefined} fw={s.haupt ? 700 : undefined}>
                  {s.wert(z)}
                </Table.Td>
              ))}
            </Table.Tr>
          ))}
        </Table.Tbody>
        {summe && (
          <Table.Tfoot>
            <Table.Tr data-testid={`${zeilenTestId}-summe`} fw={700}>
              <Table.Td>{summeTitel}</Table.Td>
              {werte.map((s) => (
                <Table.Td key={s.schluessel} ta={s.rechts ? 'right' : undefined}>
                  {s.wert(summe)}
                </Table.Td>
              ))}
            </Table.Tr>
          </Table.Tfoot>
        )}
      </Table>
    </Table.ScrollContainer>
  );
}

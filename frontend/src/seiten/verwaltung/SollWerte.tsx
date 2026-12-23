// [W-01] Soll-Werte pflegen (/verwaltung/soll-werte, Recht einstellungen.verwalten; Vertrag W2, §15.4).
// - Je Geschäftsjahr: Gesamtziel, je Team, je Verkäufer; zwölf Monatsfelder Juli bis Juni („JJJJ-MM“).
// - Jahres-Soll wird nicht gespeichert, es ist die Summe der Monate. „Jahressoll gleichmäßig verteilen“ rechnet im
//   Browser: Betrag / 12 auf Cent, die Rundungsdifferenz in den Juni.
// - PUT sendet nur geänderte Monate; ein geleertes Feld sendet betrag null (löscht den Monat).
// - Neben dem Gesamtziel als Hinweis: Summe der Verkäufer- und Teamziele (Frage 46: eigene Vorgabe, keine Summe).
import { Alert, Button, Card, Group, Loader, NativeSelect, SimpleGrid, Stack, Text, TextInput, Title } from '@mantine/core';
import { IconInfoCircle, IconPencil } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { sollWerteLaden, sollWerteSetzen, teamsLaden, type SollMonat, type SollZeile } from '../../api/auswertungen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { fehlerCode } from '../../werkzeuge/fehler';
import { GJ_MAX, GJ_MIN, geschaeftsjahrBegrenzt, geschaeftsjahrKurz, geschaeftsjahrVon } from '../../werkzeuge/geschaeftsjahr';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { monatText, useFormat } from '../auswertung/teile';
import { zahlFuerEingabe, zahlLesen } from '../projekt/werkzeug';

/** Die zwölf Monate eines Geschäftsjahres als „JJJJ-MM“, Juli bis Juni. */
export function monateDesGj(gj: number): string[] {
  return Array.from({ length: 12 }, (_, i) => {
    const m = ((6 + i) % 12) + 1;
    const j = i < 6 ? gj : gj + 1;
    return `${j}-${String(m).padStart(2, '0')}`;
  });
}

/** Jahressoll gleichmäßig auf zwölf Monate (Cent), Rest in den Juni (letzter Monat). */
export function jahressollVerteilen(betrag: number): number[] {
  const cent = Math.round(betrag * 100);
  const je = Math.floor(cent / 12);
  const rest = cent - je * 12;
  return Array.from({ length: 12 }, (_, i) => (i === 11 ? je + rest : je) / 100);
}

function leereZeile(gj: number, art: Pick<SollZeile, 'ebene' | 'benutzer' | 'team'>): SollZeile {
  return { gj, ...art, monate: monateDesGj(gj).map((monat) => ({ monat, betrag: null })), summe: 0 };
}

function zeilenTitel(z: SollZeile, t: (k: string) => string): string {
  if (z.ebene === 'gesamt') return t('soll.gesamtziel');
  if (z.team) return z.team.name;
  return z.benutzer ? `${z.benutzer.name} (${z.benutzer.kuerzel})` : '';
}

function Editor({ zeile, gespeichert, abbrechen }: { zeile: SollZeile; gespeichert: (z: SollZeile) => void; abbrechen: () => void }) {
  const { t, i18n } = useTranslation();
  const [texte, setTexte] = useState<string[]>(() => zeile.monate.map((m) => zahlFuerEingabe(m.betrag)));
  const [jahr, setJahr] = useState('');
  const [pruef, setPruef] = useState<Record<number, string>>({});
  const [jahrPruef, setJahrPruef] = useState<string | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const titel = zeilenTitel(zeile, t);

  function verteilen() {
    const b = zahlLesen(jahr);
    if (b === null || b === undefined || b < 0) {
      setJahrPruef(t('soll.betragUngueltig'));
      return;
    }
    setJahrPruef(null);
    setTexte(jahressollVerteilen(b).map((x) => zahlFuerEingabe(x)));
  }

  async function speichern() {
    const p: Record<number, string> = {};
    const geaendert: SollMonat[] = [];
    texte.forEach((text, i) => {
      const wert = zahlLesen(text);
      if (wert === undefined || (wert !== null && wert < 0)) {
        p[i] = t('soll.betragUngueltig');
        return;
      }
      const alt = zeile.monate[i];
      if (alt && (alt.betrag ?? null) !== wert) geaendert.push({ monat: alt.monat, betrag: wert });
    });
    setPruef(p);
    if (Object.keys(p).length > 0) return;
    if (geaendert.length === 0) {
      abbrechen();
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      gespeichert(await sollWerteSetzen({ gj: zeile.gj, benutzer_id: zeile.benutzer?.id ?? null, team_id: zeile.team?.id ?? null, monate: geaendert }));
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Stack gap="sm" data-testid="soll-editor">
      <Group align="flex-end" gap="xs" wrap="wrap">
        <TextInput
          label={t('soll.jahressoll')}
          inputMode="decimal"
          value={jahr}
          onChange={(e) => setJahr(e.currentTarget.value)}
          error={jahrPruef}
          w={180}
        />
        <Button variant="light" onClick={verteilen} aria-label={t('soll.verteilenFuer', { name: titel })}>
          {t('soll.verteilen')}
        </Button>
      </Group>
      <SimpleGrid cols={{ base: 2, sm: 3, md: 4, lg: 6 }} spacing="xs">
        {zeile.monate.map((m, i) => (
          <TextInput
            key={m.monat}
            size="xs"
            label={monatText(m.monat, i18n.language)}
            inputMode="decimal"
            value={texte[i] ?? ''}
            onChange={(e) => {
              const v = e.currentTarget.value;
              setTexte((alt) => alt.map((x, j) => (j === i ? v : x)));
            }}
            error={pruef[i]}
            data-monat={m.monat}
          />
        ))}
      </SimpleGrid>
      {fehlerCode(fehler) === 'kein_verkaeufer' ? (
        <Alert color="red" variant="light" role="alert">
          {t('fehler.api.kein_verkaeufer')}
        </Alert>
      ) : (
        <Fehlerhinweis fehler={fehler} />
      )}
      <Group justify="flex-end" gap="xs">
        <Button variant="default" onClick={abbrechen}>
          {t('allgemein.abbrechen')}
        </Button>
        <Button onClick={() => void speichern()} loading={sendet} aria-label={t('soll.speichernFuer', { name: titel })}>
          {t('allgemein.speichern')}
        </Button>
      </Group>
    </Stack>
  );
}

function Zeile({ zeile, hinweis, gespeichert }: { zeile: SollZeile; hinweis?: string; gespeichert: () => void }) {
  const { t } = useTranslation();
  const f = useFormat();
  const [offen, setOffen] = useState(false);
  const titel = zeilenTitel(zeile, t);
  const gesetzt = zeile.monate.filter((m) => m.betrag !== null).length;
  return (
    <Card withBorder padding="sm" radius="md" data-testid="soll-zeile" data-ebene={zeile.ebene}>
      <Stack gap="xs">
        <Group justify="space-between" wrap="wrap" gap="xs">
          <Stack gap={0}>
            <Text fw={600}>{titel}</Text>
            <Text size="sm" data-testid="soll-summe">
              {t('soll.summe', { summe: f.euro(zeile.summe), anzahl: gesetzt })}
            </Text>
          </Stack>
          {!offen && (
            <Button size="xs" variant="default" leftSection={<IconPencil size={14} />} onClick={() => setOffen(true)} aria-label={t('soll.bearbeitenFuer', { name: titel })}>
              {t('soll.bearbeiten')}
            </Button>
          )}
        </Group>
        {hinweis && (
          <Text size="xs" c="dimmed" data-testid="soll-hinweis-summen">
            {hinweis}
          </Text>
        )}
          {offen && (
            <Editor
              zeile={zeile}
              abbrechen={() => setOffen(false)}
              gespeichert={() => {
                setOffen(false);
                gespeichert();
              }}
            />
          )}
      </Stack>
    </Card>
  );
}

export function SollWerte() {
  const { t } = useTranslation();
  const f = useFormat();
  const laufend = geschaeftsjahrBegrenzt(geschaeftsjahrVon(new Date()));
  const [gj, setGj] = useState(laufend);
  const uebersicht = useAnfrage(`soll-werte|${gj}`, (signal) => sollWerteLaden({ gj }, signal));
  const teams = useAnfrage('teams', (signal) => teamsLaden(signal));
  const d = uebersicht.daten && uebersicht.daten.gj === gj ? uebersicht.daten : null;
  const auswahl = [laufend + 1, laufend, laufend - 1, laufend - 2, laufend - 3].filter((g) => g >= GJ_MIN && g <= GJ_MAX);

  const zeilen = d?.zeilen ?? [];
  const gesamt = zeilen.find((z) => z.ebene === 'gesamt') ?? leereZeile(gj, { ebene: 'gesamt', benutzer: null, team: null });
  const teamZeilen = (teams.daten ?? []).map(
    (team) => zeilen.find((z) => z.ebene === 'team' && z.team?.id === team.id) ?? leereZeile(gj, { ebene: 'team', benutzer: null, team: { id: team.id, name: team.name } }),
  );
  const verkaeufer = zeilen.filter((z) => z.ebene === 'verkaeufer');

  return (
    <Stack gap="md" data-ansicht="sollWerte">
      <Seitenkopf titel={t('ansichten.sollWerte.titel')} />
      <Alert color="blue" variant="light" icon={<IconInfoCircle size={18} />} role="note">
        {t('soll.erklaerung')}
      </Alert>
      <NativeSelect
        label={t('auswertung.geschaeftsjahr')}
        value={String(gj)}
        onChange={(e) => setGj(Number(e.currentTarget.value))}
        data={auswahl.map((g) => ({ value: String(g), label: geschaeftsjahrKurz(g) }))}
        w={160}
      />
      <Fehlerhinweis fehler={uebersicht.fehler} />
      {uebersicht.laden && !d && <Loader aria-label={t('allgemein.laden')} />}
      {d && (
        <>
          <Zeile
            key={`gesamt|${gj}|${JSON.stringify(gesamt.monate)}`}
            zeile={gesamt}
            hinweis={t('soll.hinweisSummen', { verkaeufer: f.euro(d.summe_verkaeufer), teams: f.euro(d.summe_teams) })}
            gespeichert={uebersicht.neuLaden}
          />
          <Title order={2} size="h4">
            {t('soll.teams')}
          </Title>
          {teams.daten && teamZeilen.length === 0 && <Text c="dimmed">{t('soll.keineTeams')}</Text>}
          {teamZeilen.map((z) => (
            <Zeile key={`team|${z.team?.id}|${gj}|${JSON.stringify(z.monate)}`} zeile={z} gespeichert={uebersicht.neuLaden} />
          ))}
          <Title order={2} size="h4">
            {t('soll.verkaeufer')}
          </Title>
          {verkaeufer.length === 0 && <Text c="dimmed">{t('soll.keineVerkaeufer')}</Text>}
          {verkaeufer.map((z) => (
            <Zeile key={`vk|${z.benutzer?.id}|${gj}|${JSON.stringify(z.monate)}`} zeile={z} gespeichert={uebersicht.neuLaden} />
          ))}
        </>
      )}
    </Stack>
  );
}

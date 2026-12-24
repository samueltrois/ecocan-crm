// [W-03] [P-06] [P-09] [R-02] [T-01] Forecast und Pipeline-Dashboard (Vertrag W5, §15.6, §15.10):
// - Kacheln: Pipeline, alle offenen, gewichteter Forecast der nächsten drei Monate,
// - Phasen in der Reihenfolge des Servers, Forecast je Monat/Verkäufer/Team/gesamt, Ampel,
// - Filter nach Verkäufer oder Team und die Gruppe „Team“ nur mit auswertung.alle (sonst 403 laut Vertrag).
// Die erwartete Marge ist ein Planwert (Frage 41), kein EK-Wert: Die Spalten hängen nur an den Schlüsseln der Antwort.
// ForecastTabelle, PhasenTabelle und ForecastKachel laden nichts selbst (auch für den Monatsbericht).
import { Group, Loader, NativeSelect, SegmentedControl, Stack, Text, Title } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  forecastLaden,
  pipelineLaden,
  teamsLaden,
  type ForecastGruppe,
  type ForecastParameter,
  type ForecastUmfang,
  type ForecastZeile,
  type PipelinePhase,
  type PipelineSumme,
  type PlanWerte,
} from '../../api/auswertungen';
import { benutzerAuswahlLaden } from '../../api/prio2';
import { pipelineAmpelLaden } from '../../api/projektarbeit';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { PipelineAmpelAnzeige } from './Ampel';
import { ExportKnoepfe } from './ExportKnoepfe';
import { AuswertungFehler, AuswertungTabelle, Balken, Kacheln, Kennzahl, KopfHinweise, monatText, useAuswertungRechte, useFormat, type Spalte } from './teile';
import { UmsatzZeileName } from './UmsatzMarge';

const GRUPPEN: readonly ForecastGruppe[] = ['monat', 'verkaeufer', 'team', 'gesamt'];

const GRUPPE_SCHLUESSEL: Readonly<Record<ForecastGruppe, string>> = {
  monat: 'auswertung.gruppe.monat',
  verkaeufer: 'auswertung.gruppe.verkaeufer',
  team: 'auswertung.gruppe.team',
  gesamt: 'auswertung.ebene.gesamt',
};

/** Spalten der Planwerte; Planmargen nur, wenn die Schlüssel in der Antwort stehen. */
function usePlanSpalten<Z extends PlanWerte>(beispiel: PlanWerte | undefined): Spalte<Z>[] {
  const { t } = useTranslation();
  const f = useFormat();
  const spalten: Spalte<Z>[] = [
    { schluessel: 'anzahl', titel: t('auswertung.spalten.projekte'), wert: (z) => f.zahl(z.anzahl), rechts: true },
    { schluessel: 'budget', titel: t('auswertung.spalten.budget'), wert: (z) => f.euro(z.budget), rechts: true },
    { schluessel: 'gewichteter_umsatz', titel: t('auswertung.spalten.gewichteterUmsatz'), wert: (z) => f.euro(z.gewichteter_umsatz), rechts: true, haupt: true },
  ];
  if (beispiel?.erwartete_marge !== undefined)
    spalten.push({ schluessel: 'erwartete_marge', titel: t('auswertung.spalten.erwarteteMarge'), wert: (z) => f.euro(z.erwartete_marge), rechts: true });
  if (beispiel?.erwartete_marge_gewichtet !== undefined)
    spalten.push({
      schluessel: 'erwartete_marge_gewichtet',
      titel: t('auswertung.spalten.erwarteteMargeGewichtet'),
      wert: (z) => f.euro(z.erwartete_marge_gewichtet),
      rechts: true,
    });
  return spalten;
}

export function ForecastTabelle({ zeilen, gruppe, summe, testId = 'forecast-zeile' }: { zeilen: readonly ForecastZeile[]; gruppe: ForecastGruppe; summe?: PlanWerte; testId?: string }) {
  const { t } = useTranslation();
  const werte = usePlanSpalten<ForecastZeile>(summe ?? zeilen[0]);
  const spalten: Spalte<ForecastZeile>[] = [
    {
      schluessel: 'name',
      titel: t(GRUPPE_SCHLUESSEL[gruppe]),
      wert: (z) => (gruppe === 'gesamt' && z.art === 'eintrag' ? t('auswertung.ebene.gesamt') : <UmsatzZeileName z={z} />),
    },
    ...werte,
  ];
  return (
    <AuswertungTabelle
      spalten={spalten}
      zeilen={zeilen}
      schluessel={(z, i) => `${z.art}|${i}`}
      zeilenTestId={testId}
      // Bei „Gesamt“ ist die einzige Zeile schon die Summe.
      summe={summe && gruppe !== 'gesamt' ? { art: 'summe', ...summe } : null}
      summeTitel={t('auswertung.summe')}
    />
  );
}

type PhasenZeile = PipelineSumme & { name: string };

export function PhasenTabelle({ phasen, summePipeline, summeOffen }: { phasen: readonly PipelinePhase[]; summePipeline?: PipelineSumme; summeOffen?: PipelineSumme }) {
  const { t } = useTranslation();
  const f = useFormat();
  const werte = usePlanSpalten<PhasenZeile>(phasen[0] ?? summePipeline);
  const spalten: Spalte<PhasenZeile>[] = [
    { schluessel: 'phase', titel: t('auswertung.spalten.phase'), wert: (z) => z.name },
    ...werte,
    { schluessel: 'anzahl_ueberfaellig', titel: t('auswertung.spalten.ueberfaellig'), wert: (z) => f.zahl(z.anzahl_ueberfaellig), rechts: true },
  ];
  const zeile = (p: PipelinePhase): PhasenZeile => ({ ...p, name: p.phase.bezeichnung });
  // Die Zwischensumme „Pipeline“ steht direkt nach den Pipeline-Phasen, darunter Auftrag/Lieferung und die Gesamtsumme.
  const zeilen: PhasenZeile[] = [
    ...phasen.filter((p) => p.ist_pipeline).map(zeile),
    ...(summePipeline ? [{ ...summePipeline, name: t('auswertung.pipeline.summePipeline') }] : []),
    ...phasen.filter((p) => !p.ist_pipeline).map(zeile),
  ];
  return (
    <AuswertungTabelle
      spalten={spalten}
      zeilen={zeilen}
      schluessel={(z) => z.name}
      zeilenTestId="pipeline-phase"
      summe={summeOffen ? { ...summeOffen, name: '' } : null}
      summeTitel={t('auswertung.pipeline.summeOffen')}
    />
  );
}

/** Gewichteter Forecast der ersten drei Monate (laufender und zwei folgende), ohne überfällige, spätere und Projekte ohne Monat. */
export function ForecastKachel({ zeilen }: { zeilen: readonly ForecastZeile[] }) {
  const { t, i18n } = useTranslation();
  const f = useFormat();
  const monate = zeilen.filter((z) => z.art === 'eintrag' && z.monat).slice(0, 3);
  const summe = (wert: (z: ForecastZeile) => number) => monate.reduce((s, z) => s + wert(z), 0);
  return (
    <Kennzahl
      testId="kachel-forecast"
      titel={t('auswertung.uebersicht.forecast')}
      wert={f.euro(summe((z) => z.gewichteter_umsatz))}
      zusatz={t('auswertung.uebersicht.forecastText', {
        von: monatText(monate[0]?.monat ?? '', i18n.language, true),
        bis: monatText(monate.at(-1)?.monat ?? '', i18n.language, true),
        anzahl: summe((z) => z.anzahl),
        budget: f.euro(summe((z) => z.budget)),
      })}
    />
  );
}

export function ForecastPipeline() {
  const { t } = useTranslation();
  const f = useFormat();
  const rechte = useAuswertungRechte();
  const [benutzer, setBenutzer] = useState('');
  const [team, setTeam] = useState('');
  const [gruppe, setGruppe] = useState<ForecastGruppe>('monat');
  const [umfang, setUmfang] = useState<ForecastUmfang>('pipeline');

  const teams = useAnfrage(rechte.alle ? 'teams' : null, (signal) => teamsLaden(signal));
  const personen = useAnfrage(rechte.alle ? 'benutzer-auswahl' : null, (signal) => benutzerAuswahlLaden(false, signal));

  const filter = { benutzer_id: benutzer ? Number(benutzer) : undefined, team_id: team ? Number(team) : undefined };
  const filterSchluessel = `${benutzer}|${team}`;
  const parameter: ForecastParameter = { gruppe, umfang, ...filter };

  const pipeline = useAnfrage(`pipeline|${filterSchluessel}`, (signal) => pipelineLaden(filter, signal));
  // Die Monatsreihe der Pipeline speist Kachel und Standardansicht; andere Ansichten laden eigene Zeilen.
  const monate = useAnfrage(`forecast|monate|${filterSchluessel}`, (signal) => forecastLaden({ gruppe: 'monat', umfang: 'pipeline', ...filter }, signal));
  const istStandard = gruppe === 'monat' && umfang === 'pipeline';
  const weitere = useAnfrage(istStandard ? null : `forecast|${JSON.stringify(parameter)}`, (signal) => forecastLaden(parameter, signal));
  const forecast = istStandard ? monate : weitere;
  // Block P: Die Ampel filtert Personen mit `benutzer`, Teams seit Block W mit `team_id`.
  const ampel = useAnfrage(`pipeline-ampel|${filterSchluessel}`, (signal) => pipelineAmpelLaden({ benutzer: filter.benutzer_id, team_id: filter.team_id }, signal));

  const p = pipeline.fehler ? null : pipeline.daten;
  const fc = forecast.fehler ? null : forecast.daten;
  const kachelText = (s: PipelineSumme) => t('auswertung.pipeline.kachelText', { anzahl: s.anzahl, budget: f.euro(s.budget), ueberfaellig: s.anzahl_ueberfaellig });

  return (
    <Stack gap="md" data-testid="reiter-pipeline">
      {rechte.alle && (
        <Group gap="xs" wrap="wrap" align="flex-end">
          <NativeSelect
            size="xs"
            label={t('auswertung.filter.verkaeufer')}
            value={benutzer}
            onChange={(e) => {
              setBenutzer(e.currentTarget.value);
              setTeam('');
            }}
            data={[
              { value: '', label: t('auswertung.filter.alleVerkaeufer') },
              ...(personen.daten ?? []).filter((x) => x.ist_verkaeufer).map((x) => ({ value: String(x.id), label: `${x.name} (${x.kuerzel})` })),
            ]}
          />
          <NativeSelect
            size="xs"
            label={t('auswertung.filter.team')}
            value={team}
            onChange={(e) => {
              setTeam(e.currentTarget.value);
              setBenutzer('');
            }}
            data={[{ value: '', label: t('auswertung.filter.alleTeams') }, ...(teams.daten ?? []).map((x) => ({ value: String(x.id), label: x.name }))]}
          />
        </Group>
      )}

      <AuswertungFehler fehler={pipeline.fehler} />
      {pipeline.laden && !p && <Loader size="sm" aria-label={t('allgemein.laden')} />}
      {p && <KopfHinweise kopf={p} mitBasis={false} />}
      <Kacheln spalten={3}>
        {p && <Kennzahl testId="kachel-pipeline" titel={t('auswertung.pipeline.kachelPipeline')} wert={f.euro(p.summe_pipeline.gewichteter_umsatz)} zusatz={kachelText(p.summe_pipeline)} />}
        {p && <Kennzahl testId="kachel-offen" titel={t('auswertung.pipeline.kachelOffen')} wert={f.euro(p.summe_offen.gewichteter_umsatz)} zusatz={kachelText(p.summe_offen)} />}
        {!monate.fehler && monate.daten && <ForecastKachel zeilen={monate.daten.zeilen} />}
      </Kacheln>

      {p && (
        <Stack gap="sm">
          <Title order={2} size="h4">
            {t('auswertung.pipeline.titel')}
          </Title>
          <Balken
            testId="pipeline-balken"
            zeilen={p.phasen.map((x) => ({
              schluessel: x.phase.code,
              name: x.phase.bezeichnung,
              wert: x.gewichteter_umsatz,
              text: f.euro(x.gewichteter_umsatz),
              label: t('auswertung.pipeline.balken', { name: x.phase.bezeichnung }),
              farbe: x.ist_pipeline ? 'blue' : 'gray',
            }))}
          />
          <PhasenTabelle phasen={p.phasen} summePipeline={p.summe_pipeline} summeOffen={p.summe_offen} />
        </Stack>
      )}

      <Stack gap="sm" data-testid="forecast">
        <Group justify="space-between" wrap="wrap" gap="xs" align="flex-end">
          <Title order={2} size="h4">
            {t('auswertung.forecast.titel')}
          </Title>
          <ExportKnoepfe art="forecast" parameter={parameter} titel={t('auswertung.forecast.titel')} />
        </Group>
        <Text size="sm" c="dimmed">
          {t('auswertung.forecast.erklaerung')}
        </Text>
        <Group gap="xs" wrap="wrap" align="flex-end">
          <NativeSelect
            size="xs"
            label={t('auswertung.gruppe.titel')}
            value={gruppe}
            onChange={(e) => setGruppe(e.currentTarget.value as ForecastGruppe)}
            data={GRUPPEN.filter((g) => rechte.alle || g !== 'team').map((g) => ({ value: g, label: t(GRUPPE_SCHLUESSEL[g]) }))}
          />
          <SegmentedControl
            size="xs"
            value={umfang}
            onChange={(w) => setUmfang(w === 'offen' ? 'offen' : 'pipeline')}
            data={[
              { value: 'pipeline', label: t('auswertung.forecast.umfangPipeline') },
              { value: 'offen', label: t('auswertung.forecast.umfangOffen') },
            ]}
            aria-label={t('auswertung.forecast.umfang')}
          />
        </Group>
        <AuswertungFehler fehler={forecast.fehler} />
        {forecast.laden && !fc && <Loader size="sm" aria-label={t('allgemein.laden')} />}
        {fc && fc.zeilen.length === 0 && <Text c="dimmed">{t('auswertung.leer')}</Text>}
        {/* Beschriftet nach der Antwort, nicht nach der Auswahl: Beim Umschalten stehen kurz noch die alten Zeilen da. */}
        {fc && fc.zeilen.length > 0 && <ForecastTabelle zeilen={fc.zeilen} gruppe={fc.gruppe} summe={fc.summe} />}
      </Stack>

      <PipelineAmpelAnzeige ampel={ampel} />
    </Stack>
  );
}

// [W-01] [W-03] [P-09] Übersicht der Auswertungen (§15.10): Kennzahlen-Kacheln
// - Ist/Soll des Geschäftsjahres bis heute mit Erreichung (Ist-Basis laut Einstellung),
// - Ist des laufenden Monats, Vorjahr und Veränderung,
// - [W-03] gewichteter Forecast der nächsten drei Monate (laufender und zwei folgende),
// - Anzahl roter Ampeln (P-09).
// Mit auswertung.eigene liefert der Server nur die eigenen Zahlen (Standard ohne Ebene).
import { Loader, Stack, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { forecastLaden, istSollLaden } from '../../api/auswertungen';
import { pipelineAmpelLaden } from '../../api/projektarbeit';
import { geschaeftsjahrKurz } from '../../werkzeuge/geschaeftsjahr';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { PipelineAmpelAnzeige } from './Ampel';
import { ForecastKachel } from './ForecastPipeline';
import { groesseAusBasis } from './IstSoll';
import { AuswertungFehler, Kacheln, Kennzahl, KopfHinweise, monatText, useFormat } from './teile';

export function Uebersicht({ gj }: { gj: number }) {
  const { t, i18n } = useTranslation();
  const f = useFormat();
  const istSoll = useAnfrage(`ist-soll|uebersicht|${gj}`, (signal) => istSollLaden({ gj }, signal));
  const ampel = useAnfrage('pipeline-ampel', (signal) => pipelineAmpelLaden({}, signal));
  const forecast = useAnfrage('forecast|uebersicht', (signal) => forecastLaden({ gruppe: 'monat', umfang: 'pipeline' }, signal));
  const d = istSoll.daten;
  const laufend = d?.monate?.find((m) => !m.abgeschlossen) ?? null;
  const roteAmpeln = ampel.daten ? ampel.daten.verkaeufer.filter((z) => z.rot).length : null;
  const g = d ? groesseAusBasis(d.ist_basis) : 'auftragseingang';
  return (
    <Stack gap="md" data-testid="reiter-uebersicht">
      <Title order={2} size="h4">
        {t('auswertung.uebersicht.titel', { gj: geschaeftsjahrKurz(gj) })}
      </Title>
      <AuswertungFehler fehler={istSoll.fehler} />
      {istSoll.laden && !d && <Loader size="sm" aria-label={t('allgemein.laden')} />}
      {d && <KopfHinweise kopf={d} />}
      <Kacheln>
        {d && (
          <Kennzahl
            testId="kachel-gj-bis-heute"
            titel={t('auswertung.uebersicht.gjBisHeute')}
            wert={f.pct(d.summe.erreichung_pct)}
            balken={d.summe.erreichung_pct}
            zusatz={t('auswertung.uebersicht.istVonSoll', { ist: f.euro(d.summe.ist), soll: f.euro(d.summe.soll_bis_stichtag) })}
          />
        )}
        {d && laufend && (
          <Kennzahl
            testId="kachel-monat"
            titel={t('auswertung.uebersicht.istMonat', { monat: monatText(laufend.monat, i18n.language) })}
            wert={f.euro(laufend.ist)}
            zusatz={t('auswertung.uebersicht.monatSoll', { soll: f.euro(laufend.soll), vorjahr: f.euro(g === 'auftragseingang' ? laufend.vorjahr_auftragseingang : laufend.vorjahr_umsatz_rechnung) })}
          />
        )}
        {d && (
          <Kennzahl
            testId="kachel-vorjahr"
            titel={t('auswertung.uebersicht.vorjahr')}
            wert={f.pct(d.summe.veraenderung_pct)}
            zusatz={t('auswertung.uebersicht.vorjahrText', { ist: f.euro(d.summe.ist), vorjahr: f.euro(d.summe.vorjahr_ist) })}
          />
        )}
        {forecast.daten && <ForecastKachel zeilen={forecast.daten.zeilen} />}
        {roteAmpeln !== null && (
          <Kennzahl
            testId="kachel-rote-ampeln"
            titel={t('auswertung.uebersicht.roteAmpeln')}
            wert={String(roteAmpeln)}
            farbe={roteAmpeln > 0 ? 'red.7' : undefined}
            zusatz={t('auswertung.uebersicht.roteAmpelnText', { anzahl: ampel.daten?.verkaeufer.length ?? 0 })}
          />
        )}
      </Kacheln>
      <AuswertungFehler fehler={forecast.fehler} />
      <PipelineAmpelAnzeige ampel={ampel} />
    </Stack>
  );
}

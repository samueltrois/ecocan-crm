// [B-03] Vorjahresvergleich: Kacheln Anzahl, VK und Marge (aktuell, Vorjahr, Veränderung) und die Monatsreihe Juli–Juni.
// [R-02] Marge und EK nur, wenn die API sie liefert (preise.ek_sehen); sonst keine Marge-Kachel und keine Marge-Angabe.
// Stornierte Bestellungen zählen nie (rechnet der Server, §13.7).
import { Card, Group, Loader, Progress, SegmentedControl, SimpleGrid, Stack, Text, TextInput, Title } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { bestellVergleichLaden, type BestellParameter } from '../../api/bestellungen';
import type { Vergleich as VergleichDaten } from '../../api/typenBestellung';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { datumAnzeigen, datumSprache } from '../../werkzeuge/datum';
import { DATUM_MAX, DATUM_MIN, datumImBereich, geschaeftsjahrKurz } from '../../werkzeuge/geschaeftsjahr';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen, zahlAnzeigen } from '../projekt/werkzeug';

function vorzeichen(text: string, wert: number): string {
  return wert > 0 ? `+${text}` : text;
}

function prozent(wert: number | null | undefined, sprache: string): string {
  return wert === null || wert === undefined ? '–' : `${vorzeichen(zahlAnzeigen(wert, sprache, 1), wert)} %`;
}

interface KachelProps {
  titel: string;
  aktuell: string;
  vorjahr: string;
  aenderung: string;
  aenderungPct: string;
  testId: string;
  zusatz?: string | null;
}

function Kachel({ titel, aktuell, vorjahr, aenderung, aenderungPct, testId, zusatz }: KachelProps) {
  const { t } = useTranslation();
  return (
    <Card withBorder padding="sm" radius="md" data-testid={testId}>
      <Stack gap={2}>
        <Text size="sm" c="dimmed">
          {titel}
        </Text>
        <Text fw={700} size="xl" data-testid={`${testId}-aktuell`}>
          {aktuell}
        </Text>
        <Text size="sm" data-testid={`${testId}-vorjahr`}>
          {t('bestellungen.vergleich.vorjahrWert', { wert: vorjahr })}
        </Text>
        <Text size="sm" fw={600} data-testid={`${testId}-veraenderung`}>
          {t('bestellungen.vergleich.veraenderungWert', { wert: aenderung, pct: aenderungPct })}
        </Text>
        {zusatz && (
          <Text size="xs" c="dimmed">
            {zusatz}
          </Text>
        )}
      </Stack>
    </Card>
  );
}

function monatName(monat: string, sprache: string): string {
  const [j, m] = monat.split('-').map(Number);
  if (!j || !m) return monat;
  return new Date(j, m - 1, 1).toLocaleDateString(datumSprache(sprache), { month: 'short', year: '2-digit' });
}

function Monatsreihe({ v }: { v: VergleichDaten }) {
  const { t, i18n } = useTranslation();
  const max = Math.max(1, ...v.monate.flatMap((m) => [m.aktuell.vk_netto, m.vorjahr_werte.vk_netto]));
  return (
    <Stack gap={6} data-testid="monatsreihe">
      <Title order={3} size="h5">
        {t('bestellungen.vergleich.monatsreihe')}
      </Title>
      <Group gap="md">
        <Group gap={4}>
          <Progress value={100} w={16} color="blue" aria-hidden />
          <Text size="xs">{t('bestellungen.vergleich.legendeAktuell', { gj: geschaeftsjahrKurz(v.gj) })}</Text>
        </Group>
        <Group gap={4}>
          <Progress value={100} w={16} color="gray" aria-hidden />
          <Text size="xs">{t('bestellungen.vergleich.legendeVorjahr', { gj: geschaeftsjahrKurz(v.vorjahr) })}</Text>
        </Group>
      </Group>
      {v.monate.map((m) => {
        const name = monatName(m.monat, i18n.language);
        return (
          <Stack key={m.monat} gap={2} data-testid="monat">
            <Group justify="space-between" gap="xs" wrap="wrap">
              <Text size="sm" fw={600} miw={70}>
                {name}
              </Text>
              <Text size="xs" c="dimmed">
                {t('bestellungen.vergleich.monatZeile', {
                  vk: betragAnzeigen(m.aktuell.vk_netto, i18n.language),
                  anzahl: m.aktuell.anzahl,
                  vkVorjahr: betragAnzeigen(m.vorjahr_werte.vk_netto, i18n.language),
                  anzahlVorjahr: m.vorjahr_werte.anzahl,
                })}
                {m.aktuell.marge_eur !== undefined
                  ? ` · ${t('bestellungen.vergleich.monatMarge', {
                      marge: betragAnzeigen(m.aktuell.marge_eur, i18n.language),
                      margeVorjahr: betragAnzeigen(m.vorjahr_werte.marge_eur ?? 0, i18n.language),
                    })}`
                  : ''}
              </Text>
            </Group>
            <Progress value={(m.aktuell.vk_netto / max) * 100} color="blue" size="sm" aria-label={t('bestellungen.vergleich.balkenAktuell', { monat: name })} />
            <Progress value={(m.vorjahr_werte.vk_netto / max) * 100} color="gray" size="sm" aria-label={t('bestellungen.vergleich.balkenVorjahr', { monat: name })} />
          </Stack>
        );
      })}
    </Stack>
  );
}

export type VergleichModus = 'zeitraum' | 'ganzes_jahr';

interface VergleichProps {
  filter: BestellParameter;
  modus: VergleichModus | null;
  modusAendern: (m: VergleichModus) => void;
}

export function Vergleich({ filter, modus, modusAendern }: VergleichProps) {
  const { t, i18n } = useTranslation();
  // Stichtag (optional, Standard heute beim Server): Zeitraum „bis zum selben Tag“ (Ergänzung backend)
  const [stichtag, setStichtag] = useState('');
  const parameter = { ...filter, vergleich: modus ?? undefined, stichtag: datumImBereich(stichtag) ? stichtag : undefined };
  const vergleich = useAnfrage(`bestell-vergleich|${JSON.stringify(parameter)}`, (signal) => bestellVergleichLaden(parameter, signal));
  const v = vergleich.daten;
  const s = i18n.language;
  const mitMarge = v ? v.aktuell.marge_eur !== undefined : false;
  const mitEk = v ? v.aktuell.ek_netto !== undefined && v.veraenderung.ek_netto !== undefined : false;
  const margeMitPct = (eur: number | undefined, pct: number | null | undefined) =>
    `${betragAnzeigen(eur ?? 0, s)} (${pct === null || pct === undefined ? '–' : zahlAnzeigen(pct, s, 1)} %)`;

  return (
    <Stack gap="sm" data-testid="vergleich">
      <Group justify="space-between" wrap="wrap" gap="xs">
        <Title order={2} size="h4">
          {t('bestellungen.vergleich.titel')}
        </Title>
        <Group gap="xs" align="flex-end" wrap="wrap">
          <TextInput
            type="date"
            size="xs"
            label={t('bestellungen.vergleich.stichtag')}
            value={stichtag}
            min={DATUM_MIN}
            max={DATUM_MAX}
            onChange={(e) => setStichtag(e.currentTarget.value)}
            error={stichtag && !datumImBereich(stichtag) ? t('fehler.grenzen.stichtag') : undefined}
          />
        {v && (
          <SegmentedControl
            size="xs"
            value={v.vergleich}
            onChange={(wert) => modusAendern(wert === 'ganzes_jahr' ? 'ganzes_jahr' : 'zeitraum')}
            data={[
              { value: 'zeitraum', label: t('bestellungen.vergleich.zeitraum') },
              { value: 'ganzes_jahr', label: t('bestellungen.vergleich.ganzesJahr') },
            ]}
            aria-label={t('bestellungen.vergleich.art')}
          />
        )}
        </Group>
      </Group>
      <Fehlerhinweis fehler={vergleich.fehler} />
      {vergleich.laden && !v && <Loader size="sm" aria-label={t('allgemein.laden')} />}
      {v && (
        <>
          <Text size="sm" c="dimmed" data-testid="vergleich-zeitraum">
            {t('bestellungen.vergleich.zeitraeume', {
              von: datumAnzeigen(v.zeitraum.von, s),
              bis: datumAnzeigen(v.zeitraum.bis, s),
              vonVorjahr: datumAnzeigen(v.vorjahr_zeitraum.von, s),
              bisVorjahr: datumAnzeigen(v.vorjahr_zeitraum.bis, s),
            })}
          </Text>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: mitMarge ? (mitEk ? 4 : 3) : 2 }}>
            <Kachel
              testId="kachel-anzahl"
              titel={t('bestellungen.vergleich.anzahl')}
              aktuell={String(v.aktuell.anzahl)}
              vorjahr={String(v.vorjahr_werte.anzahl)}
              aenderung={vorzeichen(String(v.veraenderung.anzahl), v.veraenderung.anzahl)}
              aenderungPct={prozent(v.veraenderung.anzahl_pct, s)}
            />
            <Kachel
              testId="kachel-vk"
              titel={t('bestellungen.vergleich.vk')}
              aktuell={betragAnzeigen(v.aktuell.vk_netto, s)}
              vorjahr={betragAnzeigen(v.vorjahr_werte.vk_netto, s)}
              aenderung={vorzeichen(betragAnzeigen(v.veraenderung.vk_netto, s), v.veraenderung.vk_netto)}
              aenderungPct={prozent(v.veraenderung.vk_pct, s)}
            />
            {mitEk && (
              <Kachel
                testId="kachel-ek"
                titel={t('bestellungen.vergleich.ek')}
                aktuell={betragAnzeigen(v.aktuell.ek_netto, s)}
                vorjahr={betragAnzeigen(v.vorjahr_werte.ek_netto, s)}
                aenderung={vorzeichen(betragAnzeigen(v.veraenderung.ek_netto ?? 0, s), v.veraenderung.ek_netto ?? 0)}
                aenderungPct={prozent(v.veraenderung.ek_pct, s)}
                zusatz={
                  v.veraenderung.anzahl_ohne_ek !== undefined
                    ? t('bestellungen.vergleich.ohneEkVeraenderung', {
                        anzahl: v.aktuell.anzahl_ohne_ek ?? 0,
                        vorjahr: v.vorjahr_werte.anzahl_ohne_ek ?? 0,
                        veraenderung: vorzeichen(String(v.veraenderung.anzahl_ohne_ek), v.veraenderung.anzahl_ohne_ek),
                      })
                    : null
                }
              />
            )}
            {mitMarge && (
              <Kachel
                testId="kachel-marge"
                titel={t('bestellungen.vergleich.marge')}
                aktuell={margeMitPct(v.aktuell.marge_eur, v.aktuell.marge_pct)}
                vorjahr={margeMitPct(v.vorjahr_werte.marge_eur, v.vorjahr_werte.marge_pct)}
                aenderung={vorzeichen(betragAnzeigen(v.veraenderung.marge_eur ?? 0, s), v.veraenderung.marge_eur ?? 0)}
                aenderungPct={prozent(v.veraenderung.marge_eur_pct, s)}
                zusatz={[
                  v.veraenderung.marge_pct_punkte === null || v.veraenderung.marge_pct_punkte === undefined
                    ? null
                    : t('bestellungen.vergleich.punkte', { count: v.veraenderung.marge_pct_punkte, wert: vorzeichen(zahlAnzeigen(v.veraenderung.marge_pct_punkte, s, 2), v.veraenderung.marge_pct_punkte) }),
                  v.aktuell.anzahl_ohne_ek ? t('bestellungen.vergleich.ohneEk', { count: v.aktuell.anzahl_ohne_ek, anzahl: v.aktuell.anzahl_ohne_ek }) : null,
                ]
                  .filter(Boolean)
                  .join(' · ')}
              />
            )}
          </SimpleGrid>
          {v.monate.length > 0 && <Monatsreihe v={v} />}
        </>
      )}
    </Stack>
  );
}

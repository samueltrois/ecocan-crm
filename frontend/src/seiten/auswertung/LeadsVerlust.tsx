// [W-04] [K-12] [P-07] [R-02] [T-01] Lead-Quellen und Verlustgründe (Vertrag W6, W7; §15.7), nur mit auswertung.alle.
// LeadQuellenTabelle und VerlustTabellen laden nichts selbst (auch für den Monatsbericht).
import { Badge, Group, Loader, NativeSelect, Stack, Text, Title } from '@mantine/core';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import {
  leadQuellenLaden,
  verlustgruendeLaden,
  type LeadQuellenWerte,
  type LeadQuelleZeile,
  type VerlustGrundZeile,
  type VerlustMitbewerberZeile,
  type VerlustWerte,
} from '../../api/auswertungen';
import { benutzerAuswahlLaden } from '../../api/prio2';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { ExportKnoepfe } from './ExportKnoepfe';
import { AuswertungFehler, AuswertungTabelle, Balken, KeinZugriff, KopfHinweise, useAuswertungRechte, useFormat, type Spalte } from './teile';
import { SONDERZEILE_SCHLUESSEL } from './UmsatzMarge';

export function LeadQuellenTabelle({ zeilen, summe, istBasis }: { zeilen: readonly LeadQuelleZeile[]; summe?: LeadQuellenWerte; istBasis: string }) {
  const { t } = useTranslation();
  const f = useFormat();
  const name = (z: LeadQuelleZeile): ReactNode =>
    z.quelle ? (
      <>
        {z.quelle.bezeichnung}
        {!z.quelle.aktiv && (
          <Badge size="xs" color="gray" variant="light" ml={4}>
            {t('auswertung.leads.inaktiv')}
          </Badge>
        )}
      </>
    ) : (
      <Text span fs="italic" size="sm">
        {t(SONDERZEILE_SCHLUESSEL[z.art] ?? 'auswertung.sonderzeile.sonstige')}
      </Text>
    );
  const zahl = (schluessel: string, titel: string, wert: (z: LeadQuelleZeile) => number): Spalte<LeadQuelleZeile> => ({ schluessel, titel, wert: (z) => f.zahl(wert(z)), rechts: true });
  const spalten: Spalte<LeadQuelleZeile>[] = [
    { schluessel: 'quelle', titel: t('auswertung.spalten.quelle'), wert: name },
    zahl('leads', t('auswertung.spalten.leads'), (z) => z.leads),
    zahl('leads_umgewandelt', t('auswertung.spalten.leadsUmgewandelt'), (z) => z.leads_umgewandelt),
    zahl('leads_verworfen', t('auswertung.spalten.leadsVerworfen'), (z) => z.leads_verworfen),
    zahl('leads_offen', t('auswertung.spalten.leadsOffen'), (z) => z.leads_offen),
    zahl('firmen_neu', t('auswertung.spalten.firmenNeu'), (z) => z.firmen_neu),
    zahl('projekte_neu', t('auswertung.spalten.projekteNeu'), (z) => z.projekte_neu),
    zahl('projekte_gewonnen', t('auswertung.spalten.projekteGewonnen'), (z) => z.projekte_gewonnen),
    zahl('projekte_verloren', t('auswertung.spalten.projekteVerloren'), (z) => z.projekte_verloren),
    zahl('projekte_offen', t('auswertung.spalten.projekteOffen'), (z) => z.projekte_offen),
    { schluessel: 'gewinnquote_pct', titel: t('auswertung.spalten.gewinnquote'), wert: (z) => f.pct(z.gewinnquote_pct), rechts: true },
    { schluessel: 'auftragseingang', titel: t('auswertung.groesse.auftragseingang'), wert: (z) => f.euro(z.auftragseingang), rechts: true, haupt: istBasis !== 'rechnung' },
    { schluessel: 'umsatz_rechnung', titel: t('auswertung.groesse.umsatz_rechnung'), wert: (z) => f.euro(z.umsatz_rechnung), rechts: true, haupt: istBasis === 'rechnung' },
  ];
  return (
    <AuswertungTabelle
      spalten={spalten}
      zeilen={zeilen}
      schluessel={(z, i) => z.quelle?.code ?? `${z.art}|${i}`}
      zeilenTestId="leadquelle-zeile"
      summe={summe ? { art: 'summe', ...summe } : null}
      summeTitel={t('auswertung.summe')}
      minBreite={1200}
    />
  );
}

export function VerlustTabellen({ summe, jeGrund, jeMitbewerber }: { summe?: VerlustWerte; jeGrund: readonly VerlustGrundZeile[]; jeMitbewerber: readonly VerlustMitbewerberZeile[] }) {
  const { t } = useTranslation();
  const f = useFormat();
  const sonder = (art: string): string => t(SONDERZEILE_SCHLUESSEL[art] ?? 'auswertung.sonderzeile.sonstige');
  const grundName = (z: VerlustGrundZeile): string => z.grund?.bezeichnung ?? sonder(z.art);
  const werte = <Z extends VerlustWerte>(): Spalte<Z>[] => [
    { schluessel: 'anzahl', titel: t('auswertung.spalten.verloreneProjekte'), wert: (z) => f.zahl(z.anzahl), rechts: true, haupt: true },
    { schluessel: 'budget', titel: t('auswertung.spalten.budget'), wert: (z) => f.euro(z.budget), rechts: true },
    { schluessel: 'vergabepreis_summe', titel: t('auswertung.spalten.vergabepreis'), wert: (z) => f.euro(z.vergabepreis_summe), rechts: true },
    { schluessel: 'anzahl_mit_vergabepreis', titel: t('auswertung.spalten.mitVergabepreis'), wert: (z) => f.zahl(z.anzahl_mit_vergabepreis), rechts: true },
  ];
  const grundSpalten: Spalte<VerlustGrundZeile>[] = [
    { schluessel: 'grund', titel: t('auswertung.spalten.grund'), wert: grundName },
    ...werte<VerlustGrundZeile>(),
    // In der Summenzeile gibt es keinen Anteil.
    { schluessel: 'anteil_pct', titel: t('auswertung.spalten.anteil'), wert: (z) => (z.art === 'summe' ? '' : f.pct(z.anteil_pct)), rechts: true },
  ];
  const mitbewerberSpalten: Spalte<VerlustMitbewerberZeile>[] = [
    { schluessel: 'mitbewerber', titel: t('auswertung.spalten.mitbewerber'), wert: (z) => z.mitbewerber?.bezeichnung ?? sonder(z.art) },
    ...werte<VerlustMitbewerberZeile>(),
  ];
  if (jeGrund.length === 0 && jeMitbewerber.length === 0) return <Text c="dimmed">{t('auswertung.verlust.leer')}</Text>;
  return (
    <Stack gap="sm">
      <Title order={3} size="h5">
        {t('auswertung.verlust.jeGrund')}
      </Title>
      <Balken
        testId="verlust-balken"
        zeilen={jeGrund.map((z, i) => ({
          schluessel: z.grund?.code ?? `${z.art}|${i}`,
          name: grundName(z),
          wert: z.anzahl,
          text: f.pct(z.anteil_pct),
          label: t('auswertung.verlust.balken', { name: grundName(z) }),
          farbe: 'red',
        }))}
      />
      <AuswertungTabelle
        spalten={grundSpalten}
        zeilen={jeGrund}
        schluessel={(z, i) => z.grund?.code ?? `${z.art}|${i}`}
        zeilenTestId="verlustgrund-zeile"
        summe={summe ? { art: 'summe', ...summe } : null}
        summeTitel={t('auswertung.summe')}
      />
      <Title order={3} size="h5">
        {t('auswertung.verlust.jeMitbewerber')}
      </Title>
      <AuswertungTabelle spalten={mitbewerberSpalten} zeilen={jeMitbewerber} schluessel={(z, i) => z.mitbewerber?.code ?? `${z.art}|${i}`} zeilenTestId="mitbewerber-zeile" />
    </Stack>
  );
}

function LeadQuellen({ gj }: { gj: number }) {
  const { t } = useTranslation();
  const anfrage = useAnfrage(`lead-quellen|${gj}`, (signal) => leadQuellenLaden({ gj }, signal));
  const d = anfrage.fehler ? null : anfrage.daten;
  return (
    <Stack gap="sm" data-testid="lead-quellen">
      <Group justify="space-between" wrap="wrap" gap="xs" align="flex-end">
        <Title order={2} size="h4">
          {t('auswertung.leads.titel')}
        </Title>
        <ExportKnoepfe art="lead-quellen" parameter={{ gj }} titel={t('auswertung.leads.titel')} />
      </Group>
      <Text size="sm" c="dimmed">
        {t('auswertung.leads.erklaerung')}
      </Text>
      <AuswertungFehler fehler={anfrage.fehler} />
      {anfrage.laden && !d && <Loader size="sm" aria-label={t('allgemein.laden')} />}
      {d && (
        <>
          <KopfHinweise kopf={d} />
          {d.zeilen.length === 0 ? <Text c="dimmed">{t('auswertung.leer')}</Text> : <LeadQuellenTabelle zeilen={d.zeilen} summe={d.summe} istBasis={d.ist_basis} />}
        </>
      )}
    </Stack>
  );
}

function Verlust({ gj }: { gj: number }) {
  const { t } = useTranslation();
  const [benutzer, setBenutzer] = useState('');
  const personen = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));
  const parameter = { gj, benutzer_id: benutzer ? Number(benutzer) : undefined };
  const anfrage = useAnfrage(`verlustgruende|${JSON.stringify(parameter)}`, (signal) => verlustgruendeLaden(parameter, signal));
  const d = anfrage.fehler ? null : anfrage.daten;
  return (
    <Stack gap="sm" data-testid="verlustgruende">
      <Group justify="space-between" wrap="wrap" gap="xs" align="flex-end">
        <Title order={2} size="h4">
          {t('auswertung.verlust.titel')}
        </Title>
        <ExportKnoepfe art="verlustgruende" parameter={parameter} titel={t('auswertung.verlust.titel')} />
      </Group>
      <Text size="sm" c="dimmed">
        {t('auswertung.verlust.erklaerung')}
      </Text>
      <Group>
        <NativeSelect
          size="xs"
          label={t('auswertung.verlust.verantwortlich')}
          value={benutzer}
          onChange={(e) => setBenutzer(e.currentTarget.value)}
          data={[{ value: '', label: t('allgemein.alle') }, ...(personen.daten ?? []).map((x) => ({ value: String(x.id), label: `${x.name} (${x.kuerzel})` }))]}
        />
      </Group>
      <AuswertungFehler fehler={anfrage.fehler} />
      {anfrage.laden && !d && <Loader size="sm" aria-label={t('allgemein.laden')} />}
      {d && (
        <>
          <KopfHinweise kopf={d} mitBasis={false} />
          <VerlustTabellen summe={d.summe} jeGrund={d.je_grund} jeMitbewerber={d.je_mitbewerber} />
        </>
      )}
    </Stack>
  );
}

export function LeadsVerlust({ gj }: { gj: number }) {
  const rechte = useAuswertungRechte();
  // Ohne auswertung.alle antwortet der Server mit 403 (W0); der Hinweis erspart zwei sinnlose Anfragen.
  if (!rechte.alle) return <KeinZugriff recht="auswertung.alle" />;
  return (
    <Stack gap="xl" data-testid="reiter-leads">
      <LeadQuellen gj={gj} />
      <Verlust gj={gj} />
    </Stack>
  );
}

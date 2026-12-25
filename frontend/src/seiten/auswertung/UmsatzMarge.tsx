// [W-02] Umsatz und Marge je Verkäufer, Team, Kunde, Konzern, Lieferant, Monat (GET /auswertungen/umsatz-marge, Vertrag W4).
// - Beide Größen (Auftragseingang, Umsatz laut Rechnungen); die Hauptgröße nach Einstellung ist hervorgehoben und beschriftet.
// - [R-02] EK- und Margenspalten nur, wenn die API die Schlüssel liefert (preise.ek_sehen); sonst fehlen die Spalten,
//   und die Sortierung nach Marge wird nicht angeboten (sonst 403 ek_recht_noetig).
// - Sonderzeilen (partneranteile, nicht_zugeordnet, ohne_team, …) mit Text aus der Sprachdatei, am Ende der Liste.
// - Mit nur auswertung.eigene keine Gruppe „Team“ (403 laut Vertrag).
import { Anchor, Badge, Group, Loader, NativeSelect, Stack, Text, Title } from '@mantine/core';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { umsatzMargeLaden, type UmsatzGruppe, type UmsatzParameter, type UmsatzWerte, type UmsatzZeile } from '../../api/auswertungen';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { ExportKnoepfe } from './ExportKnoepfe';
import { RechnungsmargeWert } from './Rechnungsmarge';
import { AuswertungFehler, AuswertungTabelle, IST_BASIS_SCHLUESSEL, KopfHinweise, monatText, useAuswertungRechte, useFormat, type Spalte } from './teile';

const PRO_SEITE = 50;

export const GRUPPEN: readonly UmsatzGruppe[] = ['verkaeufer', 'team', 'kunde', 'konzern', 'lieferant', 'monat'];

export const GRUPPE_SCHLUESSEL: Readonly<Record<UmsatzGruppe, string>> = {
  verkaeufer: 'auswertung.gruppe.verkaeufer',
  team: 'auswertung.gruppe.team',
  kunde: 'auswertung.gruppe.kunde',
  konzern: 'auswertung.gruppe.konzern',
  lieferant: 'auswertung.gruppe.lieferant',
  monat: 'auswertung.gruppe.monat',
};

/** Sonderzeilen aller Auswertungen (W4, W5, W6, W7). */
export const SONDERZEILE_SCHLUESSEL: Readonly<Record<string, string>> = {
  partneranteile: 'auswertung.sonderzeile.partneranteile',
  nicht_zugeordnet: 'auswertung.sonderzeile.nicht_zugeordnet',
  ohne_team: 'auswertung.sonderzeile.ohne_team',
  ohne_konzern: 'auswertung.sonderzeile.ohne_konzern',
  ohne_kunde: 'auswertung.sonderzeile.ohne_kunde',
  ohne_lieferant: 'auswertung.sonderzeile.ohne_lieferant',
  ueberfaellig: 'auswertung.sonderzeile.ueberfaellig',
  spaeter: 'auswertung.sonderzeile.spaeter',
  ohne_monat: 'auswertung.sonderzeile.ohne_monat',
  ohne_quelle: 'auswertung.sonderzeile.ohne_quelle',
  ohne_grund: 'auswertung.sonderzeile.ohne_grund',
  unbekannt: 'auswertung.sonderzeile.unbekannt',
};

/** Sortierungen laut Vertrag; „-“ = absteigend. Margen nur mit EK-Recht. */
const SORTIERUNGEN: readonly { wert: string; schluessel: string; ek?: boolean }[] = [
  { wert: '', schluessel: 'auswertung.sortierung.standard' },
  { wert: 'name', schluessel: 'auswertung.sortierung.name' },
  { wert: '-auftragseingang', schluessel: 'auswertung.sortierung.auftragseingang' },
  { wert: '-umsatz_rechnung', schluessel: 'auswertung.sortierung.umsatz_rechnung' },
  { wert: '-marge_bestellung_eur', schluessel: 'auswertung.sortierung.marge_bestellung_eur', ek: true },
  { wert: '-marge_rechnung_eur', schluessel: 'auswertung.sortierung.marge_rechnung_eur', ek: true },
];

/** Name der Zeile (Gruppenschlüssel oder Sonderzeile). */
export function UmsatzZeileName({ z }: { z: Omit<UmsatzZeile, keyof UmsatzWerte> }): ReactNode {
  const { t, i18n } = useTranslation();
  if (z.art !== 'eintrag') return <Text span fs="italic">{t(SONDERZEILE_SCHLUESSEL[z.art] ?? 'auswertung.sonderzeile.sonstige')}</Text>;
  if (z.verkaeufer) return `${z.verkaeufer.name} (${z.verkaeufer.kuerzel})`;
  if (z.team) return z.team.name;
  if (z.kunde)
    return (
      <Anchor component={Link} to={`/firmen/${z.kunde.id}`} size="sm">
        {z.kunde.name}
      </Anchor>
    );
  if (z.konzern)
    return (
      <Anchor component={Link} to={`/konzerne/${z.konzern.id}`} size="sm">
        {z.konzern.name}
      </Anchor>
    );
  if (z.lieferant)
    return z.lieferant.sichtbar ? (
      <Anchor component={Link} to={`/firmen/${z.lieferant.id}`} size="sm">
        {z.lieferant.name}
      </Anchor>
    ) : (
      z.lieferant.name
    );
  if (z.monat) return monatText(z.monat, i18n.language);
  return '';
}

/**
 * [R-02] Spalten der Werte; EK-Spalten nur, wenn die Schlüssel in der Antwort stehen.
 * alteBerechnung: nur für gespeicherte Berichte von vor §15.14, kennzeichnet die Rechnungsmarge im Spaltentitel.
 */
export function useWerteSpalten<Z extends UmsatzWerte>(istBasis: string, mitEk: boolean, alteBerechnung = false): Spalte<Z>[] {
  const { t } = useTranslation();
  const f = useFormat();
  const hauptAe = istBasis !== 'rechnung';
  const basisBadge = (
    <Badge size="xs" variant="light" ml={4} style={{ textTransform: 'none' }}>
      {t('auswertung.istBasisKurz')}
    </Badge>
  );
  const altBadge = alteBerechnung && (
    <Badge size="xs" variant="light" color="orange" ml={4} style={{ textTransform: 'none' }} data-testid="alte-berechnung">
      {t('auswertung.rechnungsmarge.alt')}
    </Badge>
  );
  const spalten: Spalte<Z>[] = [
    {
      schluessel: 'auftragseingang',
      titel: (
        <>
          {t('auswertung.groesse.auftragseingang')}
          {hauptAe && basisBadge}
        </>
      ),
      wert: (z) => f.euro(z.auftragseingang),
      rechts: true,
      haupt: hauptAe,
    },
    { schluessel: 'anzahl_bestellungen', titel: t('auswertung.spalten.anzahlBestellungen'), wert: (z) => f.zahl(z.anzahl_bestellungen), rechts: true },
    {
      schluessel: 'umsatz_rechnung',
      titel: (
        <>
          {t('auswertung.groesse.umsatz_rechnung')}
          {!hauptAe && basisBadge}
        </>
      ),
      wert: (z) => f.euro(z.umsatz_rechnung),
      rechts: true,
      haupt: !hauptAe,
    },
    { schluessel: 'anzahl_rechnungen', titel: t('auswertung.spalten.anzahlRechnungen'), wert: (z) => f.zahl(z.anzahl_rechnungen), rechts: true },
  ];
  if (mitEk) {
    spalten.push(
      { schluessel: 'ek_bestellung', titel: t('auswertung.spalten.ekBestellung'), wert: (z) => f.euro(z.ek_bestellung), rechts: true },
      { schluessel: 'marge_bestellung_eur', titel: t('auswertung.spalten.margeBestellung'), wert: (z) => f.euro(z.marge_bestellung_eur), rechts: true },
      { schluessel: 'marge_bestellung_pct', titel: t('auswertung.spalten.margeBestellungPct'), wert: (z) => f.pct(z.marge_bestellung_pct), rechts: true },
      { schluessel: 'anzahl_ohne_ek', titel: t('auswertung.spalten.ohneEk'), wert: (z) => f.zahl(z.anzahl_ohne_ek), rechts: true },
      { schluessel: 'ek_rechnung', titel: t('auswertung.spalten.ekRechnung'), wert: (z) => f.euro(z.ek_rechnung), rechts: true },
      { schluessel: 'marge_rechnung_eur', titel: <>{t('auswertung.spalten.margeRechnung')}{altBadge}</>, wert: (z) => <RechnungsmargeWert w={z} />, rechts: true },
      { schluessel: 'marge_rechnung_pct', titel: <>{t('auswertung.spalten.margeRechnungPct')}{altBadge}</>, wert: (z) => f.pct(z.marge_rechnung_pct), rechts: true },
    );
  }
  return spalten;
}

/** EK-Schlüssel vorhanden? (fehlen ohne preise.ek_sehen ganz, kein Fehler) */
export function hatEk(w: UmsatzWerte | null | undefined): boolean {
  return !!w && w.marge_bestellung_eur !== undefined;
}

/** §15.14: Marge laut Rechnungen nur mit Gegenstück gerechnet? Alten Berichten fehlen die Anzahlen. */
export function hatGegenstueckAnzahl(w: UmsatzWerte): boolean {
  return w.marge_rechnung_anzahl_ohne_ek !== undefined || w.marge_rechnung_anzahl_ohne_umsatz !== undefined;
}

export function UmsatzMarge({ gj }: { gj: number }) {
  const { t } = useTranslation();
  const rechte = useAuswertungRechte();
  const [gruppe, setGruppe] = useState<UmsatzGruppe>('verkaeufer');
  const [sortierung, setSortierung] = useState('');
  const [seite, setSeite] = useState(1);
  const parameter: UmsatzParameter = { gruppe, gj, sortierung: sortierung || undefined, seite, pro_seite: PRO_SEITE };
  const anfrage = useAnfrage(`umsatz-marge|${JSON.stringify(parameter)}`, (signal) => umsatzMargeLaden(parameter, signal));
  const d = anfrage.daten;
  const mitEk = d ? d.ek_sichtbar && hatEk(d.summe) : false;
  const werte = useWerteSpalten<UmsatzZeile>(d?.ist_basis ?? 'auftragseingang', mitEk);
  const spalten: Spalte<UmsatzZeile>[] = [{ schluessel: 'name', titel: t(GRUPPE_SCHLUESSEL[gruppe]), wert: (z) => <UmsatzZeileName z={z} /> }, ...werte];
  const gruppen = GRUPPEN.filter((g) => rechte.alle || g !== 'team');

  return (
    <Stack gap="sm" data-testid="reiter-umsatz">
      <Group justify="space-between" wrap="wrap" gap="xs" align="flex-end">
        <Title order={2} size="h4">
          {t('auswertung.umsatz.titel')}
        </Title>
        <ExportKnoepfe art="umsatz-marge" parameter={parameter} titel={t('auswertung.umsatz.titel')} />
      </Group>
      <Group gap="xs" wrap="wrap" align="flex-end">
        <NativeSelect
          size="xs"
          label={t('auswertung.gruppe.titel')}
          value={gruppe}
          onChange={(e) => {
            setGruppe(e.currentTarget.value as UmsatzGruppe);
            setSeite(1);
          }}
          data={gruppen.map((g) => ({ value: g, label: t(GRUPPE_SCHLUESSEL[g]) }))}
        />
        <NativeSelect
          size="xs"
          label={t('auswertung.sortierung.titel')}
          value={sortierung}
          onChange={(e) => {
            setSortierung(e.currentTarget.value);
            setSeite(1);
          }}
          data={SORTIERUNGEN.filter((s) => !s.ek || mitEk).map((s) => ({ value: s.wert, label: t(s.schluessel) }))}
        />
      </Group>
      <AuswertungFehler fehler={anfrage.fehler} />
      {anfrage.laden && !d && <Loader size="sm" aria-label={t('allgemein.laden')} />}
      {d && (
        <>
          <KopfHinweise kopf={d} />
          <Text size="xs" c="dimmed">
            {t('auswertung.umsatz.hauptgroesse', { basis: t(IST_BASIS_SCHLUESSEL[d.ist_basis] ?? '') })}
          </Text>
          {hatGegenstueckAnzahl(d.summe) && mitEk && (
            <Text size="xs" c="dimmed">
              {t('auswertung.rechnungsmarge.erklaerung')}
            </Text>
          )}
          {d.eintraege.length === 0 && <Text c="dimmed">{t('auswertung.leer')}</Text>}
          <AuswertungTabelle
            spalten={spalten}
            zeilen={d.eintraege}
            schluessel={(z, i) => `${z.art}|${i}`}
            zeilenTestId="umsatz-zeile"
            summe={{ art: 'summe', ...d.summe }}
            summeTitel={t('auswertung.summe')}
            minBreite={mitEk ? 1200 : 720}
          />
          {d.gesamt > d.pro_seite && <Seitenblaettern gesamt={d.gesamt} seite={seite} proSeite={d.pro_seite} aendern={setSeite} />}
        </>
      )}
    </Stack>
  );
}

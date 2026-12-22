// [B-01] Bestellliste: Nummer, Datum, Kunde, Lieferant, Projekt, Konditionen, EK, VK, Marge, Verkäufer, Lieferstatus.
// [B-03] Filter Geschäftsjahr (Standard laufendes GJ), Lieferant, Kunde, Verkäufer, Projekt (auch „ohne Projekt“), Status,
// Suche; oben der Vorjahresvergleich. [T-01] Am PC Tabelle, am Handy Karten.
// [R-02] Ohne preise.ek_sehen keine EK- und Marge-Spalten und keine Sortierung danach (sonst 403 ek_recht_noetig).
import { Anchor, Badge, Card, Checkbox, Chip, Group, Loader, NativeSelect, SimpleGrid, Stack, Table, Text, TextInput } from '@mantine/core';
import { useDebouncedValue, useMediaQuery } from '@mantine/hooks';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { bestellungenLaden, type BestellParameter } from '../../api/bestellungen';
import { benutzerAuswahlLaden } from '../../api/prio2';
import { LIEFERSTATUS, type BestellungKurz, type FirmaRef, type Lieferstatus, type ProjektKurz } from '../../api/typenBestellung';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { datumAnzeigen } from '../../werkzeuge/datum';
import { DATUM_MAX, DATUM_MIN, datumImBereich, GJ_MAX, GJ_MIN, geschaeftsjahrKurz, geschaeftsjahrVon } from '../../werkzeuge/geschaeftsjahr';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen } from '../projekt/werkzeug';
import { EkBetrag, LieferantName, LieferstatusBadge, LIEFERSTATUS_SCHLUESSEL, margeText } from './teile';
import { Vergleich, type VergleichModus } from './Vergleich';
import { KonzernWahl, LieferantWahl, ProjektWahl, type WahlEintrag } from './Wahl';

const PRO_SEITE = 50;
const SORTIERUNGEN = ['-bestelldatum', 'bestelldatum', '-nummer', 'nummer', '-vk_netto', 'vk_netto'] as const;
/** [R-02] nur mit preise.ek_sehen */
const SORTIERUNGEN_EK = ['-marge_eur', '-marge_pct', '-ek_netto', 'ek_netto'] as const;
const SORTIERUNG_SCHLUESSEL: Readonly<Record<string, string>> = {
  '-bestelldatum': 'bestellungen.sortierung.datumAb',
  bestelldatum: 'bestellungen.sortierung.datumAuf',
  '-nummer': 'bestellungen.sortierung.nummerAb',
  nummer: 'bestellungen.sortierung.nummerAuf',
  '-vk_netto': 'bestellungen.sortierung.vkAb',
  vk_netto: 'bestellungen.sortierung.vkAuf',
  '-marge_eur': 'bestellungen.sortierung.margeEur',
  '-marge_pct': 'bestellungen.sortierung.margePct',
  '-ek_netto': 'bestellungen.sortierung.ekAb',
  ek_netto: 'bestellungen.sortierung.ekAuf',
};
const ROLLE_SCHLUESSEL: Readonly<Record<string, string>> = {
  kunde: 'bestellungen.rolle.kunde',
  lieferant: 'bestellungen.rolle.lieferant',
};

/** Bezug der Liste: Firma (Kunde oder Lieferant, Spalte „Rolle“) oder Projekt (auch über Lieferungen). */
export interface BestellBezug {
  firma?: FirmaRef;
  projekt?: ProjektKurz;
}

function ProjektZelle({ b }: { b: BestellungKurz }) {
  const { t } = useTranslation();
  if (!b.projekt) {
    return (
      <Text span size="sm" c="dimmed">
        {t('bestellungen.ohneProjekt')}
      </Text>
    );
  }
  return (
    <Anchor component={Link} to={`/projekte/${b.projekt.id}`} size="sm">
      {b.projekt.nummer} {b.projekt.name}
    </Anchor>
  );
}

function BestellKarte({ b, ekSehen, mitRolle, zusatz }: { b: BestellungKurz; ekSehen: boolean; mitRolle: boolean; zusatz?: ReactNode }) {
  const { t, i18n } = useTranslation();
  const s = i18n.language;
  return (
    <Card withBorder padding="sm" radius="md" data-testid="bestellung-karte">
      <Stack gap={4}>
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Anchor component={Link} to={`/bestellungen/${b.id}`} fw={600}>
            {b.nummer}
          </Anchor>
          <LieferstatusBadge status={b.lieferstatus} />
        </Group>
        <Text size="sm" style={{ wordBreak: 'break-word' }}>
          {t('bestellungen.karte.kundeLieferant', { kunde: b.kunde.name, lieferant: b.lieferant.name })}
        </Text>
        <ProjektZelle b={b} />
        {b.konditionen && (
          <Text size="sm" c="dimmed" style={{ wordBreak: 'break-word' }}>
            {b.konditionen}
          </Text>
        )}
        <Group gap="xs" wrap="wrap" data-testid="karte-etiketten">
          <Text size="sm" c="dimmed">
            {datumAnzeigen(b.bestelldatum, s)}
          </Text>
          {b.verkaeufer && (
            <Text size="sm" c="dimmed">
              {b.verkaeufer.kuerzel}
            </Text>
          )}
          {mitRolle && b.rolle && (
            <Badge variant="outline" color="gray">
              {t(ROLLE_SCHLUESSEL[b.rolle] ?? 'bestellungen.rolle.kunde')}
            </Badge>
          )}
        </Group>
        <Group justify="space-between" gap="xs" wrap="wrap">
          <Text size="sm" fw={600}>
            {t('bestellungen.karte.vk', { betrag: betragAnzeigen(b.vk_netto, s) || '–' })}
          </Text>
          {ekSehen && (
            <Group gap={6}>
              <Text size="sm">{t('bestellungen.felder.ek')}:</Text>
              <EkBetrag wert={b.ek_netto} />
              <Text size="sm">{t('bestellungen.karte.marge', { marge: margeText(b.marge_eur, b.marge_pct, s) })}</Text>
            </Group>
          )}
        </Group>
        {zusatz}
      </Stack>
    </Card>
  );
}

function BestellTabelle({
  eintraege,
  ekSehen,
  mitRolle,
  zusatz,
}: {
  eintraege: BestellungKurz[];
  ekSehen: boolean;
  mitRolle: boolean;
  zusatz?: (b: BestellungKurz) => ReactNode;
}) {
  const { t, i18n } = useTranslation();
  const s = i18n.language;
  return (
    <Table.ScrollContainer minWidth={1000}>
      <Table striped highlightOnHover verticalSpacing="xs">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('bestellungen.felder.nummer')}</Table.Th>
            <Table.Th>{t('bestellungen.felder.datum')}</Table.Th>
            {mitRolle && <Table.Th>{t('bestellungen.felder.rolle')}</Table.Th>}
            <Table.Th>{t('bestellungen.felder.kunde')}</Table.Th>
            <Table.Th>{t('bestellungen.felder.lieferant')}</Table.Th>
            <Table.Th>{t('bestellungen.felder.projekt')}</Table.Th>
            <Table.Th>{t('bestellungen.felder.konditionen')}</Table.Th>
            {ekSehen && <Table.Th ta="right">{t('bestellungen.felder.ek')}</Table.Th>}
            <Table.Th ta="right">{t('bestellungen.felder.vk')}</Table.Th>
            {ekSehen && <Table.Th ta="right">{t('bestellungen.felder.marge')}</Table.Th>}
            <Table.Th>{t('bestellungen.felder.verkaeufer')}</Table.Th>
            <Table.Th>{t('bestellungen.felder.lieferstatus')}</Table.Th>
            {zusatz && <Table.Th>{t('bestellungen.felder.projektwert')}</Table.Th>}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {eintraege.map((b) => (
            <Table.Tr key={b.id} data-testid="bestellung-zeile">
              <Table.Td>
                <Anchor component={Link} to={`/bestellungen/${b.id}`} fw={600}>
                  {b.nummer}
                </Anchor>
              </Table.Td>
              <Table.Td>{datumAnzeigen(b.bestelldatum, s)}</Table.Td>
              {mitRolle && <Table.Td>{b.rolle ? t(ROLLE_SCHLUESSEL[b.rolle] ?? 'bestellungen.rolle.kunde') : ''}</Table.Td>}
              <Table.Td>
                <Anchor component={Link} to={`/firmen/${b.kunde.id}`}>
                  {b.kunde.name}
                </Anchor>
              </Table.Td>
              <Table.Td>
                <LieferantName lieferant={b.lieferant} />
              </Table.Td>
              <Table.Td>
                <ProjektZelle b={b} />
              </Table.Td>
              <Table.Td>{b.konditionen}</Table.Td>
              {ekSehen && (
                <Table.Td ta="right">
                  <EkBetrag wert={b.ek_netto} />
                </Table.Td>
              )}
              <Table.Td ta="right">{betragAnzeigen(b.vk_netto, s)}</Table.Td>
              {ekSehen && <Table.Td ta="right">{margeText(b.marge_eur, b.marge_pct, s)}</Table.Td>}
              <Table.Td>{b.verkaeufer?.kuerzel}</Table.Td>
              <Table.Td>
                <LieferstatusBadge status={b.lieferstatus} />
              </Table.Td>
              {zusatz && <Table.Td>{zusatz(b)}</Table.Td>}
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

/** Auswahl der Geschäftsjahre: laufendes GJ und neun davor; '' = alle. */
function gjOptionen(alleText: string): { value: string; label: string }[] {
  const aktuell = geschaeftsjahrVon(new Date());
  return [
    { value: '', label: alleText },
    // Grenzen der API: 2000 bis 2098 (sonst 422 validierung)
    ...Array.from({ length: 10 }, (_, i) => aktuell - i)
      .filter((gj) => gj >= GJ_MIN && gj <= GJ_MAX)
      .map((gj) => ({ value: String(gj), label: geschaeftsjahrKurz(gj) })),
  ];
}

interface BestellListeProps {
  bezug?: BestellBezug;
  /** Hauptseite: Geschäftsjahr vorgewählt (laufendes GJ), Vorjahresvergleich und alle Filter */
  hauptseite?: boolean;
  /** Knopf „Bestellung anlegen“ o. Ä. */
  aktionen?: ReactNode;
  /** zusätzliche Angabe je Bestellung (z. B. Wert für das Projekt) */
  zusatz?: (b: BestellungKurz) => ReactNode;
  /** Schlüssel, der bei Änderung neu lädt */
  stand?: number;
}

export function BestellListe({ bezug, hauptseite = false, aktionen, zusatz, stand = 0 }: BestellListeProps) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const lieferantenAuswahl = hatEinesDerRechte(['bestellung.bearbeiten', 'angebot.bearbeiten']);
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [gj, setGj] = useState(hauptseite ? String(geschaeftsjahrVon(new Date())) : '');
  const [kunde, setKunde] = useState<FirmaKurz | null>(null);
  const [lieferant, setLieferant] = useState<WahlEintrag | null>(null);
  const [lieferantFirma, setLieferantFirma] = useState<FirmaKurz | null>(null);
  const [verkaeufer, setVerkaeufer] = useState('');
  const [projekt, setProjekt] = useState<WahlEintrag | null>(null);
  const [ohneProjekt, setOhneProjekt] = useState(false);
  const [status, setStatus] = useState<Lieferstatus[]>([]);
  const [konzern, setKonzern] = useState<WahlEintrag | null>(null);
  const [datumVon, setDatumVon] = useState('');
  const [datumBis, setDatumBis] = useState('');
  const [suche, setSuche] = useState('');
  const [sortierung, setSortierung] = useState<string>('-bestelldatum');
  const [seite, setSeite] = useState(1);
  const [modus, setModus] = useState<VergleichModus | null>(null);
  const [entprellt] = useDebouncedValue(suche.trim(), 300);
  const personen = useAnfrage(hauptseite ? 'benutzer-auswahl' : null, (signal) => benutzerAuswahlLaden(false, signal));
  const zurueck = <T,>(f: (w: T) => void) => (w: T) => {
    f(w);
    setSeite(1);
  };

  const filter: BestellParameter = {
    gj: gj || undefined,
    firma_id: bezug?.firma?.id,
    projekt_id: bezug?.projekt?.id ?? (ohneProjekt ? undefined : projekt?.id),
    ohne_projekt: !bezug?.projekt && ohneProjekt ? true : undefined,
    kunde_id: kunde?.id,
    lieferant_id: lieferant?.id ?? lieferantFirma?.id,
    verkaeufer_id: verkaeufer || undefined,
    konzern_id: konzern?.id,
    // nur gültige Daten im erlaubten Bereich senden (Eingabe am Handy kann unvollständig sein)
    datum_von: datumImBereich(datumVon) ? datumVon : undefined,
    datum_bis: datumImBereich(datumBis) ? datumBis : undefined,
    lieferstatus: status,
    suche: entprellt || undefined,
  };
  const parameter = { ...filter, sortierung, seite, pro_seite: PRO_SEITE };
  const liste = useAnfrage(`bestellungen|${stand}|${JSON.stringify(parameter)}`, (signal) => bestellungenLaden(parameter, signal));
  const eintraege = liste.daten?.eintraege ?? [];
  const mitRolle = Boolean(bezug?.firma);
  const sortierungen = [...SORTIERUNGEN, ...(ekSehen ? SORTIERUNGEN_EK : [])];

  return (
    <Stack gap="sm" data-testid="bestellliste">
      {aktionen}
      <Group gap="sm" align="flex-end" wrap="wrap">
        <NativeSelect
          label={t('bestellungen.filter.geschaeftsjahr')}
          value={gj}
          onChange={(e) => zurueck(setGj)(e.currentTarget.value)}
          data={gjOptionen(t('bestellungen.filter.alleJahre'))}
        />
        <TextInput label={t('bestellungen.filter.suche')} value={suche} onChange={(e) => zurueck(setSuche)(e.currentTarget.value)} maw={280} />
        <NativeSelect
          label={t('bestellungen.filter.sortierung')}
          value={sortierung}
          onChange={(e) => setSortierung(e.currentTarget.value)}
          data={sortierungen.map((s) => ({ value: s, label: t(SORTIERUNG_SCHLUESSEL[s] ?? 'bestellungen.filter.sortierung') }))}
        />
      </Group>
      <Chip.Group multiple value={status} onChange={(w) => zurueck(setStatus)(w as Lieferstatus[])}>
        <Group gap="xs" wrap="wrap" role="group" aria-label={t('bestellungen.filter.status')}>
          {LIEFERSTATUS.map((s) => (
            <Chip key={s} value={s} size="sm">
              {t(LIEFERSTATUS_SCHLUESSEL[s])}
            </Chip>
          ))}
        </Group>
      </Chip.Group>
      {hauptseite && (
        <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }} data-testid="bestell-filter">
          <FirmaWahl wert={kunde} aendern={zurueck(setKunde)} label={t('bestellungen.filter.kunde')} />
          {lieferantenAuswahl ? (
            <LieferantWahl wert={lieferant} aendern={zurueck(setLieferant)} label={t('bestellungen.filter.lieferant')} />
          ) : (
            <FirmaWahl wert={lieferantFirma} aendern={zurueck(setLieferantFirma)} label={t('bestellungen.filter.lieferant')} />
          )}
          <NativeSelect
            label={t('bestellungen.filter.verkaeufer')}
            value={verkaeufer}
            onChange={(e) => zurueck(setVerkaeufer)(e.currentTarget.value)}
            data={[{ value: '', label: t('allgemein.alle') }, ...(personen.daten ?? []).map((p) => ({ value: String(p.id), label: `${p.name} (${p.kuerzel})` }))]}
          />
          <Stack gap={4}>
            {!ohneProjekt && <ProjektWahl wert={projekt} aendern={zurueck(setProjekt)} label={t('bestellungen.filter.projekt')} />}
            <Checkbox
              label={t('bestellungen.filter.ohneProjekt')}
              checked={ohneProjekt}
              onChange={(e) => zurueck(setOhneProjekt)(e.currentTarget.checked)}
            />
          </Stack>
          <KonzernWahl wert={konzern} aendern={zurueck(setKonzern)} label={t('bestellungen.filter.konzern')} />
          <TextInput
            type="date"
            label={t('bestellungen.filter.datumVon')}
            value={datumVon}
            min={DATUM_MIN}
            max={DATUM_MAX}
            onChange={(e) => zurueck(setDatumVon)(e.currentTarget.value)}
            error={datumVon && !datumImBereich(datumVon) ? t('fehler.grenzen.datumFilter') : undefined}
          />
          <TextInput
            type="date"
            label={t('bestellungen.filter.datumBis')}
            value={datumBis}
            min={DATUM_MIN}
            max={DATUM_MAX}
            onChange={(e) => zurueck(setDatumBis)(e.currentTarget.value)}
            error={datumBis && !datumImBereich(datumBis) ? t('fehler.grenzen.datumFilter') : undefined}
          />
        </SimpleGrid>
      )}
      {hauptseite && <Vergleich filter={filter} modus={modus} modusAendern={setModus} />}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('bestellungen.leer')}</Text>}
      {eintraege.length > 0 &&
        (istHandy ? (
          <Stack gap="sm">
            {eintraege.map((b) => (
              <BestellKarte key={b.id} b={b} ekSehen={ekSehen} mitRolle={mitRolle} zusatz={zusatz?.(b)} />
            ))}
          </Stack>
        ) : (
          <BestellTabelle eintraege={eintraege} ekSehen={ekSehen} mitRolle={mitRolle} zusatz={zusatz} />
        ))}
      {liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
    </Stack>
  );
}


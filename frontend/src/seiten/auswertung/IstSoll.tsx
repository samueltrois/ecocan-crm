// [W-01] Ist-Soll je Monat und Geschäftsjahr mit Vorjahr (GET /auswertungen/ist-soll, Vertrag W3, §15.4).
// - Ebene gesamt/Team/Verkäufer (nur auswertung.alle); mit auswertung.eigene nur die eigene Zeile (Standard des Servers).
// - Anzeige umschaltbar: Auftragseingang oder Umsatz laut Rechnungen (Standard = Ist-Basis aus der Einstellung).
// - Vergleich gleicher Zeitraum / ganzes Jahr wie B-03. Monatsreihe als schlichte Balken und als Tabelle (Karten am Handy).
import { Group, Loader, NativeSelect, Progress, SegmentedControl, Stack, Text, Title } from '@mantine/core';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { istSollLaden, teamsLaden, type IstSoll as IstSollDaten, type IstSollMonat, type IstSollParameter, type IstSollZeile, type SollEbene } from '../../api/auswertungen';
import { benutzerAuswahlLaden } from '../../api/prio2';
import { datumAnzeigen } from '../../werkzeuge/datum';
import { geschaeftsjahrKurz } from '../../werkzeuge/geschaeftsjahr';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { ExportKnoepfe } from './ExportKnoepfe';
import { AuswertungFehler, AuswertungTabelle, IST_BASIS_SCHLUESSEL, Kacheln, Kennzahl, KopfHinweise, monatText, useAuswertungRechte, useFormat, type Spalte } from './teile';

export type Groesse = 'auftragseingang' | 'umsatz_rechnung';

/** Ist-Basis der Einstellung -> angezeigte Größe. */
export function groesseAusBasis(basis: string): Groesse {
  return basis === 'rechnung' ? 'umsatz_rechnung' : 'auftragseingang';
}

const GROESSE_SCHLUESSEL: Readonly<Record<Groesse, string>> = {
  auftragseingang: 'auswertung.groesse.auftragseingang',
  umsatz_rechnung: 'auswertung.groesse.umsatz_rechnung',
};

function vorjahrWert(m: Pick<IstSollMonat, 'vorjahr_auftragseingang' | 'vorjahr_umsatz_rechnung'>, g: Groesse): number {
  return g === 'auftragseingang' ? m.vorjahr_auftragseingang : m.vorjahr_umsatz_rechnung;
}

function Monatsreihe({ d, groesse }: { d: IstSollDaten; groesse: Groesse }) {
  const { t, i18n } = useTranslation();
  const f = useFormat();
  const monate = d.monate ?? [];
  const max = Math.max(1, ...monate.flatMap((m) => [m[groesse], vorjahrWert(m, groesse), m.soll ?? 0]));
  return (
    <Stack gap={6} data-testid="istsoll-balken">
      <Group gap="md">
        <Group gap={4}>
          <Progress value={100} w={16} color="blue" aria-hidden />
          <Text size="xs">{t('auswertung.istSoll.legendeIst', { gj: geschaeftsjahrKurz(d.gj) })}</Text>
        </Group>
        <Group gap={4}>
          <Progress value={100} w={16} color="teal.2" aria-hidden />
          <Text size="xs">{t('auswertung.istSoll.legendeSoll')}</Text>
        </Group>
        <Group gap={4}>
          <Progress value={100} w={16} color="gray" aria-hidden />
          <Text size="xs">{t('auswertung.istSoll.legendeVorjahr', { gj: geschaeftsjahrKurz(d.vorjahr) })}</Text>
        </Group>
      </Group>
      {monate.map((m) => {
        const name = monatText(m.monat, i18n.language, true);
        return (
          <Stack key={m.monat} gap={1}>
            <Group justify="space-between" gap="xs" wrap="wrap">
              <Text size="sm" fw={600} miw={70}>
                {name}
              </Text>
              <Text size="xs" c="dimmed">
                {t('auswertung.istSoll.balkenText', { ist: f.euro(m[groesse]), soll: f.euro(m.soll), vorjahr: f.euro(vorjahrWert(m, groesse)) })}
              </Text>
            </Group>
            <Progress value={(m[groesse] / max) * 100} color="blue" size="sm" aria-label={t('auswertung.istSoll.balkenIst', { monat: name })} />
            <Progress value={((m.soll ?? 0) / max) * 100} color="teal.2" size="xs" aria-label={t('auswertung.istSoll.balkenSoll', { monat: name })} />
            <Progress value={(vorjahrWert(m, groesse) / max) * 100} color="gray" size="xs" aria-label={t('auswertung.istSoll.balkenVorjahr', { monat: name })} />
          </Stack>
        );
      })}
    </Stack>
  );
}

function Monatstabelle({ d, groesse }: { d: IstSollDaten; groesse: Groesse }) {
  const { t, i18n } = useTranslation();
  const f = useFormat();
  const spalten: Spalte<IstSollMonat>[] = [
    { schluessel: 'monat', titel: t('auswertung.spalten.monat'), wert: (m) => monatText(m.monat, i18n.language) },
    { schluessel: 'soll', titel: t('auswertung.spalten.soll'), wert: (m) => f.euro(m.soll), rechts: true },
    { schluessel: 'ist', titel: t(GROESSE_SCHLUESSEL[groesse]), wert: (m) => f.euro(m[groesse]), rechts: true, haupt: true },
    { schluessel: 'vorjahr', titel: t('auswertung.spalten.vorjahr'), wert: (m) => f.euro(vorjahrWert(m, groesse)), rechts: true },
    { schluessel: 'erreichung', titel: t('auswertung.spalten.erreichungBasis'), wert: (m) => f.pct(m.erreichung_pct), rechts: true },
    { schluessel: 'stand', titel: t('auswertung.spalten.stand'), wert: (m) => (m.abgeschlossen ? t('auswertung.istSoll.abgeschlossen') : t('auswertung.istSoll.offen')) },
  ];
  return <AuswertungTabelle spalten={spalten} zeilen={d.monate ?? []} schluessel={(m) => m.monat} zeilenTestId="istsoll-monat" />;
}

export function Einheitentabelle({ zeilen, groesse }: { zeilen: IstSollZeile[]; groesse: Groesse }) {
  const { t } = useTranslation();
  const f = useFormat();
  const name = (z: IstSollZeile): ReactNode => (z.benutzer ? `${z.benutzer.name} (${z.benutzer.kuerzel})` : (z.team?.name ?? ''));
  const spalten: Spalte<IstSollZeile>[] = [
    { schluessel: 'name', titel: t('auswertung.spalten.einheit'), wert: name },
    { schluessel: 'soll', titel: t('auswertung.spalten.soll'), wert: (z) => f.euro(z.summe.soll), rechts: true },
    { schluessel: 'sollBis', titel: t('auswertung.spalten.sollBisStichtag'), wert: (z) => f.euro(z.summe.soll_bis_stichtag), rechts: true },
    { schluessel: 'ist', titel: t(GROESSE_SCHLUESSEL[groesse]), wert: (z) => f.euro(z.summe[groesse]), rechts: true, haupt: true },
    { schluessel: 'vorjahr', titel: t('auswertung.spalten.vorjahr'), wert: (z) => f.euro(vorjahrWert(z.summe, groesse)), rechts: true },
    { schluessel: 'erreichung', titel: t('auswertung.spalten.erreichungBasis'), wert: (z) => f.pct(z.summe.erreichung_pct), rechts: true },
    { schluessel: 'veraenderung', titel: t('auswertung.spalten.veraenderungBasis'), wert: (z) => f.pct(z.summe.veraenderung_pct), rechts: true },
  ];
  return <AuswertungTabelle spalten={spalten} zeilen={zeilen} schluessel={(z, i) => `${z.benutzer?.id ?? ''}|${z.team?.id ?? ''}|${i}`} zeilenTestId="istsoll-einheit" />;
}

/** Kennzahlen der Summe; die Erreichung/Veränderung rechnet der Server für die Ist-Basis. */
export function IstSollKacheln({ d, groesse }: { d: IstSollDaten; groesse: Groesse }) {
  const { t } = useTranslation();
  const f = useFormat();
  const s = d.summe;
  const andere: Groesse = groesse === 'auftragseingang' ? 'umsatz_rechnung' : 'auftragseingang';
  return (
    <Kacheln>
      <Kennzahl
        testId="kachel-soll"
        titel={t('auswertung.istSoll.sollGj', { gj: geschaeftsjahrKurz(d.gj) })}
        wert={f.euro(s.soll)}
        zusatz={t('auswertung.istSoll.sollBisStichtag', { wert: f.euro(s.soll_bis_stichtag) })}
      />
      <Kennzahl
        testId="kachel-ist"
        titel={t(GROESSE_SCHLUESSEL[groesse])}
        wert={f.euro(s[groesse])}
        zusatz={t('auswertung.istSoll.vorjahrWert', { wert: f.euro(vorjahrWert(s, groesse)) })}
      />
      <Kennzahl
        testId="kachel-erreichung"
        titel={t('auswertung.istSoll.erreichung')}
        wert={f.pct(s.erreichung_pct)}
        balken={s.erreichung_pct}
        zusatz={s.soll === null ? t('auswertung.istSoll.keinSoll') : t('auswertung.istSoll.erreichungHinweis')}
      />
      <Kennzahl
        testId="kachel-veraenderung"
        titel={t('auswertung.istSoll.veraenderung')}
        wert={f.pct(s.veraenderung_pct)}
        zusatz={t('auswertung.istSoll.andereGroesse', { groesse: t(GROESSE_SCHLUESSEL[andere]), wert: f.euro(s[andere]), vorjahr: f.euro(vorjahrWert(s, andere)) })}
      />
    </Kacheln>
  );
}

export function IstSoll({ gj }: { gj: number }) {
  const { t, i18n } = useTranslation();
  const rechte = useAuswertungRechte();
  const [ebene, setEbene] = useState<SollEbene>('gesamt');
  const [einheit, setEinheit] = useState('');
  const [vergleich, setVergleich] = useState<'zeitraum' | 'ganzes_jahr' | null>(null);
  const [groesseWahl, setGroesseWahl] = useState<Groesse | null>(null);

  const teams = useAnfrage(rechte.alle && ebene === 'team' ? 'teams' : null, (signal) => teamsLaden(signal));
  const personen = useAnfrage(rechte.alle && ebene === 'verkaeufer' ? 'benutzer-auswahl' : null, (signal) => benutzerAuswahlLaden(false, signal));

  // [R-02] Mit nur auswertung.eigene keine Ebene senden: Standard des Servers = eigene Verkäuferzeile.
  const parameter: IstSollParameter = { gj, vergleich: vergleich ?? undefined };
  if (rechte.alle) {
    if (ebene === 'team' && einheit) parameter.team_id = Number(einheit);
    else if (ebene === 'verkaeufer' && einheit) parameter.benutzer_id = Number(einheit);
    else parameter.ebene = ebene;
  }
  const anfrage = useAnfrage(`ist-soll|${JSON.stringify(parameter)}`, (signal) => istSollLaden(parameter, signal));
  const d = anfrage.daten;
  const groesse = groesseWahl ?? (d ? groesseAusBasis(d.ist_basis) : 'auftragseingang');

  const einheiten =
    ebene === 'team'
      ? (teams.daten ?? []).map((x) => ({ value: String(x.id), label: x.name }))
      : (personen.daten ?? []).filter((p) => p.ist_verkaeufer).map((p) => ({ value: String(p.id), label: `${p.name} (${p.kuerzel})` }));

  return (
    <Stack gap="sm" data-testid="reiter-ist-soll">
      <Group justify="space-between" wrap="wrap" gap="xs" align="flex-end">
        <Title order={2} size="h4">
          {t('auswertung.istSoll.titel')}
        </Title>
        <ExportKnoepfe art="ist-soll" parameter={parameter} titel={t('auswertung.istSoll.titel')} />
      </Group>
      <Group gap="xs" wrap="wrap" align="flex-end">
        {rechte.alle && (
          <SegmentedControl
            size="xs"
            value={ebene}
            onChange={(w) => {
              setEbene(w === 'team' ? 'team' : w === 'verkaeufer' ? 'verkaeufer' : 'gesamt');
              setEinheit('');
            }}
            data={[
              { value: 'gesamt', label: t('auswertung.ebene.gesamt') },
              { value: 'team', label: t('auswertung.ebene.team') },
              { value: 'verkaeufer', label: t('auswertung.ebene.verkaeufer') },
            ]}
            aria-label={t('auswertung.ebene.titel')}
          />
        )}
        {rechte.alle && ebene !== 'gesamt' && (
          <NativeSelect
            size="xs"
            label={ebene === 'team' ? t('auswertung.ebene.team') : t('auswertung.ebene.verkaeufer')}
            value={einheit}
            onChange={(e) => setEinheit(e.currentTarget.value)}
            data={[{ value: '', label: ebene === 'team' ? t('auswertung.ebene.alleTeams') : t('auswertung.ebene.alleVerkaeufer') }, ...einheiten]}
          />
        )}
        <SegmentedControl
          size="xs"
          value={groesse}
          onChange={(w) => setGroesseWahl(w === 'umsatz_rechnung' ? 'umsatz_rechnung' : 'auftragseingang')}
          data={[
            { value: 'auftragseingang', label: t('auswertung.groesse.auftragseingang') },
            { value: 'umsatz_rechnung', label: t('auswertung.groesse.umsatz_rechnung') },
          ]}
          aria-label={t('auswertung.groesse.titel')}
        />
        {d && (
          <SegmentedControl
            size="xs"
            value={d.vergleich}
            onChange={(w) => setVergleich(w === 'ganzes_jahr' ? 'ganzes_jahr' : 'zeitraum')}
            data={[
              { value: 'zeitraum', label: t('bestellungen.vergleich.zeitraum') },
              { value: 'ganzes_jahr', label: t('bestellungen.vergleich.ganzesJahr') },
            ]}
            aria-label={t('bestellungen.vergleich.art')}
          />
        )}
      </Group>
      <AuswertungFehler fehler={anfrage.fehler} />
      {anfrage.laden && !d && <Loader size="sm" aria-label={t('allgemein.laden')} />}
      {d && (
        <>
          <KopfHinweise kopf={d} />
          {groesse !== groesseAusBasis(d.ist_basis) && (
            <Text size="xs" c="orange.8" data-testid="hinweis-andere-groesse">
              {t('auswertung.istSoll.hinweisAndereGroesse', { basis: t(IST_BASIS_SCHLUESSEL[d.ist_basis] ?? '') })}
            </Text>
          )}
          <Text size="sm" c="dimmed" data-testid="istsoll-zeitraum">
            {t('bestellungen.vergleich.zeitraeume', {
              von: datumAnzeigen(d.zeitraum.von, i18n.language),
              bis: datumAnzeigen(d.zeitraum.bis, i18n.language),
              vonVorjahr: datumAnzeigen(d.vorjahr_zeitraum.von, i18n.language),
              bisVorjahr: datumAnzeigen(d.vorjahr_zeitraum.bis, i18n.language),
            })}
          </Text>
          {d.benutzer && <Text fw={600}>{t('auswertung.istSoll.fuer', { name: `${d.benutzer.name} (${d.benutzer.kuerzel})` })}</Text>}
          {d.team && <Text fw={600}>{t('auswertung.istSoll.fuer', { name: d.team.name })}</Text>}
          <IstSollKacheln d={d} groesse={groesse} />
          {d.zeilen && <Einheitentabelle zeilen={d.zeilen} groesse={groesse} />}
          {d.monate && (
            <>
              <Monatsreihe d={d} groesse={groesse} />
              <Monatstabelle d={d} groesse={groesse} />
            </>
          )}
        </>
      )}
    </Stack>
  );
}

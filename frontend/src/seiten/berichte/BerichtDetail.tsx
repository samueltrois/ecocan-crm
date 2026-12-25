// [W-05] [R-02] [T-01] [T-03] Ein Monatsbericht (/berichte/:id, Ziel des Links in der Mail; Vertrag W8, §15.8).
// - KI-Hinweise zuerst (Testmodus gekennzeichnet), dann die Kennzahlen, zuletzt die Empfänger mit Status und Grund.
// - Die Zeilen sind dieselben wie in den Auswertungen, daher dieselben Tabellen. Die Ist-Basis kommt aus dem Bericht,
//   nicht aus der heutigen Einstellung. Jeder Teil des Inhalts darf fehlen.
// - [R-02] Ohne preise.ek_sehen fehlen EK-Schlüssel und EK-Hinweise schon in der Antwort; die Spalten entfallen ohne Fehler.
import { Alert, Anchor, Badge, Button, Card, Group, List, Loader, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { IconArrowLeft, IconRefresh, IconSend } from '@tabler/icons-react';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import {
  berichtLaden,
  berichtVersenden,
  monatsberichtErstellen,
  type Bericht,
  type BerichtEmpfaenger,
  type BerichtInhalt,
  type UmsatzWerte,
  type UmsatzZeile,
} from '../../api/auswertungen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Rueckfrage } from '../../komponenten/Rueckfrage';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { useTestmodus } from '../../komponenten/Testmodus';
import { datumAnzeigen, zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { Ampelkarte } from '../auswertung/Ampel';
import { ForecastTabelle, PhasenTabelle } from '../auswertung/ForecastPipeline';
import { Einheitentabelle, groesseAusBasis } from '../auswertung/IstSoll';
import { LeadQuellenTabelle, VerlustTabellen } from '../auswertung/LeadsVerlust';
import { AuswertungFehler, AuswertungTabelle, IST_BASIS_SCHLUESSEL, Kacheln, Kennzahl, monatText, useFormat, type Spalte } from '../auswertung/teile';
import { hatEk, hatGegenstueckAnzahl, UmsatzZeileName, useWerteSpalten } from '../auswertung/UmsatzMarge';
import { OhneVolleSicht, TestmodusText, useFehlendesBerichtRecht, VersandZaehler } from './teile';

function Abschnitt({ titel, testId, children }: { titel: string; testId: string; children: ReactNode }) {
  return (
    <Card withBorder padding="sm" radius="md" data-testid={testId}>
      <Stack gap="sm">
        <Title order={2} size="h4">
          {titel}
        </Title>
        {children}
      </Stack>
    </Card>
  );
}

/** Zwischenüberschrift mit Tabelle; ohne Zeilen entfällt der ganze Teil. */
function Teil({ titel, zeilen, children }: { titel: string; zeilen: readonly unknown[] | undefined; children: ReactNode }) {
  if (!zeilen?.length) return null;
  return (
    <Stack gap={4}>
      <Title order={3} size="h5">
        {titel}
      </Title>
      {children}
    </Stack>
  );
}

function KiHinweise({ b }: { b: Bericht }) {
  const { t } = useTranslation();
  return (
    <Abschnitt titel={t('berichte.ki.titel')} testId="bericht-ki">
      {/* Es zählt der Adapter beim Erstellen (§15.13), nicht der heutige Stand des KI-Dienstes. */}
      {b.ki_adapter === 'test' && <TestmodusText testId="ki-testmodus">{t('berichte.ki.testmodus')}</TestmodusText>}
      {b.ki_status === 'fehler' && (
        <Alert color="orange" variant="light" p="xs" role="note">
          {t('berichte.ki.fehlerText')}
        </Alert>
      )}
      {b.ki_status === 'aus' && <Text c="dimmed">{t('berichte.ki.ausText')}</Text>}
      {b.ki_status === 'ok' && b.ki_hinweise.length === 0 && <Text c="dimmed">{t('berichte.ki.keine')}</Text>}
      {b.ki_hinweise.length > 0 && (
        <>
          <List size="sm" spacing={4}>
            {b.ki_hinweise.map((h, i) => (
              <List.Item key={i} data-testid="ki-hinweis">
                {h.text}
              </List.Item>
            ))}
          </List>
          <Text size="xs" c="dimmed">
            {t('berichte.ki.pruefen')}
          </Text>
        </>
      )}
    </Abschnitt>
  );
}

function IstSollTeil({ inhalt }: { inhalt: BerichtInhalt }) {
  const { t, i18n } = useTranslation();
  const f = useFormat();
  const d = inhalt.ist_soll;
  if (!d) return null;
  const groesse = groesseAusBasis(inhalt.ist_basis);
  const m = d.monat;
  const g = d.gj_kumuliert;
  return (
    <Abschnitt titel={t('berichte.abschnitt.istSoll')} testId="bericht-ist-soll">
      <Kacheln spalten={2}>
        {m && (
          <Kennzahl
            testId="bericht-monat"
            titel={`${t('berichte.abschnitt.istSollMonat')} (${monatText(inhalt.monat, i18n.language)})`}
            wert={f.euro(m.ist)}
            balken={m.erreichung_pct}
            zusatz={t('berichte.sollVorjahr', { soll: f.euro(m.soll), erreichung: f.pct(m.erreichung_pct), vorjahr: f.euro(m.vorjahr_ist) })}
          />
        )}
        {g && (
          <Kennzahl
            testId="bericht-gj"
            titel={t('berichte.abschnitt.istSollGj')}
            wert={f.euro(g.ist)}
            balken={g.erreichung_pct}
            zusatz={t('berichte.sollVorjahr', { soll: f.euro(g.soll_bis_stichtag), erreichung: f.pct(g.erreichung_pct), vorjahr: f.euro(g.vorjahr_ist) })}
          />
        )}
      </Kacheln>
      <Teil titel={t('berichte.abschnitt.jeVerkaeuferGj')} zeilen={d.je_verkaeufer}>
        <Einheitentabelle zeilen={d.je_verkaeufer ?? []} groesse={groesse} />
      </Teil>
      <Teil titel={t('berichte.abschnitt.jeTeamGj')} zeilen={d.je_team}>
        <Einheitentabelle zeilen={d.je_team ?? []} groesse={groesse} />
      </Teil>
    </Abschnitt>
  );
}

/** [W-05] [R-02] Gespeicherter Bericht von vor §15.14: Margen sind da, die Anzahlen ohne Gegenstück fehlen. Ohne EK-Recht nie. */
function istAlteBerechnung(w: UmsatzWerte | undefined, mitEk: boolean): boolean {
  return mitEk && !!w && w.marge_rechnung_eur !== undefined && !hatGegenstueckAnzahl(w);
}

function UmsatzTabelle({ zeilen, kopf, istBasis, ekSichtbar }: { zeilen: readonly UmsatzZeile[]; kopf: string; istBasis: string; ekSichtbar: boolean }) {
  const mitEk = ekSichtbar && hatEk(zeilen[0]);
  const werte = useWerteSpalten<UmsatzZeile>(istBasis, mitEk, istAlteBerechnung(zeilen[0], mitEk));
  const spalten: Spalte<UmsatzZeile>[] = [{ schluessel: 'name', titel: kopf, wert: (z) => <UmsatzZeileName z={z} /> }, ...werte];
  return <AuswertungTabelle spalten={spalten} zeilen={zeilen} schluessel={(z, i) => `${z.art}|${i}`} zeilenTestId="bericht-umsatz-zeile" minBreite={mitEk ? 1200 : 720} />;
}

function UmsatzTeil({ inhalt, ekSichtbar }: { inhalt: BerichtInhalt; ekSichtbar: boolean }) {
  const { t, i18n } = useTranslation();
  const d = inhalt.umsatz_marge;
  type Gesamt = UmsatzWerte & { name: string };
  const gesamt: Gesamt[] = [
    ...(d?.gesamt_monat ? [{ ...d.gesamt_monat, name: monatText(inhalt.monat, i18n.language) }] : []),
    ...(d?.gesamt_gj ? [{ ...d.gesamt_gj, name: t('berichte.abschnitt.gj') }] : []),
  ];
  const mitEk = ekSichtbar && hatEk(gesamt[0]);
  const alleWerte: (UmsatzWerte | undefined)[] = [gesamt[0], d?.top_kunden?.[0], d?.top_konzerne?.[0], d?.je_verkaeufer?.[0]];
  const alt = alleWerte.some((w) => istAlteBerechnung(w, ekSichtbar && hatEk(w)));
  const werte = useWerteSpalten<Gesamt>(inhalt.ist_basis, mitEk, istAlteBerechnung(gesamt[0], mitEk));
  if (!d) return null;
  const tabelle = (zeilen: UmsatzZeile[] | undefined, kopf: string) => <UmsatzTabelle zeilen={zeilen ?? []} kopf={kopf} istBasis={inhalt.ist_basis} ekSichtbar={ekSichtbar} />;
  return (
    <Abschnitt titel={t('berichte.abschnitt.umsatz')} testId="bericht-umsatz">
      {alt && (
        <Alert color="orange" variant="light" p="xs" role="note" data-testid="hinweis-alte-berechnung">
          {t('auswertung.rechnungsmarge.altErklaerung')}
        </Alert>
      )}
      <Teil titel={t('berichte.abschnitt.umsatzGesamt')} zeilen={gesamt}>
        <AuswertungTabelle
          spalten={[{ schluessel: 'name', titel: t('berichte.abschnitt.zeitraum'), wert: (z) => z.name }, ...werte]}
          zeilen={gesamt}
          schluessel={(z) => z.name}
          zeilenTestId="bericht-umsatz-gesamt"
          minBreite={mitEk ? 1200 : 720}
        />
      </Teil>
      <Teil titel={t('berichte.abschnitt.topKunden')} zeilen={d.top_kunden}>
        {tabelle(d.top_kunden, t('auswertung.gruppe.kunde'))}
      </Teil>
      <Teil titel={t('berichte.abschnitt.topKonzerne')} zeilen={d.top_konzerne}>
        {tabelle(d.top_konzerne, t('auswertung.gruppe.konzern'))}
      </Teil>
      <Teil titel={t('berichte.abschnitt.umsatzVerkaeufer')} zeilen={d.je_verkaeufer}>
        {tabelle(d.je_verkaeufer, t('auswertung.gruppe.verkaeufer'))}
      </Teil>
    </Abschnitt>
  );
}

function PipelineTeil({ inhalt }: { inhalt: BerichtInhalt }) {
  const { t } = useTranslation();
  const fc = inhalt.forecast;
  const p = inhalt.pipeline;
  if (!fc && !p) return null;
  return (
    <Abschnitt titel={t('auswertung.reiter.pipeline')} testId="bericht-pipeline">
      <Teil titel={t('berichte.abschnitt.forecastMonate')} zeilen={fc?.naechste_monate}>
        <ForecastTabelle zeilen={fc?.naechste_monate ?? []} gruppe="monat" />
      </Teil>
      <Teil titel={t('berichte.abschnitt.forecastVerkaeufer')} zeilen={fc?.je_verkaeufer}>
        <ForecastTabelle zeilen={fc?.je_verkaeufer ?? []} gruppe="verkaeufer" testId="forecast-verkaeufer" />
      </Teil>
      <Teil titel={t('berichte.abschnitt.pipeline')} zeilen={p?.phasen}>
        <PhasenTabelle phasen={p?.phasen ?? []} summePipeline={p?.summe_pipeline} />
      </Teil>
      <Teil titel={t('berichte.abschnitt.ampel')} zeilen={p?.ampel}>
        <SimpleGrid cols={{ base: 1, md: 2 }} spacing="sm">
          {p?.ampel?.map((z) => <Ampelkarte key={z.benutzer.id} z={z} />)}
        </SimpleGrid>
      </Teil>
    </Abschnitt>
  );
}

const EMPFAENGER_STATUS: Readonly<Record<BerichtEmpfaenger['status'], { schluessel: string; farbe: string }>> = {
  versendet: { schluessel: 'berichte.empfaenger.versendet', farbe: 'green' },
  fehler: { schluessel: 'berichte.empfaenger.fehler', farbe: 'red' },
  ausgelassen: { schluessel: 'berichte.empfaenger.ausgelassen', farbe: 'gray' },
};

const RECHT_FEHLT = 'recht_fehlt:';

function Empfaenger({ b }: { b: Bericht }) {
  const { t, i18n } = useTranslation();
  const grund = (e: BerichtEmpfaenger): string => {
    if (!e.grund) return '';
    if (e.grund.startsWith(RECHT_FEHLT)) return t('berichte.empfaenger.rechtFehlt', { recht: e.grund.slice(RECHT_FEHLT.length) });
    return e.grund === 'keine_email' ? t('berichte.empfaenger.keineEmail') : e.grund;
  };
  const spalten: Spalte<BerichtEmpfaenger>[] = [
    { schluessel: 'name', titel: t('berichte.empfaenger.name'), wert: (e) => `${e.benutzer.name} (${e.benutzer.kuerzel})` },
    {
      schluessel: 'status',
      titel: t('berichte.empfaenger.status'),
      wert: (e) => (
        <Badge color={EMPFAENGER_STATUS[e.status].farbe} variant="light" style={{ textTransform: 'none' }}>
          {t(EMPFAENGER_STATUS[e.status].schluessel)}
        </Badge>
      ),
    },
    { schluessel: 'grund', titel: t('berichte.empfaenger.grund'), wert: grund },
    { schluessel: 'zeitpunkt', titel: t('berichte.empfaenger.zeitpunkt'), wert: (e) => zeitpunktAnzeigen(e.zeitpunkt, i18n.language) },
  ];
  return (
    <Abschnitt titel={t('berichte.empfaenger.titel')} testId="bericht-empfaenger">
      {b.empfaenger.length === 0 ? (
        <Text c="dimmed">{t('berichte.empfaenger.leer')}</Text>
      ) : (
        <AuswertungTabelle spalten={spalten} zeilen={b.empfaenger} schluessel={(e) => String(e.benutzer.id)} zeilenTestId="empfaenger-zeile" />
      )}
    </Abschnitt>
  );
}

function BerichtAnzeige({ b, neuLaden }: { b: Bericht; neuLaden: () => void }) {
  const { t, i18n } = useTranslation();
  const testmodus = useTestmodus();
  const [frage, setFrage] = useState(false);
  const [laeuft, setLaeuft] = useState<'versenden' | 'berechnen' | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [fertig, setFertig] = useState<Bericht | null>(null);
  const monat = monatText(b.monat, i18n.language);
  const inhalt = b.inhalt;
  const { verlust, lead_quellen: quellen } = inhalt;
  const neuBerechenbar = b.versendet_am === null && b.anzahl_versendet === 0;

  async function versenden() {
    setLaeuft('versenden');
    setFehler(null);
    try {
      setFertig(await berichtVersenden(b.id));
      setFrage(false);
      neuLaden();
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(null);
    }
  }

  async function neuBerechnen() {
    setLaeuft('berechnen');
    setFehler(null);
    try {
      await monatsberichtErstellen({ monat: b.monat, neu_berechnen: true, versenden: false });
      neuLaden();
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(null);
    }
  }

  return (
    <>
      <Seitenkopf
        titel={t('berichte.titelMonat', { monat })}
        aktionen={
          <>
            {neuBerechenbar && (
              <Button variant="default" leftSection={<IconRefresh size={16} />} loading={laeuft === 'berechnen'} onClick={() => void neuBerechnen()}>
                {t('berichte.erstellen.neuBerechnen')}
              </Button>
            )}
            <Button
              leftSection={<IconSend size={16} />}
              onClick={() => {
                setFehler(null);
                setFertig(null);
                setFrage(true);
              }}
            >
              {t('berichte.versenden.knopf')}
            </Button>
          </>
        }
      />
      {!frage && <Fehlerhinweis fehler={fehler} />}
      {fertig && (
        <Alert color={fertig.anzahl_fehler > 0 ? 'orange' : 'green'} variant="light" role="status" data-testid="versand-ergebnis">
          {t('berichte.versenden.fertig', { versendet: fertig.anzahl_versendet, ausgelassen: fertig.anzahl_ausgelassen, fehler: fertig.anzahl_fehler })}
        </Alert>
      )}
      <Stack gap={4} data-testid="bericht-kopf">
        <Group gap="xs" wrap="wrap">
          <Badge variant="light" style={{ textTransform: 'none' }} data-testid="ist-basis">
            {t('auswertung.istBasisLabel', { basis: t(IST_BASIS_SCHLUESSEL[b.ist_basis] ?? 'auswertung.istBasis.auftragseingang') })}
          </Badge>
          <Text size="sm">
            {t('berichte.zeitraum', { von: datumAnzeigen(b.zeitraum.von, i18n.language), bis: datumAnzeigen(b.zeitraum.bis, i18n.language) })}
          </Text>
        </Group>
        <Text size="sm">
          {b.erstellt_von
            ? t('berichte.erstelltText', { zeitpunkt: zeitpunktAnzeigen(b.erstellt_am, i18n.language), name: b.erstellt_von.name })
            : t('berichte.erstelltAutomatisch', { zeitpunkt: zeitpunktAnzeigen(b.erstellt_am, i18n.language) })}
        </Text>
        <Text size="sm">{b.versendet_am ? t('berichte.versendetText', { zeitpunkt: zeitpunktAnzeigen(b.versendet_am, i18n.language) }) : t('berichte.nichtVersendet')}</Text>
        <VersandZaehler b={b} />
        <Text size="xs" c="dimmed">
          {t('berichte.stand')}
        </Text>
      </Stack>
      <KiHinweise b={b} />
      <IstSollTeil inhalt={inhalt} />
      <UmsatzTeil inhalt={inhalt} ekSichtbar={b.ek_sichtbar} />
      <PipelineTeil inhalt={inhalt} />
      {quellen && (
        <Abschnitt titel={t('berichte.abschnitt.leads')} testId="bericht-leads">
          {quellen.length === 0 ? <Text c="dimmed">{t('auswertung.leer')}</Text> : <LeadQuellenTabelle zeilen={quellen} istBasis={inhalt.ist_basis} />}
        </Abschnitt>
      )}
      {verlust && (
        <Abschnitt titel={t('berichte.abschnitt.verlust')} testId="bericht-verlust">
          <VerlustTabellen summe={verlust.summe} jeGrund={verlust.je_grund ?? []} jeMitbewerber={verlust.je_mitbewerber ?? []} />
        </Abschnitt>
      )}
      <Empfaenger b={b} />
      <Rueckfrage
        offen={frage}
        titel={t('berichte.versenden.titel')}
        frage={t('berichte.versenden.frage', { monat })}
        hinweis={
          <>
            {t('berichte.versenden.hinweis')}
            {testmodus('mailversand') && ` ${t('berichte.versenden.testmodus')}`}
          </>
        }
        knopf={t('berichte.versenden.knopf')}
        farbe="blue"
        laeuft={laeuft === 'versenden'}
        fehler={fehler}
        abbrechen={() => {
          setFrage(false);
          setFehler(null);
        }}
        bestaetigen={() => void versenden()}
      />
    </>
  );
}

function BerichtLaden({ id }: { id: string }) {
  const { t } = useTranslation();
  const anfrage = useAnfrage(`bericht|${id}`, (signal) => berichtLaden(id, signal));
  const b = anfrage.daten;
  return (
    <>
      {!b && <Seitenkopf titel={t('ansichten.berichtDetail.titel')} />}
      <AuswertungFehler fehler={anfrage.fehler} />
      {anfrage.laden && !b && <Loader aria-label={t('allgemein.laden')} />}
      {b && !anfrage.fehler && <BerichtAnzeige b={b} neuLaden={anfrage.neuLaden} />}
    </>
  );
}

export function BerichtDetail() {
  const { t } = useTranslation();
  const { id = '' } = useParams();
  const fehlend = useFehlendesBerichtRecht();
  return (
    <Stack gap="md" data-ansicht="berichtDetail">
      <Anchor component={Link} to="/berichte" size="sm">
        <Group gap={4} component="span">
          <IconArrowLeft size={14} />
          {t('berichte.zurueck')}
        </Group>
      </Anchor>
      {fehlend ? (
        <>
          <Seitenkopf titel={t('ansichten.berichtDetail.titel')} />
          <OhneVolleSicht recht={fehlend} />
        </>
      ) : (
        <BerichtLaden key={id} id={id} />
      )}
    </Stack>
  );
}

// Projekt-Übersicht: Stammdaten [P-03] [P-04] [K-12] [K-21], Forecast [P-05] mit den drei getrennten Werten [P-06]
// und der Abschlusschance: Verkäufer und KI nebeneinander, „KI neu bewerten“ [P-19], Verlust [P-07], Energie und CO₂ [P-16]. Bearbeiten mit projekt.bearbeiten.
import { Alert, Anchor, Badge, Button, Card, Group, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { IconPencil, IconRefresh, IconSparkles } from '@tabler/icons-react';
import { useState, type FormEvent, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { kiBewerten, projektAendern } from '../../api/projekte';
import { ZusatzfelderAnzeige, ZusatzfelderEingabe } from '../../komponenten/Zusatzfelder';
import { useFelddefinitionen, useZusatzfelderFormular } from '../../werkzeuge/zusatzfelder';
import type { ProjektAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Zeile } from '../../komponenten/FreigabeTeile';
import { datumAnzeigen, zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { serverFeldFehler } from './ProjektAnlegen';
import { ProjektFormular, geaenderteDaten, projektPruefen, werteAusProjekt, type ProjektWerte } from './ProjektFormular';
import { Energie } from './Energie';
import { LEERER_VERLUST, VerlustFelder, verlustDaten, verlustPruefen, type VerlustWerte } from './VerlustFelder';
import { betragAnzeigen, monatAnzeigen, PHASE_VERLOREN, phaseIstOffen, zahlAnzeigen, zahlFuerEingabe } from './werkzeug';

function ZeileLink({ label, kind }: { label: string; kind: ReactNode }) {
  return (
    <Text size="sm" style={{ wordBreak: 'break-word' }}>
      <Text span c="dimmed">
        {label}:
      </Text>{' '}
      {kind}
    </Text>
  );
}

function Kennzahl({ label, wert, testId }: { label: string; wert: string; testId: string }) {
  const { t } = useTranslation();
  return (
    <Paper withBorder p="sm" radius="md" data-testid={testId}>
      <Text size="sm" c="dimmed">
        {label}
      </Text>
      <Text fw={700} size="lg">
        {wert || t('projekte.forecast.fehlt')}
      </Text>
    </Paper>
  );
}

/** [P-19] Abschlusschance: Schätzung des Verkäufers und KI-Schätzung nebeneinander; „KI neu bewerten“ ändert nur die KI-Werte. */
function Abschlusschance({ p, gespeichert }: { p: ProjektAusgabe; gespeichert: () => void }) {
  const { t, i18n } = useTranslation();
  const sprache = i18n.language;
  const { hatEinesDerRechte } = useAuth();
  const [laeuft, setLaeuft] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);

  async function neuBewerten() {
    setLaeuft(true);
    setFehler(null);
    try {
      await kiBewerten(p.id);
      gespeichert();
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(false);
    }
  }

  return (
    <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm" data-testid="forecast-chance">
      <Paper withBorder p="sm" radius="md" data-testid="forecast-verkauf">
        <Text size="sm" c="dimmed">
          {t('projekte.forecast.verkaufTitel')}
        </Text>
        <Text fw={700} size="lg">
          {p.wahrscheinlichkeit_pct !== null ? `${zahlAnzeigen(p.wahrscheinlichkeit_pct, sprache)} %` : t('projekte.forecast.verkaufKeine')}
        </Text>
        <Text size="xs" c="dimmed">
          {t('projekte.forecast.verkaufHinweis')}
        </Text>
      </Paper>
      <Paper withBorder p="sm" radius="md" bg="violet.0" style={{ borderColor: 'var(--mantine-color-violet-4)' }} data-testid="forecast-ki">
        <Stack gap={4}>
          <Group gap={6} wrap="nowrap">
            <IconSparkles size={16} color="var(--mantine-color-violet-7)" />
            <Text size="sm" fw={600}>
              {t('projekte.forecast.kiTitel')}
            </Text>
            <Badge size="xs" color="violet" variant="filled">
              {t('projekte.forecast.kiKennzeichen')}
            </Badge>
          </Group>
          {p.ki_wahrscheinlichkeit_pct !== null ? (
            <>
              <Text fw={700} size="lg">
                {zahlAnzeigen(p.ki_wahrscheinlichkeit_pct, sprache)} %
              </Text>
              {p.ki_begruendung && (
                <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
                  {p.ki_begruendung}
                </Text>
              )}
              {p.ki_bewertet_am && (
                <Text size="xs" c="dimmed">
                  {t('projekte.forecast.kiBewertetAm', { zeitpunkt: zeitpunktAnzeigen(p.ki_bewertet_am, sprache) })}
                </Text>
              )}
            </>
          ) : (
            <Text size="sm" c="dimmed">
              {t('projekte.forecast.kiKeine')}
            </Text>
          )}
          <Text size="xs" c="dimmed">
            {t('projekte.forecast.kiHinweis')}
          </Text>
          {hatEinesDerRechte(['projekt.bearbeiten']) && (
            <Button size="xs" variant="light" color="violet" leftSection={<IconRefresh size={14} />} loading={laeuft} onClick={() => void neuBewerten()} w="fit-content">
              {t('projekte.forecast.kiNeu')}
            </Button>
          )}
          <Fehlerhinweis fehler={fehler} />
        </Stack>
      </Paper>
    </SimpleGrid>
  );
}

/** [P-06] Gewichteter Umsatz und erwartete Marge getrennt; darunter die Abschlusschance [P-19]. */
export function Forecast({ p, gespeichert }: { p: ProjektAusgabe; gespeichert: () => void }) {
  const { t, i18n } = useTranslation();
  const sprache = i18n.language;
  return (
    <Stack gap="xs" data-testid="forecast">
      <Title order={2} size="h4">
        {t('projekte.forecast.titel')}
      </Title>
      <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="sm">
        <Kennzahl
          testId="forecast-gewichteter-umsatz"
          label={t('projekte.forecast.gewichteterUmsatz')}
          wert={betragAnzeigen(p.gewichteter_umsatz, sprache)}
        />
        <Kennzahl testId="forecast-erwartete-marge" label={t('projekte.forecast.erwarteteMarge')} wert={betragAnzeigen(p.erwartete_marge, sprache)} />
        <Kennzahl
          testId="forecast-erwartete-marge-gewichtet"
          label={t('projekte.forecast.erwarteteMargeGewichtet')}
          wert={betragAnzeigen(p.erwartete_marge_gewichtet, sprache)}
        />
      </SimpleGrid>
      <Abschlusschance p={p} gespeichert={gespeichert} />
    </Stack>
  );
}

function Anzeige({ p }: { p: ProjektAusgabe }) {
  const { t, i18n } = useTranslation();
  const sprache = i18n.language;
  const umsetzung = [datumAnzeigen(p.umsetzung_von, sprache), datumAnzeigen(p.umsetzung_bis, sprache)].filter(Boolean).join(' – ');
  return (
    <Stack gap={2} data-testid="projekt-stammdaten">
      <Zeile label={t('projekte.felder.vertriebsweg')} wert={p.vertriebsweg?.bezeichnung} />
      {p.rechnungsempfaenger && (
        <ZeileLink
          label={t('projekte.felder.rechnungsempfaenger')}
          kind={
            <Anchor component={Link} to={`/firmen/${p.rechnungsempfaenger.id}`}>
              {p.rechnungsempfaenger.name}
            </Anchor>
          }
        />
      )}
      <Zeile label={t('projekte.felder.leadQuelle')} wert={p.lead_quelle?.bezeichnung} />
      {p.tippgeber_firma && (
        <ZeileLink
          label={t('projekte.felder.tippgeberFirma')}
          kind={
            <Anchor component={Link} to={`/firmen/${p.tippgeber_firma.id}`}>
              {p.tippgeber_firma.name}
            </Anchor>
          }
        />
      )}
      {p.tippgeber_person && (
        <ZeileLink
          label={t('projekte.felder.tippgeberPerson')}
          kind={
            <Anchor component={Link} to={`/personen/${p.tippgeber_person.id}`}>
              {p.tippgeber_person.name}
            </Anchor>
          }
        />
      )}
      <Zeile label={t('projekte.felder.budgetpreis')} wert={betragAnzeigen(p.budgetpreis, sprache)} />
      <Zeile
        label={t('projekte.felder.wahrscheinlichkeit')}
        wert={p.wahrscheinlichkeit_pct !== null ? zahlAnzeigen(p.wahrscheinlichkeit_pct, sprache) : null}
      />
      <Zeile label={t('projekte.felder.marge')} wert={p.marge_pct !== null ? zahlAnzeigen(p.marge_pct, sprache) : null} />
      <Zeile label={t('projekte.felder.vergabemonat')} wert={monatAnzeigen(p.vergabemonat, sprache)} />
      <Zeile label={`${t('projekte.felder.umsetzungVon')} / ${t('projekte.felder.umsetzungBis')}`} wert={umsetzung} />
      <Zeile label={t('projekte.felder.fremdreferenz')} wert={p.fremdreferenz} />
      <Zeile label={t('projekte.felder.wiedervorlageNotiz')} wert={p.wiedervorlage_notiz} />
      {p.beschreibung && (
        <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
          {p.beschreibung}
        </Text>
      )}
      <Text size="xs" c="dimmed" mt="xs">
        {t('projekte.felder.erstellt', { name: p.erstellt_von?.name ?? '', zeitpunkt: zeitpunktAnzeigen(p.erstellt_am, sprache) })}
      </Text>
    </Stack>
  );
}

/** [P-07] Verlust nachträglich ergänzen (z. B. Vergabepreis, wenn bekannt): PATCH ohne Phase und ohne Bemerkung. */
function VerlustBearbeiten({ p, fertig, abbrechen }: { p: ProjektAusgabe; fertig: () => void; abbrechen: () => void }) {
  const { t } = useTranslation();
  const [werte, setWerte] = useState<VerlustWerte>(() => ({
    ...LEERER_VERLUST,
    grund: p.verlustgrund?.code ?? '',
    mitbewerber: p.mitbewerber,
    mitbewerberText: p.mitbewerber?.bezeichnung ?? '',
    vergabepreis: zahlFuerEingabe(p.vergabepreis),
  }));
  const [pflicht, setPflicht] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu = verlustPruefen(werte);
    setPflicht(neu);
    if (Object.keys(neu).length > 0) return;
    const { verlust_bemerkung: _ohne, ...daten } = verlustDaten(werte);
    void _ohne;
    // Ein offener Vorschlag bleibt bestehen, solange kein anderer Mitbewerber gewählt oder eingetippt wird.
    if (!daten.mitbewerber && !daten.mitbewerber_vorschlag && p.mitbewerber_vorschlag) {
      delete daten.mitbewerber;
      delete daten.mitbewerber_vorschlag;
    }
    setSendet(true);
    setFehler(null);
    try {
      await projektAendern(p.id, daten);
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <form onSubmit={(e) => void absenden(e)} noValidate data-testid="verlust-bearbeiten">
      <Stack gap="sm">
        <VerlustFelder werte={werte} setzen={(a) => setWerte((alt) => ({ ...alt, ...a }))} fehler={pflicht} mitBemerkung={false} />
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet}>
            {t('projekte.speichern')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

/** [P-07] Verlust: Grund, Mitbewerber (oder offener Vorschlag), Vergabepreis; nachträglich ergänzbar. */
function Verlust({ p, gespeichert }: { p: ProjektAusgabe; gespeichert: () => void }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [bearbeiten, setBearbeiten] = useState(false);
  const verloren = p.phase.code === PHASE_VERLOREN;
  if (!verloren && !p.verlustgrund && !p.mitbewerber && !p.mitbewerber_vorschlag && p.vergabepreis === null) return null;
  return (
    <Card withBorder padding="sm" radius="md" data-testid="projekt-verlust">
      <Stack gap={2}>
        <Group justify="space-between">
          <Text fw={600}>{t('projekte.verlust.titel')}</Text>
          {verloren && !bearbeiten && hatEinesDerRechte(['projekt.bearbeiten']) && (
            <Button size="xs" variant="light" leftSection={<IconPencil size={14} />} onClick={() => setBearbeiten(true)}>
              {t('projekte.verlust.bearbeiten')}
            </Button>
          )}
        </Group>
        {bearbeiten ? (
          <VerlustBearbeiten
            p={p}
            abbrechen={() => setBearbeiten(false)}
            fertig={() => {
              setBearbeiten(false);
              gespeichert();
            }}
          />
        ) : (
          <>
            <Zeile label={t('projekte.verlust.grund')} wert={p.verlustgrund?.bezeichnung} />
            <Zeile label={t('projekte.verlust.mitbewerber')} wert={p.mitbewerber?.bezeichnung} />
            {p.mitbewerber_vorschlag && (
              <Badge color="orange" variant="light" data-testid="mitbewerber-vorschlag" style={{ textTransform: 'none' }}>
                {t('projekte.verlust.mitbewerberVorgeschlagen', { name: p.mitbewerber_vorschlag.bezeichnung })}
              </Badge>
            )}
            <Zeile label={t('projekte.verlust.vergabepreis')} wert={betragAnzeigen(p.vergabepreis, i18n.language)} />
          </>
        )}
      </Stack>
    </Card>
  );
}

function Bearbeiten({ p, fertig, abbrechen }: { p: ProjektAusgabe; fertig: () => void; abbrechen: () => void }) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const [start] = useState<ProjektWerte>(() => werteAusProjekt(p));
  const [werte, setWerte] = useState<ProjektWerte>(start);
  const [pflicht, setPflicht] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  // [R-03] eigene Felder: nur geänderte Schlüssel
  const zusatz = useZusatzfelderFormular('projekt', p.zusatzfelder);

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu = projektPruefen(werte, phaseIstOffen(auswahl.listen, p.phase.code));
    setPflicht(neu);
    const zf = zusatz.fuerAenderung(p.zusatzfelder);
    if (Object.keys(neu).length > 0 || !zf.ok) return;
    const daten = { ...geaenderteDaten(start, werte), ...(zf.diff ? { zusatzfelder: zf.diff } : {}) };
    if (Object.keys(daten).length === 0) {
      fertig();
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      await projektAendern(p.id, daten);
      fertig();
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Paper withBorder p="sm" radius="md">
      <form onSubmit={(e) => void absenden(e)} noValidate data-testid="projekt-bearbeiten">
        <Stack gap="md">
          <ProjektFormular
            werte={werte}
            setzen={(a) => {
              setWerte((alt) => ({ ...alt, ...a }));
              setPflicht((alt) => Object.fromEntries(Object.entries(alt).filter(([k]) => !(k in a))));
            }}
            fehler={{ ...serverFeldFehler(fehler, t), ...pflicht }}
            mitPhase={false}
          />
          <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} />
          <Fehlerhinweis fehler={fehler} />
          <Group justify="flex-end">
            <Button variant="default" onClick={abbrechen}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button type="submit" loading={sendet}>
              {t('projekte.speichern')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}

export function Uebersicht({ p, gespeichert }: { p: ProjektAusgabe; gespeichert: () => void }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [bearbeiten, setBearbeiten] = useState(false);
  const [meldung, setMeldung] = useState(false);
  const { definitionen: felder, laden: felderLaden } = useFelddefinitionen('projekt');

  return (
    <Stack gap="md">
      <Forecast p={p} gespeichert={gespeichert} />
      <Verlust p={p} gespeichert={gespeichert} />
      <Energie p={p} gespeichert={gespeichert} />
      <Group justify="space-between">
        <Title order={2} size="h4">
          {t('projekte.stammdaten')}
        </Title>
        {!bearbeiten && hatEinesDerRechte(['projekt.bearbeiten']) && (
          <Button variant="light" leftSection={<IconPencil size={16} />} onClick={() => setBearbeiten(true)}>
            {t('projekte.bearbeiten')}
          </Button>
        )}
      </Group>
      {meldung && (
        <Alert color="green" variant="light" role="status" withCloseButton onClose={() => setMeldung(false)}>
          {t('projekte.gespeichert')}
        </Alert>
      )}
      {bearbeiten ? (
        <Bearbeiten
          p={p}
          abbrechen={() => setBearbeiten(false)}
          fertig={() => {
            setBearbeiten(false);
            setMeldung(true);
            gespeichert();
          }}
        />
      ) : (
        <>
          <Anzeige p={p} />
          <ZusatzfelderAnzeige definitionen={felder} laden={felderLaden} werte={p.zusatzfelder} inaktiv={p.zusatzfelder_inaktiv} fehlend={p.zusatzfelder_fehlend} />
        </>
      )}
    </Stack>
  );
}

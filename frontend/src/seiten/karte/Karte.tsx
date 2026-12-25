// [K-18] Tourenplanung: Karte mit Fähnchen je Kunde (aktiv, Besuch fällig, inaktiv) mit Legende,
// Firmen ohne Koordinaten (ergänzen per POST /karte/geokodieren), Firmen für eine Tour wählen,
// Routenvorschlag (POST /touren/vorschlag: Reihenfolge, Strecke, Linie), Tour speichern, laden, löschen.
// Am Handy: Karte oben, darunter Listen mit großen Schaltflächen.
import {
  Alert,
  Anchor,
  Badge,
  Box,
  Button,
  Card,
  Checkbox,
  Chip,
  Group,
  List,
  Loader,
  NativeSelect,
  Paper,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
} from '@mantine/core';
import { IconMapPin, IconRoute, IconTrash } from '@tabler/icons-react';
import type { LatLngTuple } from 'leaflet';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import {
  benutzerAuswahlLaden,
  geokodieren,
  karteEinstellungenLaden,
  karteFirmenLaden,
  tourenLaden,
  tourLoeschen,
  tourSpeichern,
  tourVorschlagen,
} from '../../api/prio2';
import type { Fahne, GeoPunkt, TourAusgabe, TourVorschlag } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { TestmodusHinweis } from '../../komponenten/Testmodus';
import { datumAnzeigen, lokalesDatum } from '../../werkzeuge/datum';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { FAHNEN_FARBE, KartenFlaeche } from './KartenFlaeche';

const FAHNEN: readonly Fahne[] = ['aktiv', 'faellig', 'inaktiv'];
const FAHNEN_SCHLUESSEL: Readonly<Record<Fahne, string>> = {
  aktiv: 'karte.fahne.aktiv',
  faellig: 'karte.fahne.faellig',
  inaktiv: 'karte.fahne.inaktiv',
};

function Punkt({ fahne }: { fahne: Fahne }) {
  return (
    <Box
      component="span"
      aria-hidden
      style={{ display: 'inline-block', width: 12, height: 12, borderRadius: '50%', background: FAHNEN_FARBE[fahne], flexShrink: 0 }}
    />
  );
}

/** Linie der Tour: Start, Stopps in Reihenfolge, bei Rückkehr wieder zum Start. */
export function tourLinie(v: TourVorschlag, start: GeoPunkt | null, rueckkehr: boolean): LatLngTuple[] {
  const stopps = [...v.stopps].sort((a, b) => a.reihenfolge - b.reihenfolge).map((s): LatLngTuple => [s.breite, s.laenge]);
  if (!start) return stopps;
  const s: LatLngTuple = [start.breite, start.laenge];
  return rueckkehr ? [s, ...stopps, s] : [s, ...stopps];
}

const zahl = (wert: number, sprache: string) => new Intl.NumberFormat(sprache, { maximumFractionDigits: 1 }).format(wert);

export function Karte() {
  const { t, i18n } = useTranslation();
  const { benutzer, hatEinesDerRechte } = useAuth();
  const darfBearbeiten = hatEinesDerRechte(['firma.bearbeiten']);
  const [fahnen, setFahnen] = useState<string[]>([...FAHNEN]);
  const [betreuer, setBetreuer] = useState('');
  const [auswahl, setAuswahl] = useState<number[]>([]);
  const [rueckkehr, setRueckkehr] = useState(true);
  const [start, setStart] = useState<GeoPunkt | null>(null);
  const [standortFehler, setStandortFehler] = useState(false);
  const [vorschlag, setVorschlag] = useState<{ v: TourVorschlag; start: GeoPunkt | null; rueckkehr: boolean } | null>(null);
  const [datum, setDatum] = useState(() => lokalesDatum(1));
  const [startAdresse, setStartAdresse] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [meldung, setMeldung] = useState<string | null>(null);
  const [laeuft, setLaeuft] = useState<'vorschlag' | 'speichern' | 'geo' | number | null>(null);

  const einstellungen = useAnfrage('karte-einstellungen', (signal) => karteEinstellungenLaden(signal));
  const personen = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));
  const betreuerId = betreuer === 'ich' ? benutzer?.id : betreuer ? Number(betreuer) : undefined;
  const karte = useAnfrage(`karte|${fahnen.join(',')}|${betreuerId ?? ''}`, (signal) =>
    karteFirmenLaden({ fahne: fahnen.length < FAHNEN.length ? fahnen : undefined, betreuer_id: betreuerId }, signal),
  );
  const touren = useAnfrage('touren', (signal) => tourenLaden({}, signal));
  const firmen = (karte.daten?.firmen ?? []).filter((f) => fahnen.includes(f.fahne));
  const ohne = karte.daten?.ohne_koordinaten ?? [];
  const namen = new Map<number, string>([...(karte.daten?.firmen ?? []), ...ohne].map((f) => [f.id, f.name]));

  function umschalten(id: number) {
    setAuswahl((alt) => (alt.includes(id) ? alt.filter((x) => x !== id) : [...alt, id]));
    setVorschlag(null);
    setMeldung(null);
  }

  function standortNutzen(an: boolean) {
    setStandortFehler(false);
    if (!an) {
      setStart(null);
      setVorschlag(null);
      return;
    }
    if (!('geolocation' in navigator)) {
      setStandortFehler(true);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setStart({ breite: pos.coords.latitude, laenge: pos.coords.longitude });
        setVorschlag(null);
      },
      () => setStandortFehler(true),
      { enableHighAccuracy: false, timeout: 10_000 },
    );
  }

  async function vorschlagen() {
    setLaeuft('vorschlag');
    setFehler(null);
    setMeldung(null);
    try {
      const v = await tourVorschlagen({ firma_ids: auswahl, start, rueckkehr });
      setVorschlag({ v, start, rueckkehr });
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(null);
    }
  }

  async function speichern() {
    if (!vorschlag) return;
    setLaeuft('speichern');
    setFehler(null);
    try {
      const reihenfolge = [...vorschlag.v.stopps].sort((a, b) => a.reihenfolge - b.reihenfolge).map((s) => s.firma.id);
      const ohneKoord = vorschlag.v.ohne_koordinaten.map((f) => f.id);
      const tour = await tourSpeichern({
        datum,
        firma_ids: [...reihenfolge, ...ohneKoord.filter((id) => !reihenfolge.includes(id))],
        start_adresse: startAdresse.trim() || null,
        start: vorschlag.start,
        rueckkehr: vorschlag.rueckkehr,
        optimieren: false,
      });
      setMeldung(t('karte.tourGespeichert', { datum: datumAnzeigen(tour.datum, i18n.language) }));
      touren.neuLaden();
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(null);
    }
  }

  function laden(tour: TourAusgabe) {
    const start = tour.route.start ?? null;
    const rueck = tour.route.rueckkehr ?? false;
    setAuswahl(tour.stopps.map((s) => s.id));
    setStart(start);
    setRueckkehr(rueck);
    setVorschlag({ v: tour.route, start, rueckkehr: rueck });
    setDatum(tour.datum);
    setStartAdresse(tour.start_adresse ?? '');
    setMeldung(null);
  }

  async function loeschen(tour: TourAusgabe) {
    setLaeuft(tour.id);
    setFehler(null);
    try {
      await tourLoeschen(tour.id);
      touren.neuLaden();
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(null);
    }
  }

  async function koordinatenErgaenzen() {
    setLaeuft('geo');
    setFehler(null);
    try {
      const e = await geokodieren(ohne.map((f) => f.id));
      setMeldung(t('karte.geokodiert', { count: e.ergaenzt, ergaenzt: e.ergaenzt, nichtGefunden: e.nicht_gefunden.length }));
      karte.neuLaden();
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(null);
    }
  }

  const linie = vorschlag ? tourLinie(vorschlag.v, vorschlag.start, vorschlag.rueckkehr) : null;
  const zaehler = karte.daten?.zaehler;

  return (
    <Stack gap="md" data-ansicht="karte">
      <Seitenkopf titel={t('ansichten.karte.titel')} />
      <Group gap="xs" wrap="wrap" data-testid="karte-legende" aria-label={t('karte.legende')}>
        <Chip.Group multiple value={fahnen} onChange={setFahnen}>
          {FAHNEN.map((f) => (
            <Chip key={f} value={f} variant="outline" data-testid={`legende-${f}`}>
              <Group gap={6} wrap="nowrap" component="span">
                <Punkt fahne={f} />
                {t(FAHNEN_SCHLUESSEL[f])}
                {zaehler ? ` (${zaehler[f]})` : ''}
              </Group>
            </Chip>
          ))}
        </Chip.Group>
        {einstellungen.daten && <TestmodusHinweis adapter={einstellungen.daten.geo_adapter} />}
      </Group>
      <NativeSelect
        label={t('firmen.filter.betreuer')}
        data={[
          { value: '', label: t('allgemein.alle') },
          { value: 'ich', label: t('firmen.nurMeine') },
          ...(personen.daten ?? []).filter((p) => p.id !== benutzer?.id).map((p) => ({ value: String(p.id), label: `${p.name} (${p.kuerzel})` })),
        ]}
        value={betreuer}
        onChange={(e) => setBetreuer(e.currentTarget.value)}
        maw={360}
      />
      <Fehlerhinweis fehler={karte.fehler ?? einstellungen.fehler} />
      <Paper withBorder radius="md" style={{ overflow: 'hidden' }} h={{ base: '55vh', sm: 520 }} data-testid="karte-flaeche">
        {einstellungen.daten ? (
          <KartenFlaeche kachelUrl={einstellungen.daten.kachel_url} firmen={firmen} ausgewaehlt={auswahl} umschalten={umschalten} linie={linie} />
        ) : (
          <Group justify="center" h="100%">
            <Loader aria-label={t('allgemein.laden')} />
          </Group>
        )}
      </Paper>

      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="md">
        <Paper withBorder p="sm" radius="md" data-testid="tour-planung">
          <Stack gap="sm">
            <Group gap="xs">
              <IconRoute size={20} />
              <Text fw={600}>{t('karte.tour.titel')}</Text>
            </Group>
            {auswahl.length === 0 ? (
              <Text size="sm" c="dimmed">
                {t('karte.tour.leer')}
              </Text>
            ) : (
              <Group gap={6} wrap="wrap" data-testid="tour-auswahl">
                {auswahl.map((id) => (
                  <Badge key={id} variant="light" onClick={() => umschalten(id)} style={{ cursor: 'pointer' }}>
                    {namen.get(id) ?? `#${id}`}
                  </Badge>
                ))}
              </Group>
            )}
            <Checkbox label={t('karte.tour.standort')} checked={start !== null} onChange={(e) => standortNutzen(e.currentTarget.checked)} />
            {standortFehler && (
              <Text size="sm" c="red.7">
                {t('karte.tour.standortFehler')}
              </Text>
            )}
            <Checkbox
              label={t('karte.tour.rueckkehr')}
              checked={rueckkehr}
              onChange={(e) => {
                setRueckkehr(e.currentTarget.checked);
                setVorschlag(null);
              }}
            />
            <Button onClick={() => void vorschlagen()} disabled={auswahl.length < 2} loading={laeuft === 'vorschlag'} leftSection={<IconRoute size={18} />}>
              {t('karte.tour.vorschlagen')}
            </Button>
            {vorschlag && (
              <Stack gap="xs" data-testid="tour-vorschlag">
                <Group gap="xs">
                  {vorschlag.v.gesamt_km !== null ? (
                    <Text size="sm" fw={600}>
                      {t('karte.tour.gesamt', { count: Math.round(vorschlag.v.dauer_minuten ?? 0), km: zahl(vorschlag.v.gesamt_km, i18n.language), minuten: Math.round(vorschlag.v.dauer_minuten ?? 0) })}
                    </Text>
                  ) : (
                    // [R-02] E4: Stopps nicht sichtbarer Firmen fehlen, die Summe würde sie verraten
                    <Text size="sm" c="dimmed" data-testid="tour-ohne-summe">
                      {t('karte.tour.ohneSumme')}
                    </Text>
                  )}
                  <TestmodusHinweis adapter={vorschlag.v.adapter} />
                </Group>
                <List type="ordered" size="sm" spacing={4}>
                  {[...vorschlag.v.stopps]
                    .sort((a, b) => a.reihenfolge - b.reihenfolge)
                    .map((s) => (
                      <List.Item key={s.firma.id} data-testid="tour-stopp">
                        <Anchor component={Link} to={`/firmen/${s.firma.id}`} size="sm">
                          {s.firma.name}
                        </Anchor>
                        {s.km_vom_vorherigen !== null && (
                          <Text span size="xs" c="dimmed">
                            {' '}
                            {t('karte.tour.abschnitt', { km: zahl(s.km_vom_vorherigen, i18n.language), minuten: Math.round(s.minuten_vom_vorherigen ?? 0) })}
                          </Text>
                        )}
                      </List.Item>
                    ))}
                </List>
                {vorschlag.v.rueckweg_km !== null && (
                  <Text size="xs" c="dimmed">
                    {t('karte.tour.rueckweg', { km: zahl(vorschlag.v.rueckweg_km, i18n.language) })}
                  </Text>
                )}
                {vorschlag.v.stopps_ausgeblendet && vorschlag.v.gesamt_km !== null && (
                  <Text size="xs" c="dimmed" data-testid="tour-ausgeblendet">
                    {t('karte.tour.ausgeblendet')}
                  </Text>
                )}
                {vorschlag.v.ohne_koordinaten.length > 0 && (
                  <Text size="xs" c="orange.8">
                    {t('karte.tour.ohneKoordinaten', { namen: vorschlag.v.ohne_koordinaten.map((f) => f.name).join(', ') })}
                  </Text>
                )}
                <SimpleGrid cols={{ base: 1, sm: 2 }}>
                  <TextInput type="date" label={t('karte.tour.datum')} value={datum} onChange={(e) => setDatum(e.currentTarget.value)} />
                  <TextInput label={t('karte.tour.startAdresse')} value={startAdresse} onChange={(e) => setStartAdresse(e.currentTarget.value)} />
                </SimpleGrid>
                <Button variant="light" onClick={() => void speichern()} loading={laeuft === 'speichern'} disabled={!datum}>
                  {t('karte.tour.speichern')}
                </Button>
              </Stack>
            )}
            {meldung && (
              <Alert color="green" variant="light" role="status">
                {meldung}
              </Alert>
            )}
            <Fehlerhinweis fehler={fehler} />
          </Stack>
        </Paper>

        <Stack gap="md">
          <Paper withBorder p="sm" radius="md" data-testid="touren-liste">
            <Stack gap="xs">
              <Text fw={600}>{t('karte.touren.titel')}</Text>
              {touren.daten && touren.daten.length === 0 && (
                <Text size="sm" c="dimmed">
                  {t('karte.touren.leer')}
                </Text>
              )}
              {(touren.daten ?? []).map((tour) => (
                <Card key={tour.id} withBorder padding="xs" radius="md" data-testid="tour">
                  <Group justify="space-between" wrap="nowrap" align="flex-start">
                    <Stack gap={0}>
                      <Text size="sm" fw={600}>
                        {datumAnzeigen(tour.datum, i18n.language)}
                        {tour.start_adresse ? ` · ${tour.start_adresse}` : ''}
                      </Text>
                      <Text size="xs" c="dimmed">
                        {tour.stopps.map((s) => s.name).join(' → ')}
                      </Text>
                    </Stack>
                    <Group gap={4} wrap="nowrap">
                      <Button size="compact-sm" variant="light" onClick={() => laden(tour)}>
                        {t('karte.touren.laden')}
                      </Button>
                      <Button
                        size="compact-sm"
                        variant="subtle"
                        color="red"
                        onClick={() => void loeschen(tour)}
                        loading={laeuft === tour.id}
                        aria-label={t('karte.touren.loeschen', { datum: datumAnzeigen(tour.datum, i18n.language) })}
                      >
                        <IconTrash size={16} />
                      </Button>
                    </Group>
                  </Group>
                </Card>
              ))}
            </Stack>
          </Paper>

          <Paper withBorder p="sm" radius="md" data-testid="ohne-koordinaten">
            <Stack gap="xs">
              <Group gap="xs">
                <IconMapPin size={18} />
                <Text fw={600}>{t('karte.ohne.titel', { anzahl: ohne.length })}</Text>
              </Group>
              {ohne.length === 0 ? (
                <Text size="sm" c="dimmed">
                  {t('karte.ohne.keine')}
                </Text>
              ) : (
                <>
                  <List size="sm" spacing={2}>
                    {ohne.map((f) => (
                      <List.Item key={f.id} icon={<Punkt fahne={f.fahne} />}>
                        <Anchor component={Link} to={`/firmen/${f.id}`} size="sm">
                          {f.name}
                        </Anchor>{' '}
                        <Text span size="xs" c="dimmed">
                          {[f.plz, f.ort].filter(Boolean).join(' ')}
                        </Text>
                      </List.Item>
                    ))}
                  </List>
                  {darfBearbeiten && (
                    <Button size="xs" variant="light" onClick={() => void koordinatenErgaenzen()} loading={laeuft === 'geo'} w="fit-content">
                      {t('karte.ohne.ergaenzen')}
                    </Button>
                  )}
                </>
              )}
            </Stack>
          </Paper>
        </Stack>
      </SimpleGrid>

      <Paper withBorder p="sm" radius="md" data-testid="karte-firmenliste">
        <Stack gap="xs">
          <Text fw={600}>{t('karte.liste.titel', { anzahl: firmen.length })}</Text>
          {karte.laden && !karte.daten && <Loader size="sm" aria-label={t('allgemein.laden')} />}
          {firmen.map((f) => (
            <Group key={f.id} justify="space-between" wrap="nowrap" data-testid="karte-firma" data-fahne={f.fahne}>
              <Group gap="xs" wrap="nowrap" style={{ minWidth: 0 }}>
                <Punkt fahne={f.fahne} />
                <Stack gap={0} style={{ minWidth: 0 }}>
                  <Anchor component={Link} to={`/firmen/${f.id}`} size="sm" fw={600} style={{ wordBreak: 'break-word' }}>
                    {f.name}
                  </Anchor>
                  <Text size="xs" c="dimmed">
                    {[f.plz, f.ort].filter(Boolean).join(' ')} · {t(FAHNEN_SCHLUESSEL[f.fahne])}
                  </Text>
                </Stack>
              </Group>
              <Checkbox
                aria-label={t('karte.fuerTour', { name: f.name })}
                checked={auswahl.includes(f.id)}
                onChange={() => umschalten(f.id)}
                size="md"
              />
            </Group>
          ))}
        </Stack>
      </Paper>
    </Stack>
  );
}

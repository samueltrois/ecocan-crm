// [B-02] [P-18] Lieferungen einer Bestellung: Teillieferungen mit eigener Projektzuordnung (sonst „wie die Bestellung“),
// optionaler Anteil am Bestellwert (VK, EK nur mit preise.ek_sehen), Garantie in Monaten mit Vorschlag aus den
// Einstellungen und angezeigtem Garantieende, „Das war die letzte Lieferung“, Löschen mit verständlichen Meldungen.
import { Alert, Anchor, Badge, Button, Card, Checkbox, Group, Modal, NativeSelect, SimpleGrid, Stack, Text, TextInput, Title } from '@mantine/core';
import { IconPencil, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState, type FormEvent, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useSearchParams } from 'react-router';
import { einstellungLaden, lieferungAendern, lieferungAnlegen, lieferungLoeschen } from '../../api/bestellungen';
import { firmaProjekteLaden } from '../../api/projekte';
import type { Bestellung, Lieferung, LieferungAenderung, LieferungNeu } from '../../api/typenBestellung';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { datumAnzeigen, lokalesDatum } from '../../werkzeuge/datum';
import { feldFehler } from '../../werkzeuge/fehler';
import { DATUM_MAX, datumImBereich, garantieBisVorschau } from '../../werkzeuge/geschaeftsjahr';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen, zahlFuerEingabe, zahlLesen } from '../projekt/werkzeug';

const GARANTIE_STANDARD = 'garantie_monate_standard';

/** [P-18] Garantie-Abzeichen: in Garantie, abgelaufen oder keine Garantie (0 Monate). */
export function GarantieBadge({ l }: { l: Pick<Lieferung, 'garantie_monate' | 'in_garantie'> }) {
  const { t } = useTranslation();
  if (l.garantie_monate === 0) {
    return (
      <Badge color="gray" variant="light">
        {t('lieferungen.garantie.keine')}
      </Badge>
    );
  }
  return (
    <Badge color={l.in_garantie ? 'green' : 'red'} variant="light" data-testid="garantie-status">
      {l.in_garantie ? t('lieferungen.garantie.inGarantie') : t('lieferungen.garantie.abgelaufen')}
    </Badge>
  );
}

interface Werte {
  lieferdatum: string;
  lieferschein_nr: string;
  umfang: string;
  projekt_id: string;
  vk: string;
  ek: string;
  garantie_monate: string;
  letzte_lieferung: boolean;
}

function werteAus(l: Lieferung | null, standard: number | null): Werte {
  return {
    lieferdatum: l?.lieferdatum ?? lokalesDatum(),
    lieferschein_nr: l?.lieferschein_nr ?? '',
    umfang: l?.umfang ?? '',
    projekt_id: l?.projekt_abweichend && l.projekt ? String(l.projekt.id) : '',
    vk: zahlFuerEingabe(l?.vk_netto),
    ek: zahlFuerEingabe(l?.ek_netto),
    garantie_monate: l ? String(l.garantie_monate) : standard !== null ? String(standard) : '',
    letzte_lieferung: false,
  };
}

function LieferungFormular({
  b,
  l,
  standard,
  fertig,
  abbrechen,
}: {
  b: Bestellung;
  l: Lieferung | null;
  standard: number | null;
  fertig: () => void;
  abbrechen: () => void;
}) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const [start] = useState<Werte>(() => werteAus(l, standard));
  const [werte, setWerte] = useState<Werte>(start);
  const [pruef, setPruef] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const projekte = useAnfrage(`firma-projekte|${b.kunde.id}`, (signal) => firmaProjekteLaden(b.kunde.id, signal));
  const server = feldFehler(fehler);
  const feld = (name: string) => (pruef[name] ? t(pruef[name] ?? '') : server[name]);
  const setzen = (a: Partial<Werte>) => {
    setWerte((alt) => ({ ...alt, ...a }));
    setPruef((alt) => Object.fromEntries(Object.entries(alt).filter(([k]) => !(k in a))));
  };
  const vkMoeglich = b.vk_netto !== null;
  const ekMoeglich = ekSehen && b.ek_netto !== null && b.ek_netto !== undefined;

  const projektOptionen = new Map<string, string>();
  for (const p of projekte.daten ?? []) {
    if (p.phase.code !== 'verloren' && p.projekt_id !== b.projekt?.id) projektOptionen.set(String(p.projekt_id), `${p.nummer} ${p.name}`);
  }
  if (l?.projekt_abweichend && l.projekt) projektOptionen.set(String(l.projekt.id), `${l.projekt.nummer} ${l.projekt.name}`);
  const wieBestellung = b.projekt
    ? t('lieferungen.formular.wieBestellung', { projekt: `${b.projekt.nummer} ${b.projekt.name}` })
    : t('lieferungen.formular.wieBestellungOhne');

  const monate = werte.garantie_monate.trim() === '' ? null : Number(werte.garantie_monate);
  const monateGueltig = monate === null || (Number.isInteger(monate) && monate >= 0);
  const vorschauMonate = monate ?? standard;
  const vorschau = vorschauMonate !== null && monateGueltig ? garantieBisVorschau(werte.lieferdatum, vorschauMonate) : null;

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu: Record<string, string> = {};
    if (!werte.lieferdatum) neu.lieferdatum = 'lieferungen.pflicht.datum';
    else if (!datumImBereich(werte.lieferdatum)) neu.lieferdatum = 'fehler.grenzen.lieferdatum';
    else if (werte.lieferdatum < b.bestelldatum) neu.lieferdatum = 'lieferungen.pflicht.vorBestellung';
    const vk = zahlLesen(werte.vk);
    const ek = zahlLesen(werte.ek);
    if (vk === undefined || (vk !== null && vk < 0)) neu.vk_netto = 'bestellungen.pflicht.betrag';
    if (ekMoeglich && (ek === undefined || (ek !== null && ek < 0))) neu.ek_netto = 'bestellungen.pflicht.betrag';
    if (!monateGueltig) neu.garantie_monate = 'lieferungen.pflicht.monate';
    if (monate === null && l) neu.garantie_monate = 'lieferungen.pflicht.monateLeer';
    setPruef(neu);
    if (Object.keys(neu).length > 0) return;
    const daten = {
      lieferdatum: werte.lieferdatum,
      lieferschein_nr: werte.lieferschein_nr.trim() || null,
      umfang: werte.umfang.trim() || null,
      projekt_id: werte.projekt_id ? Number(werte.projekt_id) : null,
      vk_netto: vkMoeglich ? (vk ?? null) : null,
      ek_netto: ek ?? null,
      garantie_monate: monate,
    };
    setSendet(true);
    setFehler(null);
    try {
      if (l) {
        const alt = werteAus(l, standard);
        const aenderung: LieferungAenderung = {};
        if (daten.lieferdatum !== alt.lieferdatum) aenderung.lieferdatum = daten.lieferdatum;
        if (werte.lieferschein_nr !== alt.lieferschein_nr) aenderung.lieferschein_nr = daten.lieferschein_nr;
        if (werte.umfang !== alt.umfang) aenderung.umfang = daten.umfang;
        if (werte.projekt_id !== alt.projekt_id) aenderung.projekt_id = daten.projekt_id;
        if (werte.vk !== alt.vk) aenderung.vk_netto = daten.vk_netto;
        if (ekMoeglich && werte.ek !== alt.ek) aenderung.ek_netto = daten.ek_netto;
        if (werte.garantie_monate !== alt.garantie_monate && monate !== null) aenderung.garantie_monate = monate;
        if (Object.keys(aenderung).length > 0) await lieferungAendern(l.id, aenderung);
      } else {
        const body: LieferungNeu = {
          lieferdatum: daten.lieferdatum,
          lieferschein_nr: daten.lieferschein_nr,
          umfang: daten.umfang,
          projekt_id: daten.projekt_id,
          vk_netto: daten.vk_netto,
          garantie_monate: daten.garantie_monate,
          letzte_lieferung: werte.letzte_lieferung,
        };
        // [R-02] EK-Anteil nur mit preise.ek_sehen, sonst kein Feld (403 ek_recht_noetig)
        if (ekMoeglich) body.ek_netto = daten.ek_netto;
        await lieferungAnlegen(b.id, body);
      }
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <form onSubmit={(e) => void absenden(e)} noValidate data-testid="lieferung-formular">
      <Stack gap="sm">
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput
            type="date"
            label={t('lieferungen.felder.lieferdatum')}
            value={werte.lieferdatum}
            min={b.bestelldatum}
            max={DATUM_MAX}
            onChange={(e) => setzen({ lieferdatum: e.currentTarget.value })}
            error={feld('lieferdatum')}
            withAsterisk
          />
          <TextInput
            label={t('lieferungen.felder.lieferschein')}
            value={werte.lieferschein_nr}
            onChange={(e) => setzen({ lieferschein_nr: e.currentTarget.value })}
            error={feld('lieferschein_nr')}
          />
        </SimpleGrid>
        <TextInput
          label={t('lieferungen.felder.umfang')}
          description={t('lieferungen.formular.umfangHinweis')}
          value={werte.umfang}
          onChange={(e) => setzen({ umfang: e.currentTarget.value })}
          error={feld('umfang')}
        />
        <NativeSelect
          label={t('lieferungen.felder.projekt')}
          description={t('lieferungen.formular.projektHinweis')}
          value={werte.projekt_id}
          onChange={(e) => setzen({ projekt_id: e.currentTarget.value })}
          data={[{ value: '', label: wieBestellung }, ...[...projektOptionen].map(([value, label]) => ({ value, label }))]}
          error={feld('projekt_id')}
        />
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput
            label={t('lieferungen.felder.anteilVk')}
            description={vkMoeglich ? t('lieferungen.formular.anteilHinweis') : t('lieferungen.formular.anteilOhneWert')}
            inputMode="decimal"
            value={werte.vk}
            onChange={(e) => setzen({ vk: e.currentTarget.value })}
            error={feld('vk_netto')}
            disabled={!vkMoeglich}
          />
          {ekSehen && (
            <TextInput
              label={t('lieferungen.felder.anteilEk')}
              description={ekMoeglich ? t('lieferungen.formular.anteilHinweis') : t('lieferungen.formular.anteilOhneWert')}
              inputMode="decimal"
              value={werte.ek}
              onChange={(e) => setzen({ ek: e.currentTarget.value })}
              error={feld('ek_netto')}
              disabled={!ekMoeglich}
            />
          )}
        </SimpleGrid>
        <TextInput
          label={t('lieferungen.felder.garantieMonate')}
          description={standard !== null ? t('lieferungen.formular.garantieVorschlag', { count: standard, monate: standard }) : t('lieferungen.formular.garantieOhneStandard')}
          inputMode="numeric"
          value={werte.garantie_monate}
          onChange={(e) => setzen({ garantie_monate: e.currentTarget.value })}
          error={feld('garantie_monate')}
        />
        <Text size="sm" data-testid="garantie-vorschau">
          {vorschauMonate === 0
            ? t('lieferungen.garantie.keineGarantie')
            : vorschau
              ? t('lieferungen.garantie.bisVorschau', { datum: datumAnzeigen(vorschau, i18n.language) })
              : t('lieferungen.garantie.bisUnbekannt')}
        </Text>
        {!l && (
          <Checkbox
            label={t('lieferungen.formular.letzte')}
            description={t('lieferungen.formular.letzteHinweis')}
            checked={werte.letzte_lieferung}
            onChange={(e) => setzen({ letzte_lieferung: e.currentTarget.checked })}
          />
        )}
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet}>
            {l ? t('lieferungen.speichern') : t('lieferungen.anlegen')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

function LoeschDialog({ l, schliessen, fertig }: { l: Lieferung; schliessen: () => void; fertig: () => void }) {
  const { t, i18n } = useTranslation();
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  async function loeschen() {
    setSendet(true);
    setFehler(null);
    try {
      await lieferungLoeschen(l.id);
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }
  return (
    <Modal opened onClose={schliessen} title={t('lieferungen.loeschen.titel')} centered>
      <Stack gap="sm" data-testid="lieferung-loeschen">
        <Text size="sm">
          {t('lieferungen.loeschen.frage', { datum: datumAnzeigen(l.lieferdatum, i18n.language), lieferschein: l.lieferschein_nr ?? '–' })}
        </Text>
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={schliessen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button color="red" loading={sendet} onClick={() => void loeschen()}>
            {t('lieferungen.loeschen.bestaetigen')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

/** Eine Lieferung als Karte (auch im Projekt-Detail, dort mit Bestellnummer). */
export function LieferungKarte({ l, mitBestellung = false, hervorheben = false, aktionen }: { l: Lieferung; mitBestellung?: boolean; hervorheben?: boolean; aktionen?: ReactNode }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const s = i18n.language;
  return (
    <Card
      withBorder
      padding="sm"
      radius="md"
      data-testid="lieferung"
      data-hervorgehoben={hervorheben ? 'true' : undefined}
      id={`lieferung-${l.id}`}
      style={hervorheben ? { borderLeftWidth: 4, borderLeftColor: 'var(--mantine-color-blue-6)' } : undefined}
    >
      <Stack gap={4}>
        <Group justify="space-between" wrap="wrap" gap="xs">
          <Text fw={600}>
            {datumAnzeigen(l.lieferdatum, s)}
            {l.lieferschein_nr ? ` · ${t('lieferungen.lieferscheinKurz', { nummer: l.lieferschein_nr })}` : ''}
          </Text>
          <GarantieBadge l={l} />
        </Group>
        {mitBestellung && (
          <Anchor component={Link} to={`/bestellungen/${l.bestellung.id}?lieferung=${l.id}`} size="sm">
            {t('lieferungen.ausBestellung', { nummer: l.bestellung.nummer, lieferant: l.bestellung.lieferant.name })}
          </Anchor>
        )}
        {l.umfang && (
          <Text size="sm" style={{ wordBreak: 'break-word' }}>
            {l.umfang}
          </Text>
        )}
        <Group gap="xs" wrap="wrap" data-testid="karte-etiketten">
          <Text size="sm" c="dimmed">
            {l.projekt ? `${l.projekt.nummer} ${l.projekt.name}` : t('bestellungen.ohneProjekt')}
          </Text>
          {l.projekt_abweichend && (
            <Badge variant="outline" color="blue" style={{ textTransform: 'none' }}>
              {t('lieferungen.eigenesProjekt')}
            </Badge>
          )}
        </Group>
        <Text size="sm" data-testid="lieferung-anteil">
          {l.vk_netto === null
            ? t('lieferungen.nichtAufgeteilt')
            : t('lieferungen.anteil', { betrag: betragAnzeigen(l.vk_netto, s) }) +
              (ekSehen && l.ek_netto !== undefined && l.ek_netto !== null ? ` · ${t('lieferungen.anteilEk', { betrag: betragAnzeigen(l.ek_netto, s) })}` : '')}
        </Text>
        <Text size="sm" data-testid="garantie-bis">
          {l.garantie_monate === 0
            ? t('lieferungen.garantie.keineGarantie')
            : t('lieferungen.garantie.bis', { count: l.garantie_monate, monate: l.garantie_monate, datum: datumAnzeigen(l.garantie_bis, s) })}
        </Text>
        {l.reklamationen > 0 && (
          <Text size="sm" c="orange.8">
            {t('lieferungen.reklamationen', { anzahl: l.reklamationen })}
          </Text>
        )}
        {aktionen}
      </Stack>
    </Card>
  );
}

export function Lieferungen({ bestellung: b, geaendert }: { bestellung: Bestellung; geaendert: () => void }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const darf = hatEinesDerRechte(['bestellung.bearbeiten']);
  const [suchParameter] = useSearchParams();
  const hervorgehoben = Number(suchParameter.get('lieferung') ?? 0);
  const [dialog, setDialog] = useState<{ l: Lieferung | null } | null>(null);
  const [loeschen, setLoeschen] = useState<Lieferung | null>(null);
  const standard = useAnfrage(darf ? 'einstellung|garantie_monate_standard' : null, (signal) => einstellungLaden(GARANTIE_STANDARD, signal));
  const standardWert = typeof standard.daten?.wert === 'number' ? standard.daten.wert : null;
  const storniert = b.status === 'storniert';

  return (
    <Stack gap="xs" data-testid="lieferungen">
      <Group justify="space-between" wrap="wrap" gap="xs">
        <Title order={2} size="h5">
          {t('lieferungen.titel', { anzahl: b.lieferungen.length })}
        </Title>
        {darf && !storniert && (
          <Button size="sm" variant="light" leftSection={<IconPlus size={16} />} onClick={() => setDialog({ l: null })}>
            {t('lieferungen.anlegen')}
          </Button>
        )}
      </Group>
      {storniert && (
        <Text size="sm" c="dimmed">
          {t('lieferungen.storniert')}
        </Text>
      )}
      {b.status === 'geliefert' && darf && (
        <Alert color="green" variant="light" role="note">
          {t('lieferungen.vollstaendig')}
        </Alert>
      )}
      {b.lieferungen.length === 0 && !storniert && (
        <Text size="sm" c="dimmed">
          {t('lieferungen.leer')}
        </Text>
      )}
      {b.lieferungen.map((l) => (
        <LieferungKarte
          key={l.id}
          l={l}
          hervorheben={l.id === hervorgehoben}
          aktionen={
            darf && (
              <Group gap="xs" wrap="wrap">
                <Button size="xs" variant="default" leftSection={<IconPencil size={14} />} onClick={() => setDialog({ l })} aria-label={t('lieferungen.bearbeitenFuer', { datum: datumAnzeigen(l.lieferdatum, i18n.language) })}>
                  {t('allgemein.bearbeiten')}
                </Button>
                <Button size="xs" variant="subtle" color="red" leftSection={<IconTrash size={14} />} onClick={() => setLoeschen(l)} aria-label={t('lieferungen.loeschenFuer', { datum: datumAnzeigen(l.lieferdatum, i18n.language) })}>
                  {t('lieferungen.loeschen.knopf')}
                </Button>
              </Group>
            )
          }
        />
      ))}
      <Modal opened={dialog !== null} onClose={() => setDialog(null)} title={dialog?.l ? t('lieferungen.bearbeitenTitel') : t('lieferungen.anlegen')} size="lg" centered>
        {dialog && (
          <LieferungFormular
            key={dialog.l?.id ?? 'neu'}
            b={b}
            l={dialog.l}
            standard={standardWert}
            abbrechen={() => setDialog(null)}
            fertig={() => {
              setDialog(null);
              geaendert();
            }}
          />
        )}
      </Modal>
      {loeschen && (
        <LoeschDialog
          l={loeschen}
          schliessen={() => setLoeschen(null)}
          fertig={() => {
            setLoeschen(null);
            geaendert();
          }}
        />
      )}
    </Stack>
  );
}

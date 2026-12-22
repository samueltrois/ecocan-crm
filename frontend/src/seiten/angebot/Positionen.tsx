// [A-02] Positionen eines Angebots: Faktor je Position mit Herkunft (Position / Projekt / Standard / VK direkt),
// „Kein Faktor hinterlegt“ aus 422 preis_fehlt, „Faktoren neu anwenden“. [A-04] ähnliche frühere Positionen.
// [A-04] Artikel aus dem Stamm wählen (verknüpft artikel_id). [A-03] Hinweis: Änderungen heben eine Freigabe auf. [T-01] PC Tabelle, Handy Karten.
// [R-02] Ohne preise.ek_sehen weder EK noch Faktor, Herkunft oder Marge – auch nicht, wenn die API sie liefert.
import { Alert, Anchor, Badge, Button, Card, Checkbox, Group, NativeSelect, SimpleGrid, Stack, Table, Text, TextInput, Textarea } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconArrowDown, IconArrowUp, IconCalculator, IconDeviceFloppy, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { faktorenAnwenden, positionenSetzen } from '../../api/angebote';
import type { Angebot, PositionEingabe, Produktgruppe } from '../../api/typenAngebot';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { fehlerCode, fehlerDetails, PREIS_FEHLT_GRUND } from '../../werkzeuge/fehler';
import { betragAnzeigen, zahlAnzeigen } from '../projekt/werkzeug';
import { AehnlichePositionen } from './AehnlichePositionen';
import { ArtikelFeld } from './ArtikelWahl';
import {
  aehnlicheUebernehmen,
  artikelLoesen,
  artikelUebernehmen,
  faktorEingeben,
  herkunftSchluessel,
  inhalt,
  istPruefung,
  neueReihe,
  positionFuerPut,
  reiheAusPosition,
  vkEingeben,
  type Pruefung,
  type Reihe,
} from './positionsZeilen';

interface Props {
  angebot: Angebot;
  ekSehen: boolean;
  darf: boolean;
  produktgruppen: Produktgruppe[];
  gespeichert: (a: Angebot) => void;
  geaendertMelden: (geaendert: boolean) => void;
}

type Felder = Record<
  'text' | 'gruppe' | 'menge' | 'einheit' | 'ek' | 'faktor' | 'vk' | 'rabatt' | 'optional' | 'gesamt' | 'marge' | 'aktionen',
  ReactNode
>;

const STATUS_MIT_FREIGABE = ['freigabe_noetig', 'freigegeben'];

export function Positionen({ angebot, ekSehen, darf, produktgruppen, gespeichert, geaendertMelden }: Props) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [anfang] = useState(() => angebot.positionen.map((p) => reiheAusPosition(p, ekSehen)));
  const [reihen, setReihen] = useState<Reihe[]>(anfang);
  const [pruefungen, setPruefungen] = useState<Record<number, Pruefung>>({});
  const [aktiv, setAktiv] = useState<number | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState<'speichern' | 'faktoren' | null>(null);
  const verwaltet = hatEinesDerRechte(['einstellungen.verwalten']);

  const geaendert = reihen.length !== anfang.length || reihen.some((r, i) => inhalt(r) !== inhalt(anfang[i] ?? neueReihe()));
  const unveraendert = (r: Reihe) => {
    const alt = anfang.find((x) => x.schluessel === r.schluessel);
    return alt !== undefined && inhalt(alt) === inhalt(r);
  };

  function setzen(neu: Reihe[]) {
    setReihen(neu);
    const istGeaendert = neu.length !== anfang.length || neu.some((r, i) => inhalt(r) !== inhalt(anfang[i] ?? neueReihe()));
    geaendertMelden(istGeaendert);
  }

  function aendern(schluessel: number, f: (r: Reihe) => Reihe) {
    setzen(reihen.map((r) => (r.schluessel === schluessel ? f(r) : r)));
    setPruefungen((alt) => Object.fromEntries(Object.entries(alt).filter(([k]) => k !== String(schluessel))));
  }

  function verschieben(index: number, richtung: -1 | 1) {
    const ziel = index + richtung;
    if (ziel < 0 || ziel >= reihen.length) return;
    const neu = [...reihen];
    const [r] = neu.splice(index, 1);
    if (r) neu.splice(ziel, 0, r);
    setzen(neu);
  }

  async function speichern() {
    const liste: PositionEingabe[] = [];
    const neuePruefungen: Record<number, Pruefung> = {};
    for (const r of reihen) {
      const ergebnis = positionFuerPut(r, ekSehen);
      if (istPruefung(ergebnis)) neuePruefungen[r.schluessel] = ergebnis;
      else liste.push(ergebnis);
    }
    setPruefungen(neuePruefungen);
    if (Object.keys(neuePruefungen).length > 0) return;
    setSendet('speichern');
    setFehler(null);
    try {
      const a = await positionenSetzen(angebot.id, liste);
      geaendertMelden(false);
      gespeichert(a);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(null);
    }
  }

  async function anwenden() {
    setSendet('faktoren');
    setFehler(null);
    try {
      const a = await faktorenAnwenden(angebot.id);
      gespeichert(a);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(null);
    }
  }

  // [A-02] 422 preis_fehlt: Position (pos_nr = Reihenfolge der gesendeten Liste) und Grund
  const preisFehlt = fehlerCode(fehler) === 'preis_fehlt' ? fehlerDetails(fehler) : null;
  const preisFehltIndex = preisFehlt && typeof preisFehlt.pos_nr === 'number' ? preisFehlt.pos_nr - 1 : -1;
  const preisFehltGrund = typeof preisFehlt?.grund === 'string' ? preisFehlt.grund : null;

  const gruppenOptionen = (r: Reihe) => {
    const liste = produktgruppen.filter((g) => g.aktiv || g.code === r.produktgruppe).map((g) => ({ value: g.code, label: g.name }));
    if (r.produktgruppe && !liste.some((o) => o.value === r.produktgruppe)) {
      liste.push({ value: r.produktgruppe, label: r.produktgruppeName ?? r.original?.produktgruppe?.name ?? r.produktgruppe });
    }
    return [{ value: '', label: t('angebote.pos.ohneGruppe') }, ...liste];
  };

  function felder(r: Reihe, index: number): Felder {
    const pos = index + 1;
    const name = (feld: string) => t('angebote.pos.feldVon', { feld, pos });
    const pruef = pruefungen[r.schluessel];
    const fehlerVon = (feld: Pruefung['feld']) => (pruef?.feld === feld ? t(pruef.schluessel) : undefined);
    const o = r.original;
    const gleich = unveraendert(r);
    const label = (s: string) => (istHandy ? s : undefined);

    if (!darf) {
      return {
        text: (
          <Stack gap={0}>
            <Text size="sm" style={{ wordBreak: 'break-word', whiteSpace: 'pre-wrap' }}>
              {r.text}
            </Text>
            {(o?.produktgruppe || o?.artikel) && (
              <Text size="xs" c="dimmed">
                {[o.artikel?.artikelnummer, o.produktgruppe?.name].filter(Boolean).join(' · ')}
              </Text>
            )}
          </Stack>
        ),
        gruppe: null,
        menge: zahlAnzeigen(o?.menge, i18n.language, 3),
        einheit: o?.einheit,
        ek: ekSehen ? betragAnzeigen(o?.ek_einzel, i18n.language) : null,
        faktor: ekSehen ? <Herkunft r={r} gleich /> : null,
        vk: betragAnzeigen(o?.vk_einzel, i18n.language),
        rabatt: o?.rabatt_pct ? `${zahlAnzeigen(o.rabatt_pct, i18n.language)} %` : '',
        optional: o?.ist_optional ? t('angebote.pos.optionalKurz') : '',
        gesamt: betragAnzeigen(o?.vk_gesamt, i18n.language),
        marge: ekSehen && typeof o?.marge_pct === 'number' ? `${zahlAnzeigen(o.marge_pct, i18n.language, 1)} %` : null,
        aktionen: null,
      };
    }

    return {
      text: (
        <Stack gap={4}>
          <Textarea
            label={label(t('angebote.pos.text'))}
            aria-label={name(t('angebote.pos.text'))}
            autosize
            minRows={1}
            value={r.text}
            onFocus={() => setAktiv(r.schluessel)}
            onChange={(e) => {
              const wert = e.currentTarget.value;
              aendern(r.schluessel, (x) => ({ ...x, text: wert }));
            }}
            error={fehlerVon('text')}
          />
          <ArtikelFeld
            pos={pos}
            anzeige={r.artikelAnzeige}
            ekSehen={ekSehen}
            waehlen={(art) => aendern(r.schluessel, (x) => artikelUebernehmen(x, art, ekSehen))}
            loesen={() => aendern(r.schluessel, artikelLoesen)}
          />
          {aktiv === r.schluessel && r.text !== (o?.text ?? '') && (
            <AehnlichePositionen
              text={r.text}
              angebotId={angebot.id}
              ekSehen={ekSehen}
              uebernehmen={(a) => aendern(r.schluessel, (x) => aehnlicheUebernehmen(x, a, ekSehen))}
            />
          )}
        </Stack>
      ),
      gruppe: (
        <NativeSelect
          label={label(t('angebote.pos.produktgruppe'))}
          aria-label={name(t('angebote.pos.produktgruppe'))}
          data={gruppenOptionen(r)}
          value={r.produktgruppe}
          onChange={(e) => {
            const wert = e.currentTarget.value;
            aendern(r.schluessel, (x) => ({ ...x, produktgruppe: wert }));
          }}
          size="xs"
        />
      ),
      menge: (
        <TextInput
          label={label(t('angebote.pos.menge'))}
          aria-label={name(t('angebote.pos.menge'))}
          inputMode="decimal"
          value={r.menge}
          onChange={(e) => {
            const wert = e.currentTarget.value;
            aendern(r.schluessel, (x) => ({ ...x, menge: wert }));
          }}
          error={fehlerVon('menge')}
          miw={70}
        />
      ),
      einheit: (
        <TextInput
          label={label(t('angebote.pos.einheit'))}
          aria-label={name(t('angebote.pos.einheit'))}
          value={r.einheit}
          onChange={(e) => {
            const wert = e.currentTarget.value;
            aendern(r.schluessel, (x) => ({ ...x, einheit: wert }));
          }}
          miw={60}
        />
      ),
      ek: ekSehen ? (
        <TextInput
          label={label(t('angebote.pos.ek'))}
          aria-label={name(t('angebote.pos.ek'))}
          inputMode="decimal"
          value={r.ek}
          onChange={(e) => {
            const wert = e.currentTarget.value;
            aendern(r.schluessel, (x) => ({ ...x, ek: wert }));
          }}
          error={fehlerVon('ek')}
          miw={90}
        />
      ) : null,
      faktor: ekSehen ? (
        <Stack gap={2}>
          <TextInput
            label={label(t('angebote.pos.faktor'))}
            aria-label={name(t('angebote.pos.faktor'))}
            inputMode="decimal"
            placeholder={
              r.preisart === 'auto' ? (gleich && typeof o?.faktor === 'number' ? zahlAnzeigen(o.faktor, i18n.language, 3) : t('angebote.pos.automatisch')) : undefined
            }
            value={r.faktor}
            onChange={(e) => {
              const wert = e.currentTarget.value;
              aendern(r.schluessel, (x) => faktorEingeben(x, wert));
            }}
            error={fehlerVon('faktor')}
            miw={80}
          />
          <Herkunft r={r} gleich={gleich} />
        </Stack>
      ) : null,
      vk: (
        <TextInput
          label={label(t('angebote.pos.vk'))}
          aria-label={name(t('angebote.pos.vk'))}
          inputMode="decimal"
          placeholder={
            ekSehen && r.preisart !== 'vk_direkt'
              ? gleich && o
                ? zahlAnzeigen(o.vk_einzel, i18n.language, 4)
                : t('angebote.pos.wirdBerechnet')
              : undefined
          }
          value={r.vk}
          onChange={(e) => {
            const wert = e.currentTarget.value;
            aendern(r.schluessel, (x) => vkEingeben(x, wert, ekSehen));
          }}
          error={fehlerVon('vk')}
          miw={90}
        />
      ),
      rabatt: (
        <TextInput
          label={label(t('angebote.pos.rabatt'))}
          aria-label={name(t('angebote.pos.rabatt'))}
          inputMode="decimal"
          placeholder="0"
          value={r.rabatt}
          onChange={(e) => {
            const wert = e.currentTarget.value;
            aendern(r.schluessel, (x) => ({ ...x, rabatt: wert }));
          }}
          error={fehlerVon('rabatt')}
          miw={60}
        />
      ),
      optional: (
        <Checkbox
          label={istHandy ? t('angebote.pos.optional') : undefined}
          aria-label={name(t('angebote.pos.optional'))}
          checked={r.optional}
          onChange={(e) => {
            const wert = e.currentTarget.checked;
            aendern(r.schluessel, (x) => ({ ...x, optional: wert }));
          }}
        />
      ),
      // Gesamt und Marge nur aus der gespeicherten Position (kein Nachrechnen im Browser)
      gesamt: gleich && o ? betragAnzeigen(o.vk_gesamt, i18n.language) : <Text size="xs" c="dimmed">{t('angebote.pos.nachSpeichern')}</Text>,
      marge: ekSehen ? (gleich && typeof o?.marge_pct === 'number' ? `${zahlAnzeigen(o.marge_pct, i18n.language, 1)} %` : '') : null,
      aktionen: (
        <Group gap={2} wrap="nowrap">
          <Button size="compact-xs" variant="subtle" aria-label={t('angebote.pos.nachOben', { pos })} onClick={() => verschieben(index, -1)} disabled={index === 0}>
            <IconArrowUp size={14} />
          </Button>
          <Button size="compact-xs" variant="subtle" aria-label={t('angebote.pos.nachUnten', { pos })} onClick={() => verschieben(index, 1)} disabled={index === reihen.length - 1}>
            <IconArrowDown size={14} />
          </Button>
          <Button size="compact-xs" variant="subtle" color="red" aria-label={t('angebote.pos.entfernen', { pos })} onClick={() => setzen(reihen.filter((x) => x.schluessel !== r.schluessel))}>
            <IconTrash size={14} />
          </Button>
        </Group>
      ),
    };
  }

  function keinFaktorHinweis(index: number) {
    if (index !== preisFehltIndex) return null;
    return (
      <Alert color="orange" variant="light" role="alert" data-testid="kein-faktor" p="xs">
        <Text size="sm">
          {preisFehltGrund === 'faktor_fehlt'
            ? t('angebote.pos.keinFaktor')
            : t((preisFehltGrund && PREIS_FEHLT_GRUND[preisFehltGrund]) || 'fehler.preisFehltGrund.unbekannt')}
        </Text>
        {verwaltet && ekSehen && (preisFehltGrund === 'faktor_fehlt' || preisFehltGrund === 'ohne_produktgruppe') && (
          <Anchor component={Link} to="/verwaltung/produktgruppen" size="sm">
            {t('angebote.pos.zurVerwaltung')}
          </Anchor>
        )}
      </Alert>
    );
  }

  const zeilen = reihen.map((r, i) => ({ r, i, f: felder(r, i) }));

  return (
    <Stack gap="sm" data-testid="positionen">
      {reihen.length === 0 && <Text c="dimmed">{t('angebote.pos.leer')}</Text>}
      {istHandy ? (
        <Stack gap="sm">
          {zeilen.map(({ r, i, f }) => (
            <Card key={r.schluessel} withBorder padding="sm" radius="md" data-testid="position-karte">
              <Stack gap="xs">
                <Group justify="space-between" wrap="nowrap">
                  <Text fw={600}>{t('angebote.pos.position', { pos: i + 1 })}</Text>
                  {f.aktionen}
                </Group>
                {f.text}
                {f.gruppe}
                <SimpleGrid cols={2} spacing="xs">
                  {darf ? f.menge : <Feld label={t('angebote.pos.menge')}>{f.menge} {f.einheit}</Feld>}
                  {darf && f.einheit}
                  {f.ek !== null && (darf ? f.ek : <Feld label={t('angebote.pos.ek')}>{f.ek}</Feld>)}
                  {f.faktor !== null && (darf ? f.faktor : <Feld label={t('angebote.pos.faktor')}>{f.faktor}</Feld>)}
                  {darf ? f.vk : <Feld label={t('angebote.pos.vk')}>{f.vk}</Feld>}
                  {darf ? f.rabatt : <Feld label={t('angebote.pos.rabatt')}>{f.rabatt}</Feld>}
                </SimpleGrid>
                {darf ? f.optional : f.optional && <Badge variant="outline">{f.optional}</Badge>}
                <Group justify="space-between">
                  <Feld label={t('angebote.pos.gesamt')}>{f.gesamt}</Feld>
                  {f.marge !== null && <Feld label={t('angebote.pos.marge')}>{f.marge}</Feld>}
                </Group>
                {keinFaktorHinweis(i)}
              </Stack>
            </Card>
          ))}
        </Stack>
      ) : (
        reihen.length > 0 && (
          <Table.ScrollContainer minWidth={ekSehen ? 1100 : 860}>
            <Table verticalSpacing={6} data-testid="positionen-tabelle">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('angebote.pos.nr')}</Table.Th>
                  <Table.Th miw={240}>{t('angebote.pos.text')}</Table.Th>
                  <Table.Th>{t('angebote.pos.menge')}</Table.Th>
                  <Table.Th>{t('angebote.pos.einheit')}</Table.Th>
                  {ekSehen && <Table.Th>{t('angebote.pos.ek')}</Table.Th>}
                  {ekSehen && <Table.Th>{t('angebote.pos.faktor')}</Table.Th>}
                  <Table.Th>{t('angebote.pos.vk')}</Table.Th>
                  <Table.Th>{t('angebote.pos.rabatt')}</Table.Th>
                  <Table.Th>{t('angebote.pos.optional')}</Table.Th>
                  <Table.Th ta="right">{t('angebote.pos.gesamt')}</Table.Th>
                  {ekSehen && <Table.Th ta="right">{t('angebote.pos.marge')}</Table.Th>}
                  {darf && <Table.Th />}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {zeilen.map(({ r, i, f }) => (
                  <Table.Tr key={r.schluessel} data-testid="position-zeile" style={{ verticalAlign: 'top' }}>
                    <Table.Td>{i + 1}</Table.Td>
                    <Table.Td>
                      <Stack gap={4}>
                        {f.text}
                        {f.gruppe}
                        {keinFaktorHinweis(i)}
                      </Stack>
                    </Table.Td>
                    <Table.Td>{f.menge}</Table.Td>
                    <Table.Td>{f.einheit}</Table.Td>
                    {ekSehen && <Table.Td>{f.ek}</Table.Td>}
                    {ekSehen && <Table.Td>{f.faktor}</Table.Td>}
                    <Table.Td>{f.vk}</Table.Td>
                    <Table.Td>{f.rabatt}</Table.Td>
                    <Table.Td>{f.optional}</Table.Td>
                    <Table.Td ta="right">{f.gesamt}</Table.Td>
                    {ekSehen && <Table.Td ta="right">{f.marge}</Table.Td>}
                    {darf && <Table.Td>{f.aktionen}</Table.Td>}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )
      )}
      {darf && (
        <>
          <Button variant="light" leftSection={<IconPlus size={16} />} w="fit-content" onClick={() => setzen([...reihen, neueReihe()])}>
            {t('angebote.pos.hinzufuegen')}
          </Button>
          {STATUS_MIT_FREIGABE.includes(angebot.status) && (
            <Alert color={geaendert ? 'orange' : 'gray'} variant="light" role="note" data-testid="hinweis-freigabe-aufheben">
              {t('angebote.freigabe.aenderungHebtAuf')}
            </Alert>
          )}
          <Fehlerhinweis fehler={fehler} />
          <Group gap="xs" wrap="wrap">
            <Button leftSection={<IconDeviceFloppy size={16} />} onClick={() => void speichern()} loading={sendet === 'speichern'} disabled={!geaendert || sendet !== null}>
              {t('angebote.pos.speichern')}
            </Button>
            {geaendert && (
              <Button variant="default" onClick={() => setzen(anfang)} disabled={sendet !== null}>
                {t('angebote.pos.verwerfen')}
              </Button>
            )}
            <Button
              variant="default"
              leftSection={<IconCalculator size={16} />}
              onClick={() => void anwenden()}
              loading={sendet === 'faktoren'}
              disabled={geaendert || sendet !== null || reihen.length === 0}
              title={geaendert ? t('angebote.pos.zuerstSpeichern') : undefined}
            >
              {t('angebote.pos.faktorenAnwenden')}
            </Button>
          </Group>
          {geaendert && (
            <Text size="xs" c="dimmed">
              {t('angebote.pos.ungespeichert')}
            </Text>
          )}
        </>
      )}
    </Stack>
  );
}

function Feld({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Stack gap={0}>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text size="sm" component="div">
        {children}
      </Text>
    </Stack>
  );
}

/** [A-02] Herkunft des Faktors – nur mit preise.ek_sehen gerendert. */
function Herkunft({ r, gleich }: { r: Reihe; gleich: boolean }) {
  const { t, i18n } = useTranslation();
  const schluessel = herkunftSchluessel(r, gleich);
  const o = r.original;
  const istDirekt = schluessel === 'angebote.pos.herkunft.vkDirekt';
  // §12.3: Bei „VK direkt“ wird der tatsächliche Aufschlag VK / EK nur angezeigt (EK sieht die Person ja).
  const aufschlag =
    gleich && istDirekt && o && typeof o.ek_einzel === 'number' && o.ek_einzel > 0 ? zahlAnzeigen(o.vk_einzel / o.ek_einzel, i18n.language, 3) : null;
  return (
    <Group gap={4} wrap="wrap">
      <Badge size="xs" variant="light" color={istDirekt ? 'gray' : 'blue'} style={{ textTransform: 'none' }} data-testid="faktor-herkunft">
        {t(schluessel)}
      </Badge>
      {gleich && !istDirekt && typeof o?.faktor === 'number' && r.preisart !== 'manuell' && (
        <Text size="xs">{zahlAnzeigen(o.faktor, i18n.language, 3)}</Text>
      )}
      {aufschlag && (
        <Text size="xs" c="dimmed">
          {t('angebote.pos.tatsaechlicherAufschlag', { aufschlag })}
        </Text>
      )}
    </Group>
  );
}

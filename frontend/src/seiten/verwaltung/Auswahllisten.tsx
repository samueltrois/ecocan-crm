// [R-03] [T-04] Auswahllisten verwalten (§14.4, Vertrag Block R, R3; Recht felder.verwalten): Listen links, Werte
// rechts (am Handy nacheinander). Liste anlegen und umbenennen (nicht Systemlisten), Wert anlegen (nur erweiterbare
// Listen), umbenennen, Übersetzung (it), aktiv, Reihenfolge. Systemwerte lassen sich nicht deaktivieren (Schloss).
// In kundenstatus (K-09) und projektphase (P-03) ist die Reihenfolge fest: keine Pfeile. Kein Löschen.
import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  Modal,
  NavLink,
  Stack,
  Switch,
  Text,
  TextInput,
  Title,
  Tooltip,
} from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconArrowDown, IconArrowLeft, IconArrowUp, IconLock, IconPencil, IconPlus } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import type { Auswahlliste, Auswahlwert } from '../../api/typen';
import {
  auswahllisteAnlegen,
  auswahllisteReihenfolge,
  auswahllistenAlleLaden,
  auswahllisteUmbenennen,
  auswahlwertAendern,
  auswahlwertNeu,
  LISTEN_REIHENFOLGE_FEST,
} from '../../api/verwaltung';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { feldFehler } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

/** Code aus einer Bezeichnung vorschlagen: klein, Umlaute ersetzt, nur a-z, 0-9 und _, beginnt mit Buchstabe. */
export function codeVorschlag(text: string, max = 40): string {
  const ersetzt = text
    .toLowerCase()
    .replace(/ä/g, 'ae')
    .replace(/ö/g, 'oe')
    .replace(/ü/g, 'ue')
    .replace(/ß/g, 'ss')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^[^a-z]+/, '')
    .replace(/_+$/, '');
  return ersetzt.slice(0, max).replace(/_+$/, '');
}

export const CODE_MUSTER = /^[a-z][a-z0-9_]*$/;

function Textdialog({
  titel,
  felder,
  absenden,
  schliessen,
}: {
  titel: string;
  felder: { name: string; label: string; wert: string; pflicht?: boolean; beschreibung?: string; vorschlagAus?: string }[];
  absenden: (werte: Record<string, string>) => Promise<void>;
  schliessen: () => void;
}) {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [werte, setWerte] = useState<Record<string, string>>(() => Object.fromEntries(felder.map((f) => [f.name, f.wert])));
  const [beruehrt, setBeruehrt] = useState<Set<string>>(new Set());
  const [pruef, setPruef] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function speichern(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const p: Record<string, string> = {};
    for (const f of felder) {
      if (f.pflicht && !(werte[f.name] ?? '').trim()) p[f.name] = t('verwaltung.benutzer.pflicht');
      if (f.name === 'code' && werte.code && !CODE_MUSTER.test(werte.code)) p.code = t('verwaltung.listen.codeMuster');
    }
    setPruef(p);
    if (Object.keys(p).length > 0) return;
    setSendet(true);
    setFehler(null);
    try {
      await absenden(werte);
      schliessen();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const server = feldFehler(fehler);
  return (
    <Modal opened onClose={schliessen} title={titel} fullScreen={istHandy} centered>
      <form onSubmit={(e) => void speichern(e)} noValidate>
        <Stack gap="sm">
          {felder.map((f) => (
            <TextInput
              key={f.name}
              label={f.label}
              description={f.beschreibung}
              value={werte[f.name] ?? ''}
              required={f.pflicht}
              error={pruef[f.name] ?? server[f.name]}
              onChange={(e) => {
                const wert = e.currentTarget.value;
                setBeruehrt((b) => new Set(b).add(f.name));
                setWerte((alt) => {
                  const neu = { ...alt, [f.name]: wert };
                  // Code aus der Bezeichnung vorschlagen, solange niemand den Code selbst geändert hat
                  for (const g of felder) {
                    if (g.vorschlagAus === f.name && !beruehrt.has(g.name)) neu[g.name] = codeVorschlag(wert);
                  }
                  return neu;
                });
              }}
            />
          ))}
          <Fehlerhinweis fehler={fehler} />
          <Group justify="flex-end">
            <Button variant="default" onClick={schliessen}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button type="submit" loading={sendet}>
              {t('allgemein.speichern')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function WertZeile({
  liste,
  wert,
  position,
  anzahl,
  geaendert,
  verschieben,
  bearbeiten,
}: {
  liste: Auswahlliste;
  wert: Auswahlwert;
  position: number;
  anzahl: number;
  geaendert: (meldung?: string) => void;
  verschieben: (richtung: -1 | 1) => void;
  bearbeiten: () => void;
}) {
  const { t } = useTranslation();
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const fest = LISTEN_REIHENFOLGE_FEST.has(liste.code);
  const it = wert.uebersetzungen?.it;

  async function aktivSetzen(aktiv: boolean) {
    setSendet(true);
    setFehler(null);
    try {
      const neu = await auswahlwertAendern(liste.code, wert.id, { aktiv });
      geaendert(
        !aktiv && typeof neu.anzahl_verwendet === 'number'
          ? t('verwaltung.listen.deaktiviertVerwendet', { count: neu.anzahl_verwendet, wert: wert.bezeichnung, anzahl: neu.anzahl_verwendet })
          : undefined,
      );
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Card withBorder padding="xs" radius="sm" data-testid={`wert-${wert.code}`} style={{ opacity: wert.aktiv ? 1 : 0.7 }}>
      <Stack gap={4}>
        <Group justify="space-between" gap="xs" wrap="nowrap">
          <Stack gap={0} style={{ minWidth: 0 }}>
            <Group gap={6}>
              {wert.system && (
                <Tooltip label={t('verwaltung.listen.systemwert')}>
                  <IconLock size={14} aria-label={t('verwaltung.listen.systemwert')} data-testid="schloss" />
                </Tooltip>
              )}
              <Text size="sm" fw={500} style={{ wordBreak: 'break-word' }}>
                {wert.bezeichnung}
              </Text>
              {!wert.aktiv && (
                <Badge size="xs" color="gray" variant="light" style={{ textTransform: 'none' }}>
                  {t('verwaltung.listen.inaktiv')}
                </Badge>
              )}
            </Group>
            <Text size="xs" c="dimmed">
              {wert.code}
              {it ? ` · ${t('verwaltung.listen.itKurz', { text: it })}` : ''}
            </Text>
          </Stack>
          <Group gap={2} wrap="nowrap">
            {!fest && (
              <>
                <ActionIcon variant="subtle" disabled={position === 0} onClick={() => verschieben(-1)} aria-label={t('verwaltung.listen.nachOben', { wert: wert.bezeichnung })}>
                  <IconArrowUp size={16} />
                </ActionIcon>
                <ActionIcon variant="subtle" disabled={position === anzahl - 1} onClick={() => verschieben(1)} aria-label={t('verwaltung.listen.nachUnten', { wert: wert.bezeichnung })}>
                  <IconArrowDown size={16} />
                </ActionIcon>
              </>
            )}
            <ActionIcon variant="subtle" onClick={bearbeiten} aria-label={t('verwaltung.listen.wertBearbeiten', { wert: wert.bezeichnung })}>
              <IconPencil size={16} />
            </ActionIcon>
          </Group>
        </Group>
        <Switch
          size="sm"
          checked={wert.aktiv}
          disabled={wert.system === true || sendet}
          onChange={(e) => void aktivSetzen(e.currentTarget.checked)}
          label={t('verwaltung.listen.aktivVon', { wert: wert.bezeichnung })}
        />
        {wert.system && (
          <Text size="xs" c="dimmed">
            {t('verwaltung.listen.systemwertErklaerung')}
          </Text>
        )}
        <Fehlerhinweis fehler={fehler} />
      </Stack>
    </Card>
  );
}

function Werte({ liste, neuLaden, zurueck }: { liste: Auswahlliste; neuLaden: () => void; zurueck?: () => void }) {
  const { t } = useTranslation();
  const [dialog, setDialog] = useState<'umbenennen' | 'neu' | Auswahlwert | null>(null);
  const [meldung, setMeldung] = useState<string | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const werte = [...liste.werte].sort((a, b) => a.sortierung - b.sortierung);
  const fest = LISTEN_REIHENFOLGE_FEST.has(liste.code);

  const geaendert = (m?: string) => {
    setMeldung(m ?? null);
    neuLaden();
  };

  async function verschieben(i: number, richtung: -1 | 1) {
    const ids = werte.map((w) => w.id);
    const ziel = i + richtung;
    const a = ids[i];
    const b = ids[ziel];
    if (a === undefined || b === undefined) return;
    ids[i] = b;
    ids[ziel] = a;
    setFehler(null);
    try {
      await auswahllisteReihenfolge(liste.code, ids);
      geaendert();
    } catch (err) {
      setFehler(err);
    }
  }

  return (
    <Stack gap="sm" data-testid="werte">
      {zurueck && (
        <Button variant="subtle" leftSection={<IconArrowLeft size={14} />} onClick={zurueck} w="fit-content" px={0}>
          {t('verwaltung.listen.zuDenListen')}
        </Button>
      )}
      <Group justify="space-between" gap="xs">
        <Group gap={6}>
          {liste.system && <IconLock size={16} aria-label={t('verwaltung.listen.systemliste')} />}
          <Title order={2} size="h4">
            {liste.bezeichnung}
          </Title>
          <Text size="xs" c="dimmed">
            {liste.code}
          </Text>
        </Group>
        <Group gap="xs">
          {!liste.system && (
            <Button size="xs" variant="default" onClick={() => setDialog('umbenennen')}>
              {t('verwaltung.listen.listeUmbenennen')}
            </Button>
          )}
          {liste.erweiterbar !== false && (
            <Button size="xs" leftSection={<IconPlus size={14} />} onClick={() => setDialog('neu')}>
              {t('verwaltung.listen.neuerWert')}
            </Button>
          )}
        </Group>
      </Group>
      {fest && (
        <Text size="sm" c="dimmed" data-testid="reihenfolge-fest">
          {t('verwaltung.listen.reihenfolgeFest')}
        </Text>
      )}
      {liste.erweiterbar === false && (
        <Text size="sm" c="dimmed">
          {t('verwaltung.listen.nichtErweiterbar')}
        </Text>
      )}
      {meldung && (
        <Alert color="blue" variant="light" withCloseButton onClose={() => setMeldung(null)} data-testid="listen-meldung">
          {meldung}
        </Alert>
      )}
      <Fehlerhinweis fehler={fehler} />
      {werte.length === 0 && <Text c="dimmed">{t('verwaltung.listen.keineWerte')}</Text>}
      {werte.map((w, i) => (
        <WertZeile
          key={w.id}
          liste={liste}
          wert={w}
          position={i}
          anzahl={werte.length}
          geaendert={geaendert}
          verschieben={(r) => void verschieben(i, r)}
          bearbeiten={() => setDialog(w)}
        />
      ))}
      {dialog === 'umbenennen' && (
        <Textdialog
          titel={t('verwaltung.listen.listeUmbenennen')}
          felder={[{ name: 'bezeichnung', label: t('verwaltung.listen.bezeichnung'), wert: liste.bezeichnung, pflicht: true }]}
          absenden={async (w) => {
            await auswahllisteUmbenennen(liste.code, (w.bezeichnung ?? '').trim());
            geaendert();
          }}
          schliessen={() => setDialog(null)}
        />
      )}
      {dialog === 'neu' && (
        <Textdialog
          titel={t('verwaltung.listen.neuerWert')}
          felder={[{ name: 'bezeichnung', label: t('verwaltung.listen.bezeichnung'), wert: '', pflicht: true }]}
          absenden={async (w) => {
            await auswahlwertNeu(liste.code, (w.bezeichnung ?? '').trim());
            geaendert();
          }}
          schliessen={() => setDialog(null)}
        />
      )}
      {dialog !== null && typeof dialog === 'object' && (
        <Textdialog
          titel={t('verwaltung.listen.wertBearbeiten', { wert: dialog.bezeichnung })}
          felder={[
            { name: 'bezeichnung', label: t('verwaltung.listen.bezeichnung'), wert: dialog.bezeichnung, pflicht: true },
            { name: 'it', label: t('verwaltung.listen.uebersetzungIt'), wert: dialog.uebersetzungen?.it ?? '', beschreibung: t('verwaltung.listen.uebersetzungHinweis') },
          ]}
          absenden={async (w) => {
            const bezeichnung = (w.bezeichnung ?? '').trim();
            const it = (w.it ?? '').trim();
            const alt = dialog.uebersetzungen ?? {};
            const daten: { bezeichnung?: string; uebersetzungen?: Record<string, string> } = {};
            if (bezeichnung !== dialog.bezeichnung) daten.bezeichnung = bezeichnung;
            if (it !== (alt.it ?? '')) {
              const rest = Object.fromEntries(Object.entries(alt).filter(([k]) => k !== 'it'));
              daten.uebersetzungen = it ? { ...rest, it } : rest;
            }
            if (Object.keys(daten).length === 0) return;
            await auswahlwertAendern(liste.code, dialog.id, daten);
            geaendert();
          }}
          schliessen={() => setDialog(null)}
        />
      )}
    </Stack>
  );
}

export function Auswahllisten() {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const auswahl = useAuswahl();
  const anfrage = useAnfrage('auswahllisten-verwaltung', (signal) => auswahllistenAlleLaden(signal));
  const [gewaehlt, setGewaehlt] = useState<string | null>(null);
  const [neueListe, setNeueListe] = useState(false);
  const listen = [...(anfrage.daten ?? [])].sort((a, b) => a.bezeichnung.localeCompare(b.bezeichnung, 'de'));
  const liste = listen.find((l) => l.code === gewaehlt) ?? null;

  const neuLaden = () => {
    anfrage.neuLaden();
    // [T-04] Auswahlfelder der ganzen App zeigen sofort die neuen Bezeichnungen
    auswahl.neuLaden();
  };

  const listenSpalte = (
    <Stack gap={4} data-testid="listen">
      {listen.map((l) => (
        <NavLink
          key={l.code}
          active={l.code === gewaehlt}
          label={l.bezeichnung}
          description={t('verwaltung.listen.anzahlWerte', { count: l.werte.length, anzahl: l.werte.length })}
          leftSection={l.system ? <IconLock size={14} aria-hidden /> : undefined}
          onClick={() => setGewaehlt(l.code)}
        />
      ))}
    </Stack>
  );

  return (
    <Stack gap="md" data-ansicht="auswahllisten">
      <Seitenkopf
        titel={t('ansichten.auswahllisten.titel')}
        aktionen={
          <Button leftSection={<IconPlus size={16} />} variant="light" onClick={() => setNeueListe(true)}>
            {t('verwaltung.listen.neueListe')}
          </Button>
        }
      />
      <Fehlerhinweis fehler={anfrage.fehler} />
      {anfrage.laden && !anfrage.daten && <Loader aria-label={t('allgemein.laden')} />}
      {anfrage.daten &&
        (istHandy ? (
          liste ? (
            <Werte liste={liste} neuLaden={neuLaden} zurueck={() => setGewaehlt(null)} />
          ) : (
            listenSpalte
          )
        ) : (
          <Grid>
            <Grid.Col span={4}>{listenSpalte}</Grid.Col>
            <Grid.Col span={8}>{liste ? <Werte liste={liste} neuLaden={neuLaden} /> : <Text c="dimmed">{t('verwaltung.listen.listeWaehlen')}</Text>}</Grid.Col>
          </Grid>
        ))}
      {neueListe && (
        <Textdialog
          titel={t('verwaltung.listen.neueListe')}
          felder={[
            { name: 'bezeichnung', label: t('verwaltung.listen.bezeichnung'), wert: '', pflicht: true },
            { name: 'code', label: t('verwaltung.listen.code'), wert: '', pflicht: true, beschreibung: t('verwaltung.listen.codeHinweis'), vorschlagAus: 'bezeichnung' },
          ]}
          absenden={async (w) => {
            const neu = await auswahllisteAnlegen(w.code ?? '', (w.bezeichnung ?? '').trim());
            setGewaehlt(neu.code);
            neuLaden();
          }}
          schliessen={() => setNeueListe(false)}
        />
      )}
    </Stack>
  );
}

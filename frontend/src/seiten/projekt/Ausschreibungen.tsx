// [P-12] Ausschreibungen je Projekt: Bezeichnung, ausschreibende Firma, Abgabefrist (Datum + Uhrzeit),
// Erinnerungen n Tage vorher (mehrere), „als abgegeben markieren“. Frist bald (innerhalb der größten Erinnerung)
// orange, abgelaufen rot. Erinnert wird der Verantwortliche des Projekts (Worker-Job „fristen“).
import { Anchor, Badge, Button, Card, Group, Loader, Modal, SimpleGrid, Stack, Text, TextInput, Textarea } from '@mantine/core';
import { IconCheck, IconPencil, IconPlus, IconRotate, IconTrash } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ausschreibungAendern, ausschreibungAnlegen, ausschreibungenLaden, ausschreibungLoeschen } from '../../api/projektarbeit';
import type { Ausschreibung, ProjektAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Rueckfrage } from '../../komponenten/Rueckfrage';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { lokalAusZeitpunkt, lokalesDatum, zeitpunktAnzeigen, zeitpunktAusLokal } from '../../werkzeuge/datum';
import { feldFehler } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

/** „7, 2“ -> [7, 2] (absteigend). Ungültig (keine ganze Zahl 0–365 oder doppelt) -> null. Leer -> []. */
export function erinnerungenLesen(text: string): number[] | null {
  const teile = text.split(/[\s,;]+/).filter(Boolean);
  const zahlen: number[] = [];
  for (const teil of teile) {
    if (!/^\d+$/.test(teil)) return null;
    const n = Number(teil);
    if (n > 365 || zahlen.includes(n)) return null;
    zahlen.push(n);
  }
  return zahlen.sort((a, b) => b - a);
}

/** [P-12] Farbe der Frist: abgegeben grün, abgelaufen rot, bald (innerhalb der größten Erinnerung, mind. 7 Tage) orange. */
export function fristStufe(a: Ausschreibung): 'abgegeben' | 'abgelaufen' | 'bald' | 'offen' {
  if (a.status === 'abgegeben') return 'abgegeben';
  if (a.status === 'frist_abgelaufen' || a.tage_bis_frist < 0) return 'abgelaufen';
  const grenze = Math.max(7, ...a.erinnerung_tage_vorher);
  return a.tage_bis_frist <= grenze ? 'bald' : 'offen';
}

const STUFE_FARBE = { abgegeben: 'green', abgelaufen: 'red', bald: 'orange', offen: 'gray' } as const;

function jetzt(): string | null {
  const d = new Date();
  return zeitpunktAusLokal(lokalesDatum(0, 0, d), `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`);
}

interface Werte {
  bezeichnung: string;
  firma: FirmaKurz | null;
  datum: string;
  zeit: string;
  erinnerungen: string;
  notiz: string;
}

function Formular({ p, a, fertig, abbrechen }: { p: ProjektAusgabe; a: Ausschreibung | null; fertig: () => void; abbrechen: () => void }) {
  const { t } = useTranslation();
  const [werte, setWerte] = useState<Werte>(() => {
    const frist = lokalAusZeitpunkt(a?.abgabefrist);
    return {
      bezeichnung: a?.bezeichnung ?? '',
      firma: a?.ausschreibende_firma ?? null,
      datum: frist.datum,
      zeit: frist.zeit || '12:00',
      erinnerungen: (a?.erinnerung_tage_vorher ?? [7, 2]).join(', '),
      notiz: a?.notiz ?? '',
    };
  });
  const [pflicht, setPflicht] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const server = feldFehler(fehler);
  const feld = (name: string, serverName = name) => (pflicht[name] ? t(pflicht[name]) : server[serverName]);

  function setzen(x: Partial<Werte>) {
    setWerte((alt) => ({ ...alt, ...x }));
    setPflicht({});
  }

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu: Record<string, string> = {};
    if (!werte.bezeichnung.trim()) neu.bezeichnung = 'ausschreibungen.pflicht.bezeichnung';
    const frist = zeitpunktAusLokal(werte.datum, werte.zeit);
    if (!frist) neu.frist = 'ausschreibungen.pflicht.frist';
    const erinnerungen = erinnerungenLesen(werte.erinnerungen);
    if (erinnerungen === null) neu.erinnerungen = 'ausschreibungen.pflicht.erinnerungen';
    setPflicht(neu);
    if (Object.keys(neu).length > 0 || !frist || !erinnerungen) return;
    setSendet(true);
    setFehler(null);
    const daten = {
      bezeichnung: werte.bezeichnung.trim(),
      ausschreibende_firma_id: werte.firma?.id ?? null,
      abgabefrist: frist,
      erinnerung_tage_vorher: erinnerungen,
      notiz: werte.notiz.trim() || null,
    };
    try {
      if (a) await ausschreibungAendern(a.id, daten);
      else await ausschreibungAnlegen({ projekt_id: p.id, ...daten });
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <form onSubmit={(e) => void absenden(e)} noValidate>
      <Stack gap="sm">
        <TextInput label={t('ausschreibungen.bezeichnung')} value={werte.bezeichnung} onChange={(e) => setzen({ bezeichnung: e.currentTarget.value })} error={feld('bezeichnung')} withAsterisk />
        <FirmaWahl wert={werte.firma} aendern={(f) => setzen({ firma: f })} label={t('ausschreibungen.firma')} />
        <SimpleGrid cols={2} spacing="sm">
          <TextInput type="date" label={t('ausschreibungen.fristDatum')} value={werte.datum} onChange={(e) => setzen({ datum: e.currentTarget.value })} error={feld('frist', 'abgabefrist')} withAsterisk />
          <TextInput type="time" label={t('ausschreibungen.fristZeit')} value={werte.zeit} onChange={(e) => setzen({ zeit: e.currentTarget.value })} withAsterisk />
        </SimpleGrid>
        <TextInput
          label={t('ausschreibungen.erinnerungen')}
          description={t('ausschreibungen.erinnerungenHinweis')}
          value={werte.erinnerungen}
          onChange={(e) => setzen({ erinnerungen: e.currentTarget.value })}
          error={feld('erinnerungen', 'erinnerung_tage_vorher')}
          inputMode="numeric"
        />
        <Textarea label={t('ausschreibungen.notiz')} value={werte.notiz} onChange={(e) => setzen({ notiz: e.currentTarget.value })} autosize minRows={2} />
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet}>
            {t('ausschreibungen.speichern')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

function Fristtext({ a }: { a: Ausschreibung }) {
  const { t } = useTranslation();
  const stufe = fristStufe(a);
  if (stufe === 'abgegeben') return <Badge color="green" variant="light">{t('ausschreibungen.status.abgegeben')}</Badge>;
  if (stufe === 'abgelaufen') return <Badge color="red" variant="filled">{t('ausschreibungen.status.abgelaufen')}</Badge>;
  return (
    <Badge color={STUFE_FARBE[stufe]} variant={stufe === 'bald' ? 'filled' : 'light'}>
      {a.tage_bis_frist === 0 ? t('ausschreibungen.heute') : t('ausschreibungen.inTagen', { count: a.tage_bis_frist })}
    </Badge>
  );
}

export function Ausschreibungen({ p }: { p: ProjektAusgabe }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const darf = hatEinesDerRechte(['projekt.bearbeiten']);
  const liste = useAnfrage(`ausschreibungen|${p.id}`, (signal) => ausschreibungenLaden({ projekt_id: p.id, pro_seite: 100 }, signal));
  const [dialog, setDialog] = useState<{ a: Ausschreibung | null } | null>(null);
  const [aktionFehler, setAktionFehler] = useState<unknown>(null);
  const [laeuft, setLaeuft] = useState<number | null>(null);
  const eintraege = liste.daten?.eintraege ?? [];
  const [zuLoeschen, setZuLoeschen] = useState<Ausschreibung | null>(null);
  const [loescht, setLoescht] = useState(false);
  const [loeschFehler, setLoeschFehler] = useState<unknown>(null);

  async function loeschenBestaetigt() {
    if (!zuLoeschen) return;
    setLoescht(true);
    setLoeschFehler(null);
    try {
      await ausschreibungLoeschen(zuLoeschen.id);
      setZuLoeschen(null);
      liste.neuLaden();
    } catch (err) {
      setLoeschFehler(err);
    } finally {
      setLoescht(false);
    }
  }

  async function abgabe(a: Ausschreibung) {
    setLaeuft(a.id);
    setAktionFehler(null);
    try {
      await ausschreibungAendern(a.id, { abgegeben_am: a.abgegeben_am ? null : jetzt() });
      liste.neuLaden();
    } catch (err) {
      setAktionFehler(err);
    } finally {
      setLaeuft(null);
    }
  }

  return (
    <Stack gap="sm">
      {darf && (
        <Button variant="light" leftSection={<IconPlus size={16} />} w="fit-content" onClick={() => setDialog({ a: null })}>
          {t('ausschreibungen.anlegen')}
        </Button>
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      <Fehlerhinweis fehler={aktionFehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('ausschreibungen.leer')}</Text>}
      {eintraege.map((a) => {
        const stufe = fristStufe(a);
        return (
          <Card
            key={a.id}
            withBorder
            padding="sm"
            radius="md"
            data-testid="ausschreibung"
            data-stufe={stufe}
            style={stufe === 'bald' || stufe === 'abgelaufen' ? { borderColor: `var(--mantine-color-${STUFE_FARBE[stufe]}-6)`, borderLeftWidth: 4 } : undefined}
          >
            <Stack gap={4}>
              <Group justify="space-between" wrap="nowrap" align="flex-start" gap="xs">
                <Text fw={600} style={{ wordBreak: 'break-word' }}>
                  {a.bezeichnung}
                </Text>
                <Fristtext a={a} />
              </Group>
              {a.ausschreibende_firma && (
                <Anchor component={Link} to={`/firmen/${a.ausschreibende_firma.id}`} size="sm">
                  {a.ausschreibende_firma.name}
                </Anchor>
              )}
              <Text size="sm" c={stufe === 'abgelaufen' ? 'red.7' : stufe === 'bald' ? 'orange.8' : undefined} fw={stufe === 'bald' || stufe === 'abgelaufen' ? 600 : undefined}>
                {t('ausschreibungen.fristAm', { zeitpunkt: zeitpunktAnzeigen(a.abgabefrist, i18n.language) })}
              </Text>
              {a.abgegeben_am ? (
                <Text size="sm" c="green.8">
                  {t('ausschreibungen.abgegebenAm', { zeitpunkt: zeitpunktAnzeigen(a.abgegeben_am, i18n.language) })}
                </Text>
              ) : (
                <Text size="xs" c="dimmed">
                  {a.erinnerung_tage_vorher.length > 0
                    ? t('ausschreibungen.erinnerungAn', {
                        // Einzahl nur bei genau einer Erinnerung („1 Tag vorher“), eine Liste („7, 1 Tage“) ist Mehrzahl
                        count: a.erinnerung_tage_vorher.length === 1 ? (a.erinnerung_tage_vorher[0] ?? 0) : a.erinnerung_tage_vorher.length,
                        tage: a.erinnerung_tage_vorher.join(', '),
                      })
                    : t('ausschreibungen.keineErinnerung')}
                </Text>
              )}
              {a.notiz && <Text size="sm">{a.notiz}</Text>}
              {darf && (
                <Group gap="xs" wrap="wrap">
                  <Button
                    size="sm"
                    variant={a.abgegeben_am ? 'default' : 'light'}
                    color={a.abgegeben_am ? undefined : 'green'}
                    leftSection={a.abgegeben_am ? <IconRotate size={16} /> : <IconCheck size={16} />}
                    loading={laeuft === a.id}
                    onClick={() => void abgabe(a)}
                    aria-label={t(a.abgegeben_am ? 'ausschreibungen.abgabeZuruecknehmenFuer' : 'ausschreibungen.abgegebenFuer', { bezeichnung: a.bezeichnung })}
                  >
                    {t(a.abgegeben_am ? 'ausschreibungen.abgabeZuruecknehmen' : 'ausschreibungen.alsAbgegeben')}
                  </Button>
                  <Button size="sm" variant="default" leftSection={<IconPencil size={16} />} onClick={() => setDialog({ a })} aria-label={t('ausschreibungen.bearbeitenFuer', { bezeichnung: a.bezeichnung })}>
                    {t('ausschreibungen.bearbeiten')}
                  </Button>
                  <Button
                    size="sm"
                    variant="subtle"
                    color="red"
                    leftSection={<IconTrash size={16} />}
                    onClick={() => {
                      setLoeschFehler(null);
                      setZuLoeschen(a);
                    }}
                    aria-label={t('ausschreibungen.loeschenFuer', { bezeichnung: a.bezeichnung })}
                  >
                    {t('ausschreibungen.loeschen')}
                  </Button>
                </Group>
              )}
            </Stack>
          </Card>
        );
      })}
      <Rueckfrage
        offen={zuLoeschen !== null}
        titel={t('ausschreibungen.loeschenTitel')}
        frage={t('ausschreibungen.loeschenFrage', { bezeichnung: zuLoeschen?.bezeichnung ?? '' })}
        hinweis={t('ausschreibungen.loeschenHinweis')}
        knopf={t('ausschreibungen.loeschen')}
        laeuft={loescht}
        fehler={loeschFehler}
        abbrechen={() => setZuLoeschen(null)}
        bestaetigen={() => void loeschenBestaetigt()}
      />
      <Modal opened={dialog !== null} onClose={() => setDialog(null)} title={t(dialog?.a ? 'ausschreibungen.bearbeitenTitel' : 'ausschreibungen.anlegen')} centered size="lg">
        {dialog && (
          <Formular
            key={dialog.a?.id ?? 'neu'}
            p={p}
            a={dialog.a}
            abbrechen={() => setDialog(null)}
            fertig={() => {
              setDialog(null);
              liste.neuLaden();
            }}
          />
        )}
      </Modal>
    </Stack>
  );
}

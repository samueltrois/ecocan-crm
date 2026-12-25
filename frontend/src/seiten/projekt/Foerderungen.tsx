// [P-17] Förderungen je Projekt: Programm (Liste foerderprogramm), Status, Antrags- und Nachweisfrist, Beträge.
// Aktive Frist (naechste_frist, vom Server): bald (≤ 7 Tage, größte Erinnerungsstufe [7, 2]) orange, überfällig rot.
// Erinnert wird der Verantwortliche des Projekts (Worker-Job „fristen“). Schreiben mit projekt.bearbeiten.
import { Badge, Button, Card, Group, Loader, Modal, NativeSelect, SimpleGrid, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { IconPencil, IconPlus } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { foerderungAendern, foerderungAnlegen, foerderungenLaden } from '../../api/projektarbeit';
import type { Foerderung, FoerderungAenderung, FoerderungNeu, FoerderungStatus, ProjektAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { NeuerAuswahlwert } from '../../komponenten/NeuerAuswahlwert';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { datumAnzeigen } from '../../werkzeuge/datum';
import { feldFehler } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen, zahlFuerEingabe, zahlLesen } from './werkzeug';

/** Größte Erinnerungsstufe (Startwert [7, 2] laut Vertrag). */
const BALD_TAGE = 7;

export const FOERDER_STATUS: readonly FoerderungStatus[] = ['geplant', 'beantragt', 'bewilligt', 'abgelehnt', 'ausbezahlt'];
const STATUS_FARBE: Readonly<Record<FoerderungStatus, string>> = {
  geplant: 'gray',
  beantragt: 'blue',
  bewilligt: 'green',
  abgelehnt: 'red',
  ausbezahlt: 'teal',
};

export type FoerderStufe = 'ueberfaellig' | 'bald' | 'normal' | 'keine';

export function fristStufeFoerderung(f: Pick<Foerderung, 'naechste_frist'>): FoerderStufe {
  if (!f.naechste_frist) return 'keine';
  if (f.naechste_frist.tage < 0) return 'ueberfaellig';
  return f.naechste_frist.tage <= BALD_TAGE ? 'bald' : 'normal';
}

const STUFE_FARBE: Readonly<Record<FoerderStufe, string | undefined>> = {
  ueberfaellig: 'red',
  bald: 'orange',
  normal: undefined,
  keine: undefined,
};

function Frist({ f }: { f: Foerderung }) {
  const { t, i18n } = useTranslation();
  const n = f.naechste_frist;
  if (!n) return null;
  const stufe = fristStufeFoerderung(f);
  const art = t(n.art === 'antrag' ? 'foerderungen.fristArt.antrag' : 'foerderungen.fristArt.nachweis');
  const text =
    n.tage < 0
      ? t('foerderungen.fristUeberfaellig', { count: -n.tage, art, tage: -n.tage })
      : n.tage === 0
        ? t('foerderungen.fristHeute', { art })
        : t('foerderungen.fristIn', { count: n.tage, art, tage: n.tage });
  const farbe = STUFE_FARBE[stufe];
  return (
    <Text size="sm" c={farbe ? `${farbe}.8` : undefined} fw={farbe ? 600 : undefined}>
      {text} · {datumAnzeigen(n.datum, i18n.language)}
    </Text>
  );
}

interface Werte {
  programm: string;
  status: FoerderungStatus;
  frist_antrag: string;
  frist_nachweis: string;
  betrag_beantragt: string;
  betrag_bewilligt: string;
  notiz: string;
}

function werteAus(f: Foerderung | null): Werte {
  return {
    programm: f?.programm.code ?? '',
    status: f?.status ?? 'geplant',
    frist_antrag: f?.frist_antrag ?? '',
    frist_nachweis: f?.frist_nachweis ?? '',
    betrag_beantragt: zahlFuerEingabe(f?.betrag_beantragt),
    betrag_bewilligt: zahlFuerEingabe(f?.betrag_bewilligt),
    notiz: f?.notiz ?? '',
  };
}

/** Prüft und baut den Body (POST: alles, PATCH: nur Geändertes). Fehler = i18n-Schlüssel je Feld. */
export function foerderungDaten(w: Werte): { daten: Omit<FoerderungNeu, 'projekt_id'> | null; fehler: Record<string, string> } {
  const fehler: Record<string, string> = {};
  if (!w.programm) fehler.programm = 'foerderungen.pflicht.programm';
  const beantragt = zahlLesen(w.betrag_beantragt);
  const bewilligt = zahlLesen(w.betrag_bewilligt);
  if (beantragt === undefined || (beantragt !== null && beantragt < 0)) fehler.betrag_beantragt = 'foerderungen.pflicht.betrag';
  if (bewilligt === undefined || (bewilligt !== null && bewilligt < 0)) fehler.betrag_bewilligt = 'foerderungen.pflicht.betrag';
  if (Object.keys(fehler).length > 0) return { daten: null, fehler };
  return {
    daten: {
      programm: w.programm,
      status: w.status,
      frist_antrag: w.frist_antrag || null,
      frist_nachweis: w.frist_nachweis || null,
      betrag_beantragt: beantragt ?? null,
      betrag_bewilligt: bewilligt ?? null,
      notiz: w.notiz.trim() || null,
    },
    fehler,
  };
}

function Formular({ p, f, fertig, abbrechen }: { p: ProjektAusgabe; f: Foerderung | null; fertig: () => void; abbrechen: () => void }) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const [werte, setWerte] = useState<Werte>(() => werteAus(f));
  const [pruef, setPruef] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const server = feldFehler(fehler);
  const feld = (name: string) => (pruef[name] ? t(pruef[name] ?? '') : server[name]);
  const setzen = (a: Partial<Werte>) => {
    setWerte((alt) => ({ ...alt, ...a }));
    setPruef((alt) => Object.fromEntries(Object.entries(alt).filter(([k]) => !(k in a))));
  };
  const programme = auswahl.optionen('foerderprogramm');
  if (werte.programm && !programme.some((o) => o.value === werte.programm)) {
    programme.push({ value: werte.programm, label: f?.programm.bezeichnung ?? werte.programm });
  }

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const { daten, fehler: neu } = foerderungDaten(werte);
    setPruef(neu);
    if (!daten) return;
    setSendet(true);
    setFehler(null);
    try {
      if (f) {
        const alt = foerderungDaten(werteAus(f)).daten ?? daten;
        const aenderung: FoerderungAenderung = Object.fromEntries(
          Object.entries(daten).filter(([k, v]) => alt[k as keyof typeof alt] !== v),
        );
        if (Object.keys(aenderung).length > 0) await foerderungAendern(f.id, aenderung);
      } else {
        await foerderungAnlegen({ projekt_id: p.id, ...daten });
      }
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <form onSubmit={(e) => void absenden(e)} noValidate data-testid="foerderung-formular">
      <Stack gap="sm">
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <Stack gap={4}>
            <ListenSelect
              // Ein gespeichertes Programm bringt seine Bezeichnung mit, nur die leere Auswahl wartet auf die Liste.
              laedt={auswahl.erstLaden && werte.programm === ''}
              label={t('foerderungen.felder.programm')}
              data={[{ value: '', label: t('allgemein.bitteWaehlen') }, ...programme]}
              value={werte.programm}
              onChange={(e) => setzen({ programm: e.currentTarget.value })}
              error={feld('programm')}
              withAsterisk
            />
            <NeuerAuswahlwert liste="foerderprogramm" gewaehlt={(programm) => setzen({ programm })} />
          </Stack>
          <NativeSelect
            label={t('foerderungen.felder.status')}
            data={FOERDER_STATUS.map((s) => ({ value: s, label: t(STATUS_SCHLUESSEL[s]) }))}
            value={werte.status}
            onChange={(e) => setzen({ status: e.currentTarget.value as FoerderungStatus })}
            withAsterisk
          />
          <TextInput type="date" label={t('foerderungen.felder.fristAntrag')} value={werte.frist_antrag} onChange={(e) => setzen({ frist_antrag: e.currentTarget.value })} error={feld('frist_antrag')} />
          <TextInput type="date" label={t('foerderungen.felder.fristNachweis')} value={werte.frist_nachweis} onChange={(e) => setzen({ frist_nachweis: e.currentTarget.value })} error={feld('frist_nachweis')} />
          <TextInput label={t('foerderungen.felder.betragBeantragt')} inputMode="decimal" value={werte.betrag_beantragt} onChange={(e) => setzen({ betrag_beantragt: e.currentTarget.value })} error={feld('betrag_beantragt')} />
          <TextInput label={t('foerderungen.felder.betragBewilligt')} inputMode="decimal" value={werte.betrag_bewilligt} onChange={(e) => setzen({ betrag_bewilligt: e.currentTarget.value })} error={feld('betrag_bewilligt')} />
        </SimpleGrid>
        <Text size="xs" c="dimmed">
          {t('foerderungen.fristHinweis')}
        </Text>
        <Textarea label={t('foerderungen.felder.notiz')} description={t('foerderungen.notizHinweis')} autosize minRows={2} value={werte.notiz} onChange={(e) => setzen({ notiz: e.currentTarget.value })} />
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet}>
            {t('foerderungen.speichern')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

const STATUS_SCHLUESSEL: Readonly<Record<FoerderungStatus, string>> = {
  geplant: 'foerderungen.status.geplant',
  beantragt: 'foerderungen.status.beantragt',
  bewilligt: 'foerderungen.status.bewilligt',
  abgelehnt: 'foerderungen.status.abgelehnt',
  ausbezahlt: 'foerderungen.status.ausbezahlt',
};

export function Foerderungen({ p }: { p: ProjektAusgabe }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const darf = hatEinesDerRechte(['projekt.bearbeiten']);
  const liste = useAnfrage(`foerderungen|${p.id}`, (signal) => foerderungenLaden({ projekt_id: p.id, pro_seite: 100 }, signal));
  const [dialog, setDialog] = useState<{ f: Foerderung | null } | null>(null);
  const eintraege = liste.daten?.eintraege ?? [];
  const euro = (n: number | null) => betragAnzeigen(n, i18n.language) || '–';

  return (
    <Stack gap="sm">
      {darf && (
        <Button variant="light" leftSection={<IconPlus size={16} />} w="fit-content" onClick={() => setDialog({ f: null })}>
          {t('foerderungen.anlegen')}
        </Button>
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('foerderungen.leer')}</Text>}
      {eintraege.map((f) => {
        const stufe = fristStufeFoerderung(f);
        const farbe = STUFE_FARBE[stufe];
        return (
          <Card
            key={f.id}
            withBorder
            padding="sm"
            radius="md"
            data-testid="foerderung"
            data-stufe={stufe}
            style={farbe ? { borderColor: `var(--mantine-color-${farbe}-6)`, borderLeftWidth: 4 } : undefined}
          >
            <Stack gap={4}>
              <Group justify="space-between" wrap="nowrap" align="flex-start" gap="xs">
                <Text fw={600} style={{ wordBreak: 'break-word' }}>
                  {f.programm.bezeichnung}
                </Text>
                <Badge color={STATUS_FARBE[f.status]} variant="light">
                  {t(STATUS_SCHLUESSEL[f.status])}
                </Badge>
              </Group>
              <Frist f={f} />
              <Text size="sm" c="dimmed">
                {t('foerderungen.fristen', {
                  antrag: datumAnzeigen(f.frist_antrag, i18n.language) || '–',
                  nachweis: datumAnzeigen(f.frist_nachweis, i18n.language) || '–',
                })}
              </Text>
              <Text size="sm">
                {t('foerderungen.betraege', { beantragt: euro(f.betrag_beantragt), bewilligt: euro(f.betrag_bewilligt) })}
              </Text>
              {f.notiz && (
                <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
                  {f.notiz}
                </Text>
              )}
              {darf && (
                <Group gap="xs">
                  <Button
                    size="sm"
                    variant="default"
                    leftSection={<IconPencil size={16} />}
                    onClick={() => setDialog({ f })}
                    aria-label={t('foerderungen.bearbeitenFuer', { programm: f.programm.bezeichnung })}
                  >
                    {t('foerderungen.bearbeiten')}
                  </Button>
                </Group>
              )}
            </Stack>
          </Card>
        );
      })}
      <Modal opened={dialog !== null} onClose={() => setDialog(null)} title={t(dialog?.f ? 'foerderungen.bearbeitenTitel' : 'foerderungen.anlegen')} centered size="lg">
        {dialog && (
          <Formular
            key={dialog.f?.id ?? 'neu'}
            p={p}
            f={dialog.f}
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

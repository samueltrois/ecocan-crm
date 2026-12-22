// [P-03] Phasenwechsel über eine Auswahl (PC und Handy, kein Drag-and-Drop nötig, T-01).
// Die Pflichtregeln werden vorher abgefragt statt blind zu scheitern:
// offene Phase -> Verantwortlicher und Wiedervorlage [P-08]; „Verloren“ -> Verlustgrund usw. [P-07].
// Alles geht in EINEM PATCH, weil der Server die Werte nach der Änderung prüft.
import { Button, Group, Modal, NativeSelect, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { benutzerAuswahlLaden } from '../../api/prio2';
import { projektAendern } from '../../api/projekte';
import type { ProjektAenderung, ProjektAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { LEERER_VERLUST, VerlustFelder, verlustDaten, verlustPruefen, type VerlustWerte } from './VerlustFelder';
import { PHASE_VERLOREN, phaseIstOffen } from './werkzeug';

interface Bedarf {
  verantwortlich: boolean;
  wiedervorlage: boolean;
  verlust: boolean;
}

const FELD_ZU_BEDARF: Record<string, keyof Bedarf> = {
  verantwortlich_id: 'verantwortlich',
  wiedervorlage_am: 'wiedervorlage',
  verlustgrund: 'verlust',
};

function PflichtDialog({
  projekt,
  ziel,
  bedarf,
  startFehler,
  schliessen,
  gespeichert,
}: {
  projekt: ProjektAusgabe;
  ziel: string;
  bedarf: Bedarf;
  startFehler: unknown;
  schliessen: () => void;
  gespeichert: (p: ProjektAusgabe) => void;
}) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const [noetig, setNoetig] = useState<Bedarf>(bedarf);
  const personen = useAnfrage(noetig.verantwortlich ? 'benutzer-auswahl' : null, (signal) => benutzerAuswahlLaden(false, signal));
  const [verantwortlich, setVerantwortlich] = useState('');
  const [wiedervorlage, setWiedervorlage] = useState('');
  const [notiz, setNotiz] = useState('');
  const [verlust, setVerlust] = useState<VerlustWerte>(LEERER_VERLUST);
  const [pflicht, setPflicht] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(startFehler);
  const [sendet, setSendet] = useState(false);

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu: Record<string, string> = noetig.verlust ? verlustPruefen(verlust) : {};
    if (noetig.verantwortlich && !verantwortlich) neu.verantwortlich_id = 'projekte.pflicht.verantwortlich';
    if (noetig.wiedervorlage && !wiedervorlage) neu.wiedervorlage_am = 'projekte.pflicht.wiedervorlage';
    setPflicht(neu);
    if (Object.keys(neu).length > 0) return;
    const daten: ProjektAenderung = { phase: ziel };
    if (noetig.verantwortlich) daten.verantwortlich_id = Number(verantwortlich);
    if (noetig.wiedervorlage) {
      daten.wiedervorlage_am = wiedervorlage;
      if (notiz.trim()) daten.wiedervorlage_notiz = notiz.trim();
    }
    if (noetig.verlust) Object.assign(daten, verlustDaten(verlust));
    setSendet(true);
    setFehler(null);
    try {
      gespeichert(await projektAendern(projekt.id, daten));
    } catch (err) {
      const feld = fehlerDetails(err).feld;
      const zusatz = typeof feld === 'string' ? FELD_ZU_BEDARF[feld] : undefined;
      if (zusatz) setNoetig((alt) => ({ ...alt, [zusatz]: true }));
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Modal opened onClose={schliessen} title={t('projekte.pflichtDialog.titel', { phase: auswahl.bezeichnung('projektphase', ziel) })}>
      <form onSubmit={(e) => void absenden(e)} noValidate data-testid="phasen-dialog">
        <Stack gap="sm">
          {(noetig.verantwortlich || noetig.wiedervorlage) && (
            <Text size="sm" c="dimmed">
              {t('projekte.pflichtDialog.hinweis')}
            </Text>
          )}
          {noetig.verantwortlich && (
            <NativeSelect
              label={t('projekte.felder.verantwortlich')}
              required
              data={[
                { value: '', label: t('allgemein.bitteWaehlen') },
                ...(personen.daten ?? []).map((p) => ({ value: String(p.id), label: `${p.name} (${p.kuerzel})` })),
              ]}
              value={verantwortlich}
              onChange={(e) => setVerantwortlich(e.currentTarget.value)}
              error={pflicht.verantwortlich_id ? t(pflicht.verantwortlich_id) : undefined}
            />
          )}
          {noetig.wiedervorlage && (
            <>
              <TextInput
                type="date"
                label={t('projekte.felder.wiedervorlageAm')}
                required
                value={wiedervorlage}
                onChange={(e) => setWiedervorlage(e.currentTarget.value)}
                error={pflicht.wiedervorlage_am ? t(pflicht.wiedervorlage_am) : undefined}
              />
              <Textarea
                label={t('projekte.felder.wiedervorlageNotiz')}
                autosize
                minRows={1}
                value={notiz}
                onChange={(e) => setNotiz(e.currentTarget.value)}
              />
            </>
          )}
          {noetig.verlust && (
            <VerlustFelder werte={verlust} setzen={(a) => setVerlust((alt) => ({ ...alt, ...a }))} fehler={pflicht} />
          )}
          <Fehlerhinweis fehler={fehler} />
          <Group justify="flex-end">
            <Button variant="default" onClick={schliessen}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button type="submit" loading={sendet}>
              {t('projekte.pflichtDialog.speichern')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

/**
 * Auswahl der Phase mit Pflichtdialog. Nur mit projekt.bearbeiten veränderbar.
 * `gespeichert` bekommt das geänderte Projekt.
 */
export function PhasenAuswahl({
  projekt,
  gespeichert,
  label,
  kompakt = false,
}: {
  projekt: ProjektAusgabe;
  gespeichert: (p: ProjektAusgabe) => void;
  label?: string;
  kompakt?: boolean;
}) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const { hatEinesDerRechte } = useAuth();
  const darf = hatEinesDerRechte(['projekt.bearbeiten']);
  const [dialog, setDialog] = useState<{ ziel: string; bedarf: Bedarf; fehler: unknown } | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function wechseln(ziel: string) {
    if (!ziel || ziel === projekt.phase.code) return;
    setFehler(null);
    const offen = phaseIstOffen(auswahl.listen, ziel);
    const bedarf: Bedarf = {
      verantwortlich: offen && !projekt.verantwortlich,
      wiedervorlage: offen && !projekt.wiedervorlage_am,
      verlust: ziel === PHASE_VERLOREN,
    };
    if (bedarf.verantwortlich || bedarf.wiedervorlage || bedarf.verlust) {
      setDialog({ ziel, bedarf, fehler: null });
      return;
    }
    setSendet(true);
    try {
      gespeichert(await projektAendern(projekt.id, { phase: ziel }));
    } catch (err) {
      const feld = fehlerDetails(err).feld;
      const zusatz = typeof feld === 'string' ? FELD_ZU_BEDARF[feld] : undefined;
      if (zusatz && fehlerCode(err)?.endsWith('_fehlt')) {
        setDialog({ ziel, bedarf: { ...bedarf, [zusatz]: true }, fehler: err });
      } else {
        setFehler(err);
      }
    } finally {
      setSendet(false);
    }
  }

  const optionen = auswahl.optionen('projektphase');
  const daten = optionen.some((o) => o.value === projekt.phase.code)
    ? optionen
    : [{ value: projekt.phase.code, label: projekt.phase.bezeichnung }, ...optionen];

  return (
    <>
      <NativeSelect
        label={kompakt ? undefined : (label ?? t('projekte.phaseWechseln'))}
        aria-label={kompakt ? t('projekte.phaseVon', { name: projekt.name }) : undefined}
        size={kompakt ? 'xs' : 'sm'}
        data={daten}
        value={projekt.phase.code}
        onChange={(e) => void wechseln(e.currentTarget.value)}
        disabled={!darf || sendet}
        data-testid="phase-auswahl"
      />
      <Fehlerhinweis fehler={fehler} />
      {dialog && (
        <PflichtDialog
          projekt={projekt}
          ziel={dialog.ziel}
          bedarf={dialog.bedarf}
          startFehler={dialog.fehler}
          schliessen={() => setDialog(null)}
          gespeichert={(p) => {
            setDialog(null);
            gespeichert(p);
          }}
        />
      )}
    </>
  );
}

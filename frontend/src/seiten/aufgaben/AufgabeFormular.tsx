// [P-14] Aufgabe (mit Fälligkeit) oder Termin (Beginn bis Ende) anlegen bzw. bearbeiten.
// Bezug: Projekt und/oder Firma (mindestens eines, sonst 422 bezug_fehlt). Verantwortlicher Standard: man selbst.
import { Button, Group, Modal, NativeSelect, SegmentedControl, SimpleGrid, Stack, Text, TextInput, Textarea } from '@mantine/core';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { ansprechpartnerLaden } from '../../api/crm';
import { benutzerAuswahlLaden } from '../../api/prio2';
import { aufgabeAendern, aufgabeAnlegen } from '../../api/projektarbeit';
import type { Aufgabe, AufgabeArt, AufgabeNeu } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { lokalAusZeitpunkt, zeitpunktAusLokal } from '../../werkzeuge/datum';
import { fehlerCode, feldFehler } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

export interface AufgabeBezug {
  projekt_id?: number;
  firma_id?: number;
}

interface Werte {
  art: AufgabeArt;
  titel: string;
  beschreibung: string;
  faellig_am: string;
  beginn_datum: string;
  beginn_zeit: string;
  ende_datum: string;
  ende_zeit: string;
  ort: string;
  verantwortlich_id: string;
  person_id: string;
}

function werteAus(a: Aufgabe | null, eigeneId: number | string | undefined): Werte {
  const beginn = lokalAusZeitpunkt(a?.beginn);
  const ende = lokalAusZeitpunkt(a?.ende);
  return {
    art: a?.art ?? 'aufgabe',
    titel: a?.titel ?? '',
    beschreibung: a?.beschreibung ?? '',
    faellig_am: a?.faellig_am ?? '',
    beginn_datum: beginn.datum,
    beginn_zeit: beginn.zeit,
    ende_datum: ende.datum,
    ende_zeit: ende.zeit,
    ort: a?.ort ?? '',
    verantwortlich_id: a ? String(a.verantwortlich.id) : eigeneId ? String(eigeneId) : '',
    person_id: a?.person ? String(a.person.id) : '',
  };
}

/** Prüfung vor dem Senden; Schlüssel = Feldname, Wert = i18n-Schlüssel. */
export function aufgabePruefen(w: Werte, mitFirmaWahl: boolean, firma: FirmaKurz | null): Record<string, string> {
  const f: Record<string, string> = {};
  if (!w.titel.trim()) f.titel = 'aufgaben.pflicht.titel';
  if (mitFirmaWahl && !firma) f.firma = 'aufgaben.pflicht.firma';
  if (w.art === 'termin') {
    if (!zeitpunktAusLokal(w.beginn_datum, w.beginn_zeit)) f.beginn = 'aufgaben.pflicht.beginn';
    const ende = w.ende_datum || w.ende_zeit ? zeitpunktAusLokal(w.ende_datum, w.ende_zeit) : null;
    if ((w.ende_datum || w.ende_zeit) && !ende) f.ende = 'aufgaben.pflicht.ende';
    const beginn = zeitpunktAusLokal(w.beginn_datum, w.beginn_zeit);
    if (beginn && ende && new Date(ende).getTime() < new Date(beginn).getTime()) f.ende = 'fehler.api.zeitraum_ungueltig';
  }
  return f;
}

function datenAus(w: Werte): Omit<AufgabeNeu, 'projekt_id' | 'firma_id'> {
  const termin = w.art === 'termin';
  return {
    art: w.art,
    titel: w.titel.trim(),
    beschreibung: w.beschreibung.trim() || null,
    faellig_am: termin ? null : w.faellig_am || null,
    beginn: termin ? zeitpunktAusLokal(w.beginn_datum, w.beginn_zeit) : null,
    ende: termin && (w.ende_datum || w.ende_zeit) ? zeitpunktAusLokal(w.ende_datum, w.ende_zeit) : null,
    ort: termin ? w.ort.trim() || null : null,
    verantwortlich_id: w.verantwortlich_id ? Number(w.verantwortlich_id) : null,
    person_id: w.person_id ? Number(w.person_id) : null,
  };
}

export function AufgabeDialog({
  offen,
  aufgabe,
  bezug,
  personen = [],
  schliessen,
  gespeichert,
}: {
  offen: boolean;
  /** null = neue Aufgabe */
  aufgabe: Aufgabe | null;
  /** ohne Bezug (Liste „Meine Aufgaben“) wird die Firma im Formular gewählt */
  bezug: AufgabeBezug | null;
  /** zusätzliche Personen zur Auswahl (z. B. Ansprechpartner der Projektbeteiligten) */
  personen?: readonly { id: number; name: string }[];
  schliessen: () => void;
  gespeichert: () => void;
}) {
  const { t } = useTranslation();
  const titel = aufgabe ? t('aufgaben.bearbeitenTitel') : t('aufgaben.neuTitel');
  return (
    <Modal opened={offen} onClose={schliessen} title={titel} centered size="lg">
      {offen && (
        <Formular
          key={aufgabe?.id ?? 'neu'}
          aufgabe={aufgabe}
          bezug={bezug}
          personen={personen}
          abbrechen={schliessen}
          gespeichert={gespeichert}
        />
      )}
    </Modal>
  );
}

function Formular({
  aufgabe,
  bezug,
  personen,
  abbrechen,
  gespeichert,
}: {
  aufgabe: Aufgabe | null;
  bezug: AufgabeBezug | null;
  personen: readonly { id: number; name: string }[];
  abbrechen: () => void;
  gespeichert: () => void;
}) {
  const { t } = useTranslation();
  const { benutzer } = useAuth();
  const [werte, setWerte] = useState<Werte>(() => werteAus(aufgabe, benutzer?.id));
  const [firma, setFirma] = useState<FirmaKurz | null>(null);
  const [pflicht, setPflicht] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const mitFirmaWahl = !aufgabe && !bezug;
  const firmaId = aufgabe?.firma?.id ?? bezug?.firma_id ?? firma?.id ?? null;

  const verkaeufer = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));
  const ansprechpartner = useAnfrage(firmaId ? `aufgabe-ap|${firmaId}` : null, (signal) =>
    ansprechpartnerLaden(firmaId ?? 0, signal),
  );

  const personOptionen = new Map<number, string>();
  for (const p of personen) personOptionen.set(p.id, p.name);
  for (const a of ansprechpartner.daten ?? []) personOptionen.set(a.person.id, a.person.name);
  if (aufgabe?.person) personOptionen.set(aufgabe.person.id, aufgabe.person.name);

  const verantwortlichOptionen = new Map<string, string>();
  if (benutzer) verantwortlichOptionen.set(String(benutzer.id), `${benutzer.name} (${benutzer.kuerzel})`);
  for (const b of verkaeufer.daten ?? []) verantwortlichOptionen.set(String(b.id), `${b.name} (${b.kuerzel})`);
  if (aufgabe) verantwortlichOptionen.set(String(aufgabe.verantwortlich.id), `${aufgabe.verantwortlich.name} (${aufgabe.verantwortlich.kuerzel})`);

  const server = feldFehler(fehler);
  const code = fehlerCode(fehler);
  const feld = (name: string): string | undefined => {
    if (pflicht[name]) return t(pflicht[name]);
    if (server[name]) return server[name];
    if (name === 'beginn' && code === 'beginn_fehlt') return t('fehler.api.beginn_fehlt');
    if (name === 'ende' && code === 'zeitraum_ungueltig') return t('fehler.api.zeitraum_ungueltig');
    return undefined;
  };

  function setzen(a: Partial<Werte>) {
    setWerte((alt) => ({ ...alt, ...a }));
    setPflicht({});
  }

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu = aufgabePruefen(werte, mitFirmaWahl, firma);
    setPflicht(neu);
    if (Object.keys(neu).length > 0) return;
    setSendet(true);
    setFehler(null);
    try {
      const daten = datenAus(werte);
      if (aufgabe) {
        await aufgabeAendern(aufgabe.id, daten);
      } else {
        await aufgabeAnlegen({
          ...daten,
          projekt_id: bezug?.projekt_id ?? null,
          firma_id: bezug?.firma_id ?? firma?.id ?? null,
        });
      }
      gespeichert();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const termin = werte.art === 'termin';
  return (
    <form onSubmit={(e) => void absenden(e)} noValidate>
      <Stack gap="sm">
        <SegmentedControl
          value={werte.art}
          onChange={(v) => setzen({ art: v === 'termin' ? 'termin' : 'aufgabe' })}
          data={[
            { value: 'aufgabe', label: t('aufgaben.art.aufgabe') },
            { value: 'termin', label: t('aufgaben.art.termin') },
          ]}
          aria-label={t('aufgaben.artWaehlen')}
        />
        {mitFirmaWahl && (
          <Stack gap={2}>
            <FirmaWahl wert={firma} aendern={(f) => { setFirma(f); setPflicht({}); }} label={t('aufgaben.felder.firma')} />
            {pflicht.firma && (
              <Text size="xs" c="red.7">
                {t(pflicht.firma)}
              </Text>
            )}
          </Stack>
        )}
        <TextInput label={t('aufgaben.felder.titel')} value={werte.titel} onChange={(e) => setzen({ titel: e.currentTarget.value })} error={feld('titel')} withAsterisk />
        {termin ? (
          <>
            <SimpleGrid cols={2} spacing="sm">
              <TextInput type="date" label={t('aufgaben.felder.beginnDatum')} value={werte.beginn_datum} onChange={(e) => setzen({ beginn_datum: e.currentTarget.value })} error={feld('beginn')} withAsterisk />
              <TextInput type="time" label={t('aufgaben.felder.beginnZeit')} value={werte.beginn_zeit} onChange={(e) => setzen({ beginn_zeit: e.currentTarget.value })} />
              <TextInput type="date" label={t('aufgaben.felder.endeDatum')} value={werte.ende_datum} onChange={(e) => setzen({ ende_datum: e.currentTarget.value })} error={feld('ende')} />
              <TextInput type="time" label={t('aufgaben.felder.endeZeit')} value={werte.ende_zeit} onChange={(e) => setzen({ ende_zeit: e.currentTarget.value })} />
            </SimpleGrid>
            <TextInput label={t('aufgaben.felder.ort')} value={werte.ort} onChange={(e) => setzen({ ort: e.currentTarget.value })} />
          </>
        ) : (
          <TextInput type="date" label={t('aufgaben.felder.faelligAm')} value={werte.faellig_am} onChange={(e) => setzen({ faellig_am: e.currentTarget.value })} error={feld('faellig_am')} />
        )}
        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
          <NativeSelect
            label={t('aufgaben.felder.verantwortlich')}
            data={[...verantwortlichOptionen].map(([id, name]) => ({ value: id, label: name }))}
            value={werte.verantwortlich_id}
            onChange={(e) => setzen({ verantwortlich_id: e.currentTarget.value })}
            error={feld('verantwortlich_id')}
          />
          <NativeSelect
            label={t('aufgaben.felder.person')}
            data={[{ value: '', label: t('allgemein.keineAngabe') }, ...[...personOptionen].map(([id, name]) => ({ value: String(id), label: name }))]}
            value={werte.person_id}
            onChange={(e) => setzen({ person_id: e.currentTarget.value })}
            error={feld('person_id')}
          />
        </SimpleGrid>
        <Textarea label={t('aufgaben.felder.beschreibung')} value={werte.beschreibung} onChange={(e) => setzen({ beschreibung: e.currentTarget.value })} autosize minRows={2} />
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet}>
            {t('aufgaben.speichern')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

// [R-03] [R-02] [T-04] Eigene Felder (§14.3, §14.8; Vertrag Block R, R2; Recht felder.verwalten). Je Objekt eine Liste
// mit Bezeichnung, Code, Datentyp, Liste, Pflicht, aktiv, Sortierung (Pfeile). „Feld anlegen“: Code wird aus der
// Bezeichnung vorgeschlagen; bei Auswahl die Liste oder „neue Liste anlegen“. Nach der Anlage sind Objekt, Code,
// Datentyp und Liste gesperrt. Löschen nur ohne Werte, sonst deaktivieren. Codes mit ek_, marge, materialmarge,
// faktor sind reserviert (R-02), Spaltennamen prüft der Server (422 feldcode_reserviert).
import { ActionIcon, Alert, Badge, Button, Card, Checkbox, Group, Loader, Modal, NativeSelect, Stack, Switch, Text, TextInput } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconArrowDown, IconArrowUp, IconLock, IconPencil, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import {
  auswahllisteAnlegen,
  auswahllistenAlleLaden,
  FELD_DATENTYPEN,
  FELD_OBJEKTE,
  felddefinitionAendern,
  felddefinitionAnlegen,
  felddefinitionenLaden,
  felddefinitionLoeschen,
  type FeldDatentyp,
  type FeldDefinition,
  type FeldObjekt,
} from '../../api/verwaltung';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { fehlerCode, feldFehler } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { CODE_MUSTER, codeVorschlag } from './Auswahllisten';

export const OBJEKT_TEXT: Readonly<Record<FeldObjekt, string>> = {
  firma: 'verwaltung.felder.objekte.firma',
  person: 'verwaltung.felder.objekte.person',
  beschaeftigung: 'verwaltung.felder.objekte.beschaeftigung',
  projekt: 'verwaltung.felder.objekte.projekt',
  angebot: 'verwaltung.felder.objekte.angebot',
  bestellung: 'verwaltung.felder.objekte.bestellung',
  lead: 'verwaltung.felder.objekte.lead',
};

export const DATENTYP_TEXT: Readonly<Record<FeldDatentyp, string>> = {
  text: 'verwaltung.felder.datentypen.text',
  zahl: 'verwaltung.felder.datentypen.zahl',
  datum: 'verwaltung.felder.datentypen.datum',
  ja_nein: 'verwaltung.felder.datentypen.ja_nein',
  auswahl: 'verwaltung.felder.datentypen.auswahl',
  mehrfachauswahl: 'verwaltung.felder.datentypen.mehrfachauswahl',
};

/** [R-02] Reservierte Vorsilben (EK-Felder erkennen die Ausgabe-Filter am Namen). */
export function codeReserviert(code: string): boolean {
  return /^(ek_|marge|materialmarge|faktor)/.test(code);
}

const NEUE_LISTE = '__neu__';
const mitListe = (d: string) => d === 'auswahl' || d === 'mehrfachauswahl';

function FeldAnlegen({ objekt, fertig, abbrechen }: { objekt: FeldObjekt; fertig: () => void; abbrechen: () => void }) {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const auswahl = useAuswahl();
  const listen = useAnfrage('auswahllisten-verwaltung', (signal) => auswahllistenAlleLaden(signal));
  const [bezeichnung, setBezeichnung] = useState('');
  const [code, setCode] = useState('');
  const [codeBeruehrt, setCodeBeruehrt] = useState(false);
  const [datentyp, setDatentyp] = useState<FeldDatentyp>('text');
  const [liste, setListe] = useState('');
  const [neueListeName, setNeueListeName] = useState('');
  const [neueListeCode, setNeueListeCode] = useState('');
  const [pflicht, setPflicht] = useState(false);
  const [pruef, setPruef] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function speichern(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const p: Record<string, string> = {};
    if (!bezeichnung.trim()) p.bezeichnung = t('verwaltung.benutzer.pflicht');
    if (!CODE_MUSTER.test(code) || code.length > 40) p.code = t('verwaltung.listen.codeMuster');
    else if (codeReserviert(code)) p.code = t('verwaltung.felder.codeReserviert');
    if (mitListe(datentyp) && !liste) p.auswahlliste = t('verwaltung.felder.listeWaehlen');
    if (liste === NEUE_LISTE && mitListe(datentyp)) {
      if (!neueListeName.trim()) p.neueListeName = t('verwaltung.benutzer.pflicht');
      if (!CODE_MUSTER.test(neueListeCode)) p.neueListeCode = t('verwaltung.listen.codeMuster');
    }
    setPruef(p);
    if (Object.keys(p).length > 0) return;
    setSendet(true);
    setFehler(null);
    try {
      let listenCode: string | null = mitListe(datentyp) ? liste : null;
      if (listenCode === NEUE_LISTE) {
        const neu = await auswahllisteAnlegen(neueListeCode, neueListeName.trim());
        listenCode = neu.code;
        // Liste existiert jetzt; bei einem späteren Fehler nicht erneut anlegen
        setListe(neu.code);
        listen.neuLaden();
        auswahl.neuLaden();
      }
      await felddefinitionAnlegen({ objekt, code, bezeichnung: bezeichnung.trim(), datentyp, auswahlliste: listenCode, pflicht });
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const fc = fehlerCode(fehler);
  const server = feldFehler(fehler);
  const codeFehler =
    pruef.code ??
    (fc === 'feldcode_reserviert' ? t('fehler.api.feldcode_reserviert') : fc === 'feld_vorhanden' ? t('fehler.api.feld_vorhanden') : server.code);
  return (
    <Modal opened onClose={abbrechen} title={t('verwaltung.felder.anlegenFuer', { objekt: t(OBJEKT_TEXT[objekt]) })} fullScreen={istHandy} centered size="lg">
      <form onSubmit={(e) => void speichern(e)} noValidate>
        <Stack gap="sm">
          <TextInput
            label={t('verwaltung.felder.bezeichnung')}
            value={bezeichnung}
            required
            maxLength={100}
            error={pruef.bezeichnung ?? server.bezeichnung}
            onChange={(e) => {
              const wert = e.currentTarget.value;
              setBezeichnung(wert);
              if (!codeBeruehrt) setCode(codeVorschlag(wert));
            }}
          />
          <TextInput
            label={t('verwaltung.felder.code')}
            description={t('verwaltung.felder.codeHinweis')}
            value={code}
            required
            maxLength={40}
            error={codeFehler}
            onChange={(e) => {
              setCodeBeruehrt(true);
              setCode(e.currentTarget.value);
            }}
          />
          <NativeSelect
            label={t('verwaltung.felder.datentyp')}
            value={datentyp}
            onChange={(e) => setDatentyp(e.currentTarget.value as FeldDatentyp)}
            data={FELD_DATENTYPEN.map((d) => ({ value: d, label: t(DATENTYP_TEXT[d]) }))}
          />
          {mitListe(datentyp) && (
            <NativeSelect
              label={t('verwaltung.felder.auswahlliste')}
              value={liste}
              required
              onChange={(e) => setListe(e.currentTarget.value)}
              error={pruef.auswahlliste ?? (fc === 'auswahlliste_unbekannt' ? t('fehler.api.auswahlliste_unbekannt') : server.auswahlliste)}
              data={[
                { value: '', label: t('allgemein.bitteWaehlen') },
                ...[...(listen.daten ?? [])]
                  .sort((a, b) => a.bezeichnung.localeCompare(b.bezeichnung, 'de'))
                  .map((l) => ({ value: l.code, label: l.bezeichnung })),
                { value: NEUE_LISTE, label: t('verwaltung.felder.neueListe') },
              ]}
            />
          )}
          {mitListe(datentyp) && liste === NEUE_LISTE && (
            <Group grow align="flex-start">
              <TextInput
                label={t('verwaltung.felder.neueListeName')}
                value={neueListeName}
                required
                error={pruef.neueListeName}
                onChange={(e) => {
                  const wert = e.currentTarget.value;
                  setNeueListeName(wert);
                  setNeueListeCode(codeVorschlag(wert));
                }}
              />
              <TextInput
                label={t('verwaltung.felder.neueListeCode')}
                value={neueListeCode}
                required
                error={pruef.neueListeCode ?? (fc === 'liste_vorhanden' ? t('fehler.api.liste_vorhanden') : undefined)}
                onChange={(e) => setNeueListeCode(e.currentTarget.value)}
              />
            </Group>
          )}
          <Checkbox label={t('verwaltung.felder.pflicht')} description={t('verwaltung.felder.pflichtHinweis')} checked={pflicht} onChange={(e) => setPflicht(e.currentTarget.checked)} />
          <Alert color="gray" variant="light" icon={<IconLock size={16} />}>
            {t('verwaltung.felder.sperreHinweis')}
          </Alert>
          {!['feldcode_reserviert', 'feld_vorhanden', 'liste_vorhanden', 'auswahlliste_unbekannt'].includes(fc ?? '') && <Fehlerhinweis fehler={fehler} />}
          <Group justify="flex-end">
            <Button variant="default" onClick={abbrechen}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button type="submit" loading={sendet}>
              {t('verwaltung.felder.anlegen')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function FeldBearbeiten({ feld, fertig, abbrechen }: { feld: FeldDefinition; fertig: () => void; abbrechen: () => void }) {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [bezeichnung, setBezeichnung] = useState(feld.bezeichnung);
  const [it, setIt] = useState(feld.uebersetzungen?.it ?? '');
  const [pflicht, setPflicht] = useState(feld.pflicht);
  const [pruef, setPruef] = useState<string | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function speichern(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!bezeichnung.trim()) {
      setPruef(t('verwaltung.benutzer.pflicht'));
      return;
    }
    const daten: { bezeichnung?: string; uebersetzungen?: Record<string, string>; pflicht?: boolean } = {};
    if (bezeichnung.trim() !== feld.bezeichnung) daten.bezeichnung = bezeichnung.trim();
    if (it.trim() !== (feld.uebersetzungen?.it ?? '')) {
      const rest = Object.fromEntries(Object.entries(feld.uebersetzungen ?? {}).filter(([k]) => k !== 'it'));
      daten.uebersetzungen = it.trim() ? { ...rest, it: it.trim() } : rest;
    }
    if (pflicht !== feld.pflicht) daten.pflicht = pflicht;
    if (Object.keys(daten).length === 0) {
      abbrechen();
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      await felddefinitionAendern(feld.id, daten);
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Modal opened onClose={abbrechen} title={t('verwaltung.felder.bearbeitenVon', { feld: feld.bezeichnung })} fullScreen={istHandy} centered>
      <form onSubmit={(e) => void speichern(e)} noValidate>
        <Stack gap="sm">
          <TextInput label={t('verwaltung.felder.bezeichnung')} value={bezeichnung} required maxLength={100} error={pruef ?? feldFehler(fehler).bezeichnung} onChange={(e) => setBezeichnung(e.currentTarget.value)} />
          <TextInput label={t('verwaltung.listen.uebersetzungIt')} value={it} onChange={(e) => setIt(e.currentTarget.value)} />
          <Checkbox label={t('verwaltung.felder.pflicht')} description={t('verwaltung.felder.pflichtHinweis')} checked={pflicht} onChange={(e) => setPflicht(e.currentTarget.checked)} />
          <TextInput label={t('verwaltung.felder.code')} value={feld.code} disabled leftSection={<IconLock size={14} />} />
          <TextInput label={t('verwaltung.felder.datentyp')} value={t(DATENTYP_TEXT[feld.datentyp] ?? feld.datentyp)} disabled leftSection={<IconLock size={14} />} />
          {feld.auswahlliste && <TextInput label={t('verwaltung.felder.auswahlliste')} value={feld.auswahlliste} disabled leftSection={<IconLock size={14} />} />}
          <Text size="xs" c="dimmed" data-testid="sperre-hinweis">
            {t('verwaltung.felder.gesperrtWarum')}
          </Text>
          <Fehlerhinweis fehler={fehler} />
          <Group justify="flex-end">
            <Button variant="default" onClick={abbrechen}>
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

function FeldKarte({
  feld,
  position,
  anzahl,
  verschieben,
  bearbeiten,
  loeschen,
  geaendert,
}: {
  feld: FeldDefinition;
  position: number;
  anzahl: number;
  verschieben: (r: -1 | 1) => void;
  bearbeiten: () => void;
  loeschen: () => void;
  geaendert: () => void;
}) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const listenName = feld.auswahlliste ? auswahl.listen.find((l) => l.code === feld.auswahlliste)?.bezeichnung ?? feld.auswahlliste : null;

  async function aktivSetzen(aktiv: boolean) {
    setSendet(true);
    setFehler(null);
    try {
      await felddefinitionAendern(feld.id, { aktiv });
      geaendert();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid={`feld-${feld.code}`} style={{ opacity: feld.aktiv ? 1 : 0.7 }}>
      <Stack gap={6}>
        <Group justify="space-between" gap="xs" wrap="nowrap">
          <Stack gap={0} style={{ minWidth: 0 }}>
            <Group gap={6}>
              <Text fw={600} style={{ wordBreak: 'break-word' }}>
                {feld.bezeichnung}
              </Text>
              {feld.pflicht && (
                <Badge size="sm" color="orange" variant="light" style={{ textTransform: 'none' }}>
                  {t('verwaltung.felder.pflichtKurz')}
                </Badge>
              )}
              {!feld.aktiv && (
                <Badge size="sm" color="gray" variant="light" style={{ textTransform: 'none' }}>
                  {t('verwaltung.listen.inaktiv')}
                </Badge>
              )}
            </Group>
            <Text size="xs" c="dimmed" style={{ wordBreak: 'break-word' }}>
              {[feld.code, t(DATENTYP_TEXT[feld.datentyp] ?? feld.datentyp), listenName ? t('verwaltung.felder.listeText', { liste: listenName }) : null].filter(Boolean).join(' · ')}
            </Text>
            <Text size="xs" c="dimmed">
              {t('verwaltung.felder.anzahlWerte', { count: feld.anzahl_werte ?? 0, anzahl: feld.anzahl_werte ?? 0 })}
              {feld.pflicht && typeof feld.anzahl_ohne_wert === 'number' && feld.anzahl_ohne_wert > 0
                ? ` · ${t('verwaltung.felder.ohneWert', { anzahl: feld.anzahl_ohne_wert })}`
                : ''}
            </Text>
          </Stack>
          <Group gap={2} wrap="nowrap">
            <ActionIcon variant="subtle" disabled={position === 0} onClick={() => verschieben(-1)} aria-label={t('verwaltung.listen.nachOben', { wert: feld.bezeichnung })}>
              <IconArrowUp size={16} />
            </ActionIcon>
            <ActionIcon variant="subtle" disabled={position === anzahl - 1} onClick={() => verschieben(1)} aria-label={t('verwaltung.listen.nachUnten', { wert: feld.bezeichnung })}>
              <IconArrowDown size={16} />
            </ActionIcon>
            <ActionIcon variant="subtle" onClick={bearbeiten} aria-label={t('verwaltung.felder.bearbeitenVon', { feld: feld.bezeichnung })}>
              <IconPencil size={16} />
            </ActionIcon>
            {(feld.anzahl_werte ?? 0) === 0 && (
              <ActionIcon variant="subtle" color="red" onClick={loeschen} aria-label={t('verwaltung.felder.loeschenVon', { feld: feld.bezeichnung })}>
                <IconTrash size={16} />
              </ActionIcon>
            )}
          </Group>
        </Group>
        <Switch
          size="sm"
          checked={feld.aktiv}
          disabled={sendet}
          onChange={(e) => void aktivSetzen(e.currentTarget.checked)}
          label={t('verwaltung.listen.aktivVon', { wert: feld.bezeichnung })}
        />
        <Fehlerhinweis fehler={fehler} />
      </Stack>
    </Card>
  );
}

export function EigeneFelder() {
  const { t } = useTranslation();
  const [objekt, setObjekt] = useState<FeldObjekt>('firma');
  const [dialog, setDialog] = useState<'neu' | FeldDefinition | null>(null);
  const [loeschen, setLoeschen] = useState<FeldDefinition | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const anfrage = useAnfrage(`felddefinitionen|${objekt}`, (signal) => felddefinitionenLaden(objekt, false, signal));
  const felder = [...(anfrage.daten ?? [])].filter((f) => f.objekt === objekt).sort((a, b) => a.sortierung - b.sortierung || a.code.localeCompare(b.code));

  /** Neue Reihenfolge: Sortierung 10, 20, 30 … per PATCH, nur wo sie sich ändert. */
  async function verschieben(i: number, richtung: -1 | 1) {
    const reihe = [...felder];
    const a = reihe[i];
    const b = reihe[i + richtung];
    if (!a || !b) return;
    reihe[i] = b;
    reihe[i + richtung] = a;
    setFehler(null);
    try {
      for (const [index, f] of reihe.entries()) {
        const sortierung = (index + 1) * 10;
        if (f.sortierung !== sortierung) await felddefinitionAendern(f.id, { sortierung });
      }
    } catch (err) {
      setFehler(err);
    }
    anfrage.neuLaden();
  }

  async function loeschenBestaetigt(f: FeldDefinition) {
    setSendet(true);
    setFehler(null);
    try {
      await felddefinitionLoeschen(f.id);
      setLoeschen(null);
      anfrage.neuLaden();
    } catch (err) {
      setFehler(err);
      setLoeschen(null);
      anfrage.neuLaden();
    } finally {
      setSendet(false);
    }
  }

  return (
    <Stack gap="md" data-ansicht="felder">
      <Seitenkopf
        titel={t('ansichten.felder.titel')}
        aktionen={
          <Button leftSection={<IconPlus size={16} />} onClick={() => setDialog('neu')}>
            {t('verwaltung.felder.anlegen')}
          </Button>
        }
      />
      <Text size="sm" c="dimmed">
        {t('verwaltung.felder.hinweis')}
      </Text>
      <NativeSelect
        label={t('verwaltung.felder.objekt')}
        value={objekt}
        onChange={(e) => {
          setObjekt(e.currentTarget.value as FeldObjekt);
          setFehler(null);
        }}
        data={FELD_OBJEKTE.map((o) => ({ value: o, label: t(OBJEKT_TEXT[o]) }))}
        maw={360}
      />
      <Fehlerhinweis fehler={anfrage.fehler} />
      <Fehlerhinweis fehler={fehler} />
      {anfrage.laden && !anfrage.daten && <Loader aria-label={t('allgemein.laden')} />}
      {anfrage.daten && felder.length === 0 && <Text c="dimmed">{t('verwaltung.felder.leer')}</Text>}
      {felder.map((f, i) => (
        <FeldKarte
          key={f.id}
          feld={f}
          position={i}
          anzahl={felder.length}
          verschieben={(r) => void verschieben(i, r)}
          bearbeiten={() => setDialog(f)}
          loeschen={() => setLoeschen(f)}
          geaendert={anfrage.neuLaden}
        />
      ))}
      {dialog === 'neu' && (
        <FeldAnlegen
          objekt={objekt}
          abbrechen={() => setDialog(null)}
          fertig={() => {
            setDialog(null);
            anfrage.neuLaden();
          }}
        />
      )}
      {dialog !== null && dialog !== 'neu' && (
        <FeldBearbeiten
          feld={dialog}
          abbrechen={() => setDialog(null)}
          fertig={() => {
            setDialog(null);
            anfrage.neuLaden();
          }}
        />
      )}
      <Modal opened={loeschen !== null} onClose={() => setLoeschen(null)} title={t('verwaltung.felder.loeschen')} centered>
        {loeschen && (
          <Stack gap="sm">
            <Text size="sm">{t('verwaltung.felder.loeschenFrage', { feld: loeschen.bezeichnung })}</Text>
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setLoeschen(null)}>
                {t('allgemein.abbrechen')}
              </Button>
              <Button color="red" loading={sendet} onClick={() => void loeschenBestaetigt(loeschen)}>
                {t('verwaltung.felder.loeschen')}
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </Stack>
  );
}

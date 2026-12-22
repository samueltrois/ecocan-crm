// [P-18] Reklamationen und Garantiefälle im Projekt-Detail und im Firma-Detail: Liste (offene zuerst), anlegen und
// bearbeiten (Art, Kunde, Projekt, Lieferant, gemeldet am, Beschreibung, Status, Verantwortlicher), Dokumente zur
// Reklamation über die bestehende Ablage (reklamation_id). Schreiben mit projekt.bearbeiten (§11.9), auch in der Firma.
// Block B [P-18]: Auswahl der Lieferung (GET /lieferungen?firma_id=&projekt_id=) mit Lieferdatum, Lieferschein, Bestellnummer
// und Garantieende. Mit Lieferung sind Projekt und Lieferant gesperrt und kommen aus der Lieferung (§13.9); sie werden
// dann nicht gesendet. Bei einem Garantiefall außerhalb der Garantie ein Hinweis (abgelehnt wird nicht).
import { Alert, Anchor, Badge, Button, Card, Group, Loader, Modal, NativeSelect, SegmentedControl, SimpleGrid, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { IconFiles, IconPencil, IconPlus } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { lieferungenLaden } from '../../api/bestellungen';
import { benutzerAuswahlLaden } from '../../api/prio2';
import { reklamationAendern, reklamationAnlegen, reklamationenLaden } from '../../api/projektarbeit';
import { firmaProjekteLaden } from '../../api/projekte';
import type { Reklamation, ReklamationAenderung, ReklamationArt, ReklamationNeu, ReklamationStatus } from '../../api/typen';
import type { Lieferung } from '../../api/typenBestellung';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { datumAnzeigen, lokalesDatum } from '../../werkzeuge/datum';
import { feldFehler } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { DokumentAblage, dokumentRecht } from '../firma/Dokumente';

const RECHT = 'projekt.bearbeiten';
const ARTEN: readonly ReklamationArt[] = ['reklamation', 'garantiefall'];
const STATUS: readonly ReklamationStatus[] = ['offen', 'in_bearbeitung', 'erledigt', 'abgelehnt'];
const ART_SCHLUESSEL: Readonly<Record<ReklamationArt, string>> = {
  reklamation: 'reklamationen.art.reklamation',
  garantiefall: 'reklamationen.art.garantiefall',
};
const STATUS_SCHLUESSEL: Readonly<Record<ReklamationStatus, string>> = {
  offen: 'reklamationen.status.offen',
  in_bearbeitung: 'reklamationen.status.in_bearbeitung',
  erledigt: 'reklamationen.status.erledigt',
  abgelehnt: 'reklamationen.status.abgelehnt',
};
const STATUS_FARBE: Readonly<Record<ReklamationStatus, string>> = {
  offen: 'orange',
  in_bearbeitung: 'blue',
  erledigt: 'green',
  abgelehnt: 'gray',
};

/** Bezug der Liste: Projekt (Kunde = Auftraggeber vorgewählt) oder Firma (Kunde fest). */
export type ReklamationBezug =
  | { projekt: { id: number; nummer: string; name: string }; kunde: FirmaKurz | null }
  | { firma: FirmaKurz };

interface Werte {
  art: ReklamationArt;
  firma: FirmaKurz | null;
  projekt_id: string;
  lieferant: FirmaKurz | null;
  lieferung_id: string;
  gemeldet_am: string;
  beschreibung: string;
  status: ReklamationStatus;
  verantwortlich_id: string;
}

/** Angaben einer Lieferung für Auswahl und Anzeige (aus GET /lieferungen oder aus der Reklamation). */
interface LieferungInfo {
  id: number;
  lieferdatum: string;
  lieferschein_nr: string | null;
  bestellnummer: string;
  garantie_bis: string;
  garantie_monate: number | null;
  projekt: { id: number; nummer: string; name: string } | null;
  lieferant: FirmaKurz | null;
}

function infoAus(l: Lieferung): LieferungInfo {
  return {
    id: l.id,
    lieferdatum: l.lieferdatum,
    lieferschein_nr: l.lieferschein_nr,
    bestellnummer: l.bestellung.nummer,
    garantie_bis: l.garantie_bis,
    garantie_monate: l.garantie_monate,
    projekt: l.projekt,
    lieferant: l.bestellung.lieferant,
  };
}

/** [P-18] außerhalb der Garantie: 0 Monate oder gemeldet nach dem Garantieende. */
function ausserhalbGarantie(l: LieferungInfo, gemeldet: string): boolean {
  return l.garantie_monate === 0 || (gemeldet !== '' && gemeldet > l.garantie_bis);
}

function werteAus(r: Reklamation | null, bezug: ReklamationBezug, eigeneId: string | null): Werte {
  if (r) {
    return {
      art: r.art,
      firma: r.firma,
      projekt_id: r.projekt ? String(r.projekt.id) : '',
      lieferant: r.lieferant,
      lieferung_id: r.lieferung_id ? String(r.lieferung_id) : '',
      gemeldet_am: r.gemeldet_am,
      beschreibung: r.beschreibung,
      status: r.status,
      verantwortlich_id: r.verantwortlich ? String(r.verantwortlich.id) : '',
    };
  }
  return {
    art: 'reklamation',
    firma: 'firma' in bezug ? bezug.firma : bezug.kunde,
    projekt_id: 'projekt' in bezug ? String(bezug.projekt.id) : '',
    lieferant: null,
    lieferung_id: '',
    gemeldet_am: lokalesDatum(),
    beschreibung: '',
    status: 'offen',
    verantwortlich_id: eigeneId ?? '',
  };
}

function datenAus(w: Werte): Omit<ReklamationNeu, 'firma_id'> & { firma_id: number | null } {
  // [P-18] Mit Lieferung: Projekt und Lieferant nicht senden (kommen aus der Lieferung, §13.9)
  const bezug = w.lieferung_id
    ? { lieferung_id: Number(w.lieferung_id) }
    : { projekt_id: w.projekt_id ? Number(w.projekt_id) : null, lieferant_firma_id: w.lieferant?.id ?? null };
  return {
    art: w.art,
    firma_id: w.firma?.id ?? null,
    ...bezug,
    gemeldet_am: w.gemeldet_am || null,
    beschreibung: w.beschreibung.trim(),
    status: w.status,
    verantwortlich_id: w.verantwortlich_id ? Number(w.verantwortlich_id) : null,
  };
}

function Formular({
  r,
  bezug,
  fertig,
  abbrechen,
}: {
  r: Reklamation | null;
  bezug: ReklamationBezug;
  fertig: () => void;
  abbrechen: () => void;
}) {
  const { t, i18n } = useTranslation();
  const { benutzer } = useAuth();
  const [start] = useState<Werte>(() => werteAus(r, bezug, benutzer ? String(benutzer.id) : null));
  const [werte, setWerte] = useState<Werte>(start);
  const [pruef, setPruef] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const personen = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));
  const firmaId = werte.firma?.id ?? null;
  // Projekt wählbar, wenn die Liste zur Firma gehört (im Projekt steht es fest)
  const projektWahl = 'firma' in bezug;
  const projekte = useAnfrage(projektWahl && firmaId ? `firma-projekte|${firmaId}` : null, (signal) => firmaProjekteLaden(firmaId ?? 0, signal));
  const projektFilter = 'projekt' in bezug ? bezug.projekt.id : undefined;
  const lieferungen = useAnfrage(firmaId ? `rekl-lieferungen|${firmaId}|${projektFilter ?? ''}` : null, (signal) =>
    lieferungenLaden({ firma_id: firmaId, projekt_id: projektFilter, pro_seite: 100 }, signal),
  );
  const server = feldFehler(fehler);
  const feld = (name: string) => (pruef[name] ? t(pruef[name] ?? '') : server[name]);
  const setzen = (a: Partial<Werte>) => {
    setWerte((alt) => ({ ...alt, ...a }));
    setPruef((alt) => Object.fromEntries(Object.entries(alt).filter(([k]) => !(k in a))));
  };

  const lieferungInfos = new Map<string, LieferungInfo>();
  for (const l of lieferungen.daten?.eintraege ?? []) lieferungInfos.set(String(l.id), infoAus(l));
  if (r?.lieferung && !lieferungInfos.has(String(r.lieferung.id))) {
    lieferungInfos.set(String(r.lieferung.id), {
      id: r.lieferung.id,
      lieferdatum: r.lieferung.lieferdatum,
      lieferschein_nr: r.lieferung.lieferschein_nr,
      bestellnummer: r.lieferung.bestellung.nummer,
      garantie_bis: r.lieferung.garantie_bis,
      garantie_monate: null,
      projekt: r.projekt,
      lieferant: r.lieferant,
    });
  }
  const gewaehlteLieferung = werte.lieferung_id ? (lieferungInfos.get(werte.lieferung_id) ?? null) : null;
  const lieferungText = (l: LieferungInfo) =>
    t('reklamationen.lieferungOption', {
      datum: datumAnzeigen(l.lieferdatum, i18n.language),
      lieferschein: l.lieferschein_nr ?? '–',
      bestellung: l.bestellnummer,
      garantie: datumAnzeigen(l.garantie_bis, i18n.language),
    });
  const garantieHinweis = werte.art === 'garantiefall' && gewaehlteLieferung !== null && ausserhalbGarantie(gewaehlteLieferung, werte.gemeldet_am);

  const personOptionen = new Map<string, string>();
  if (benutzer) personOptionen.set(String(benutzer.id), `${benutzer.name} (${benutzer.kuerzel})`);
  for (const b of personen.daten ?? []) personOptionen.set(String(b.id), `${b.name} (${b.kuerzel})`);
  if (r?.verantwortlich) personOptionen.set(String(r.verantwortlich.id), `${r.verantwortlich.name} (${r.verantwortlich.kuerzel})`);
  const projektOptionen = new Map<string, string>();
  for (const p of projekte.daten ?? []) projektOptionen.set(String(p.projekt_id), `${p.nummer} ${p.name}`);
  if (r?.projekt) projektOptionen.set(String(r.projekt.id), `${r.projekt.nummer} ${r.projekt.name}`);

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu: Record<string, string> = {};
    if (!werte.firma) neu.firma_id = 'reklamationen.pflicht.firma';
    if (!werte.beschreibung.trim()) neu.beschreibung = 'reklamationen.pflicht.beschreibung';
    if (!werte.gemeldet_am) neu.gemeldet_am = 'reklamationen.pflicht.gemeldet';
    setPruef(neu);
    if (Object.keys(neu).length > 0) return;
    const daten = datenAus(werte);
    setSendet(true);
    setFehler(null);
    try {
      if (r) {
        const alt = datenAus(start);
        const aenderung = Object.fromEntries(
          Object.entries(daten).filter(([k, v]) => alt[k as keyof typeof alt] !== v),
        ) as ReklamationAenderung;
        // [P-18] Lieferung entfernt: ausdrücklich null senden (Projekt und Lieferant übernimmt die API)
        if (!werte.lieferung_id && start.lieferung_id) aenderung.lieferung_id = null;
        if (Object.keys(aenderung).length > 0) await reklamationAendern(r.id, aenderung);
      } else {
        await reklamationAnlegen({ ...daten, firma_id: daten.firma_id ?? 0 });
      }
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <form onSubmit={(e) => void absenden(e)} noValidate data-testid="reklamation-formular">
      <Stack gap="sm">
        <SegmentedControl
          value={werte.art}
          onChange={(v) => setzen({ art: v as ReklamationArt })}
          data={ARTEN.map((a) => ({ value: a, label: t(ART_SCHLUESSEL[a]) }))}
          aria-label={t('reklamationen.felder.art')}
        />
        <FirmaWahl
          wert={werte.firma}
          aendern={(firma) => setzen({ firma, lieferung_id: '', ...(projektWahl ? { projekt_id: '' } : {}) })}
          label={t('reklamationen.felder.firma')}
          gesperrt={'firma' in bezug && !r}
        />
        {feld('firma_id') && (
          <Text size="sm" c="red" role="alert">
            {feld('firma_id')}
          </Text>
        )}
        {firmaId !== null && (
          <NativeSelect
            label={t('reklamationen.felder.lieferung')}
            description={t('reklamationen.lieferungHinweis')}
            data={[
              { value: '', label: t('reklamationen.ohneLieferung') },
              ...[...lieferungInfos.values()].map((l) => ({ value: String(l.id), label: lieferungText(l) })),
            ]}
            value={werte.lieferung_id}
            onChange={(e) => setzen({ lieferung_id: e.currentTarget.value })}
            error={feld('lieferung_id')}
          />
        )}
        {gewaehlteLieferung && (
          <Alert color="gray" variant="light" data-testid="aus-lieferung">
            <Text size="sm">
              {t('reklamationen.ausLieferung', {
                projekt: gewaehlteLieferung.projekt ? `${gewaehlteLieferung.projekt.nummer} ${gewaehlteLieferung.projekt.name}` : t('reklamationen.ohneProjekt'),
                lieferant: gewaehlteLieferung.lieferant?.name ?? '–',
              })}
            </Text>
            <Text size="sm" data-testid="rekl-garantie-bis">
              {t('reklamationen.garantieBis', { datum: datumAnzeigen(gewaehlteLieferung.garantie_bis, i18n.language) })}
            </Text>
          </Alert>
        )}
        {garantieHinweis && (
          <Alert color="orange" variant="light" role="status" data-testid="ausserhalb-garantie">
            {t('reklamationen.ausserhalbGarantie')}
          </Alert>
        )}
        {projektWahl && firmaId !== null && !gewaehlteLieferung && (
          <NativeSelect
            label={t('reklamationen.felder.projekt')}
            data={[{ value: '', label: t('reklamationen.ohneProjekt') }, ...[...projektOptionen].map(([value, label]) => ({ value, label }))]}
            value={werte.projekt_id}
            onChange={(e) => setzen({ projekt_id: e.currentTarget.value })}
            error={feld('projekt_id')}
          />
        )}
        <Textarea
          label={t('reklamationen.felder.beschreibung')}
          autosize
          minRows={2}
          value={werte.beschreibung}
          onChange={(e) => setzen({ beschreibung: e.currentTarget.value })}
          error={feld('beschreibung')}
          withAsterisk
        />
        {!gewaehlteLieferung && (
          <FirmaWahl wert={werte.lieferant} aendern={(lieferant) => setzen({ lieferant })} label={t('reklamationen.felder.lieferant')} />
        )}
        {feld('lieferant_firma_id') && (
          <Text size="sm" c="red" role="alert">
            {feld('lieferant_firma_id')}
          </Text>
        )}
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <TextInput type="date" label={t('reklamationen.felder.gemeldetAm')} value={werte.gemeldet_am} onChange={(e) => setzen({ gemeldet_am: e.currentTarget.value })} error={feld('gemeldet_am')} withAsterisk />
          <NativeSelect
            label={t('reklamationen.felder.status')}
            data={STATUS.map((s) => ({ value: s, label: t(STATUS_SCHLUESSEL[s]) }))}
            value={werte.status}
            onChange={(e) => setzen({ status: e.currentTarget.value as ReklamationStatus })}
            withAsterisk
          />
          <NativeSelect
            label={t('reklamationen.felder.verantwortlich')}
            data={[{ value: '', label: t('allgemein.keineAngabe') }, ...[...personOptionen].map(([value, label]) => ({ value, label }))]}
            value={werte.verantwortlich_id}
            onChange={(e) => setzen({ verantwortlich_id: e.currentTarget.value })}
            error={feld('verantwortlich_id')}
          />
        </SimpleGrid>
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet}>
            {t('reklamationen.speichern')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

function Karte({
  r,
  bezug,
  darf,
  bearbeiten,
  geaendert,
}: {
  r: Reklamation;
  bezug: ReklamationBezug;
  darf: boolean;
  bearbeiten: (r: Reklamation) => void;
  geaendert: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [dokumenteOffen, setDokumenteOffen] = useState(false);
  const dokBezug = { reklamation_id: r.id, projekt_id: r.projekt?.id ?? null, firma_id: r.firma.id };
  return (
    <Card
      withBorder
      padding="sm"
      radius="md"
      data-testid="reklamation"
      data-offen={r.offen ? 'true' : 'false'}
      style={r.offen ? { borderLeftWidth: 4, borderLeftColor: 'var(--mantine-color-orange-6)' } : undefined}
    >
      <Stack gap={4}>
        <Group justify="space-between" wrap="nowrap" align="flex-start" gap="xs">
          <Group gap={6} wrap="wrap">
            <Badge variant="light" color={r.art === 'garantiefall' ? 'grape' : 'red'}>
              {t(ART_SCHLUESSEL[r.art])}
            </Badge>
            <Text fw={600} style={{ wordBreak: 'break-word' }}>
              {r.beschreibung}
            </Text>
          </Group>
          {r.art === 'garantiefall' && r.in_garantie === false && (
            <Badge color="orange" variant="light" data-testid="badge-ausserhalb-garantie">
              {t('reklamationen.ausserhalbGarantieKurz')}
            </Badge>
          )}
          <Badge color={STATUS_FARBE[r.status]} variant="light">
            {t(STATUS_SCHLUESSEL[r.status])}
          </Badge>
        </Group>
        <Text size="sm" c="dimmed">
          {[
            t('reklamationen.gemeldetAm', { datum: datumAnzeigen(r.gemeldet_am, i18n.language) }),
            r.erledigt_am ? t('reklamationen.erledigtAm', { datum: datumAnzeigen(r.erledigt_am, i18n.language) }) : null,
            r.verantwortlich ? t('reklamationen.verantwortlichKurz', { kuerzel: r.verantwortlich.kuerzel }) : null,
          ]
            .filter(Boolean)
            .join(' · ')}
        </Text>
        <Group gap="xs" wrap="wrap">
          {!('firma' in bezug && bezug.firma.id === r.firma.id) && (
            <Text size="sm">
              <Text span c="dimmed">
                {t('reklamationen.felder.firma')}:
              </Text>{' '}
              <Anchor component={Link} to={`/firmen/${r.firma.id}`}>
                {r.firma.name}
              </Anchor>
            </Text>
          )}
          {r.projekt && !('projekt' in bezug) && (
            <Anchor component={Link} to={`/projekte/${r.projekt.id}`} size="sm">
              {r.projekt.nummer} {r.projekt.name}
            </Anchor>
          )}
          {r.lieferung && (
            <Text size="sm" data-testid="reklamation-lieferung">
              <Text span c="dimmed">
                {t('reklamationen.felder.lieferung')}:
              </Text>{' '}
              <Anchor component={Link} to={`/bestellungen/${r.lieferung.bestellung.id}?lieferung=${r.lieferung.id}`}>
                {t('reklamationen.lieferungKurz', {
                  datum: datumAnzeigen(r.lieferung.lieferdatum, i18n.language),
                  bestellung: r.lieferung.bestellung.nummer,
                })}
              </Anchor>{' '}
              {t('reklamationen.garantieBis', { datum: datumAnzeigen(r.lieferung.garantie_bis, i18n.language) })}
            </Text>
          )}
          {r.lieferant && (
            <Text size="sm">
              <Text span c="dimmed">
                {t('reklamationen.felder.lieferant')}:
              </Text>{' '}
              <Anchor component={Link} to={`/firmen/${r.lieferant.id}`}>
                {r.lieferant.name}
              </Anchor>
            </Text>
          )}
        </Group>
        <Group gap="xs" wrap="wrap">
          <Button
            size="sm"
            variant="light"
            leftSection={<IconFiles size={16} />}
            onClick={() => setDokumenteOffen((o) => !o)}
            aria-expanded={dokumenteOffen}
            aria-label={t('reklamationen.dokumenteFuer', { anzahl: r.dokumente, beschreibung: r.beschreibung })}
          >
            {t('reklamationen.dokumente', { anzahl: r.dokumente })}
          </Button>
          {darf && (
            <Button
              size="sm"
              variant="default"
              leftSection={<IconPencil size={16} />}
              onClick={() => bearbeiten(r)}
              aria-label={t('reklamationen.bearbeitenFuer', { beschreibung: r.beschreibung })}
            >
              {t('reklamationen.bearbeiten')}
            </Button>
          )}
        </Group>
        {dokumenteOffen && <DokumentAblage bezug={dokBezug} recht={dokumentRecht(dokBezug)} geaendert={geaendert} />}
      </Stack>
    </Card>
  );
}

export function Reklamationen({ bezug }: { bezug: ReklamationBezug }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const darf = hatEinesDerRechte([RECHT]);
  const filter = 'projekt' in bezug ? { projekt_id: bezug.projekt.id } : { firma_id: bezug.firma.id };
  const schluessel = 'projekt' in bezug ? `p${bezug.projekt.id}` : `f${bezug.firma.id}`;
  const liste = useAnfrage(`reklamationen|${schluessel}`, (signal) => reklamationenLaden({ ...filter, pro_seite: 100 }, signal));
  const [dialog, setDialog] = useState<{ r: Reklamation | null } | null>(null);
  const eintraege = liste.daten?.eintraege ?? [];

  return (
    <Stack gap="sm" data-testid="reklamationen">
      {darf && (
        <Button variant="light" leftSection={<IconPlus size={16} />} w="fit-content" onClick={() => setDialog({ r: null })}>
          {t('reklamationen.anlegen')}
        </Button>
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('reklamationen.leer')}</Text>}
      {eintraege.map((r) => (
        <Karte key={r.id} r={r} bezug={bezug} darf={darf} bearbeiten={(x) => setDialog({ r: x })} geaendert={liste.neuLaden} />
      ))}
      <Modal
        opened={dialog !== null}
        onClose={() => setDialog(null)}
        title={t(dialog?.r ? 'reklamationen.bearbeitenTitel' : 'reklamationen.anlegen')}
        centered
        size="lg"
      >
        {dialog && (
          <Formular
            key={dialog.r?.id ?? 'neu'}
            r={dialog.r}
            bezug={bezug}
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

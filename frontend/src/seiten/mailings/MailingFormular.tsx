// [K-19] Mailing anlegen bzw. ändern: Textvorlage, Betreff und Text mit Platzhaltern, Versandzeitpunkt,
// Zielgruppe (Firmentyp, Status, A/B/C, PLZ, Land, Betreuer, Funktion, nur Hauptkontakt, nur aktive Firmen).
import { Alert, Button, Checkbox, Code, Group, Paper, SimpleGrid, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { benutzerAuswahlLaden, mailingAendern, mailingAnlegen, platzhalterLaden, textvorlagenLaden } from '../../api/prio2';
import type { MailingAusgabe, MailingNeu, Zielgruppe } from '../../api/typen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

interface Werte {
  name: string;
  textvorlage_id: string;
  betreff: string;
  inhalt: string;
  geplant_fuer: string;
  firmentypen: string[];
  status: string[];
  klassifizierung: string[];
  plz: string;
  laender: string;
  betreuer: string[];
  funktion: string;
  nur_hauptkontakt: boolean;
  nur_aktive_firmen: boolean;
}

const liste = (text: string): string[] =>
  text
    .split(/[,;\s]+/)
    .map((x) => x.trim())
    .filter(Boolean);

/** ISO mit Zeitzone -> Wert für <input type="datetime-local"> (Ortszeit). */
function zuLokal(iso: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  const z = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}T${z(d.getHours())}:${z(d.getMinutes())}`;
}

function werteAus(m: MailingAusgabe | null): Werte {
  const z = m?.zielgruppe ?? {};
  return {
    name: m?.name ?? '',
    textvorlage_id: m?.textvorlage_id ? String(m.textvorlage_id) : '',
    betreff: m?.betreff ?? '',
    inhalt: m?.inhalt ?? '',
    geplant_fuer: zuLokal(m?.geplant_fuer ?? null),
    firmentypen: z.firmentypen ?? [],
    status: z.status ?? [],
    klassifizierung: z.klassifizierung ?? [],
    plz: (z.plz_beginnt_mit ?? []).join(', '),
    laender: (z.laender ?? []).join(', '),
    betreuer: (z.betreuer_ids ?? []).map(String),
    funktion: z.funktion_enthaelt ?? '',
    nur_hauptkontakt: z.nur_hauptkontakt ?? false,
    nur_aktive_firmen: z.nur_aktive_firmen ?? true,
  };
}

export function zielgruppeAus(w: Werte): Zielgruppe {
  const z: Zielgruppe = { nur_hauptkontakt: w.nur_hauptkontakt, nur_aktive_firmen: w.nur_aktive_firmen };
  if (w.firmentypen.length) z.firmentypen = w.firmentypen;
  if (w.status.length) z.status = w.status;
  if (w.klassifizierung.length) z.klassifizierung = w.klassifizierung;
  if (liste(w.plz).length) z.plz_beginnt_mit = liste(w.plz);
  if (liste(w.laender).length) z.laender = liste(w.laender).map((l) => l.toUpperCase());
  if (w.betreuer.length) z.betreuer_ids = w.betreuer.map(Number);
  if (w.funktion.trim()) z.funktion_enthaelt = w.funktion.trim();
  return z;
}

export function MailingFormular({
  mailing,
  gespeichert,
  abbrechen,
}: {
  mailing: MailingAusgabe | null;
  gespeichert: (m: MailingAusgabe) => void;
  abbrechen: () => void;
}) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const vorlagen = useAnfrage('textvorlagen|email', (signal) => textvorlagenLaden('email', signal));
  const platzhalter = useAnfrage('mailing-platzhalter', (signal) => platzhalterLaden(signal));
  const personen = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));
  const [w, setW] = useState<Werte>(() => werteAus(mailing));
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const setzen = (a: Partial<Werte>) => setW((alt) => ({ ...alt, ...a }));

  function vorlageWaehlen(id: string) {
    const v = (vorlagen.daten ?? []).find((x) => String(x.id) === id);
    setzen({ textvorlage_id: id, ...(v ? { betreff: v.betreff ?? '', inhalt: v.inhalt } : {}) });
  }

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSendet(true);
    setFehler(null);
    const daten: MailingNeu = {
      name: w.name.trim(),
      textvorlage_id: w.textvorlage_id ? Number(w.textvorlage_id) : null,
      betreff: w.betreff,
      inhalt: w.inhalt,
      geplant_fuer: w.geplant_fuer ? new Date(w.geplant_fuer).toISOString() : null,
      zielgruppe: zielgruppeAus(w),
    };
    try {
      if (mailing) {
        const { textvorlage_id: _ohne, ...aenderung } = daten;
        void _ohne;
        gespeichert(await mailingAendern(mailing.id, aenderung));
      } else {
        gespeichert(await mailingAnlegen(daten));
      }
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const details = fehlerDetails(fehler);
  const unbekannt = fehlerCode(fehler) === 'platzhalter_unbekannt' && Array.isArray(details.platzhalter) ? (details.platzhalter as string[]) : [];
  const erlaubt = Array.isArray(details.erlaubt) ? (details.erlaubt as string[]) : Object.keys(platzhalter.daten ?? {});

  const chips = (label: string, feld: 'firmentypen' | 'status' | 'klassifizierung', listeCode: string) => (
    <Checkbox.Group label={label} value={w[feld]} onChange={(v) => setzen({ [feld]: v })}>
      <Group gap="sm" mt={4}>
        {auswahl.erstLaden && (
          <Text size="sm" c="dimmed" aria-busy data-testid={`zielgruppe-laden-${feld}`}>
            {t('allgemein.laden')}
          </Text>
        )}
        {auswahl.optionen(listeCode).map((o) => (
          <Checkbox key={o.value} value={o.value} label={o.label} />
        ))}
      </Group>
    </Checkbox.Group>
  );

  return (
    <form onSubmit={(e) => void absenden(e)} noValidate data-testid="mailing-formular">
      <Stack gap="sm">
        <TextInput label={t('mailings.felder.name')} required value={w.name} onChange={(e) => setzen({ name: e.currentTarget.value })} />
        {!mailing && (
          <ListenSelect
            laedt={vorlagen.laden && vorlagen.daten === null}
            label={t('mailings.felder.vorlage')}
            data={[
              { value: '', label: t('allgemein.keineAngabe') },
              ...(vorlagen.daten ?? []).filter((v) => v.aktiv).map((v) => ({ value: String(v.id), label: v.name })),
            ]}
            value={w.textvorlage_id}
            onChange={(e) => vorlageWaehlen(e.currentTarget.value)}
          />
        )}
        <TextInput label={t('mailings.felder.betreff')} required value={w.betreff} onChange={(e) => setzen({ betreff: e.currentTarget.value })} />
        <Textarea
          label={t('mailings.felder.inhalt')}
          required
          autosize
          minRows={6}
          value={w.inhalt}
          onChange={(e) => setzen({ inhalt: e.currentTarget.value })}
          description={t('mailings.platzhalterHinweis', { beispiel: '{{briefanrede}}' })}
        />
        {erlaubt.length > 0 && (
          <Text size="xs" c="dimmed" data-testid="platzhalter-liste">
            {t('mailings.platzhalter')}{' '}
            {erlaubt.map((p) => (
              <Code key={p} mr={4}>{`{{${p}}}`}</Code>
            ))}
          </Text>
        )}
        <TextInput
          type="datetime-local"
          label={t('mailings.felder.geplant')}
          description={t('mailings.felder.geplantHinweis')}
          value={w.geplant_fuer}
          onChange={(e) => setzen({ geplant_fuer: e.currentTarget.value })}
        />
        <Paper withBorder p="sm" radius="md">
          <Stack gap="sm">
            <Text fw={600}>{t('mailings.zielgruppe.titel')}</Text>
            <Text size="xs" c="dimmed">
              {t('mailings.zielgruppe.hinweis')}
            </Text>
            {chips(t('mailings.zielgruppe.firmentypen'), 'firmentypen', 'firmentyp')}
            {chips(t('mailings.zielgruppe.status'), 'status', 'kundenstatus')}
            {chips(t('mailings.zielgruppe.klassifizierung'), 'klassifizierung', 'klassifizierung')}
            <SimpleGrid cols={{ base: 1, sm: 3 }}>
              <TextInput label={t('mailings.zielgruppe.plz')} placeholder={t('mailings.zielgruppe.plzBeispiel')} value={w.plz} onChange={(e) => setzen({ plz: e.currentTarget.value })} />
              <TextInput label={t('mailings.zielgruppe.laender')} placeholder={t('mailings.zielgruppe.laenderBeispiel')} value={w.laender} onChange={(e) => setzen({ laender: e.currentTarget.value })} />
              <TextInput label={t('mailings.zielgruppe.funktion')} value={w.funktion} onChange={(e) => setzen({ funktion: e.currentTarget.value })} />
            </SimpleGrid>
            <Checkbox.Group label={t('mailings.zielgruppe.betreuer')} value={w.betreuer} onChange={(v) => setzen({ betreuer: v })}>
              <Group gap="sm" mt={4}>
                {personen.laden && personen.daten === null && (
                  <Text size="sm" c="dimmed" aria-busy data-testid="zielgruppe-laden-betreuer">
                    {t('allgemein.laden')}
                  </Text>
                )}
                {(personen.daten ?? []).map((p) => (
                  <Checkbox key={p.id} value={String(p.id)} label={`${p.name} (${p.kuerzel})`} />
                ))}
              </Group>
            </Checkbox.Group>
            <Checkbox label={t('mailings.zielgruppe.nurHauptkontakt')} checked={w.nur_hauptkontakt} onChange={(e) => setzen({ nur_hauptkontakt: e.currentTarget.checked })} />
            <Checkbox label={t('mailings.zielgruppe.nurAktive')} checked={w.nur_aktive_firmen} onChange={(e) => setzen({ nur_aktive_firmen: e.currentTarget.checked })} />
          </Stack>
        </Paper>
        <Fehlerhinweis fehler={fehler} />
        {unbekannt.length > 0 && (
          <Alert color="red" variant="light" data-testid="platzhalter-unbekannt">
            {t('mailings.platzhalterUnbekannt', { liste: unbekannt.map((p) => `{{${p}}}`).join(', ') })}
          </Alert>
        )}
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet} disabled={!w.name.trim() || !w.betreff.trim() || !w.inhalt.trim()}>
            {t('allgemein.speichern')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

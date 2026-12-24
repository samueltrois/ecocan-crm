// Felder einer Firma, gemeinsam für „Firma anlegen“ und „Stammdaten bearbeiten“.
// [K-01] Typen mehrfach, [K-02] UID/FN/Gemeinde, [K-06] Konzern, [K-08] Status + nächster Kontakt (Pflicht),
// [K-11] A/B/C, [K-12] Lead-Quelle, [K-09] [R-02] Betreuer (GET /benutzer/auswahl).
import { Checkbox, Group, NativeSelect, SimpleGrid, Stack, Text, TextInput } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { konzerneLaden } from '../api/crm';
import { benutzerAuswahlLaden } from '../api/prio2';
import type { FirmaAenderung, FirmaAusgabe, FirmaNeu } from '../api/typen';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { ListenSelect } from './ListenSelect';
import { useAnfrage } from '../werkzeuge/useAnfrage';

export interface FirmaWerte {
  name: string;
  status: string;
  naechster_kontakt: string;
  typen: string[];
  klassifizierung: string;
  lead_quelle: string;
  uid: string;
  firmenbuchnummer: string;
  ist_gemeinde: boolean;
  konzern_id: string;
  betreuer_id: string;
  strasse: string;
  plz: string;
  ort: string;
  land: string;
  telefon: string;
  email: string;
  website: string;
}

export const LEERE_FIRMA: FirmaWerte = {
  name: '',
  status: '',
  naechster_kontakt: '',
  typen: [],
  klassifizierung: '',
  lead_quelle: '',
  uid: '',
  firmenbuchnummer: '',
  ist_gemeinde: false,
  konzern_id: '',
  betreuer_id: '',
  strasse: '',
  plz: '',
  ort: '',
  land: 'AT',
  telefon: '',
  email: '',
  website: '',
};

export function werteAusFirma(f: FirmaAusgabe): FirmaWerte {
  return {
    name: f.name,
    status: f.status.code,
    naechster_kontakt: f.naechster_kontakt ?? '',
    typen: f.typen.map((x) => x.code),
    klassifizierung: f.klassifizierung?.code ?? '',
    lead_quelle: f.lead_quelle?.code ?? '',
    uid: f.uid ?? '',
    firmenbuchnummer: f.firmenbuchnummer ?? '',
    ist_gemeinde: f.ist_gemeinde,
    konzern_id: f.konzern ? String(f.konzern.id) : '',
    betreuer_id: f.betreuer ? String(f.betreuer.id) : '',
    strasse: f.strasse ?? '',
    plz: f.plz ?? '',
    ort: f.ort ?? '',
    land: f.land ?? 'AT',
    telefon: f.telefon ?? '',
    email: f.email ?? '',
    website: f.website ?? '',
  };
}

const leerZuNull = (s: string): string | null => (s.trim() === '' ? null : s.trim());

/** Pflichtfelder K-08 (und Name). Ergebnis: Feld -> i18n-Schlüssel. */
export function pflichtfelderPruefen(w: FirmaWerte): Record<string, string> {
  const fehler: Record<string, string> = {};
  if (!w.name.trim()) fehler.name = 'firmaFormular.pflicht';
  if (!w.status) fehler.status = 'firmaFormular.pflicht';
  if (!w.naechster_kontakt) fehler.naechster_kontakt = 'firmaFormular.pflicht';
  return fehler;
}

export function zuFirmaNeu(w: FirmaWerte, aehnlicheBestaetigt: boolean): FirmaNeu {
  return {
    name: w.name.trim(),
    status: w.status,
    naechster_kontakt: w.naechster_kontakt,
    typen: w.typen,
    klassifizierung: leerZuNull(w.klassifizierung),
    lead_quelle: leerZuNull(w.lead_quelle),
    uid: leerZuNull(w.uid),
    firmenbuchnummer: leerZuNull(w.firmenbuchnummer),
    ist_gemeinde: w.ist_gemeinde,
    konzern_id: w.konzern_id ? Number(w.konzern_id) : null,
    betreuer_id: w.betreuer_id ? Number(w.betreuer_id) : null,
    strasse: leerZuNull(w.strasse),
    plz: leerZuNull(w.plz),
    ort: leerZuNull(w.ort),
    land: w.land.trim() || 'AT',
    telefon: leerZuNull(w.telefon),
    email: leerZuNull(w.email),
    website: leerZuNull(w.website),
    aehnliche_bestaetigt: aehnlicheBestaetigt,
  };
}

/** Nur geänderte Felder für PATCH /firmen/{id}. */
export function aenderungen(alt: FirmaWerte, neu: FirmaWerte): FirmaAenderung {
  const a = zuFirmaNeu(alt, false);
  const n = zuFirmaNeu(neu, false);
  const ergebnis: Record<string, unknown> = {};
  for (const feld of Object.keys(n) as (keyof FirmaNeu)[]) {
    if (feld === 'aehnliche_bestaetigt') continue;
    if (JSON.stringify(a[feld]) !== JSON.stringify(n[feld])) {
      ergebnis[feld] = n[feld];
    }
  }
  return ergebnis as FirmaAenderung;
}

interface Props {
  werte: FirmaWerte;
  setzen: (aenderung: Partial<FirmaWerte>) => void;
  /** Feld -> fertiger Fehlertext */
  feldfehler: Record<string, string>;
}

export function FirmaFormular({ werte, setzen, feldfehler }: Props) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const konzerne = useAnfrage('konzerne-auswahl', (signal) => konzerneLaden({ pro_seite: 200 }, signal));
  const benutzer = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));

  const ohne = [{ value: '', label: t('allgemein.keineAngabe') }];
  const bitteWaehlen = [{ value: '', label: t('allgemein.bitteWaehlen') }];
  const konzernOptionen = [
    ...ohne,
    ...(konzerne.daten?.eintraege ?? []).map((k) => ({ value: String(k.id), label: k.name })),
  ];
  // Aktuell zugeordneter Konzern, auch wenn er nicht in der geladenen Liste steht.
  if (werte.konzern_id && !konzernOptionen.some((o) => o.value === werte.konzern_id)) {
    konzernOptionen.push({ value: werte.konzern_id, label: t('firmaFormular.konzernNr', { id: werte.konzern_id }) });
  }

  const textfeld = (feld: keyof FirmaWerte, schluessel: string, extra: Record<string, unknown> = {}) => (
    <TextInput
      label={t(schluessel)}
      value={werte[feld] as string}
      onChange={(e) => setzen({ [feld]: e.currentTarget.value })}
      error={feldfehler[feld]}
      {...extra}
    />
  );

  const betreuerOptionen = [
    ...ohne,
    ...(benutzer.daten ?? []).map((b) => ({ value: String(b.id), label: `${b.name} (${b.kuerzel})` })),
  ];
  if (werte.betreuer_id && !betreuerOptionen.some((o) => o.value === werte.betreuer_id)) {
    betreuerOptionen.push({ value: werte.betreuer_id, label: t('firmaFormular.betreuerNr', { id: werte.betreuer_id }) });
  }

  return (
    <Stack gap="md">
      {textfeld('name', 'firmaFormular.name', { required: true, autoComplete: 'organization' })}
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <ListenSelect
          laedt={auswahl.erstLaden}
          label={t('firmaFormular.status')}
          required
          data={[...bitteWaehlen, ...auswahl.optionen('kundenstatus')]}
          value={werte.status}
          onChange={(e) => setzen({ status: e.currentTarget.value })}
          error={feldfehler.status}
        />
        <TextInput
          type="date"
          label={t('firmaFormular.naechsterKontakt')}
          required
          value={werte.naechster_kontakt}
          onChange={(e) => setzen({ naechster_kontakt: e.currentTarget.value })}
          error={feldfehler.naechster_kontakt}
        />
      </SimpleGrid>
      <Checkbox.Group
        label={t('firmaFormular.typen')}
        description={t('firmaFormular.typenHinweis')}
        value={werte.typen}
        onChange={(typen) => setzen({ typen })}
        error={feldfehler.typen}
      >
        <Group gap="md" mt={6}>
          {auswahl.erstLaden && (
            <Text size="sm" c="dimmed" aria-busy data-testid="typen-laden">
              {t('allgemein.laden')}
            </Text>
          )}
          {auswahl.optionen('firmentyp').map((o) => (
            <Checkbox key={o.value} value={o.value} label={o.label} />
          ))}
        </Group>
      </Checkbox.Group>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <NativeSelect
          label={t('firmaFormular.betreuer')}
          data={betreuerOptionen}
          value={werte.betreuer_id}
          onChange={(e) => setzen({ betreuer_id: e.currentTarget.value })}
          error={feldfehler.betreuer_id}
        />
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <ListenSelect
          laedt={auswahl.erstLaden}
          label={t('firmaFormular.klassifizierung')}
          data={[...ohne, ...auswahl.optionen('klassifizierung')]}
          value={werte.klassifizierung}
          onChange={(e) => setzen({ klassifizierung: e.currentTarget.value })}
          error={feldfehler.klassifizierung}
        />
        <ListenSelect
          laedt={auswahl.erstLaden}
          label={t('firmaFormular.leadQuelle')}
          data={[...ohne, ...auswahl.optionen('lead_quelle')]}
          value={werte.lead_quelle}
          onChange={(e) => setzen({ lead_quelle: e.currentTarget.value })}
          error={feldfehler.lead_quelle}
        />
        <NativeSelect
          label={t('firmaFormular.konzern')}
          data={konzernOptionen}
          value={werte.konzern_id}
          onChange={(e) => setzen({ konzern_id: e.currentTarget.value })}
          error={feldfehler.konzern_id}
        />
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {textfeld('uid', 'firmaFormular.uid', { placeholder: t('firmaFormular.uidBeispiel') })}
        {textfeld('firmenbuchnummer', 'firmaFormular.firmenbuchnummer', {
          placeholder: t('firmaFormular.firmenbuchnummerBeispiel'),
        })}
      </SimpleGrid>
      <Checkbox
        label={t('firmaFormular.istGemeinde')}
        description={t('firmaFormular.istGemeindeHinweis')}
        checked={werte.ist_gemeinde}
        onChange={(e) => setzen({ ist_gemeinde: e.currentTarget.checked })}
      />
      {textfeld('strasse', 'firmaFormular.strasse', { autoComplete: 'street-address' })}
      <SimpleGrid cols={{ base: 2, sm: 3 }}>
        {textfeld('plz', 'firmaFormular.plz', { autoComplete: 'postal-code', inputMode: 'numeric' })}
        {textfeld('ort', 'firmaFormular.ort')}
        {textfeld('land', 'firmaFormular.land')}
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        {textfeld('telefon', 'firmaFormular.telefon', { type: 'tel', placeholder: t('firmaFormular.telefonBeispiel') })}
        {textfeld('email', 'firmaFormular.email', { type: 'email' })}
        {textfeld('website', 'firmaFormular.website', { type: 'url' })}
      </SimpleGrid>
    </Stack>
  );
}

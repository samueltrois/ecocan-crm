// Felder eines Projekts für Anlegen und Bearbeiten [P-03] [P-04] [P-05] [K-12] [K-21] [P-08].
// Die Projektnummer gibt es hier nicht: Sie vergibt das System (Z-01).
import { SimpleGrid, Stack, Textarea, TextInput, Title } from '@mantine/core';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { ansprechpartnerLaden } from '../../api/crm';
import { benutzerAuswahlLaden } from '../../api/prio2';
import type { ProjektAenderung, ProjektAusgabe } from '../../api/typen';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { MonatFeld } from './MonatFeld';
import { datumAusMonat, monatAusDatum, phaseIstOffen, zahlFuerEingabe, zahlLesen } from './werkzeug';

export interface ProjektWerte {
  name: string;
  phase: string;
  verantwortlich_id: string;
  wiedervorlage_am: string;
  wiedervorlage_notiz: string;
  beschreibung: string;
  fremdreferenz: string;
  vertriebsweg: string;
  lead_quelle: string;
  tippgeber_firma: FirmaKurz | null;
  tippgeber_person_id: string;
  budgetpreis: string;
  wahrscheinlichkeit_pct: string;
  marge_pct: string;
  vergabemonat: string;
  umsetzung_von: string;
  umsetzung_bis: string;
}

export const LEERES_PROJEKT: ProjektWerte = {
  name: '',
  phase: 'anfrage',
  verantwortlich_id: '',
  wiedervorlage_am: '',
  wiedervorlage_notiz: '',
  beschreibung: '',
  fremdreferenz: '',
  vertriebsweg: '',
  lead_quelle: '',
  tippgeber_firma: null,
  tippgeber_person_id: '',
  budgetpreis: '',
  wahrscheinlichkeit_pct: '',
  marge_pct: '',
  vergabemonat: '',
  umsetzung_von: '',
  umsetzung_bis: '',
};

export function werteAusProjekt(p: ProjektAusgabe): ProjektWerte {
  return {
    name: p.name,
    phase: p.phase.code,
    verantwortlich_id: p.verantwortlich ? String(p.verantwortlich.id) : '',
    wiedervorlage_am: p.wiedervorlage_am ?? '',
    wiedervorlage_notiz: p.wiedervorlage_notiz ?? '',
    beschreibung: p.beschreibung ?? '',
    fremdreferenz: p.fremdreferenz ?? '',
    vertriebsweg: p.vertriebsweg?.code ?? '',
    lead_quelle: p.lead_quelle?.code ?? '',
    tippgeber_firma: p.tippgeber_firma,
    tippgeber_person_id: p.tippgeber_person ? String(p.tippgeber_person.id) : '',
    budgetpreis: zahlFuerEingabe(p.budgetpreis),
    wahrscheinlichkeit_pct: zahlFuerEingabe(p.wahrscheinlichkeit_pct),
    marge_pct: zahlFuerEingabe(p.marge_pct),
    vergabemonat: monatAusDatum(p.vergabemonat),
    umsetzung_von: p.umsetzung_von ?? '',
    umsetzung_bis: p.umsetzung_bis ?? '',
  };
}

/** Prüft Pflicht und Zahlen vor dem Senden; Schlüssel der Fehlertexte je Feld. */
export function projektPruefen(w: ProjektWerte, offen: boolean): Record<string, string> {
  const f: Record<string, string> = {};
  if (!w.name.trim()) f.name = 'projekte.pflicht.name';
  if (offen && !w.verantwortlich_id) f.verantwortlich_id = 'projekte.pflicht.verantwortlich';
  if (offen && !w.wiedervorlage_am) f.wiedervorlage_am = 'projekte.pflicht.wiedervorlage';
  const budget = zahlLesen(w.budgetpreis);
  if (budget === undefined || (budget !== null && budget < 0)) f.budgetpreis = 'projekte.pflicht.zahl';
  const wk = zahlLesen(w.wahrscheinlichkeit_pct);
  if (wk === undefined || (wk !== null && (!Number.isInteger(wk) || wk < 0 || wk > 100))) f.wahrscheinlichkeit_pct = 'projekte.pflicht.prozent';
  const marge = zahlLesen(w.marge_pct);
  if (marge === undefined || (marge !== null && (marge < -100 || marge > 100))) f.marge_pct = 'projekte.pflicht.marge';
  if (w.vergabemonat && datumAusMonat(w.vergabemonat) === null) f.vergabemonat = 'projekte.pflicht.monat';
  if (w.umsetzung_von && w.umsetzung_bis && w.umsetzung_bis < w.umsetzung_von) f.umsetzung_bis = 'projekte.pflicht.umsetzung';
  return f;
}

/** Alle Felder (ohne Phase) für POST/PATCH; nur nach erfolgreicher Prüfung aufrufen. */
export function projektDaten(w: ProjektWerte): ProjektAenderung {
  const text = (s: string) => s.trim() || null;
  return {
    name: w.name.trim(),
    verantwortlich_id: w.verantwortlich_id ? Number(w.verantwortlich_id) : null,
    wiedervorlage_am: w.wiedervorlage_am || null,
    wiedervorlage_notiz: text(w.wiedervorlage_notiz),
    beschreibung: text(w.beschreibung),
    fremdreferenz: text(w.fremdreferenz),
    vertriebsweg: w.vertriebsweg || null,
    lead_quelle: w.lead_quelle || null,
    tippgeber_firma_id: w.tippgeber_firma?.id ?? null,
    tippgeber_person_id: w.tippgeber_person_id ? Number(w.tippgeber_person_id) : null,
    budgetpreis: zahlLesen(w.budgetpreis) ?? null,
    wahrscheinlichkeit_pct: zahlLesen(w.wahrscheinlichkeit_pct) ?? null,
    marge_pct: zahlLesen(w.marge_pct) ?? null,
    vergabemonat: datumAusMonat(w.vergabemonat),
    umsetzung_von: w.umsetzung_von || null,
    umsetzung_bis: w.umsetzung_bis || null,
  };
}

/** Nur geänderte Felder (PATCH: nur gesendete Felder ändern sich). */
export function geaenderteDaten(alt: ProjektWerte, neu: ProjektWerte): ProjektAenderung {
  const a = projektDaten(alt) as Record<string, unknown>;
  const n = projektDaten(neu) as Record<string, unknown>;
  return Object.fromEntries(Object.entries(n).filter(([k, v]) => a[k] !== v)) as ProjektAenderung;
}

export function ProjektFormular({
  werte,
  setzen,
  fehler,
  mitPhase,
  zusatz,
}: {
  werte: ProjektWerte;
  setzen: (a: Partial<ProjektWerte>) => void;
  fehler: Record<string, string>;
  mitPhase: boolean;
  /** z. B. Firma mit Rolle beim Anlegen */
  zusatz?: ReactNode;
}) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const personen = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));
  const tippFirma = werte.tippgeber_firma;
  const tippPersonen = useAnfrage(tippFirma ? `ansprechpartner|${tippFirma.id}` : null, (signal) =>
    ansprechpartnerLaden(tippFirma?.id ?? 0, signal),
  );
  const offen = phaseIstOffen(auswahl.listen, werte.phase);
  const keine = { value: '', label: t('allgemein.keineAngabe') };
  const err = (feld: string) => (fehler[feld] ? (fehler[feld].startsWith('projekte.') ? t(fehler[feld]) : fehler[feld]) : undefined);
  const verantwortliche = [
    { value: '', label: offen ? t('allgemein.bitteWaehlen') : t('allgemein.keineAngabe') },
    ...(personen.daten ?? []).map((p) => ({ value: String(p.id), label: `${p.name} (${p.kuerzel})` })),
  ];
  // Aktueller Verantwortlicher, falls inzwischen nicht mehr in der Auswahl
  if (werte.verantwortlich_id && !verantwortliche.some((o) => o.value === werte.verantwortlich_id)) {
    verantwortliche.push({ value: werte.verantwortlich_id, label: werte.verantwortlich_id });
  }

  return (
    <Stack gap="sm">
      <TextInput
        label={t('projekte.felder.name')}
        required
        value={werte.name}
        onChange={(e) => setzen({ name: e.currentTarget.value })}
        error={err('name')}
      />
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
        {mitPhase && (
          <ListenSelect
            laedt={auswahl.erstLaden}
            label={t('projekte.felder.phase')}
            required
            data={auswahl.optionen('projektphase')}
            value={werte.phase}
            onChange={(e) => setzen({ phase: e.currentTarget.value })}
          />
        )}
        <ListenSelect
          laedt={personen.laden && personen.daten === null && werte.verantwortlich_id !== ''}
          label={t('projekte.felder.verantwortlich')}
          required={offen}
          data={verantwortliche}
          value={werte.verantwortlich_id}
          onChange={(e) => setzen({ verantwortlich_id: e.currentTarget.value })}
          error={err('verantwortlich_id')}
        />
        <TextInput
          type="date"
          label={t('projekte.felder.wiedervorlageAm')}
          required={offen}
          value={werte.wiedervorlage_am}
          onChange={(e) => setzen({ wiedervorlage_am: e.currentTarget.value })}
          error={err('wiedervorlage_am')}
        />
        <TextInput
          label={t('projekte.felder.wiedervorlageNotiz')}
          value={werte.wiedervorlage_notiz}
          onChange={(e) => setzen({ wiedervorlage_notiz: e.currentTarget.value })}
        />
        <ListenSelect
          laedt={auswahl.erstLaden}
          label={t('projekte.felder.vertriebsweg')}
          description={t('projekte.felder.vertriebswegHinweis')}
          data={[keine, ...auswahl.optionen('vertriebsweg')]}
          value={werte.vertriebsweg}
          onChange={(e) => setzen({ vertriebsweg: e.currentTarget.value })}
          error={err('vertriebsweg')}
        />
        <ListenSelect
          laedt={auswahl.erstLaden}
          label={t('projekte.felder.leadQuelle')}
          data={[keine, ...auswahl.optionen('lead_quelle')]}
          value={werte.lead_quelle}
          onChange={(e) => setzen({ lead_quelle: e.currentTarget.value })}
          error={err('lead_quelle')}
        />
        <TextInput
          label={t('projekte.felder.fremdreferenz')}
          value={werte.fremdreferenz}
          onChange={(e) => setzen({ fremdreferenz: e.currentTarget.value })}
        />
      </SimpleGrid>
      {zusatz}
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
        <FirmaWahl
          wert={werte.tippgeber_firma}
          aendern={(f) => setzen({ tippgeber_firma: f, tippgeber_person_id: '' })}
          label={t('projekte.felder.tippgeberFirma')}
        />
        {tippFirma && (
          <ListenSelect
            laedt={tippPersonen.laden && tippPersonen.daten === null}
            label={t('projekte.felder.tippgeberPerson')}
            data={[
              keine,
              ...(tippPersonen.daten ?? [])
                .filter((p) => p.aktuell || String(p.person.id) === werte.tippgeber_person_id)
                .map((p) => ({ value: String(p.person.id), label: p.person.name })),
            ]}
            value={werte.tippgeber_person_id}
            onChange={(e) => setzen({ tippgeber_person_id: e.currentTarget.value })}
          />
        )}
      </SimpleGrid>
      <Textarea
        label={t('projekte.felder.beschreibung')}
        autosize
        minRows={2}
        value={werte.beschreibung}
        onChange={(e) => setzen({ beschreibung: e.currentTarget.value })}
      />
      <Title order={2} size="h4">
        {t('projekte.forecast.titel')}
      </Title>
      <SimpleGrid cols={{ base: 1, xs: 3 }} spacing="sm">
        <TextInput
          label={t('projekte.felder.budgetpreis')}
          inputMode="decimal"
          value={werte.budgetpreis}
          onChange={(e) => setzen({ budgetpreis: e.currentTarget.value })}
          error={err('budgetpreis')}
        />
        <TextInput
          label={t('projekte.felder.wahrscheinlichkeit')}
          inputMode="numeric"
          value={werte.wahrscheinlichkeit_pct}
          onChange={(e) => setzen({ wahrscheinlichkeit_pct: e.currentTarget.value })}
          error={err('wahrscheinlichkeit_pct')}
        />
        <TextInput
          label={t('projekte.felder.marge')}
          inputMode="decimal"
          value={werte.marge_pct}
          onChange={(e) => setzen({ marge_pct: e.currentTarget.value })}
          error={err('marge_pct')}
        />
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, xs: 3 }} spacing="sm">
        <MonatFeld
          label={t('projekte.felder.vergabemonat')}
          wert={werte.vergabemonat}
          setzen={(v) => setzen({ vergabemonat: v })}
          fehler={err('vergabemonat')}
        />
        <TextInput
          type="date"
          label={t('projekte.felder.umsetzungVon')}
          value={werte.umsetzung_von}
          onChange={(e) => setzen({ umsetzung_von: e.currentTarget.value })}
          error={err('umsetzung_von')}
        />
        <TextInput
          type="date"
          label={t('projekte.felder.umsetzungBis')}
          value={werte.umsetzung_bis}
          onChange={(e) => setzen({ umsetzung_bis: e.currentTarget.value })}
          error={err('umsetzung_bis')}
        />
      </SimpleGrid>
    </Stack>
  );
}

// [K-12] [K-21] [P-03] Optionales Projekt bei der Lead-Umwandlung (POST /leads/{id}/umwandeln, Feld `projekt`).
// Lead-Quelle und Tippgeber übernimmt der Server aus dem Lead; die Firma wird Auftraggeber.
// Daher werden diese Felder hier nicht angeboten und nicht gesendet.
import { Alert, SimpleGrid, Stack, TextInput } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { benutzerAuswahlLaden } from '../../api/prio2';
import type { ProjektNeu } from '../../api/typen';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { projektDaten, projektPruefen, type ProjektWerte } from './ProjektFormular';
import { phaseIstOffen } from './werkzeug';

/** Felder, die bei der Umwandlung gesendet werden (ohne lead_quelle und Tippgeber). */
export function leadProjektDaten(w: ProjektWerte): Omit<ProjektNeu, 'firma_id' | 'firma_rolle'> {
  const d = projektDaten(w);
  return {
    name: w.name.trim(),
    phase: w.phase,
    verantwortlich_id: d.verantwortlich_id ?? null,
    wiedervorlage_am: d.wiedervorlage_am ?? null,
    vertriebsweg: d.vertriebsweg ?? null,
    budgetpreis: d.budgetpreis ?? null,
    wahrscheinlichkeit_pct: d.wahrscheinlichkeit_pct ?? null,
  };
}

export function leadProjektPruefen(w: ProjektWerte, listen: Parameters<typeof phaseIstOffen>[0]): Record<string, string> {
  return projektPruefen(w, phaseIstOffen(listen, w.phase));
}

export function LeadProjekt({
  werte,
  setzen,
  fehler,
  vorschlag,
}: {
  werte: ProjektWerte;
  setzen: (a: Partial<ProjektWerte>) => void;
  fehler: Record<string, string>;
  /** Firma wird nur vorgeschlagen: Projekt entsteht erst mit der Freigabe */
  vorschlag: boolean;
}) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const personen = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));
  const offen = phaseIstOffen(auswahl.listen, werte.phase);
  const err = (feld: string) => (fehler[feld] ? t(fehler[feld]) : undefined);

  return (
    <Stack gap="sm" data-testid="lead-projekt">
      <Alert color="gray" variant="light" role="note">
        {t('projekte.lead.hinweis')} {vorschlag ? t('projekte.lead.vorschlagHinweis') : ''}
      </Alert>
      <TextInput label={t('projekte.felder.name')} required value={werte.name} onChange={(e) => setzen({ name: e.currentTarget.value })} error={err('name')} />
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
        <ListenSelect
          laedt={auswahl.erstLaden}
          label={t('projekte.felder.phase')}
          required
          data={auswahl.optionen('projektphase')}
          value={werte.phase}
          onChange={(e) => setzen({ phase: e.currentTarget.value })}
        />
        <ListenSelect
          laedt={personen.laden && personen.daten === null && werte.verantwortlich_id !== ''}
          label={t('projekte.felder.verantwortlich')}
          required={offen}
          data={[
            { value: '', label: t('allgemein.bitteWaehlen') },
            ...(personen.daten ?? []).map((p) => ({ value: String(p.id), label: `${p.name} (${p.kuerzel})` })),
          ]}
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
        <ListenSelect
          laedt={auswahl.erstLaden}
          label={t('projekte.felder.vertriebsweg')}
          data={[{ value: '', label: t('allgemein.keineAngabe') }, ...auswahl.optionen('vertriebsweg')]}
          value={werte.vertriebsweg}
          onChange={(e) => setzen({ vertriebsweg: e.currentTarget.value })}
        />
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
      </SimpleGrid>
    </Stack>
  );
}

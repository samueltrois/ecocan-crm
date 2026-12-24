// [T-06] [R-01] [R-02] Änderungsprotokoll in der Verwaltung (/verwaltung/protokoll, architektur.md §14.6, Vertrag R5).
// Recht protokoll.lesen (Ansicht); die Gesamtliste braucht zusätzlich firma.lesen_alle (sonst 403 von der API, daher
// ohne das Recht gar keine Anfrage, nur ein Hinweis auf den Reiter „Änderungen“). Filter stehen in der Adresse.
// Die Tabellen des Filters liefert GET /protokoll/tabellen (nach Rechten, aus den Triggern).
import { Alert, Button, Loader, MultiSelect, Select, SimpleGrid, Stack, Text, TextInput } from '@mantine/core';
import { IconInfoCircle } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import { benutzerAuswahlLaden } from '../../api/prio2';
import {
  PROTOKOLL_AKTIONEN,
  PROTOKOLL_KANAELE,
  protokollLaden,
  protokollTabellenLaden,
  type ProtokollFilter,
} from '../../api/protokoll';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { ProtokollListe } from '../../komponenten/ProtokollListe';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { kanalText, tabelleText } from '../../werkzeuge/protokoll';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

export const PROTOKOLL_PRO_SEITE = 50;
const DATUM_MIN = '2000-01-01';
const DATUM_MAX = '2099-12-31';

const AKTION_SCHLUESSEL: Record<string, string> = {
  INSERT: 'protokoll.aktionen.INSERT',
  UPDATE: 'protokoll.aktionen.UPDATE',
  DELETE: 'protokoll.aktionen.DELETE',
};

function datumGueltig(wert: string): boolean {
  return wert === '' || (/^\d{4}-\d{2}-\d{2}$/.test(wert) && wert >= DATUM_MIN && wert <= DATUM_MAX);
}

/** Fehlt firma.lesen_alle, meldet die API 403 mit details.recht = firma.lesen_alle (R5). */
function fehltAlleKunden(fehler: unknown): boolean {
  return fehlerCode(fehler) === 'keine_berechtigung' && fehlerDetails(fehler).recht === 'firma.lesen_alle';
}

function OhneAlleKunden() {
  const { t } = useTranslation();
  return (
    <Alert color="yellow" variant="light" icon={<IconInfoCircle size={18} />} data-testid="protokoll-ohne-alle-kunden">
      {t('protokoll.ohneAlleKunden')}
    </Alert>
  );
}

export function Protokoll() {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const alleKunden = hatEinesDerRechte(['firma.lesen_alle']);
  const [suche, setSuche] = useSearchParams();

  const tabelle = suche.get('tabelle') ?? '';
  const datensatz = suche.get('datensatz_id') ?? '';
  const benutzer = suche.get('benutzer_id') ?? '';
  const kanaele = suche.getAll('kanal');
  const aktion = suche.get('aktion') ?? '';
  const von = suche.get('von') ?? '';
  const bis = suche.get('bis') ?? '';
  const seite = Math.max(1, Number(suche.get('seite')) || 1);

  const vonFehler = datumGueltig(von) ? null : t('protokoll.filter.datumGrenzen');
  const bisFehler = datumGueltig(bis)
    ? von && bis && von > bis && !vonFehler
      ? t('protokoll.filter.vonNachBis')
      : null
    : t('protokoll.filter.datumGrenzen');
  const gueltig = !vonFehler && !bisFehler;

  const filter: ProtokollFilter = {
    tabelle: tabelle || undefined,
    // Vertrag R5: datensatz_id nur zusammen mit tabelle (sonst 422 validierung)
    datensatz_id: (tabelle && datensatz.trim()) || undefined,
    benutzer_id: benutzer ? Number(benutzer) : undefined,
    kanal: kanaele,
    aktion: aktion || undefined,
    von: von || undefined,
    bis: bis || undefined,
    seite,
    pro_seite: PROTOKOLL_PRO_SEITE,
  };
  const liste = useAnfrage(alleKunden && gueltig ? 'protokoll|' + JSON.stringify(filter) : null, (signal) => protokollLaden(filter, signal));
  const personen = useAnfrage('benutzer/auswahl|alle', (signal) => benutzerAuswahlLaden(true, signal));
  // Tabellen kommen aus GET /protokoll/tabellen, schon nach Rechten gefiltert (R5); ein Fehler dort stört die Liste nicht.
  const tabellen = useAnfrage(alleKunden ? 'protokoll/tabellen' : null, (signal) => protokollTabellenLaden(signal));
  const tabellenCodes = Array.isArray(tabellen.daten) ? tabellen.daten : [];
  // Eine Tabelle aus der Adresse bleibt wählbar, auch wenn die Liste (noch) fehlt
  const tabellenAuswahl = [...new Set(tabelle && !tabellenCodes.includes(tabelle) ? [...tabellenCodes, tabelle] : tabellenCodes)]
    .map((x) => ({ value: x, label: tabelleText(t, x) }))
    .sort((a, b) => a.label.localeCompare(b.label));

  // Eine Person aus der Adresse steht nie als „alle“ da: beim Laden der Ladetext, nach einem Fehler ihre Id
  const personenLaden = personen.laden && personen.daten === null;
  const personenAuswahl = (personen.daten ?? []).map((p) => ({ value: String(p.id), label: p.name + ' (' + p.kuerzel + ')' }));
  if (benutzer && !personenAuswahl.some((o) => o.value === benutzer)) {
    personenAuswahl.push({ value: benutzer, label: personenLaden ? t('allgemein.laden') : benutzer });
  }

  function setzen(werte: Record<string, string | string[] | null>) {
    setSuche(
      (alt) => {
        const neu = new URLSearchParams(alt);
        for (const [name, wert] of Object.entries(werte)) {
          neu.delete(name);
          for (const w of Array.isArray(wert) ? wert : [wert]) {
            if (w) neu.append(name, w);
          }
        }
        // Jede Filteränderung beginnt wieder auf Seite 1
        if (!('seite' in werte)) neu.delete('seite');
        return neu;
      },
      { replace: true },
    );
  }

  const daten = liste.daten;
  const hatFilter = Boolean(tabelle || datensatz || benutzer || kanaele.length || aktion || von || bis);

  return (
    <Stack gap="md" data-ansicht="protokoll">
      <Seitenkopf titel={t('ansichten.protokoll.titel')} />
      {!alleKunden ? (
        <OhneAlleKunden />
      ) : (
        <>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }} spacing="sm" verticalSpacing="sm" data-testid="protokoll-filter">
              <Select
                label={t('protokoll.filter.tabelle')}
                placeholder={t('protokoll.filter.tabelleAlle')}
                data={tabellenAuswahl}
                value={tabelle || null}
                onChange={(v) => setzen(v ? { tabelle: v } : { tabelle: null, datensatz_id: null })}
                searchable
                clearable
              />
              <TextInput
                label={t('protokoll.filter.datensatz')}
                description={t('protokoll.filter.datensatzHinweis')}
                value={datensatz}
                inputMode="numeric"
                disabled={!tabelle}
                onChange={(e) => setzen({ datensatz_id: e.currentTarget.value })}
              />
              <Select
                label={t('protokoll.filter.benutzer')}
                placeholder={t('protokoll.filter.benutzerAlle')}
                data={personenAuswahl}
                disabled={personenLaden && benutzer !== ''}
                value={benutzer || null}
                onChange={(v) => setzen({ benutzer_id: v })}
                searchable
                clearable
              />
              <MultiSelect
                label={t('protokoll.filter.kanal')}
                placeholder={kanaele.length ? undefined : t('protokoll.filter.kanalAlle')}
                data={PROTOKOLL_KANAELE.map((k) => ({ value: k, label: kanalText(t, k === 'ohne' ? null : k) }))}
                value={kanaele}
                onChange={(v) => setzen({ kanal: v })}
                clearable
              />
              <Select
                label={t('protokoll.filter.aktion')}
                placeholder={t('protokoll.filter.aktionAlle')}
                data={PROTOKOLL_AKTIONEN.map((a) => ({ value: a, label: t(AKTION_SCHLUESSEL[a] ?? a) }))}
                value={aktion || null}
                onChange={(v) => setzen({ aktion: v })}
                clearable
              />
              <TextInput type="date" label={t('protokoll.filter.von')} value={von} min={DATUM_MIN} max={DATUM_MAX} error={vonFehler} onChange={(e) => setzen({ von: e.currentTarget.value })} />
              <TextInput type="date" label={t('protokoll.filter.bis')} value={bis} min={DATUM_MIN} max={DATUM_MAX} error={bisFehler} onChange={(e) => setzen({ bis: e.currentTarget.value })} />
          </SimpleGrid>
          {hatFilter && (
            <Button variant="subtle" w="fit-content" onClick={() => setSuche(new URLSearchParams(), { replace: true })}>
              {t('protokoll.filter.zuruecksetzen')}
            </Button>
          )}
          {fehltAlleKunden(liste.fehler) ? <OhneAlleKunden /> : <Fehlerhinweis fehler={liste.fehler} />}
          {liste.laden && !daten && <Loader aria-label={t('allgemein.laden')} />}
          {daten && daten.eintraege.length === 0 && <Text c="dimmed">{t('protokoll.listeLeer')}</Text>}
          {daten && daten.eintraege.length > 0 && <ProtokollListe eintraege={daten.eintraege} />}
          {daten && (
            <Seitenblaettern gesamt={daten.gesamt} seite={seite} proSeite={PROTOKOLL_PRO_SEITE} aendern={(s) => setzen({ seite: s > 1 ? String(s) : null })} />
          )}
        </>
      )}
    </Stack>
  );
}

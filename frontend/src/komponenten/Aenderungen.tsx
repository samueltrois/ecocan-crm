// [T-06] [R-01] [R-02] Reiter „Änderungen“ an Firma, Person, Projekt, Angebot, Bestellung und Lead (architektur.md §14.6,
// Vertrag R5: GET /protokoll?objekt=&objekt_id=). Nur mit protokoll.lesen sichtbar; die Einträge umfassen auch die
// Unterdaten (z. B. Positionen, Lieferungen). 403 und 404 werden als ruhiger Hinweis gezeigt, nicht als Fehler.
// Geladen wird erst, wenn der Reiter bzw. der Abschnitt geöffnet ist.
import { Button, Card, Loader, Stack, Text } from '@mantine/core';
import { IconChevronDown, IconChevronRight, IconHistory } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { objektProtokollLaden, type ProtokollObjekt } from '../api/protokoll';
import { useAuth } from '../auth/kontext';
import { fehlerCode } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { Fehlerhinweis } from './Fehlerhinweis';
import { ProtokollListe } from './ProtokollListe';
import { Seitenblaettern } from './Seitenblaettern';

export const AENDERUNGEN_PRO_SEITE = 20;

/** Darf die angemeldete Person den Reiter „Änderungen“ sehen? */
export function useDarfAenderungenSehen(): boolean {
  return useAuth().hatEinesDerRechte(['protokoll.lesen']);
}

/** Inhalt des Reiters: Einträge des Datensatzes und seiner Unterdaten, neueste zuerst, mit Seitenblättern. */
export function Aenderungen({ objekt, objektId, alsKarten = false }: { objekt: ProtokollObjekt; objektId: number | string; alsKarten?: boolean }) {
  const { t } = useTranslation();
  const [seite, setSeite] = useState(1);
  const liste = useAnfrage('protokoll|' + objekt + '|' + String(objektId) + '|' + String(seite), (signal) =>
    objektProtokollLaden(objekt, objektId, seite, AENDERUNGEN_PRO_SEITE, signal),
  );
  const code = fehlerCode(liste.fehler);
  const daten = liste.daten;
  return (
    <Stack gap="sm" data-testid="aenderungen" data-objekt={objekt}>
      <Text size="sm" c="dimmed">
        {t('protokoll.reiterHinweis')}
      </Text>
      {code === 'nicht_gefunden' ? (
        <Text c="dimmed" data-testid="aenderungen-nicht-gefunden">
          {t('protokoll.reiterNichtGefunden')}
        </Text>
      ) : code === 'keine_berechtigung' ? (
        <Text c="dimmed" data-testid="aenderungen-kein-recht">
          {t('protokoll.reiterKeinRecht')}
        </Text>
      ) : (
        <Fehlerhinweis fehler={liste.fehler} />
      )}
      {liste.laden && !daten && <Loader aria-label={t('allgemein.laden')} />}
      {!liste.fehler && daten && daten.eintraege.length === 0 && <Text c="dimmed">{t('protokoll.reiterLeer')}</Text>}
      {!liste.fehler && daten && daten.eintraege.length > 0 && <ProtokollListe eintraege={daten.eintraege} alsKarten={alsKarten} />}
      {!liste.fehler && daten && daten.gesamt > AENDERUNGEN_PRO_SEITE && (
        <Seitenblaettern gesamt={daten.gesamt} seite={seite} proSeite={AENDERUNGEN_PRO_SEITE} aendern={setSeite} />
      )}
    </Stack>
  );
}

/**
 * Für Detailseiten ohne Reiterleiste (Person, Angebot, Bestellung, Lead): aufklappbarer Abschnitt „Änderungen“.
 * Erscheint nur mit protokoll.lesen und lädt erst beim Aufklappen.
 */
export function AenderungenAbschnitt({ objekt, objektId, alsKarten = false }: { objekt: ProtokollObjekt; objektId: number | string; alsKarten?: boolean }) {
  const { t } = useTranslation();
  const darf = useDarfAenderungenSehen();
  const [offen, setOffen] = useState(false);
  if (!darf) return null;
  return (
    <Card withBorder padding="sm" radius="md" data-testid="aenderungen-abschnitt">
      <Stack gap="sm">
        <Button
          variant="subtle"
          w="fit-content"
          leftSection={<IconHistory size={18} />}
          rightSection={offen ? <IconChevronDown size={16} /> : <IconChevronRight size={16} />}
          aria-expanded={offen}
          onClick={() => setOffen((o) => !o)}
        >
          {offen ? t('protokoll.abschnittSchliessen') : t('protokoll.abschnittOeffnen')}
        </Button>
        {offen && <Aenderungen objekt={objekt} objektId={objektId} alsKarten={alsKarten} />}
      </Stack>
    </Card>
  );
}

// Glocke mit Anzahl ungelesener Benachrichtigungen, Liste, „als gelesen markieren“.
// [K-04] Freigabe offen/entschieden, [K-20] Website-Anfrage, [P-08] [P-12] [P-15] [P-17] [P-18] Hinweise zu Projekten
// (Link über projekt_id). Fehler bleiben still (die Glocke ist Zusatz).
// [A-08] angebot_angenommen mit projekt_id: Aktion „Projekt auf Auftrag setzen“ (nur mit projekt.bearbeiten). Es gibt
// keinen eigenen Endpunkt: PATCH /projekte/{id} mit phase auftrag, Pflichtangaben aus dem Phasen-Dialog (P-03, P-08).
import { ActionIcon, Badge, Button, Drawer, Group, Indicator, Loader, SegmentedControl, Stack, Text, UnstyledButton } from '@mantine/core';
import { useDisclosure, useInterval, useMediaQuery } from '@mantine/hooks';
import { IconBell, IconBriefcase } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import {
  alleBenachrichtigungenGelesen,
  benachrichtigungenAnzahl,
  benachrichtigungenLaden,
  benachrichtigungGelesen,
} from '../api/prio2';
import type { Benachrichtigung } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { PhaseSetzenDialog } from '../seiten/projekt/PhasenWechsel';
import { PHASE_AUFTRAG } from '../seiten/projekt/werkzeug';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { HANDY_MEDIA_QUERY } from './navigation';

/** Alle 60 Sekunden die Anzahl neu abfragen. */
const TAKT_MS = 60_000;

const ART_SCHLUESSEL: Readonly<Record<string, string>> = {
  freigabe_offen: 'benachrichtigungen.art.freigabe_offen',
  freigabe_entschieden: 'benachrichtigungen.art.freigabe_entschieden',
  website_anfrage: 'benachrichtigungen.art.website_anfrage',
  // [R-03] niemand hat felder.verwalten: Hinweis an benutzer.verwalten, das Recht zu vergeben
  recht_vergeben: 'benachrichtigungen.art.recht_vergeben',
  // Block P, Scheibe B [P-08] [P-12]
  wiedervorlage_faellig: 'benachrichtigungen.art.wiedervorlage_faellig',
  wiedervorlage_ueberfaellig: 'benachrichtigungen.art.wiedervorlage_ueberfaellig',
  ausschreibung_frist: 'benachrichtigungen.art.ausschreibung_frist',
  // Block P, Scheibe C [P-15] [P-17] [P-18]
  kalender_konflikt: 'benachrichtigungen.art.kalender_konflikt',
  kalender_geloescht: 'benachrichtigungen.art.kalender_geloescht',
  foerderung_frist: 'benachrichtigungen.art.foerderung_frist',
  garantie_ablauf: 'benachrichtigungen.art.garantie_ablauf',
  // Block A, Scheibe C [A-08]
  angebot_angenommen: 'benachrichtigungen.art.angebot_angenommen',
  angebot_geoeffnet: 'benachrichtigungen.art.angebot_geoeffnet',
  angebot_abgelaufen: 'benachrichtigungen.art.angebot_abgelaufen',
  angebot_nachfass_ende: 'benachrichtigungen.art.angebot_nachfass_ende',
  angebot_nachfass_fehler: 'benachrichtigungen.art.angebot_nachfass_fehler',
};

/** [A-08] Projekt, das die Aktion „Projekt auf Auftrag setzen“ betrifft, oder null. */
export function auftragProjekt(b: Benachrichtigung, darfProjekt: boolean): number | null {
  return darfProjekt && b.art === 'angebot_angenommen' && typeof b.projekt_id === 'number' ? b.projekt_id : null;
}

/** Abschnitt im Projekt-Detail je Bezug (projekt_id leitet der Server aus dem Bezug ab, Scheibe C). */
const PROJEKT_ABSCHNITT: Readonly<Record<string, string>> = {
  ausschreibung: 'ausschreibungen',
  foerderung: 'foerderungen',
  reklamation: 'reklamationen',
  aufgabe: 'aufgaben',
};

/** Ziel einer Benachrichtigung in der Oberfläche. */
export function benachrichtigungZiel(b: Benachrichtigung, darfFreigeben: boolean): string | null {
  if (b.bezug_tabelle === 'lead' && b.bezug_id !== null) {
    return `/leads?lead=${b.bezug_id}`;
  }
  if (b.art === 'recht_vergeben') {
    return '/verwaltung';
  }
  // [A-08] angebot_angenommen, angebot_geoeffnet, angebot_abgelaufen, angebot_nachfass_ende/-fehler -> Angebot
  if (b.bezug_id !== null && (b.bezug_tabelle === 'angebot' || (!b.bezug_tabelle && b.art.startsWith('angebot_')))) {
    return `/angebote/${b.bezug_id}`;
  }
  // [P-08] fällige Wiedervorlagen -> tägliche Liste; Warnung zu einem Projekt -> Projekt
  if (b.art === 'wiedervorlage_faellig') {
    return '/wiedervorlagen';
  }
  if (b.bezug_tabelle === 'projekt' && b.bezug_id !== null) {
    return `/projekte/${b.bezug_id}`;
  }
  // [P-18] Block B: Garantieablauf einer Lieferung -> Bestellung mit der Lieferung (über /lieferungen/{id});
  // ist die Lieferung nicht sichtbar, leitet die Seite zum Projekt aus projekt_id weiter.
  if (b.bezug_tabelle === 'lieferung' && b.bezug_id !== null) {
    return typeof b.projekt_id === 'number' ? `/lieferungen/${b.bezug_id}?projekt=${b.projekt_id}` : `/lieferungen/${b.bezug_id}`;
  }
  // [P-12] [P-15] [P-17] [P-18] Ausschreibung, Förderung, Reklamation, Aufgabe, Lieferung -> deren Projekt
  if (b.projekt_id !== null && b.projekt_id !== undefined) {
    const abschnitt = b.bezug_tabelle ? PROJEKT_ABSCHNITT[b.bezug_tabelle] : undefined;
    return abschnitt ? `/projekte/${b.projekt_id}?abschnitt=${abschnitt}` : `/projekte/${b.projekt_id}`;
  }
  // [P-15] Aufgabe ohne Projekt: „Meine Wiedervorlagen und Aufgaben“
  if (b.bezug_tabelle === 'aufgabe') {
    return '/wiedervorlagen';
  }
  if (b.bezug_tabelle === 'freigabe') {
    return b.art === 'freigabe_offen' && darfFreigeben ? '/freigaben' : '/freigaben/meine';
  }
  return null;
}

function Liste({ schliessen, gezaehlt, aufAuftrag }: { schliessen: () => void; gezaehlt: () => void; aufAuftrag: (projektId: number) => void }) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { hatEinesDerRechte } = useAuth();
  const [filter, setFilter] = useState<'ungelesen' | 'alle'>('ungelesen');
  const liste = useAnfrage(`benachrichtigungen|${filter}`, (signal) =>
    benachrichtigungenLaden({ filter, seite: 1, pro_seite: 20 }, signal),
  );
  const eintraege = liste.daten?.eintraege ?? [];
  const darfProjekt = hatEinesDerRechte(['projekt.bearbeiten']);
  const darfFreigeben = hatEinesDerRechte(['firma.anlegen', 'person.freigeben', 'angebot.marge_freigeben', 'felder.verwalten', 'angebot.bearbeiten']);

  async function oeffnen(b: Benachrichtigung) {
    try {
      if (!b.gelesen_am) await benachrichtigungGelesen(b.id);
    } catch (err) {
      // [R-02] E5: 404 = Bezug inzwischen nicht mehr sichtbar, die Benachrichtigung ist ausgeblendet; still neu laden
      if (fehlerCode(err) === 'nicht_gefunden') {
        liste.neuLaden();
        gezaehlt();
        return;
      }
      // sonst: Markieren ist Zusatz; das Ziel trotzdem öffnen
    }
    gezaehlt();
    const ziel = benachrichtigungZiel(b, darfFreigeben);
    schliessen();
    if (ziel) navigate(ziel);
    else liste.neuLaden();
  }

  async function umschalten(b: Benachrichtigung) {
    try {
      await benachrichtigungGelesen(b.id, b.gelesen_am !== null);
    } catch (err) {
      // [R-02] E5: ausgeblendete Benachrichtigung (404) still übergehen, die Liste lädt ohne sie neu
      if (fehlerCode(err) !== 'nicht_gefunden') throw err;
    } finally {
      liste.neuLaden();
      gezaehlt();
    }
  }

  async function alleGelesen() {
    try {
      await alleBenachrichtigungenGelesen();
    } finally {
      liste.neuLaden();
      gezaehlt();
    }
  }

  return (
    <Stack gap="xs" data-testid="benachrichtigungen-liste">
      <Group justify="space-between" wrap="wrap" gap="xs">
        <SegmentedControl
          size="xs"
          value={filter}
          onChange={(v) => setFilter(v === 'alle' ? 'alle' : 'ungelesen')}
          data={[
            { value: 'ungelesen', label: t('benachrichtigungen.ungelesen') },
            { value: 'alle', label: t('allgemein.alle') },
          ]}
          aria-label={t('benachrichtigungen.filter')}
        />
        <Button size="xs" variant="subtle" onClick={() => void alleGelesen()}>
          {t('benachrichtigungen.alleGelesen')}
        </Button>
      </Group>
      {liste.laden && !liste.daten && <Loader size="sm" aria-label={t('allgemein.laden')} />}
      {liste.fehler !== null && !liste.daten && (
        <Text size="sm" c="dimmed">
          {t('benachrichtigungen.fehler')}
        </Text>
      )}
      {liste.daten && eintraege.length === 0 && (
        <Text size="sm" c="dimmed">
          {t('benachrichtigungen.leer')}
        </Text>
      )}
      {eintraege.map((b) => (
        <Group key={b.id} gap="xs" wrap="nowrap" align="flex-start" data-testid="benachrichtigung" data-gelesen={b.gelesen_am ? 'true' : 'false'}>
          <UnstyledButton onClick={() => void oeffnen(b)} style={{ flex: 1 }} aria-label={t('benachrichtigungen.oeffnen', { titel: b.titel })}>
            <Stack gap={2}>
              <Group gap={6} wrap="nowrap">
                {!b.gelesen_am && <Badge size="xs" color="red" circle aria-hidden>•</Badge>}
                <Text size="sm" fw={b.gelesen_am ? 400 : 700}>
                  {b.titel}
                </Text>
              </Group>
              {b.text && (
                <Text size="xs" c="dimmed" lineClamp={2}>
                  {b.text}
                </Text>
              )}
              <Text size="xs" c="dimmed">
                {t(ART_SCHLUESSEL[b.art] ?? 'benachrichtigungen.art.sonstige')} · {zeitpunktAnzeigen(b.erstellt_am, i18n.language)}
              </Text>
            </Stack>
          </UnstyledButton>
          <Stack gap={4} align="flex-end">
            <Button size="compact-xs" variant="subtle" onClick={() => void umschalten(b)}>
              {b.gelesen_am ? t('benachrichtigungen.alsUngelesen') : t('benachrichtigungen.alsGelesen')}
            </Button>
            {auftragProjekt(b, darfProjekt) !== null && (
              <Button
                size="compact-xs"
                variant="light"
                leftSection={<IconBriefcase size={14} />}
                onClick={() => aufAuftrag(auftragProjekt(b, darfProjekt) as number)}
                data-testid="aktion-auf-auftrag"
              >
                {t('benachrichtigungen.aufAuftrag')}
              </Button>
            )}
          </Stack>
        </Group>
      ))}
    </Stack>
  );
}

export function Benachrichtigungen() {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [offen, steuerung] = useDisclosure(false);
  const anzahl = useAnfrage('benachrichtigungen-anzahl', (signal) => benachrichtigungenAnzahl(signal));
  useInterval(anzahl.neuLaden, TAKT_MS, { autoInvoke: true });
  const ungelesen = anzahl.daten?.ungelesen ?? 0;
  const navigate = useNavigate();
  // Der Dialog liegt außerhalb der Schublade, damit er beim Schließen der Liste nicht verschwindet.
  const [auftragFuer, setAuftragFuer] = useState<number | null>(null);

  const knopf = (
    <Indicator label={ungelesen > 99 ? '99+' : ungelesen} size={18} color="red" disabled={ungelesen === 0} offset={4}>
      <ActionIcon
        variant="subtle"
        size="lg"
        onClick={steuerung.toggle}
        aria-label={t('benachrichtigungen.knopf', { anzahl: ungelesen })}
        data-testid="glocke"
      >
        <IconBell size={22} stroke={1.6} />
      </ActionIcon>
    </Indicator>
  );
  return (
    <>
      {knopf}
      <Drawer
        opened={offen}
        onClose={steuerung.close}
        position={istHandy ? 'bottom' : 'right'}
        size={istHandy ? '80%' : 'md'}
        title={t('benachrichtigungen.titel')}
      >
        {offen && (
          <Liste
            schliessen={steuerung.close}
            gezaehlt={anzahl.neuLaden}
            aufAuftrag={(id) => {
              steuerung.close();
              setAuftragFuer(id);
            }}
          />
        )}
      </Drawer>
      {auftragFuer !== null && (
        <PhaseSetzenDialog
          projektId={auftragFuer}
          ziel={PHASE_AUFTRAG}
          schliessen={() => setAuftragFuer(null)}
          gespeichert={(p) => {
            setAuftragFuer(null);
            navigate(`/projekte/${p.id}`);
          }}
        />
      )}
    </>
  );
}

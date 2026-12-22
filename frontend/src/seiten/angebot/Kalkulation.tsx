// [A-03] Summen, Marge und Mindestmarge-Hinweis; Freigabe der Geschäftsführung anfordern; Stand der Freigabe.
// [R-02] Ohne preise.ek_sehen nur VK-Summen: kein EK, keine Marge, kein „unter Mindestmarge“ (kein Orakel, §12.10).
// Angezeigt wird nur, was die API liefert – nichts wird aus anderen Werten zurückgerechnet.
import { Alert, Anchor, Button, Card, Group, List, Modal, SimpleGrid, Stack, Text, Textarea } from '@mantine/core';
import { IconShieldCheck } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { freigabeAnfordern } from '../../api/angebote';
import { freigabeLaden } from '../../api/crm';
import type { Angebot } from '../../api/typenAngebot';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { fehlerCode } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen, zahlAnzeigen } from '../projekt/werkzeug';
import { GRUND_SCHLUESSEL } from './schluessel';

export function grundText(t: (s: string) => string, grund: string): string {
  const schluessel = GRUND_SCHLUESSEL[grund];
  return schluessel ? t(schluessel) : grund;
}

function Wert({ label, wert, testid }: { label: string; wert: string; testid?: string }) {
  return (
    <Stack gap={0} data-testid={testid}>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text fw={600}>{wert || '–'}</Text>
    </Stack>
  );
}

export function Kalkulation({
  angebot,
  ekSehen,
  darf,
  ungespeichert,
  aktualisieren,
}: {
  angebot: Angebot;
  ekSehen: boolean;
  darf: boolean;
  ungespeichert: boolean;
  aktualisieren: () => void;
}) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const k = angebot.kalkulation;
  const [dialog, setDialog] = useState(false);
  const [kommentar, setKommentar] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const [angefordert, setAngefordert] = useState(false);
  const unter = ekSehen && k.unter_mindestmarge === true;
  const gruende = ekSehen && Array.isArray(k.gruende) ? k.gruende : [];
  const f = angebot.freigabe;
  // [A-03] GF hat den aktuellen Stand freigegeben (auch nach dem Versand): Marge bleibt unter der Mindestmarge,
  // aber es ist nichts mehr zu tun.
  const freigegebenFuerStand = f?.status === 'freigegeben' && f.gilt_fuer_aktuellen_stand;
  // Mit EK-Recht nur, wenn die API „unter Mindestmarge“ meldet; ohne EK-Recht immer im Entwurf (§12.10).
  const kannAnfordern = darf && angebot.status === 'entwurf' && (ekSehen ? unter : true);

  async function anfordern() {
    setSendet(true);
    setFehler(null);
    try {
      await freigabeAnfordern(angebot.id, kommentar.trim() || null);
      setDialog(false);
      setKommentar('');
      setAngefordert(true);
      aktualisieren();
    } catch (err) {
      setFehler(err);
      // Status hat sich geändert (z. B. schon angefordert): Angebot neu laden
      if (['freigabe_offen', 'angebot_status', 'keine_freigabe_noetig'].includes(fehlerCode(err) ?? '')) aktualisieren();
    } finally {
      setSendet(false);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid="kalkulation">
      <Stack gap="sm">
        <SimpleGrid cols={{ base: 2, sm: ekSehen ? 4 : 3 }} spacing="sm">
          <Wert label={t('angebote.kalkulation.vkNetto')} wert={betragAnzeigen(k.vk_netto, i18n.language)} testid="vk-netto" />
          {k.vk_optional > 0 && <Wert label={t('angebote.kalkulation.vkOptional')} wert={betragAnzeigen(k.vk_optional, i18n.language)} />}
          {ekSehen && 'ek_netto' in k && <Wert label={t('angebote.kalkulation.ekNetto')} wert={betragAnzeigen(k.ek_netto, i18n.language)} testid="ek-netto" />}
          {ekSehen && 'marge_eur' in k && (
            <Wert
              label={t('angebote.kalkulation.marge')}
              wert={[betragAnzeigen(k.marge_eur, i18n.language), typeof k.marge_pct === 'number' ? `${zahlAnzeigen(k.marge_pct, i18n.language, 1)} %` : ''].filter(Boolean).join(' · ')}
              testid="marge"
            />
          )}
          {ekSehen && 'mindestmarge_pct' in k && (
            <Wert
              label={t('angebote.kalkulation.mindestmarge')}
              wert={typeof k.mindestmarge_pct === 'number' ? `${zahlAnzeigen(k.mindestmarge_pct, i18n.language, 1)} %` : t('angebote.kalkulation.nichtGesetzt')}
            />
          )}
          {ekSehen && typeof k.min_marge_pct_optional === 'number' && (
            <Wert label={t('angebote.kalkulation.minMargeOptional')} wert={`${zahlAnzeigen(k.min_marge_pct_optional, i18n.language, 1)} %`} />
          )}
        </SimpleGrid>
        {ungespeichert && (
          <Text size="xs" c="dimmed">
            {t('angebote.kalkulation.ausGespeichertem')}
          </Text>
        )}
        {unter && (
          <Alert
            color={freigegebenFuerStand ? 'yellow' : 'orange'}
            variant="light"
            role={freigegebenFuerStand ? 'status' : 'alert'}
            data-testid="unter-mindestmarge"
            title={t('angebote.kalkulation.unterMindestmarge')}
          >
            <Text size="sm">
              {freigegebenFuerStand
                ? t('angebote.kalkulation.unterMindestmargeFreigegeben')
                : t('angebote.kalkulation.unterMindestmargeHinweis')}
            </Text>
            {gruende.length > 0 && (
              <List size="sm" mt={4}>
                {gruende.map((g) => (
                  <List.Item key={g}>{grundText(t, g)}</List.Item>
                ))}
              </List>
            )}
          </Alert>
        )}
        {ekSehen && k.unter_mindestmarge === false && (
          <Text size="sm" c="green.8" data-testid="mindestmarge-erreicht">
            {t('angebote.kalkulation.mindestmargeErreicht')}
          </Text>
        )}

        <FreigabeStand angebot={angebot} />

        {angefordert && angebot.status === 'freigabe_noetig' && (
          <Alert color="green" variant="light" role="status">
            {t('angebote.freigabe.angefordert')}
          </Alert>
        )}
        {kannAnfordern && (
          <Stack gap={4}>
            {!ekSehen && (
              <Text size="sm" c="dimmed">
                {t('angebote.freigabe.hinweisOhneEk')}
              </Text>
            )}
            <Button
              leftSection={<IconShieldCheck size={16} />}
              color="orange"
              variant={ekSehen ? 'filled' : 'light'}
              w="fit-content"
              onClick={() => setDialog(true)}
              disabled={ungespeichert}
            >
              {t('angebote.freigabe.anfordern')}
            </Button>
            {ungespeichert && (
              <Text size="xs" c="dimmed">
                {t('angebote.pos.zuerstSpeichern')}
              </Text>
            )}
          </Stack>
        )}
        {!dialog && <Fehlerhinweis fehler={fehler} />}
        {f?.status === 'offen' && hatEinesDerRechte(['angebot.marge_freigeben']) && (
          <Anchor component={Link} to="/freigaben?typ=mindestmarge" size="sm">
            {t('angebote.freigabe.zurEntscheidung')}
          </Anchor>
        )}
      </Stack>
      <Modal opened={dialog} onClose={() => setDialog(false)} title={t('angebote.freigabe.anfordern')} centered>
        <Stack gap="sm">
          <Text size="sm">{t('angebote.freigabe.dialogText')}</Text>
          <Textarea label={t('angebote.freigabe.kommentar')} autosize minRows={2} value={kommentar} onChange={(e) => setKommentar(e.currentTarget.value)} />
          {fehlerCode(fehler) === 'freigabe_offen' ? (
            <Alert color="orange" variant="light" role="alert">
              {t('angebote.freigabe.schonOffen')}
            </Alert>
          ) : (
            <Fehlerhinweis fehler={fehler} />
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setDialog(false)}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button color="orange" onClick={() => void anfordern()} loading={sendet}>
              {t('angebote.freigabe.anfordernSenden')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Card>
  );
}

/**
 * [A-03] Antrag: wer, wann und mit welcher Begründung. Begründung, beantragt_von und beantragt_am kommen aus
 * GET /freigaben/{id} (Block K); Angebot.freigabe enthält laut Vertrag kein `daten`. Liefert die Angebots-Antwort
 * beantragt_von/beantragt_am schon mit, wird das als Vorbelegung genutzt.
 */
function Antrag({ f }: { f: NonNullable<Angebot['freigabe']> }) {
  const { t, i18n } = useTranslation();
  const geladen = useAnfrage(`freigabe|${f.id}|${f.status}`, (signal) => freigabeLaden(f.id, signal));
  const von = geladen.daten?.beantragt_von ?? f.beantragt_von ?? null;
  const am = geladen.daten?.beantragt_am ?? f.beantragt_am ?? null;
  const begruendung = geladen.daten?.daten.begruendung;
  return (
    <Stack gap={0} data-testid="freigabe-antrag">
      {von && am && (
        <Text size="xs" c="dimmed">
          {t('angebote.freigabe.beantragt', { name: von.name, zeitpunkt: zeitpunktAnzeigen(am, i18n.language) })}
        </Text>
      )}
      {typeof begruendung === 'string' && begruendung.trim() && (
        <Text size="sm" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
          {t('angebote.freigabe.begruendung', { text: begruendung })}
        </Text>
      )}
    </Stack>
  );
}

/** [A-03] Stand der jüngsten Mindestmarge-Freigabe; „gilt nicht mehr“, wenn das Angebot seitdem geändert wurde (§12.5). */
function FreigabeStand({ angebot }: { angebot: Angebot }) {
  const f = angebot.freigabe;
  if (!f) return null;
  return (
    <Stack gap={4}>
      <FreigabeStatus f={f} />
      <Antrag f={f} />
    </Stack>
  );
}

function FreigabeStatus({ f }: { f: NonNullable<Angebot['freigabe']> }) {
  const { t, i18n } = useTranslation();
  const wann = zeitpunktAnzeigen(f.entschieden_am, i18n.language);
  const wer = f.entschieden_von?.name ?? '';
  if (f.status === 'offen') {
    return (
      <Alert color="blue" variant="light" role="status" data-testid="freigabe-stand">
        {t('angebote.freigabe.offen')}
      </Alert>
    );
  }
  if (f.status === 'freigegeben' && !f.gilt_fuer_aktuellen_stand) {
    return (
      <Alert color="orange" variant="light" role="alert" data-testid="freigabe-stand">
        {t('angebote.freigabe.giltNichtMehr', { zeitpunkt: wann })}
      </Alert>
    );
  }
  if (f.status === 'freigegeben') {
    return (
      <Alert color="green" variant="light" role="status" data-testid="freigabe-stand">
        {t('angebote.freigabe.freigegeben', { name: wer, zeitpunkt: wann })}
        {f.kommentar ? ` – ${f.kommentar}` : ''}
      </Alert>
    );
  }
  if (f.status === 'abgelehnt') {
    return (
      <Alert color="red" variant="light" role="status" data-testid="freigabe-stand">
        {t('angebote.freigabe.abgelehnt', { name: wer, zeitpunkt: wann })}
        {f.kommentar ? ` – ${f.kommentar}` : ''}
      </Alert>
    );
  }
  return (
    <Text size="sm" c="dimmed" data-testid="freigabe-stand">
      {t('angebote.freigabe.zurueckgezogen')}
    </Text>
  );
}

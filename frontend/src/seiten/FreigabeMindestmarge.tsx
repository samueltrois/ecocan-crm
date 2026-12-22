// [A-03] Freigabe eines Angebots unter der Mindestmarge durch die Geschäftsführung (Recht angebot.marge_freigeben).
// [R-02] EK, Marge und Gründe nur, wenn die API sie liefert (ohne preise.ek_sehen entfernt) UND die Person das Recht hat.
// [A-03] Begründung des Antragstellers aus daten.begruendung (auch ohne preise.ek_sehen); daten.stand wird nie gelesen.
// 409 freigabe_veraltet: Das Angebot wurde seit der Anforderung geändert, die Freigabe ist zurückgezogen (§12.5).
import { Alert, Anchor, Badge, Button, Card, Group, List, Stack, Text, Textarea } from '@mantine/core';
import { IconCheck, IconX } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { freigabeEntscheiden } from '../api/crm';
import type { FreigabeAusgabe } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { STATUS_SCHLUESSEL, Zeile } from '../komponenten/FreigabeTeile';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode } from '../werkzeuge/fehler';
import { grundText } from './angebot/Kalkulation';
import { betragAnzeigen, zahlAnzeigen } from './projekt/werkzeug';

function zahl(wert: unknown): number | null {
  return typeof wert === 'number' ? wert : null;
}

export function MindestmargeFreigabeKarte({
  f,
  fertig,
  veraltet,
}: {
  f: FreigabeAusgabe;
  fertig: (f: FreigabeAusgabe) => void;
  veraltet: () => void;
}) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const d = f.daten;
  const angebotId = f.bezug?.id ?? f.bezug_id;
  const nummer = f.bezug?.nummer ?? (typeof d.angebot_nummer === 'string' ? d.angebot_nummer : '');
  const darfEntscheiden = f.status === 'offen' && hatEinesDerRechte([f.erforderliches_recht || 'angebot.marge_freigeben']);
  const [kommentar, setKommentar] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState<'freigeben' | 'ablehnen' | null>(null);
  const [istVeraltet, setIstVeraltet] = useState(false);
  const gruende = ekSehen && Array.isArray(d.gruende) ? d.gruende.map(String) : [];
  const prozent = (w: unknown) => (zahl(w) === null ? null : `${zahlAnzeigen(zahl(w), i18n.language, 1)} %`);

  async function entscheiden(entscheidung: 'freigeben' | 'ablehnen') {
    setSendet(entscheidung);
    setFehler(null);
    try {
      fertig(await freigabeEntscheiden(f.id, { entscheidung, kommentar: kommentar.trim() || null }));
    } catch (err) {
      if (fehlerCode(err) === 'freigabe_entschieden') {
        veraltet();
        return;
      }
      if (fehlerCode(err) === 'freigabe_veraltet') setIstVeraltet(true);
      setFehler(err);
    } finally {
      setSendet(null);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid="freigabe" data-freigabe-id={f.id} data-typ="mindestmarge">
      <Stack gap="xs">
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Stack gap={0}>
            {angebotId ? (
              <Anchor component={Link} to={`/angebote/${angebotId}`} fw={600} size="lg">
                {t('freigaben.mindestmarge.angebot', { nummer })}
              </Anchor>
            ) : (
              <Text fw={600} size="lg">
                {t('freigaben.mindestmarge.angebot', { nummer })}
              </Text>
            )}
            {f.bezug?.firma && (
              <Anchor component={Link} to={`/firmen/${f.bezug.firma.id}`} size="sm">
                {f.bezug.firma.name}
              </Anchor>
            )}
          </Stack>
          <Badge variant="light" color={f.status === 'offen' ? 'orange' : f.status === 'freigegeben' ? 'green' : 'gray'}>
            {t(STATUS_SCHLUESSEL[f.status])}
          </Badge>
        </Group>
        <Text size="sm" c="dimmed">
          {t('freigaben.mindestmarge.angefordert', {
            name: f.beantragt_von?.name ?? '',
            zeitpunkt: zeitpunktAnzeigen(f.beantragt_am, i18n.language),
          })}
        </Text>
        {typeof d.begruendung === 'string' && d.begruendung.trim() && (
          <Stack gap={0} data-testid="freigabe-begruendung">
            <Text size="xs" c="dimmed">
              {t('freigaben.mindestmarge.begruendung')}
            </Text>
            <Text size="sm" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
              {d.begruendung}
            </Text>
          </Stack>
        )}
        <Stack gap={0}>
          <Zeile label={t('angebote.kalkulation.vkNetto')} wert={zahl(d.vk_netto) === null ? null : betragAnzeigen(zahl(d.vk_netto), i18n.language)} />
          {ekSehen && (
            <>
              <Zeile label={t('angebote.kalkulation.ekNetto')} wert={zahl(d.ek_netto) === null ? null : betragAnzeigen(zahl(d.ek_netto), i18n.language)} />
              <Zeile label={t('angebote.kalkulation.margeProzent')} wert={prozent(d.marge_pct)} />
              <Zeile label={t('angebote.kalkulation.mindestmarge')} wert={prozent(d.mindestmarge_pct)} />
              <Zeile label={t('angebote.kalkulation.minMargeOptional')} wert={prozent(d.min_marge_pct_optional)} />
              <Zeile label={t('freigaben.mindestmarge.ohneEk')} wert={zahl(d.anzahl_ohne_ek) ? String(d.anzahl_ohne_ek) : null} />
            </>
          )}
        </Stack>
        {gruende.length > 0 && (
          <Stack gap={2}>
            <Text size="sm" fw={600}>
              {t('freigaben.mindestmarge.gruende')}
            </Text>
            <List size="sm">
              {gruende.map((g) => (
                <List.Item key={g}>{grundText(t, g)}</List.Item>
              ))}
            </List>
          </Stack>
        )}
        {ekSehen && Array.isArray(d.gruende) && d.gruende.length === 0 && (
          <Text size="sm" c="green.8">
            {t('freigaben.mindestmarge.keineGruende')}
          </Text>
        )}
        {f.status !== 'offen' && f.entschieden_von && (
          <Text size="sm">
            {t('freigaben.entschieden', { name: f.entschieden_von.name, zeitpunkt: zeitpunktAnzeigen(f.entschieden_am, i18n.language) })}
            {f.kommentar ? ` – ${f.kommentar}` : ''}
          </Text>
        )}
        {istVeraltet && (
          <Alert color="orange" variant="light" role="alert">
            {t('fehler.api.freigabe_veraltet')}
          </Alert>
        )}
        {darfEntscheiden && !istVeraltet && (
          <Stack gap="xs">
            <Textarea label={t('freigaben.kommentar')} autosize minRows={2} value={kommentar} onChange={(e) => setKommentar(e.currentTarget.value)} />
            <Fehlerhinweis fehler={fehler} />
            <Group gap="xs">
              <Button color="green" leftSection={<IconCheck size={18} />} onClick={() => void entscheiden('freigeben')} loading={sendet === 'freigeben'} disabled={sendet !== null}>
                {t('freigaben.freigeben')}
              </Button>
              <Button color="red" variant="light" leftSection={<IconX size={18} />} onClick={() => void entscheiden('ablehnen')} loading={sendet === 'ablehnen'} disabled={sendet !== null}>
                {t('freigaben.ablehnen')}
              </Button>
            </Group>
          </Stack>
        )}
      </Stack>
    </Card>
  );
}

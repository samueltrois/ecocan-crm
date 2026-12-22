// [A-08] Nachfass, Öffnung und Annahme im Angebot-Editor (§12.12):
// - Nachfass-Status: Stufe, nächster Termin oder warum kein weiterer Nachfass kommt; stoppen und fortsetzen.
// - Öffnungen über alle Mails „geöffnet (ungefähr)“ (Mailprogramme laden Bilder vor oder blockieren sie).
// - Annahme: wann, von wem, Bemerkung; Link zur Annahmeseite zum Kopieren (erst nach dem ersten Versand vorhanden).
// Vertragslücke: Einen Grund für „kein weiterer Nachfass“ liefert die API nicht. Abgeleitet wird nur, was eindeutig ist
// (Endstatus, abgelaufen, alle Stufen gesendet); sonst ein neutraler Text.
import { ActionIcon, Alert, Button, Card, CopyButton, Group, Stack, Text, TextInput, Title, Tooltip } from '@mantine/core';
import { IconCheck, IconCopy, IconPlayerPause, IconPlayerPlay } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { nachfassFortsetzen, nachfassStoppen } from '../../api/angebote';
import type { Angebot } from '../../api/typenAngebot';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { datumAnzeigen, zeitpunktAnzeigen } from '../../werkzeuge/datum';

const ENDSTATUS = ['angenommen', 'abgelehnt', 'storniert'];

/** Text zum Nachfass-Stand; `null` = vor dem Versand (kein Nachfass-Plan). */
export function nachfassZustand(a: Angebot): { schluessel: string; werte: Record<string, string | number>; fortsetzbar: boolean; stoppbar: boolean } | null {
  const n = a.nachfass;
  const warVersendet = a.status === 'versendet' || (ENDSTATUS.includes(a.status) && a.versendet_am !== null);
  if (!n || !warVersendet) return null;
  const werte = { stufe: n.stufe, gesamt: n.stufen_gesamt };
  if (a.status === 'versendet' && n.naechstes_am) {
    return { schluessel: 'angebote.nachfass.geplant', werte: { ...werte, datum: n.naechstes_am }, fortsetzbar: false, stoppbar: !a.abgelaufen };
  }
  if (ENDSTATUS.includes(a.status)) {
    return { schluessel: `angebote.nachfass.gestoppt.${a.status}`, werte, fortsetzbar: false, stoppbar: false };
  }
  if (a.abgelaufen) return { schluessel: 'angebote.nachfass.gestoppt.abgelaufen', werte, fortsetzbar: false, stoppbar: false };
  if (n.stufe >= n.stufen_gesamt) return { schluessel: 'angebote.nachfass.gestoppt.alleStufen', werte, fortsetzbar: false, stoppbar: false };
  return { schluessel: 'angebote.nachfass.gestoppt.keinWeiterer', werte, fortsetzbar: true, stoppbar: false };
}

export function AngebotNachfass({ angebot: a, darf, uebernehmen }: { angebot: Angebot; darf: boolean; uebernehmen: (x: Angebot) => void }) {
  const { t, i18n } = useTranslation();
  const [sendet, setSendet] = useState<'stoppen' | 'fortsetzen' | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const zustand = nachfassZustand(a);
  const annahme = a.annahme;
  const oeffnung = a.oeffnung;
  if (!zustand && !annahme?.link && !annahme?.angenommen_am) return null;

  async function aktion(art: 'stoppen' | 'fortsetzen') {
    setSendet(art);
    setFehler(null);
    try {
      uebernehmen(await (art === 'stoppen' ? nachfassStoppen(a.id) : nachfassFortsetzen(a.id)));
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(null);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid="angebot-nachfass">
      <Stack gap="xs">
        <Title order={2} size="h4">
          {t('angebote.nachfass.titel')}
        </Title>
        {annahme?.angenommen_am && (
          <Alert color="green" variant="light" role="status" data-testid="angebot-annahme">
            <Text size="sm">
              {t('angebote.annahme.angenommen', {
                name: annahme.angenommen_name ?? '',
                zeitpunkt: zeitpunktAnzeigen(annahme.angenommen_am, i18n.language),
              })}
            </Text>
            {annahme.bemerkung && (
              <Text size="sm" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }} data-testid="annahme-bemerkung">
                {t('angebote.annahme.bemerkung', { text: annahme.bemerkung })}
              </Text>
            )}
          </Alert>
        )}
        {zustand && (
          <Group justify="space-between" wrap="wrap" gap="xs" data-testid="nachfass-zustand">
            <Text size="sm">
              {t(zustand.schluessel, {
                ...zustand.werte,
                datum: typeof zustand.werte.datum === 'string' ? datumAnzeigen(zustand.werte.datum, i18n.language) : '',
              })}
            </Text>
            {darf && zustand.stoppbar && (
              <Button size="xs" variant="light" color="orange" leftSection={<IconPlayerPause size={14} />} loading={sendet === 'stoppen'} disabled={sendet !== null} onClick={() => void aktion('stoppen')}>
                {t('angebote.nachfass.stoppen')}
              </Button>
            )}
            {darf && zustand.fortsetzbar && (
              <Button size="xs" variant="light" leftSection={<IconPlayerPlay size={14} />} loading={sendet === 'fortsetzen'} disabled={sendet !== null} onClick={() => void aktion('fortsetzen')}>
                {t('angebote.nachfass.fortsetzen')}
              </Button>
            )}
          </Group>
        )}
        <Fehlerhinweis fehler={fehler} />
        {oeffnung && (a.versendet_am || (a.mails?.length ?? 0) > 0) && (
          <Stack gap={0} data-testid="angebot-oeffnung">
            <Text size="sm">
              {oeffnung.oeffnungen > 0
                ? t('angebote.oeffnung.geoeffnet', {
                    count: oeffnung.oeffnungen,
                    zeitpunkt: zeitpunktAnzeigen(oeffnung.erste_oeffnung_am, i18n.language),
                  })
                : t('angebote.oeffnung.nichtGeoeffnet')}
            </Text>
            <Text size="xs" c="dimmed">
              {t('angebote.oeffnung.ungefaehrHinweis')}
            </Text>
          </Stack>
        )}
        {annahme?.link && (
          <Group gap="xs" wrap="nowrap" align="flex-end">
            <TextInput
              label={t('angebote.annahme.link')}
              description={t('angebote.annahme.linkHinweis')}
              value={annahme.link}
              readOnly
              onFocus={(e) => e.currentTarget.select()}
              style={{ flex: 1, minWidth: 0 }}
              data-testid="annahme-link"
            />
            <CopyButton value={annahme.link}>
              {({ copied, copy }) => (
                <Tooltip label={copied ? t('angebote.annahme.kopiert') : t('angebote.annahme.kopieren')} withArrow>
                  <ActionIcon size="lg" variant="light" color={copied ? 'green' : 'blue'} onClick={copy} aria-label={copied ? t('angebote.annahme.kopiert') : t('angebote.annahme.kopieren')}>
                    {copied ? <IconCheck size={18} /> : <IconCopy size={18} />}
                  </ActionIcon>
                </Tooltip>
              )}
            </CopyButton>
          </Group>
        )}
      </Stack>
    </Card>
  );
}

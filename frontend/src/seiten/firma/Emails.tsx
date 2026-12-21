// [K-14] E-Mails einer Firma (gesendet und empfangen), automatisch aus Outlook zugeordnet.
// Hinweis auf den Ablage-Modus (nur Mails aus dem CRM oder alle) und das eigene Postfach:
// verbinden, trennen, jetzt abgleichen (jede angemeldete Person für ihr eigenes Postfach).
import { Alert, Button, Card, Group, Loader, SegmentedControl, Stack, Text } from '@mantine/core';
import { IconMail, IconRefresh } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { emailsLaden, outlookAbgleichen, outlookStatusLaden, outlookTrennen, outlookVerbinden } from '../../api/prio2';
import type { AbgleichErgebnis, FirmaAusgabe } from '../../api/typen';
import { EmailDialog, RichtungBadge } from '../../komponenten/EmailAnzeige';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { TestmodusHinweis } from '../../komponenten/Testmodus';
import { zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

const PRO_SEITE = 20;

export function OutlookPostfach({ geaendert }: { geaendert?: () => void }) {
  const { t, i18n } = useTranslation();
  const status = useAnfrage('outlook-status', (signal) => outlookStatusLaden(signal));
  const [fehler, setFehler] = useState<unknown>(null);
  const [laeuft, setLaeuft] = useState<'verbinden' | 'trennen' | 'abgleichen' | null>(null);
  const [ergebnis, setErgebnis] = useState<AbgleichErgebnis | null>(null);
  const s = status.daten;

  async function ausfuehren(art: 'verbinden' | 'trennen' | 'abgleichen') {
    setLaeuft(art);
    setFehler(null);
    setErgebnis(null);
    try {
      if (art === 'verbinden') await outlookVerbinden();
      if (art === 'trennen') await outlookTrennen();
      if (art === 'abgleichen') {
        setErgebnis(await outlookAbgleichen());
        geaendert?.();
      }
      status.neuLaden();
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(null);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid="outlook-postfach">
      <Stack gap="xs">
        <Group gap="xs" wrap="wrap">
          <IconMail size={18} />
          <Text fw={600}>{t('emails.postfach.titel')}</Text>
          {s && <TestmodusHinweis adapter={s.adapter} />}
        </Group>
        <Fehlerhinweis fehler={status.fehler} />
        {s && (
          <>
            <Text size="sm" data-testid="ablage-hinweis">
              {s.ablage === 'alle' ? t('emails.ablage.alle') : t('emails.ablage.nur_crm')}
            </Text>
            <Text size="sm" c={s.verbunden ? 'green.8' : 'dimmed'}>
              {s.verbunden
                ? t('emails.postfach.verbunden', {
                    konto: s.konto ?? '',
                    zeitpunkt: s.verbunden_am ? zeitpunktAnzeigen(s.verbunden_am, i18n.language) : '',
                  })
                : t('emails.postfach.nichtVerbunden')}
            </Text>
            <Group gap="xs" wrap="wrap">
              {s.verbunden ? (
                <>
                  <Button
                    size="sm"
                    leftSection={<IconRefresh size={16} />}
                    onClick={() => void ausfuehren('abgleichen')}
                    loading={laeuft === 'abgleichen'}
                  >
                    {t('emails.postfach.abgleichen')}
                  </Button>
                  <Button size="sm" variant="default" onClick={() => void ausfuehren('trennen')} loading={laeuft === 'trennen'}>
                    {t('emails.postfach.trennen')}
                  </Button>
                </>
              ) : (
                <Button size="sm" onClick={() => void ausfuehren('verbinden')} loading={laeuft === 'verbinden'}>
                  {t('emails.postfach.verbinden')}
                </Button>
              )}
            </Group>
          </>
        )}
        {ergebnis && (
          <Alert color="green" variant="light" role="status">
            {t('emails.postfach.ergebnis', {
              neu: ergebnis.neu,
              doppelt: ergebnis.doppelt,
              nichtZugeordnet: ergebnis.nicht_zugeordnet,
              nichtAusCrm: ergebnis.nicht_aus_crm,
            })}
          </Alert>
        )}
        <Fehlerhinweis fehler={fehler} />
      </Stack>
    </Card>
  );
}

export function EmailsAbschnitt({ firma }: { firma: FirmaAusgabe }) {
  const { t, i18n } = useTranslation();
  const [richtung, setRichtung] = useState('');
  const [seite, setSeite] = useState(1);
  const [offen, setOffen] = useState<number | null>(null);
  const liste = useAnfrage(`emails|${firma.id}|${richtung}|${seite}`, (signal) =>
    emailsLaden({ firma_id: firma.id, richtung: richtung || undefined, seite, pro_seite: PRO_SEITE }, signal),
  );
  const eintraege = liste.daten?.eintraege ?? [];

  return (
    <Stack gap="md">
      <OutlookPostfach geaendert={liste.neuLaden} />
      <SegmentedControl
        value={richtung}
        onChange={(v) => {
          setRichtung(v);
          setSeite(1);
        }}
        data={[
          { value: '', label: t('allgemein.alle') },
          { value: 'eingehend', label: t('emails.eingehend') },
          { value: 'ausgehend', label: t('emails.ausgehend') },
        ]}
        aria-label={t('emails.richtung')}
        maw={420}
      />
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('emails.leer')}</Text>}
      <Stack gap="xs">
        {eintraege.map((m) => (
          <Card
            key={m.id}
            withBorder
            padding="sm"
            radius="md"
            component="button"
            type="button"
            onClick={() => setOffen(m.id)}
            style={{ textAlign: 'left', cursor: 'pointer' }}
            data-testid="email"
            aria-label={t('emails.oeffnen', { betreff: m.betreff ?? t('emails.ohneBetreff') })}
          >
            <Stack gap={2}>
              <Group gap="xs" wrap="wrap">
                <RichtungBadge e={m} />
                <Text size="sm" c="dimmed">
                  {zeitpunktAnzeigen(m.gesendet_am, i18n.language)}
                </Text>
              </Group>
              <Text fw={600} style={{ wordBreak: 'break-word' }}>
                {m.betreff ?? t('emails.ohneBetreff')}
              </Text>
              <Text size="sm" c="dimmed" style={{ wordBreak: 'break-word' }}>
                {m.richtung === 'eingehend' ? t('emails.von', { adresse: m.absender }) : t('emails.an', { adressen: m.empfaenger.join(', ') })}
              </Text>
              {m.inhalt_text && (
                <Text size="sm" lineClamp={2}>
                  {m.inhalt_text}
                </Text>
              )}
            </Stack>
          </Card>
        ))}
      </Stack>
      {liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
      <EmailDialog id={offen} schliessen={() => setOffen(null)} />
    </Stack>
  );
}

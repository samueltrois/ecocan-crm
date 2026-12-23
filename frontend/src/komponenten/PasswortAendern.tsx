// [R-01] Eigenes Passwort ändern (POST /auth/passwort, Block R, R1) für jede angemeldete Person. Das neue Passwort
// braucht mindestens 8 Zeichen; die API widerruft alle anderen Sitzungen und Token, die laufende Sitzung bleibt.
import { Alert, Button, Group, Modal, PasswordInput, Stack, Text } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { eigenesPasswortAendern } from '../api/verwaltung';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { fehlerCode, feldFehler } from '../werkzeuge/fehler';
import { Fehlerhinweis } from './Fehlerhinweis';

export function PasswortAendernDialog({ offen, schliessen }: { offen: boolean; schliessen: () => void }) {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [alt, setAlt] = useState('');
  const [neu, setNeu] = useState('');
  const [wiederholung, setWiederholung] = useState('');
  const [pruef, setPruef] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const [fertig, setFertig] = useState(false);

  function zuruecksetzen() {
    setAlt('');
    setNeu('');
    setWiederholung('');
    setPruef({});
    setFehler(null);
    setFertig(false);
  }

  async function speichern(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const p: Record<string, string> = {};
    if (!alt) p.alt = t('verwaltung.passwort.altFehlt');
    if (neu.length < 8) p.neu = t('verwaltung.passwort.zuKurz');
    else if (neu !== wiederholung) p.wiederholung = t('verwaltung.passwort.ungleich');
    setPruef(p);
    if (Object.keys(p).length > 0) return;
    setSendet(true);
    setFehler(null);
    try {
      await eigenesPasswortAendern(alt, neu);
      setFertig(true);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const code = fehlerCode(fehler);
  const server = feldFehler(fehler);
  return (
    <Modal
      opened={offen}
      onClose={() => {
        zuruecksetzen();
        schliessen();
      }}
      title={t('verwaltung.passwort.titel')}
      fullScreen={istHandy}
      centered
    >
      {fertig ? (
        <Stack gap="sm">
          <Alert color="green" variant="light" role="status">
            {t('verwaltung.passwort.geaendert')}
          </Alert>
          <Group justify="flex-end">
            <Button
              onClick={() => {
                zuruecksetzen();
                schliessen();
              }}
            >
              {t('allgemein.schliessen')}
            </Button>
          </Group>
        </Stack>
      ) : (
        <form onSubmit={(e) => void speichern(e)} noValidate>
          <Stack gap="sm">
            <Text size="sm" c="dimmed">
              {t('verwaltung.passwort.hinweis')}
            </Text>
            <PasswordInput
              label={t('verwaltung.passwort.alt')}
              value={alt}
              onChange={(e) => setAlt(e.currentTarget.value)}
              error={pruef.alt ?? (code === 'passwort_falsch' ? t('fehler.api.passwort_falsch') : undefined)}
              autoComplete="current-password"
            />
            <PasswordInput
              label={t('verwaltung.passwort.neu')}
              value={neu}
              onChange={(e) => setNeu(e.currentTarget.value)}
              error={pruef.neu ?? server.neues_passwort}
              autoComplete="new-password"
            />
            <PasswordInput
              label={t('verwaltung.passwort.wiederholung')}
              value={wiederholung}
              onChange={(e) => setWiederholung(e.currentTarget.value)}
              error={pruef.wiederholung}
              autoComplete="new-password"
            />
            {code !== 'passwort_falsch' && <Fehlerhinweis fehler={fehler} />}
            <Group justify="flex-end">
              <Button
                variant="default"
                onClick={() => {
                  zuruecksetzen();
                  schliessen();
                }}
              >
                {t('allgemein.abbrechen')}
              </Button>
              <Button type="submit" loading={sendet}>
                {t('verwaltung.passwort.speichern')}
              </Button>
            </Group>
          </Stack>
        </form>
      )}
    </Modal>
  );
}

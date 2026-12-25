// [R-01] Anmeldung. [T-04] Sprachauswahl aus den vorhandenen Sprachdateien.
import { Alert, Button, Center, Paper, PasswordInput, Select, Stack, Text, TextInput, Title } from '@mantine/core';
import { IconAlertCircle } from '@tabler/icons-react';
import type { TFunction } from 'i18next';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Navigate, useLocation, useNavigate } from 'react-router';
import { ApiFehler } from '../api/client';
import { useAuth } from '../auth/kontext';
import { spracheSpeichern, verfuegbareSprachen } from '../i18n';
import { fehlerDetails } from '../werkzeuge/fehler';

function zielNachAnmeldung(state: unknown): string {
  if (state && typeof state === 'object' && 'von' in state && typeof state.von === 'string' && state.von.startsWith('/')) {
    return state.von;
  }
  return '/';
}

/** [R-01] Falsche Daten, Sperre nach zu vielen Versuchen (429, `details.retry_after` in Sekunden) oder Störung. */
function anmeldeFehler(t: TFunction, err: unknown): string {
  if (err instanceof ApiFehler && err.status === 401) return t('anmeldung.fehler.ungueltig');
  if (err instanceof ApiFehler && err.status === 429) {
    const sekunden = fehlerDetails(err).retry_after;
    return typeof sekunden === 'number' && sekunden > 0 ? t('anmeldung.fehler.gesperrtMinuten', { count: Math.ceil(sekunden / 60) }) : t('anmeldung.fehler.gesperrt');
  }
  return t('anmeldung.fehler.allgemein');
}

export function Anmeldung() {
  const { t, i18n } = useTranslation();
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const ziel = zielNachAnmeldung(location.state);

  const [login, setLogin] = useState('');
  const [passwort, setPasswort] = useState('');
  const [fehler, setFehler] = useState<string | null>(null);
  const [sendet, setSendet] = useState(false);

  if (auth.zustand === 'angemeldet') {
    return <Navigate to={ziel} replace />;
  }

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!login.trim() || !passwort) {
      setFehler(t('anmeldung.fehler.pflicht'));
      return;
    }
    setFehler(null);
    setSendet(true);
    try {
      await auth.anmelden(login.trim(), passwort);
      navigate(ziel, { replace: true });
    } catch (err) {
      // Texte kommen aus der Sprachdatei, nicht aus der Server-Meldung (T-04).
      setFehler(anmeldeFehler(t, err));
      setPasswort('');
    } finally {
      setSendet(false);
    }
  }

  const sprachen = verfuegbareSprachen.map((code) => ({ value: code, label: i18n.t('sprache.name', { lng: code }) }));

  return (
    <Center mih="100dvh" p="md">
      <Paper withBorder shadow="sm" p="lg" radius="md" w="100%" maw={400}>
        <form onSubmit={absenden} noValidate>
          <Stack gap="md">
            <div>
              <Text fw={700} c="ecocan.7">
                {t('app.name')}
              </Text>
              <Title order={1} size="h2">
                {t('anmeldung.titel')}
              </Title>
              <Text c="dimmed" size="sm">
                {t('anmeldung.untertitel')}
              </Text>
            </div>
            {fehler && (
              <Alert color="red" icon={<IconAlertCircle size={18} />} role="alert">
                {fehler}
              </Alert>
            )}
            <TextInput
              label={t('anmeldung.login')}
              autoComplete="username"
              autoCapitalize="none"
              value={login}
              onChange={(e) => setLogin(e.currentTarget.value)}
              required
              size="md"
            />
            <PasswordInput
              label={t('anmeldung.passwort')}
              autoComplete="current-password"
              visibilityToggleButtonProps={{ 'aria-label': t('anmeldung.passwortZeigen') }}
              value={passwort}
              onChange={(e) => setPasswort(e.currentTarget.value)}
              required
              size="md"
            />
            <Button type="submit" loading={sendet} size="md" fullWidth>
              {t('anmeldung.absenden')}
            </Button>
            <Select
              label={t('sprache.auswahl')}
              data={sprachen}
              value={i18n.resolvedLanguage ?? i18n.language}
              allowDeselect={false}
              onChange={(code) => {
                if (code) {
                  spracheSpeichern(code);
                  void i18n.changeLanguage(code);
                }
              }}
            />
          </Stack>
        </form>
      </Paper>
    </Center>
  );
}

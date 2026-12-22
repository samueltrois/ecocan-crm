// [R-03] Neuer Wert für eine erweiterbare Auswahlliste direkt am Auswahlfeld (z. B. Projektrolle, Verlustgrund,
// Förderprogramm), nur bei `erweiterbar = true`. Mit felder.verwalten: anlegen (POST /auswahllisten/{liste}/werte, gleicher Name -> 409 mit dem
// vorhandenen Code). Ohne: vorschlagen (POST …/vorschlaege): vorhanden/angelegt -> auswählen, sonst Freigabe mit
// Hinweis auf „Meine Vorschläge“. Danach werden die Auswahllisten neu geladen.
import { Alert, Anchor, Button, Group, Stack, Text, TextInput } from '@mantine/core';
import { IconPlus } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { auswahlwertAnlegen, auswahlwertVorschlagen } from '../api/projekte';
import { useAuth } from '../auth/kontext';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { fehlerCode, fehlerDetails } from '../werkzeuge/fehler';
import { Fehlerhinweis } from './Fehlerhinweis';

type Meldung = { art: 'angelegt' | 'vorhanden' } | { art: 'freigabe'; name: string };

export function NeuerAuswahlwert({ liste, gewaehlt }: { liste: string; gewaehlt: (code: string) => void }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const auswahl = useAuswahl();
  const darfAnlegen = hatEinesDerRechte(['felder.verwalten']);
  const [offen, setOffen] = useState(false);
  const [name, setName] = useState('');
  const [sendet, setSendet] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [meldung, setMeldung] = useState<Meldung | null>(null);
  // Nur Listen mit erweiterbar = true nehmen neue Werte an (sonst 422 liste_nicht_erweiterbar)
  const erweiterbar = auswahl.listen.find((l) => l.code === liste)?.erweiterbar === true;

  async function absenden() {
    const bezeichnung = name.trim();
    if (!bezeichnung) return;
    setSendet(true);
    setFehler(null);
    setMeldung(null);
    try {
      if (darfAnlegen) {
        const wert = await auswahlwertAnlegen(liste, bezeichnung);
        auswahl.neuLaden();
        gewaehlt(wert.code);
        setMeldung({ art: 'angelegt' });
      } else {
        const ergebnis = await auswahlwertVorschlagen(liste, bezeichnung);
        if (ergebnis.ergebnis === 'freigabe' || !ergebnis.wert) {
          setMeldung({ art: 'freigabe', name: bezeichnung });
        } else {
          if (ergebnis.ergebnis === 'angelegt') auswahl.neuLaden();
          gewaehlt(ergebnis.wert.code);
          setMeldung({ art: ergebnis.ergebnis });
        }
      }
      setName('');
      setOffen(false);
    } catch (err) {
      const code = fehlerDetails(err).code;
      if (fehlerCode(err) === 'auswahlwert_doppelt' && typeof code === 'string') {
        gewaehlt(code);
        setMeldung({ art: 'vorhanden' });
        setName('');
        setOffen(false);
      } else {
        setFehler(err);
      }
    } finally {
      setSendet(false);
    }
  }

  if (!erweiterbar) return null;

  return (
    <Stack gap={4} data-testid={`neuer-wert-${liste}`}>
      {!offen && (
        <Button
          size="compact-sm"
          variant="subtle"
          leftSection={<IconPlus size={14} />}
          w="fit-content"
          onClick={() => {
            setOffen(true);
            setMeldung(null);
          }}
        >
          {t('auswahlwerte.neu')}
        </Button>
      )}
      {offen && (
        <Group gap="xs" align="flex-end" wrap="wrap">
          <TextInput
            label={t('auswahlwerte.bezeichnung')}
            description={darfAnlegen ? undefined : t('auswahlwerte.vorschlagHinweis')}
            value={name}
            onChange={(e) => setName(e.currentTarget.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                void absenden();
              }
            }}
            style={{ flex: 1, minWidth: 180 }}
          />
          <Button onClick={() => void absenden()} loading={sendet} disabled={!name.trim()}>
            {t(darfAnlegen ? 'auswahlwerte.anlegen' : 'auswahlwerte.vorschlagen')}
          </Button>
          <Button variant="default" onClick={() => setOffen(false)}>
            {t('allgemein.abbrechen')}
          </Button>
        </Group>
      )}
      <Fehlerhinweis fehler={fehler} />
      {meldung?.art === 'freigabe' && (
        <Alert color="blue" variant="light" role="status" p="xs">
          <Text size="sm">{t('auswahlwerte.zurFreigabe', { name: meldung.name })}</Text>
          <Anchor component={Link} to="/freigaben/meine" size="sm">
            {t('auswahlwerte.meineVorschlaege')}
          </Anchor>
        </Alert>
      )}
      {meldung && meldung.art !== 'freigabe' && (
        <Text size="sm" c="green.8" role="status">
          {t(meldung.art === 'angelegt' ? 'auswahlwerte.angelegt' : 'auswahlwerte.vorhanden')}
        </Text>
      )}
    </Stack>
  );
}

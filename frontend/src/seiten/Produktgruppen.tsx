// [A-02] Verwaltung: Produktgruppen (einstellungen.verwalten) und Standard-Aufschlagsfaktoren je Produktgruppe und
// Vertriebsweg (zusätzlich preise.ek_sehen, §12.1). [R-02] Ohne preise.ek_sehen wird die Faktor-Matrix weder
// geladen noch gezeigt (Faktor × EK = VK verrät den EK).
import { Alert, Badge, Button, Card, Checkbox, Group, Loader, Stack, Text, TextInput, Title } from '@mantine/core';
import { IconDeviceFloppy, IconPlus } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  faktorMatrixLaden,
  produktgruppeAendern,
  produktgruppeAnlegen,
  produktgruppeFaktorenSetzen,
  produktgruppenLaden,
} from '../api/angebote';
import { codeVon, type FaktorEintrag, type Produktgruppe } from '../api/typenAngebot';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { zahlFuerEingabe, zahlLesen } from './projekt/werkzeug';

function GruppeAnlegen({ fertig }: { fertig: () => void }) {
  const { t } = useTranslation();
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [pruefung, setPruefung] = useState<string | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function anlegen() {
    const c = code.trim();
    if (!c || !name.trim()) {
      setPruefung(t('produktgruppen.pflicht'));
      return;
    }
    if (!/^[a-z][a-z0-9_]*$/.test(c)) {
      setPruefung(t('produktgruppen.codeFormat'));
      return;
    }
    setPruefung(null);
    setSendet(true);
    setFehler(null);
    try {
      await produktgruppeAnlegen({ code: c, name: name.trim() });
      setCode('');
      setName('');
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md">
      <Stack gap="xs">
        <Text fw={600}>{t('produktgruppen.neu')}</Text>
        <Group align="flex-end" gap="xs" wrap="wrap">
          <TextInput label={t('produktgruppen.code')} description={t('produktgruppen.codeHinweis')} value={code} onChange={(e) => setCode(e.currentTarget.value)} maw={220} />
          <TextInput label={t('produktgruppen.name')} value={name} onChange={(e) => setName(e.currentTarget.value)} maw={300} />
          <Button leftSection={<IconPlus size={16} />} onClick={() => void anlegen()} loading={sendet}>
            {t('produktgruppen.anlegen')}
          </Button>
        </Group>
        {pruefung && (
          <Text size="sm" c="red.7" role="alert">
            {pruefung}
          </Text>
        )}
        <Fehlerhinweis fehler={fehler} />
      </Stack>
    </Card>
  );
}

function GruppeZeile({
  g,
  ekSehen,
  vertriebswege,
  faktoren,
  gespeichert,
}: {
  g: Produktgruppe;
  ekSehen: boolean;
  vertriebswege: { value: string; label: string }[];
  faktoren: FaktorEintrag[];
  gespeichert: () => void;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState(g.name);
  const [aktiv, setAktiv] = useState(g.aktiv);
  const [werte, setWerte] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      vertriebswege.map((v) => {
        const e = faktoren.find((f) => codeVon(f.produktgruppe) === g.code && codeVon(f.vertriebsweg) === v.value);
        return [v.value, e ? zahlFuerEingabe(e.faktor) : ''];
      }),
    ),
  );
  const [pruefung, setPruefung] = useState<string | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const [ok, setOk] = useState(false);

  async function speichern() {
    const liste: { vertriebsweg: string; faktor: number }[] = [];
    if (ekSehen) {
      for (const v of vertriebswege) {
        const text = werte[v.value] ?? '';
        if (!text.trim()) continue;
        const f = zahlLesen(text, 3, true);
        if (typeof f !== 'number' || f <= 0) {
          setPruefung(t('produktgruppen.faktorUngueltig', { weg: v.label }));
          return;
        }
        liste.push({ vertriebsweg: v.value, faktor: f });
      }
    }
    if (!name.trim()) {
      setPruefung(t('produktgruppen.pflicht'));
      return;
    }
    setPruefung(null);
    setSendet(true);
    setFehler(null);
    setOk(false);
    try {
      if (name.trim() !== g.name || aktiv !== g.aktiv) await produktgruppeAendern(g.id, { name: name.trim(), aktiv });
      if (ekSehen) await produktgruppeFaktorenSetzen(g.id, liste);
      setOk(true);
      gespeichert();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid="produktgruppe" data-code={g.code}>
      <Stack gap="xs">
        <Group gap="xs" wrap="wrap" align="flex-end">
          <TextInput label={t('produktgruppen.name')} aria-label={t('produktgruppen.nameVon', { code: g.code })} value={name} onChange={(e) => setName(e.currentTarget.value)} maw={300} />
          <Badge variant="outline" color="gray" style={{ textTransform: 'none' }}>
            {g.code}
          </Badge>
          <Checkbox label={t('produktgruppen.aktiv')} checked={aktiv} onChange={(e) => setAktiv(e.currentTarget.checked)} />
        </Group>
        {ekSehen && (
          <Group gap="xs" wrap="wrap" align="flex-end" data-testid="faktoren">
            {vertriebswege.map((v) => (
              <TextInput
                key={v.value}
                label={t('produktgruppen.faktorFuer', { weg: v.label })}
                aria-label={t('produktgruppen.faktorVon', { gruppe: g.name, weg: v.label })}
                inputMode="decimal"
                placeholder={t('produktgruppen.keinFaktor')}
                value={werte[v.value] ?? ''}
                onChange={(e) => {
                  const wert = e.currentTarget.value;
                  setWerte((alt) => ({ ...alt, [v.value]: wert }));
                }}
                maw={200}
              />
            ))}
          </Group>
        )}
        {pruefung && (
          <Text size="sm" c="red.7" role="alert">
            {pruefung}
          </Text>
        )}
        <Fehlerhinweis fehler={fehler} />
        {ok && (
          <Text size="sm" c="green.8" role="status">
            {t('produktgruppen.gespeichert')}
          </Text>
        )}
        <Button size="xs" variant="light" leftSection={<IconDeviceFloppy size={14} />} w="fit-content" onClick={() => void speichern()} loading={sendet}>
          {t('produktgruppen.speichernFuer', { name: g.name })}
        </Button>
      </Stack>
    </Card>
  );
}

export function Produktgruppen() {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const auswahl = useAuswahl();
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const gruppen = useAnfrage('produktgruppen-verwaltung', (signal) => produktgruppenLaden(signal));
  const matrix = useAnfrage(ekSehen ? 'faktor-matrix' : null, (signal) => faktorMatrixLaden(signal));
  const vertriebswege = auswahl.optionen('vertriebsweg');
  const bereit = gruppen.daten && (!ekSehen || matrix.daten) && vertriebswege.length > 0;

  return (
    <Stack gap="md" data-ansicht="produktgruppen">
      <Seitenkopf titel={t('ansichten.produktgruppen.titel')} />
      <Text size="sm" c="dimmed">
        {t('produktgruppen.hinweis')}
      </Text>
      {ekSehen ? (
        <Alert color="blue" variant="light" role="note">
          {t('produktgruppen.hinweisFaktoren')}
        </Alert>
      ) : (
        <Alert color="gray" variant="light" role="note" data-testid="ohne-ek-hinweis">
          {t('produktgruppen.ohneEk')}
        </Alert>
      )}
      <GruppeAnlegen fertig={gruppen.neuLaden} />
      <Title order={2} size="h4">
        {t('produktgruppen.liste')}
      </Title>
      <Fehlerhinweis fehler={gruppen.fehler ?? matrix.fehler} />
      {!bereit && (gruppen.laden || matrix.laden) && <Loader aria-label={t('allgemein.laden')} />}
      {gruppen.daten && gruppen.daten.length === 0 && <Text c="dimmed">{t('produktgruppen.leer')}</Text>}
      {bereit && (
        <Stack gap="sm">
          {(gruppen.daten ?? []).map((g) => (
            <GruppeZeile
              key={g.id}
              g={g}
              ekSehen={ekSehen}
              vertriebswege={vertriebswege}
              faktoren={matrix.daten ?? []}
              gespeichert={() => {
                gruppen.neuLaden();
                if (ekSehen) matrix.neuLaden();
              }}
            />
          ))}
        </Stack>
      )}
    </Stack>
  );
}

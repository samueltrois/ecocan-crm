// [P-16] Energie und CO₂ je Projekt: Verbrauch alt/neu (kWh/Jahr), CO₂-Faktor (g/kWh), „als Referenz freigegeben“.
// Die Einsparung rechnet der Server (einsparung_kwh_jahr, einsparung_co2_kg_jahr nur mit Faktor, sonst „Faktor fehlt“).
// Bearbeiten mit projekt.bearbeiten: eigenes PATCH nur mit den geänderten Energiefeldern.
import { Button, Card, Checkbox, Group, Paper, SimpleGrid, Stack, Text, TextInput, Title } from '@mantine/core';
import { IconLeaf, IconPencil } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { projektAendern } from '../../api/projekte';
import type { ProjektAenderung, ProjektAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { feldFehler } from '../../werkzeuge/fehler';
import { zahlAnzeigen, zahlFuerEingabe, zahlLesen } from './werkzeug';

type Zahlfeld = 'verbrauch_alt_kwh_jahr' | 'verbrauch_neu_kwh_jahr' | 'co2_faktor_g_kwh';
const ZAHLFELDER: readonly Zahlfeld[] = ['verbrauch_alt_kwh_jahr', 'verbrauch_neu_kwh_jahr', 'co2_faktor_g_kwh'];
const LABEL: Readonly<Record<Zahlfeld, string>> = {
  verbrauch_alt_kwh_jahr: 'projekte.energie.alt',
  verbrauch_neu_kwh_jahr: 'projekte.energie.neu',
  co2_faktor_g_kwh: 'projekte.energie.faktor',
};

/** Prüft die Eingaben (leer = null, >= 0, höchstens 2 Nachkommastellen) und liefert nur geänderte Felder. */
export function energieAenderung(
  p: Pick<ProjektAusgabe, Zahlfeld | 'als_referenz_freigegeben'>,
  texte: Record<Zahlfeld, string>,
  referenz: boolean,
): { daten: ProjektAenderung; fehler: Partial<Record<Zahlfeld, string>> } {
  const daten: ProjektAenderung = {};
  const fehler: Partial<Record<Zahlfeld, string>> = {};
  for (const feld of ZAHLFELDER) {
    const wert = zahlLesen(texte[feld]);
    if (wert === undefined || (wert !== null && wert < 0)) {
      fehler[feld] = 'projekte.energie.ungueltig';
    } else if (wert !== p[feld]) {
      daten[feld] = wert;
    }
  }
  if (referenz !== p.als_referenz_freigegeben) daten.als_referenz_freigegeben = referenz;
  return { daten, fehler };
}

function Wert({ label, wert, einheit, testId, leer }: { label: string; wert: number | null; einheit: string; testId: string; leer: string }) {
  const { i18n } = useTranslation();
  return (
    <Paper withBorder p="xs" radius="md" data-testid={testId}>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text fw={600}>{wert === null ? leer : `${zahlAnzeigen(wert, i18n.language)} ${einheit}`}</Text>
    </Paper>
  );
}

function Bearbeiten({ p, fertig, abbrechen }: { p: ProjektAusgabe; fertig: () => void; abbrechen: () => void }) {
  const { t } = useTranslation();
  const [texte, setTexte] = useState<Record<Zahlfeld, string>>(() => ({
    verbrauch_alt_kwh_jahr: zahlFuerEingabe(p.verbrauch_alt_kwh_jahr),
    verbrauch_neu_kwh_jahr: zahlFuerEingabe(p.verbrauch_neu_kwh_jahr),
    co2_faktor_g_kwh: zahlFuerEingabe(p.co2_faktor_g_kwh),
  }));
  const [referenz, setReferenz] = useState(p.als_referenz_freigegeben);
  const [pruef, setPruef] = useState<Partial<Record<Zahlfeld, string>>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const server = feldFehler(fehler);

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const { daten, fehler: neu } = energieAenderung(p, texte, referenz);
    setPruef(neu);
    if (Object.keys(neu).length > 0) return;
    if (Object.keys(daten).length === 0) {
      fertig();
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      await projektAendern(p.id, daten);
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <form onSubmit={(e) => void absenden(e)} noValidate data-testid="energie-bearbeiten">
      <Stack gap="sm">
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          {ZAHLFELDER.map((feld) => (
            <TextInput
              key={feld}
              label={t(LABEL[feld])}
              inputMode="decimal"
              value={texte[feld]}
              onChange={(ev) => {
                const wert = ev.currentTarget.value;
                setTexte((alt) => ({ ...alt, [feld]: wert }));
                setPruef((alt) => ({ ...alt, [feld]: undefined }));
              }}
              error={pruef[feld] ? t(pruef[feld] ?? '') : server[feld]}
            />
          ))}
        </SimpleGrid>
        <Checkbox label={t('projekte.energie.referenz')} checked={referenz} onChange={(ev) => setReferenz(ev.currentTarget.checked)} />
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet}>
            {t('projekte.speichern')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

export function Energie({ p, gespeichert }: { p: ProjektAusgabe; gespeichert: () => void }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [bearbeiten, setBearbeiten] = useState(false);
  const leer = t('projekte.energie.leer');
  return (
    <Card withBorder padding="sm" radius="md" data-testid="projekt-energie">
      <Stack gap="xs">
        <Group justify="space-between" wrap="wrap" gap="xs">
          <Group gap={6}>
            <IconLeaf size={18} color="var(--mantine-color-green-7)" />
            <Title order={2} size="h4">
              {t('projekte.energie.titel')}
            </Title>
          </Group>
          {!bearbeiten && hatEinesDerRechte(['projekt.bearbeiten']) && (
            <Button size="xs" variant="light" leftSection={<IconPencil size={14} />} onClick={() => setBearbeiten(true)}>
              {t('projekte.energie.bearbeiten')}
            </Button>
          )}
        </Group>
        {bearbeiten ? (
          <Bearbeiten
            p={p}
            abbrechen={() => setBearbeiten(false)}
            fertig={() => {
              setBearbeiten(false);
              gespeichert();
            }}
          />
        ) : (
          <>
            <SimpleGrid cols={{ base: 2, sm: 3, lg: 5 }} spacing="xs">
              <Wert testId="energie-alt" label={t('projekte.energie.alt')} wert={p.verbrauch_alt_kwh_jahr} einheit="kWh" leer={leer} />
              <Wert testId="energie-neu" label={t('projekte.energie.neu')} wert={p.verbrauch_neu_kwh_jahr} einheit="kWh" leer={leer} />
              <Wert testId="energie-faktor" label={t('projekte.energie.faktor')} wert={p.co2_faktor_g_kwh} einheit="g/kWh" leer={leer} />
              <Wert
                testId="einsparung-kwh"
                label={t('projekte.energie.einsparungKwh')}
                wert={p.einsparung_kwh_jahr}
                einheit="kWh"
                leer={t('projekte.energie.nochOffen')}
              />
              <Wert
                testId="einsparung-co2"
                label={t('projekte.energie.einsparungCo2')}
                wert={p.einsparung_co2_kg_jahr}
                einheit="kg"
                leer={p.einsparung_kwh_jahr !== null && p.co2_faktor_g_kwh === null ? t('projekte.energie.faktorFehlt') : t('projekte.energie.nochOffen')}
              />
            </SimpleGrid>
            <Text size="sm" data-testid="energie-referenz" c={p.als_referenz_freigegeben ? 'green.8' : 'dimmed'}>
              {t(p.als_referenz_freigegeben ? 'projekte.energie.referenzJa' : 'projekte.energie.referenzNein')}
            </Text>
          </>
        )}
      </Stack>
    </Card>
  );
}

// [A-02] Aufschlagsfaktor im Projekt anpassbar: Projektfaktor je Produktgruppe. Er gilt nur für Angebote mit dem
// Vertriebsweg des Projekts (§12.3). Sichtbar nur mit preise.ek_sehen, ändern zusätzlich mit projekt.bearbeiten.
import { Alert, Button, Group, Loader, Stack, Table, Text, TextInput } from '@mantine/core';
import { IconDeviceFloppy } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { produktgruppenLaden, projektFaktorenLaden, projektFaktorenSetzen } from '../../api/angebote';
import type { ProjektAusgabe } from '../../api/typen';
import { codeVon, type Produktgruppe, type ProjektFaktor } from '../../api/typenAngebot';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { zahlAnzeigen, zahlFuerEingabe, zahlLesen } from './werkzeug';

function Tabelle({ p, gruppen, faktoren, darf, gespeichert }: { p: ProjektAusgabe; gruppen: Produktgruppe[]; faktoren: ProjektFaktor[]; darf: boolean; gespeichert: () => void }) {
  const { t, i18n } = useTranslation();
  const [werte, setWerte] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      faktoren.map((f) => [codeVon(f.produktgruppe), typeof f.faktor === 'number' ? zahlFuerEingabe(f.faktor) : '']),
    ),
  );
  const [pruefung, setPruefung] = useState<string | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const [ok, setOk] = useState(false);
  const sichtbar = gruppen.filter((g) => g.aktiv || (werte[g.code] ?? '') !== '');

  async function speichern() {
    const liste: { produktgruppe: string; faktor: number }[] = [];
    for (const g of sichtbar) {
      const text = werte[g.code] ?? '';
      if (!text.trim()) continue;
      const f = zahlLesen(text, 3, true);
      if (typeof f !== 'number' || f <= 0) {
        setPruefung(t('projekte.faktoren.ungueltig', { gruppe: g.name }));
        return;
      }
      liste.push({ produktgruppe: g.code, faktor: f });
    }
    setPruefung(null);
    setSendet(true);
    setFehler(null);
    setOk(false);
    try {
      await projektFaktorenSetzen(p.id, liste);
      setOk(true);
      gespeichert();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Stack gap="sm" data-testid="projekt-faktoren">
      <Table verticalSpacing={4} maw={520}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('projekte.faktoren.produktgruppe')}</Table.Th>
            <Table.Th>{t('projekte.faktoren.faktor')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {sichtbar.map((g) => (
            <Table.Tr key={g.code}>
              <Table.Td>{g.name}</Table.Td>
              <Table.Td>
                {darf ? (
                  <TextInput
                    aria-label={t('projekte.faktoren.faktorVon', { gruppe: g.name })}
                    inputMode="decimal"
                    placeholder={t('projekte.faktoren.standard')}
                    value={werte[g.code] ?? ''}
                    onChange={(e) => {
                      const wert = e.currentTarget.value;
                      setWerte((alt) => ({ ...alt, [g.code]: wert }));
                    }}
                    size="xs"
                    maw={140}
                  />
                ) : (
                  <Text size="sm">{werte[g.code] ? zahlAnzeigen(zahlLesen(werte[g.code] ?? '', 3, true), i18n.language, 3) : t('projekte.faktoren.standard')}</Text>
                )}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      {sichtbar.length === 0 && <Text c="dimmed">{t('projekte.faktoren.keineGruppen')}</Text>}
      {pruefung && (
        <Text size="sm" c="red.7" role="alert">
          {pruefung}
        </Text>
      )}
      <Fehlerhinweis fehler={fehler} />
      {ok && (
        <Text size="sm" c="green.8" role="status">
          {t('projekte.faktoren.gespeichert')}
        </Text>
      )}
      {darf && sichtbar.length > 0 && (
        <Group>
          <Button leftSection={<IconDeviceFloppy size={16} />} onClick={() => void speichern()} loading={sendet}>
            {t('projekte.faktoren.speichern')}
          </Button>
        </Group>
      )}
    </Stack>
  );
}

export function Faktoren({ p }: { p: ProjektAusgabe }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const darf = ekSehen && hatEinesDerRechte(['projekt.bearbeiten']);
  const gruppen = useAnfrage(ekSehen ? 'produktgruppen' : null, (signal) => produktgruppenLaden(signal));
  const faktoren = useAnfrage(ekSehen ? `projekt-faktoren|${p.id}` : null, (signal) => projektFaktorenLaden(p.id, signal));
  if (!ekSehen) return null;
  return (
    <Stack gap="sm">
      <Alert color="blue" variant="light" role="note">
        {p.vertriebsweg
          ? t('projekte.faktoren.hinweis', { weg: p.vertriebsweg.bezeichnung })
          : t('projekte.faktoren.hinweisOhneWeg')}
      </Alert>
      <Fehlerhinweis fehler={gruppen.fehler ?? faktoren.fehler} />
      {(!gruppen.daten || !faktoren.daten) && (gruppen.laden || faktoren.laden) && <Loader aria-label={t('allgemein.laden')} />}
      {gruppen.daten && faktoren.daten && (
        <Tabelle key={p.id} p={p} gruppen={gruppen.daten} faktoren={faktoren.daten} darf={darf} gespeichert={faktoren.neuLaden} />
      )}
    </Stack>
  );
}

// [P-07] Verlust: Grund (Pflicht), Mitbewerber mit Ähnlichkeitssuche beim Tippen, Vergabepreis, Bemerkung.
// [R-03] Ein neuer Mitbewerber wird ohne felder.verwalten als Freigabe eingereicht (Vertrag §11.3).
import { Alert, Anchor, Button, Group, Loader, Stack, Text, Textarea, TextInput, UnstyledButton } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { useTranslation } from 'react-i18next';
import { aehnlicheAuswahlwerte } from '../../api/projekte';
import type { ProjektAenderung, Wert } from '../../api/typen';
import { Ladefehler } from '../../komponenten/Ladefehler';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { NeuerAuswahlwert } from '../../komponenten/NeuerAuswahlwert';
import { useAuth } from '../../auth/kontext';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { zahlLesen } from './werkzeug';

export interface VerlustWerte {
  grund: string;
  /** vorhandener Wert der Liste mitbewerber */
  mitbewerber: Wert | null;
  /** getippter Name; ohne Auswahl eines vorhandenen Werts ein Vorschlag */
  mitbewerberText: string;
  vergabepreis: string;
  bemerkung: string;
}

export const LEERER_VERLUST: VerlustWerte = { grund: '', mitbewerber: null, mitbewerberText: '', vergabepreis: '', bemerkung: '' };

function normal(text: string): string {
  return text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, ' ').trim().toLowerCase();
}

/** Prüft die Eingaben; Schlüssel der Fehlertexte je Feld. */
export function verlustPruefen(w: VerlustWerte): Record<string, string> {
  const fehler: Record<string, string> = {};
  if (!w.grund) fehler.verlustgrund = 'projekte.pflicht.verlustgrund';
  const preis = zahlLesen(w.vergabepreis);
  if (preis === undefined || (typeof preis === 'number' && preis < 0)) fehler.vergabepreis = 'projekte.pflicht.zahl';
  return fehler;
}

/** Felder für PATCH /projekte/{id} (nur zusammen mit phase: verloren). */
export function verlustDaten(w: VerlustWerte): ProjektAenderung {
  const name = w.mitbewerberText.trim();
  return {
    verlustgrund: w.grund,
    mitbewerber: w.mitbewerber?.code ?? null,
    mitbewerber_vorschlag: w.mitbewerber ? null : name || null,
    vergabepreis: zahlLesen(w.vergabepreis) ?? null,
    verlust_bemerkung: w.bemerkung.trim() || null,
  };
}

export function VerlustFelder({
  werte,
  setzen,
  fehler,
  mitBemerkung = true,
}: {
  werte: VerlustWerte;
  setzen: (aenderung: Partial<VerlustWerte>) => void;
  fehler: Record<string, string>;
  /** Bemerkung nur beim Wechsel auf „Verloren“ (Vertrag: nur zusammen mit Phase verloren) */
  mitBemerkung?: boolean;
}) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const { hatEinesDerRechte } = useAuth();
  const darfAnlegen = hatEinesDerRechte(['felder.verwalten']);
  const [text] = useDebouncedValue(werte.mitbewerberText.trim(), 300);
  const aehnliche = useAnfrage(!werte.mitbewerber && text.length >= 2 ? `mitbewerber-aehnliche|${text}` : null, (signal) =>
    aehnlicheAuswahlwerte('mitbewerber', text, signal),
  );
  const treffer = !werte.mitbewerber && text.length >= 2 ? (aehnliche.daten ?? []) : [];
  const name = werte.mitbewerberText.trim();
  const gleicherName = treffer.some((w) => normal(w.bezeichnung) === normal(name));
  const istNeu = !werte.mitbewerber && name.length > 0 && !aehnliche.laden && !gleicherName && text === name;

  return (
    <Stack gap="sm" data-testid="verlust-felder">
      <ListenSelect
        laedt={auswahl.erstLaden}
        label={t('projekte.verlust.grund')}
        required
        data={[{ value: '', label: t('allgemein.bitteWaehlen') }, ...auswahl.optionen('verlustgrund')]}
        value={werte.grund}
        onChange={(e) => setzen({ grund: e.currentTarget.value })}
        error={fehler.verlustgrund ? t(fehler.verlustgrund) : undefined}
      />
      {auswahl.ladefehler && <Ladefehler text={t('projekte.verlust.gruendeFehler')} neuLaden={auswahl.neuLaden} />}
      <NeuerAuswahlwert liste="verlustgrund" gewaehlt={(grund) => setzen({ grund })} />
      {werte.mitbewerber ? (
        <Stack gap={2}>
          <Text size="sm" fw={500}>
            {t('projekte.verlust.mitbewerber')}
          </Text>
          <Group gap="xs" justify="space-between" wrap="nowrap">
            <Text data-testid="mitbewerber-gewaehlt">{t('projekte.verlust.mitbewerberGewaehlt', { name: werte.mitbewerber.bezeichnung })}</Text>
            <Button size="xs" variant="subtle" onClick={() => setzen({ mitbewerber: null, mitbewerberText: '' })}>
              {t('projekte.verlust.mitbewerberAendern')}
            </Button>
          </Group>
        </Stack>
      ) : (
        <Stack gap={4}>
          <TextInput
            label={t('projekte.verlust.mitbewerber')}
            description={t('projekte.verlust.mitbewerberHinweis')}
            value={werte.mitbewerberText}
            onChange={(e) => setzen({ mitbewerberText: e.currentTarget.value })}
            autoComplete="off"
          />
          {aehnliche.laden && <Loader size="xs" />}
          {treffer.length > 0 && (
            <Stack gap={0} role="list" aria-label={t('projekte.verlust.aehnliche')}>
              {treffer.map((w) => (
                <UnstyledButton
                  key={w.id}
                  role="listitem"
                  py={8}
                  px={4}
                  style={{ borderBottom: '1px solid var(--mantine-color-gray-2)' }}
                  onClick={() => setzen({ mitbewerber: { code: w.code, bezeichnung: w.bezeichnung }, mitbewerberText: w.bezeichnung })}
                  aria-label={t('projekte.verlust.mitbewerberWaehlen', { name: w.bezeichnung })}
                >
                  <Anchor component="span" size="sm">
                    {w.bezeichnung}
                  </Anchor>
                </UnstyledButton>
              ))}
            </Stack>
          )}
          {istNeu && (
            <Alert color="blue" variant="light" role="note" data-testid="mitbewerber-neu">
              {t('projekte.verlust.mitbewerberNeu', { name })}{' '}
              {darfAnlegen ? t('projekte.verlust.mitbewerberDirekt') : t('projekte.verlust.mitbewerberFreigabe')}
            </Alert>
          )}
        </Stack>
      )}
      <TextInput
        label={t('projekte.verlust.vergabepreis')}
        inputMode="decimal"
        value={werte.vergabepreis}
        onChange={(e) => setzen({ vergabepreis: e.currentTarget.value })}
        error={fehler.vergabepreis ? t(fehler.vergabepreis) : undefined}
      />
      {mitBemerkung && (
        <Textarea
          label={t('projekte.verlust.bemerkung')}
          autosize
          minRows={2}
          value={werte.bemerkung}
          onChange={(e) => setzen({ bemerkung: e.currentTarget.value })}
        />
      )}
    </Stack>
  );
}

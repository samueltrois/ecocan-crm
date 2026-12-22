// [R-03] [P-07] Freigabe eines neuen Auswahlwerts (typ auswahlwert_anlage, z. B. neuer Mitbewerber aus einem
// verlorenen Projekt). Entscheiden mit felder.verwalten: neu anlegen (Name korrigierbar) oder einen vorhandenen
// Wert zuordnen, damit es keine Doppeleinträge gibt. Danach setzt der Server den Wert in allen bezogenen Projekten.
// Allgemeine Vorschläge (POST /auswahllisten/{liste}/vorschlaege, Scheibe C) haben keinen Projektbezug.
import { Anchor, Badge, Button, Card, Group, Loader, NativeSelect, SegmentedControl, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { IconCheck, IconX } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { freigabeEntscheiden } from '../api/crm';
import { aehnlicheAuswahlwerte } from '../api/projekte';
import type { FreigabeAusgabe } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { STATUS_SCHLUESSEL } from '../komponenten/FreigabeTeile';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';

/** Namen der erweiterbaren Listen (R-03); unbekannte Listen mit ihrem Code. */
export const LISTEN_SCHLUESSEL: Readonly<Record<string, string>> = {
  mitbewerber: 'freigaben.auswahlwert.listen.mitbewerber',
  projektrolle: 'freigaben.auswahlwert.listen.projektrolle',
  verlustgrund: 'freigaben.auswahlwert.listen.verlustgrund',
  foerderprogramm: 'freigaben.auswahlwert.listen.foerderprogramm',
};

/** Projekte, auf die sich die Freigabe bezieht: bezug_id und daten.weitere_bezuege. */
export function bezogeneProjekte(f: FreigabeAusgabe): number[] {
  const ids = new Set<number>();
  if (f.bezug_tabelle === 'projekt' && f.bezug_id !== null) ids.add(f.bezug_id);
  if (Array.isArray(f.daten.weitere_bezuege)) {
    for (const id of f.daten.weitere_bezuege) if (typeof id === 'number') ids.add(id);
  }
  return [...ids];
}

function Entscheidung({ f, fertig, veraltet }: { f: FreigabeAusgabe; fertig: (f: FreigabeAusgabe) => void; veraltet: () => void }) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const liste = String(f.daten.liste ?? '');
  const name = String(f.daten.bezeichnung ?? '');
  const aehnliche = useAnfrage(liste && name ? `aehnliche-wert|${liste}|${name}` : null, (signal) => aehnlicheAuswahlwerte(liste, name, signal));
  const treffer = aehnliche.daten ?? [];
  const [art, setArt] = useState<'neu' | 'vorhanden' | null>(null);
  const gewaehlteArt = art ?? (treffer.length > 0 ? 'vorhanden' : 'neu');
  const [bezeichnung, setBezeichnung] = useState(name);
  const [wertId, setWertId] = useState('');
  const [wertFehlt, setWertFehlt] = useState(false);
  const [kommentar, setKommentar] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState<'freigeben' | 'ablehnen' | null>(null);

  // Vorhandene Werte: ähnliche zuerst, dann alle aktiven Werte der Liste (ohne Doppelte)
  const alle = (auswahl.listen.find((l) => l.code === liste)?.werte ?? []).filter((w) => w.aktiv !== false);
  const optionen = [
    ...treffer.map((w) => ({ value: String(w.id), label: w.bezeichnung })),
    ...alle.filter((w) => !treffer.some((x) => x.id === w.id)).map((w) => ({ value: String(w.id), label: w.bezeichnung })),
  ];
  const gewaehlterWert = wertId || (treffer[0] ? String(treffer[0].id) : '');

  async function entscheiden(entscheidung: 'freigeben' | 'ablehnen') {
    if (entscheidung === 'freigeben' && gewaehlteArt === 'vorhanden' && !gewaehlterWert) {
      setWertFehlt(true);
      return;
    }
    setSendet(entscheidung);
    setFehler(null);
    try {
      const korrigiert = bezeichnung.trim();
      const ergebnis = await freigabeEntscheiden(f.id, {
        entscheidung,
        kommentar: kommentar.trim() || null,
        ...(entscheidung === 'freigeben' && gewaehlteArt === 'vorhanden'
          ? { auswahlwert_id: Number(gewaehlterWert), bezeichnung: null }
          : {}),
        ...(entscheidung === 'freigeben' && gewaehlteArt === 'neu'
          ? { auswahlwert_id: null, bezeichnung: korrigiert && korrigiert !== name ? korrigiert : null }
          : {}),
      });
      fertig(ergebnis);
    } catch (err) {
      if (fehlerCode(err) === 'freigabe_entschieden') {
        veraltet();
        return;
      }
      setFehler(err);
    } finally {
      setSendet(null);
    }
  }

  return (
    <Stack gap="xs">
      {aehnliche.laden && <Loader size="xs" />}
      {aehnliche.daten && (
        <Stack gap={2} data-testid="auswahlwert-aehnliche">
          <Text size="sm" fw={600}>
            {t('freigaben.auswahlwert.aehnliche')}
          </Text>
          {treffer.length === 0 ? (
            <Text size="sm" c="dimmed">
              {t('freigaben.auswahlwert.keineAehnlichen')}
            </Text>
          ) : (
            <Group gap={4}>
              {treffer.map((w) => (
                <Badge key={w.id} variant="outline" color="orange" style={{ textTransform: 'none' }}>
                  {w.bezeichnung}
                </Badge>
              ))}
            </Group>
          )}
        </Stack>
      )}
      <SegmentedControl
        value={gewaehlteArt}
        onChange={(v) => {
          setArt(v === 'vorhanden' ? 'vorhanden' : 'neu');
          setWertFehlt(false);
        }}
        data={[
          { value: 'neu', label: t('freigaben.auswahlwert.neu') },
          { value: 'vorhanden', label: t('freigaben.auswahlwert.vorhanden') },
        ]}
        aria-label={t('freigaben.auswahlwert.art')}
        maw={420}
      />
      {gewaehlteArt === 'neu' ? (
        <TextInput label={t('freigaben.auswahlwert.bezeichnung')} value={bezeichnung} onChange={(e) => setBezeichnung(e.currentTarget.value)} />
      ) : (
        <NativeSelect
          label={t('freigaben.auswahlwert.wert')}
          data={[{ value: '', label: t('allgemein.bitteWaehlen') }, ...optionen]}
          value={gewaehlterWert}
          onChange={(e) => {
            setWertId(e.currentTarget.value);
            setWertFehlt(false);
          }}
          error={wertFehlt ? t('freigaben.auswahlwert.wertFehlt') : undefined}
        />
      )}
      <Textarea label={t('freigaben.kommentar')} autosize minRows={2} value={kommentar} onChange={(e) => setKommentar(e.currentTarget.value)} />
      <Fehlerhinweis fehler={fehler} />
      <Group gap="xs">
        <Button
          color="green"
          leftSection={<IconCheck size={18} />}
          onClick={() => void entscheiden('freigeben')}
          loading={sendet === 'freigeben'}
          disabled={sendet !== null}
        >
          {t('freigaben.freigeben')}
        </Button>
        <Button
          color="red"
          variant="light"
          leftSection={<IconX size={18} />}
          onClick={() => void entscheiden('ablehnen')}
          loading={sendet === 'ablehnen'}
          disabled={sendet !== null}
        >
          {t('freigaben.ablehnen')}
        </Button>
      </Group>
    </Stack>
  );
}

export function AuswahlwertFreigabeKarte({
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
  const liste = String(f.daten.liste ?? '');
  const projekte = bezogeneProjekte(f);
  const darfEntscheiden = f.status === 'offen' && hatEinesDerRechte([f.erforderliches_recht]);

  return (
    <Card withBorder padding="sm" radius="md" data-testid="freigabe" data-freigabe-id={f.id}>
      <Stack gap="xs">
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Text fw={600} size="lg" style={{ wordBreak: 'break-word' }}>
            {String(f.daten.bezeichnung ?? '')}
          </Text>
          <Badge variant="light" color={f.status === 'offen' ? 'orange' : f.status === 'freigegeben' ? 'green' : 'gray'}>
            {t(STATUS_SCHLUESSEL[f.status])}
          </Badge>
        </Group>
        <Text size="sm">
          <Text span c="dimmed">
            {t('freigaben.auswahlwert.liste')}:
          </Text>{' '}
          {LISTEN_SCHLUESSEL[liste] ? t(LISTEN_SCHLUESSEL[liste] ?? '') : liste}
        </Text>
        <Text size="sm" c="dimmed">
          {t('freigaben.beantragt', {
            name: f.beantragt_von?.name ?? '',
            zeitpunkt: zeitpunktAnzeigen(f.beantragt_am, i18n.language),
          })}
        </Text>
        {projekte.length === 0 && (
          <Text size="sm" c="dimmed">
            {t('freigaben.auswahlwert.ohneBezug')}
          </Text>
        )}
        {projekte.length > 0 && (
          <Group gap="xs" wrap="wrap">
            <Text size="sm">{t('freigaben.auswahlwert.projekte', { anzahl: projekte.length })}</Text>
            {projekte.map((id) => (
              <Anchor key={id} component={Link} to={`/projekte/${id}`} size="sm" aria-label={`${t('freigaben.auswahlwert.zumProjekt')} ${id}`}>
                {t('freigaben.auswahlwert.zumProjekt')}
              </Anchor>
            ))}
          </Group>
        )}
        {f.status !== 'offen' && (
          <Text size="sm">
            {t('freigaben.entschieden', {
              name: f.entschieden_von?.name ?? '',
              zeitpunkt: zeitpunktAnzeigen(f.entschieden_am, i18n.language),
            })}
            {f.kommentar ? ` – ${f.kommentar}` : ''}
          </Text>
        )}
        {darfEntscheiden && <Entscheidung f={f} fertig={fertig} veraltet={veraltet} />}
      </Stack>
    </Card>
  );
}

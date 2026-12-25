// [T-06] [R-01] Verwaltung „Datenschutz“ (/verwaltung/datenschutz, architektur.md §14.11, Vertrag R6), Recht dsgvo.ausfuehren:
// Löschfristen anzeigen und ändern (leere Frist = noch nicht festgelegt, Frage 7: dann wird nichts gelöscht) und die
// Liste der DSGVO-Vorgänge (Auskunft, Löschung …) mit Seitenblättern. Am Handy Karten statt Tabelle (T-01).
import { Alert, Anchor, Badge, Button, Card, Group, Loader, NativeSelect, NumberInput, Stack, Switch, Table, Text, Title } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconInfoCircle } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useSearchParams } from 'react-router';
import {
  DSGVO_ARTEN,
  dsgvoVorgaengeLaden,
  loeschregelAendern,
  loeschregelnLaden,
  type DsgvoVorgang,
  type Loeschregel,
} from '../../api/dsgvo';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { textOderCode } from '../../komponenten/Dsgvo';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { feldFehler } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

export const VORGAENGE_PRO_SEITE = 25;

/** Frist als Text: leer, ganze Zahl > 0 oder ungültig. */
function fristPruefen(wert: string | number): { ok: boolean; frist: number | null } {
  if (wert === '' || wert === null) return { ok: true, frist: null };
  const zahl = typeof wert === 'number' ? wert : Number(wert);
  return Number.isInteger(zahl) && zahl > 0 ? { ok: true, frist: zahl } : { ok: false, frist: null };
}

function LoeschregelZeile({ regel, gespeichert }: { regel: Loeschregel; gespeichert: () => void }) {
  const { t } = useTranslation();
  const [frist, setFrist] = useState<string | number>(regel.frist_monate ?? '');
  const [aktiv, setAktiv] = useState(regel.aktiv);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const [ok, setOk] = useState(false);
  const pruefung = fristPruefen(frist);
  // Vertrag R6: aktiv nur mit Frist; ohne Frist wird immer aktiv = false gesendet
  const aktivWirksam = pruefung.frist !== null && aktiv;
  const geaendert = pruefung.frist !== regel.frist_monate || aktivWirksam !== regel.aktiv;
  const ff = feldFehler(fehler);

  async function speichern() {
    if (!pruefung.ok || !geaendert) return;
    setSendet(true);
    setFehler(null);
    setOk(false);
    try {
      await loeschregelAendern(regel.objekt, { frist_monate: pruefung.frist, aktiv: aktivWirksam });
      setOk(true);
      gespeichert();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid="loeschregel" data-objekt={regel.objekt}>
      <Stack gap="xs">
        <Group justify="space-between" wrap="wrap" gap="xs">
          <Text fw={600}>{textOderCode(t, 'dsgvo.loeschregeln.objekte.' + regel.objekt, regel.objekt)}</Text>
          {regel.frist_monate === null ? (
            <Badge color="orange" variant="filled" data-testid="frist-offen">
              {t('dsgvo.loeschregeln.nichtFestgelegt')}
            </Badge>
          ) : regel.aktiv ? (
            <Badge color="green" variant="light">
              {t('dsgvo.loeschregeln.aktivText', { count: regel.frist_monate, monate: regel.frist_monate })}
            </Badge>
          ) : (
            <Badge color="gray" variant="light">
              {t('dsgvo.loeschregeln.inaktivText', { count: regel.frist_monate, monate: regel.frist_monate })}
            </Badge>
          )}
        </Group>
        <Text size="sm" c="dimmed">
          {t('dsgvo.loeschregeln.bezug', { bezug: regel.bezugsdatum ?? '' })}
          {' · '}
          {t('dsgvo.loeschregeln.aktionText', { aktion: textOderCode(t, 'dsgvo.loeschregeln.aktionen.' + (regel.aktion ?? ''), regel.aktion ?? '') })}
        </Text>
        <Group align="flex-end" wrap="wrap" gap="sm">
          <NumberInput
            label={t('dsgvo.loeschregeln.frist')}
            description={t('dsgvo.loeschregeln.fristHinweis')}
            placeholder={t('dsgvo.loeschregeln.nichtFestgelegt')}
            value={frist}
            onChange={(w) => {
              setOk(false);
              setFrist(w);
            }}
            min={1}
            allowDecimal={false}
            allowNegative={false}
            w={{ base: '100%', sm: 220 }}
            error={!pruefung.ok ? t('dsgvo.loeschregeln.fristUngueltig') : ff.frist_monate}
          />
          <Switch
            label={t('dsgvo.loeschregeln.aktiv')}
            description={pruefung.frist === null ? t('dsgvo.loeschregeln.aktivNurMitFrist') : undefined}
            checked={aktivWirksam}
            disabled={pruefung.frist === null}
            onChange={(e) => {
              setOk(false);
              setAktiv(e.currentTarget.checked);
            }}
          />
          <Button onClick={() => void speichern()} disabled={!geaendert || !pruefung.ok} loading={sendet}>
            {t('allgemein.speichern')}
          </Button>
        </Group>
        {ok && (
          <Text size="sm" c="green" role="status">
            {t('dsgvo.loeschregeln.gespeichert')}
          </Text>
        )}
        <Fehlerhinweis fehler={fehler} />
      </Stack>
    </Card>
  );
}

function Loeschfristen() {
  const { t } = useTranslation();
  const regeln = useAnfrage('loeschregeln', (signal) => loeschregelnLaden(signal));
  const liste = Array.isArray(regeln.daten) ? regeln.daten : null;
  const offen = liste ? liste.filter((r) => r.frist_monate === null).length : 0;
  return (
    <Stack gap="sm" data-testid="loeschfristen">
      <Title order={2} size="h4">
        {t('dsgvo.loeschregeln.titel')}
      </Title>
      {offen > 0 && (
        <Alert color="orange" variant="light" icon={<IconInfoCircle size={18} />} data-testid="fristen-offen-hinweis">
          {t('dsgvo.loeschregeln.offenHinweis', { count: offen })}
        </Alert>
      )}
      <Fehlerhinweis fehler={regeln.fehler} />
      {regeln.laden && !liste && <Loader aria-label={t('allgemein.laden')} />}
      {liste &&
        liste.map((r) => (
          <LoeschregelZeile key={r.objekt} regel={r} gespeichert={regeln.neuLaden} />
        ))}
    </Stack>
  );
}

function PersonVerweis({ v }: { v: DsgvoVorgang }) {
  const { t } = useTranslation();
  if (v.person_id === null) return <Text size="sm">{t('dsgvo.vorgaenge.ohnePerson')}</Text>;
  return (
    <Anchor component={Link} to={`/personen/${v.person_id}`} size="sm">
      {t('dsgvo.vorgaenge.person', { id: v.person_id })}
    </Anchor>
  );
}

function Vorgaenge() {
  const { t, i18n } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY) ?? false;
  const [suche, setSuche] = useSearchParams();
  const art = suche.get('art') ?? '';
  const seite = Math.max(1, Number(suche.get('seite')) || 1);
  const filter = { art: art || undefined, seite, pro_seite: VORGAENGE_PRO_SEITE };
  const vorgaenge = useAnfrage('dsgvo-vorgaenge|' + JSON.stringify(filter), (signal) => dsgvoVorgaengeLaden(filter, signal));
  const daten = vorgaenge.daten;
  const s = i18n.language;
  const artText = (a: string) => textOderCode(t, 'dsgvo.arten.' + a, a);

  function setzen(name: string, wert: string | null) {
    setSuche(
      (alt) => {
        const neu = new URLSearchParams(alt);
        if (wert) neu.set(name, wert);
        else neu.delete(name);
        if (name !== 'seite') neu.delete('seite');
        return neu;
      },
      { replace: true },
    );
  }

  return (
    <Stack gap="sm" data-testid="dsgvo-vorgaenge">
      <Title order={2} size="h4">
        {t('dsgvo.vorgaenge.titel')}
      </Title>
      <NativeSelect
        label={t('dsgvo.vorgaenge.art')}
        data={[{ value: '', label: t('dsgvo.vorgaenge.alleArten') }, ...DSGVO_ARTEN.map((a) => ({ value: a, label: artText(a) }))]}
        value={art}
        onChange={(e) => setzen('art', e.currentTarget.value || null)}
        w={{ base: '100%', sm: 260 }}
      />
      <Fehlerhinweis fehler={vorgaenge.fehler} />
      {vorgaenge.laden && !daten && <Loader aria-label={t('allgemein.laden')} />}
      {daten && daten.eintraege.length === 0 && <Text c="dimmed">{t('dsgvo.vorgaenge.leer')}</Text>}
      {daten && daten.eintraege.length > 0 && istHandy && (
        <Stack gap="xs" data-testid="vorgaenge-karten">
          {daten.eintraege.map((v) => (
            <Card key={v.id} withBorder padding="sm" radius="md" data-testid="dsgvo-vorgang">
              <Stack gap={2}>
                <Group justify="space-between" wrap="nowrap">
                  <Badge variant="light">{artText(v.art)}</Badge>
                  <Text size="xs" c="dimmed">
                    {zeitpunktAnzeigen(v.erledigt_am ?? v.angefordert_am, s)}
                  </Text>
                </Group>
                <PersonVerweis v={v} />
                {v.erledigt_von && <Text size="sm">{t('dsgvo.vorgaenge.vonText', { name: v.erledigt_von.name, kuerzel: v.erledigt_von.kuerzel })}</Text>}
                {v.ergebnis && (
                  <Text size="sm" style={{ overflowWrap: 'anywhere' }}>
                    {v.ergebnis}
                  </Text>
                )}
                {v.notiz && (
                  <Text size="sm" c="dimmed" style={{ overflowWrap: 'anywhere' }}>
                    {v.notiz}
                  </Text>
                )}
              </Stack>
            </Card>
          ))}
        </Stack>
      )}
      {daten && daten.eintraege.length > 0 && !istHandy && (
        <Table.ScrollContainer minWidth={700}>
          <Table striped data-testid="vorgaenge-tabelle">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('dsgvo.vorgaenge.spalten.art')}</Table.Th>
                <Table.Th>{t('dsgvo.vorgaenge.spalten.person')}</Table.Th>
                <Table.Th>{t('dsgvo.vorgaenge.spalten.angefordert')}</Table.Th>
                <Table.Th>{t('dsgvo.vorgaenge.spalten.erledigt')}</Table.Th>
                <Table.Th>{t('dsgvo.vorgaenge.spalten.von')}</Table.Th>
                <Table.Th>{t('dsgvo.vorgaenge.spalten.ergebnis')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {daten.eintraege.map((v) => (
                <Table.Tr key={v.id} data-testid="dsgvo-vorgang">
                  <Table.Td>{artText(v.art)}</Table.Td>
                  <Table.Td>
                    <PersonVerweis v={v} />
                  </Table.Td>
                  <Table.Td>{zeitpunktAnzeigen(v.angefordert_am, s)}</Table.Td>
                  <Table.Td>{v.erledigt_am ? zeitpunktAnzeigen(v.erledigt_am, s) : t('dsgvo.vorgaenge.offen')}</Table.Td>
                  <Table.Td>{v.erledigt_von ? `${v.erledigt_von.name} (${v.erledigt_von.kuerzel})` : ''}</Table.Td>
                  <Table.Td style={{ overflowWrap: 'anywhere' }}>
                    {v.ergebnis}
                    {v.notiz && (
                      <Text size="xs" c="dimmed">
                        {v.notiz}
                      </Text>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {daten && <Seitenblaettern gesamt={daten.gesamt} seite={seite} proSeite={VORGAENGE_PRO_SEITE} aendern={(x) => setzen('seite', x > 1 ? String(x) : null)} />}
    </Stack>
  );
}

export function Datenschutz() {
  const { t } = useTranslation();
  return (
    <Stack gap="lg" data-ansicht="datenschutz">
      <Seitenkopf titel={t('ansichten.datenschutz.titel')} />
      <Text size="sm" c="dimmed">
        {t('dsgvo.verwaltungHinweis')}
      </Text>
      <Loeschfristen />
      <Vorgaenge />
    </Stack>
  );
}

// [A-08] Öffentliche Annahmeseite /annahme/:token (§12.12): ohne Anmeldung, außerhalb der App-Navigation,
// ohne Testmodus-Band und ohne interne Daten. Zeigt das Angebot mit Positionen und VK (nie EK, Faktor, Marge),
// der Kunde nimmt es mit Name, Bestätigung und optionaler Bemerkung als Ganzes an.
// [T-01] Am Handy: Positionen als Karten, große Knöpfe; am PC als Tabelle.
// Es werden nur die hier ausdrücklich genannten Felder angezeigt, nie die ganze Antwort.
import { Alert, Anchor, Badge, Box, Button, Card, Checkbox, Container, Divider, Group, Loader, Paper, Stack, Table, Text, TextInput, Textarea, Title } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconAlertCircle, IconCircleCheck, IconClockX, IconLinkOff } from '@tabler/icons-react';
import { useState, type FormEvent, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';
import { annahmeLaden, annahmeSenden } from '../api/angebote';
import type { AnnahmePosition, AnnahmeSeite } from '../api/typenAngebot';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { datumAnzeigen, zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { betragAnzeigen, zahlAnzeigen } from './projekt/werkzeug';

/** 409-Codes beim Annehmen, die einen anderen Zustand der Seite bedeuten (danach wird neu geladen). */
const ZUSTANDS_FEHLER = ['bereits_angenommen', 'nicht_annehmbar', 'abgelaufen'];

function mengeText(p: AnnahmePosition, sprache: string): string {
  return `${zahlAnzeigen(p.menge, sprache, Number.isInteger(p.menge) ? 0 : 3)} ${p.einheit}`;
}

function PositionenListe({ positionen }: { positionen: AnnahmePosition[] }) {
  const { t, i18n } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const sprache = i18n.language;
  const optional = (p: AnnahmePosition) =>
    p.ist_optional ? (
      <Badge variant="light" color="gray" size="sm" style={{ textTransform: 'none' }}>
        {t('annahme.optional')}
      </Badge>
    ) : null;

  if (istHandy) {
    return (
      <Stack gap="xs" data-testid="annahme-positionen">
        {positionen.map((p) => (
          <Card key={p.pos_nr} withBorder padding="sm" radius="md" data-testid="annahme-position">
            <Stack gap={4}>
              <Group justify="space-between" wrap="nowrap" align="flex-start" gap="xs">
                <Text size="sm" fw={600} style={{ wordBreak: 'break-word', whiteSpace: 'pre-wrap' }}>
                  {p.pos_nr}. {p.text}
                </Text>
                {optional(p)}
              </Group>
              <Text size="sm" c="dimmed">
                {t('annahme.mengeMalPreis', { menge: mengeText(p, sprache), preis: betragAnzeigen(p.vk_einzel, sprache) })}
                {p.rabatt_pct ? ` · ${t('annahme.rabatt', { pct: zahlAnzeigen(p.rabatt_pct, sprache, 2) })}` : ''}
              </Text>
              <Text size="sm" fw={600} ta="right">
                {betragAnzeigen(p.vk_gesamt, sprache)}
              </Text>
            </Stack>
          </Card>
        ))}
      </Stack>
    );
  }

  return (
    <Table.ScrollContainer minWidth={560}>
      <Table striped data-testid="annahme-positionen">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('annahme.spalte.pos')}</Table.Th>
            <Table.Th>{t('annahme.spalte.text')}</Table.Th>
            <Table.Th ta="right">{t('annahme.spalte.menge')}</Table.Th>
            <Table.Th ta="right">{t('annahme.spalte.einzelpreis')}</Table.Th>
            <Table.Th ta="right">{t('annahme.spalte.rabatt')}</Table.Th>
            <Table.Th ta="right">{t('annahme.spalte.gesamt')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {positionen.map((p) => (
            <Table.Tr key={p.pos_nr} data-testid="annahme-position">
              <Table.Td>{p.pos_nr}</Table.Td>
              <Table.Td>
                <Group gap="xs" wrap="wrap">
                  <Text size="sm" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                    {p.text}
                  </Text>
                  {optional(p)}
                </Group>
              </Table.Td>
              <Table.Td ta="right">{mengeText(p, sprache)}</Table.Td>
              <Table.Td ta="right">{betragAnzeigen(p.vk_einzel, sprache)}</Table.Td>
              <Table.Td ta="right">{p.rabatt_pct ? `${zahlAnzeigen(p.rabatt_pct, sprache, 2)} %` : ''}</Table.Td>
              <Table.Td ta="right">{betragAnzeigen(p.vk_gesamt, sprache)}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

function AnnahmeFormular({ token, fertig, zustandGeaendert }: { token: string; fertig: (s: AnnahmeSeite) => void; zustandGeaendert: () => void }) {
  const { t } = useTranslation();
  const [name, setName] = useState('');
  const [bemerkung, setBemerkung] = useState('');
  const [bestaetigt, setBestaetigt] = useState(false);
  const [pruef, setPruef] = useState<{ name?: string; bestaetigt?: string }>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu: { name?: string; bestaetigt?: string } = {};
    if (!name.trim()) neu.name = t('annahme.pruef.name');
    if (!bestaetigt) neu.bestaetigt = t('annahme.pruef.bestaetigt');
    setPruef(neu);
    if (neu.name || neu.bestaetigt) return;
    setSendet(true);
    setFehler(null);
    try {
      fertig(await annahmeSenden(token, { name: name.trim(), bestaetigt: true, bemerkung: bemerkung.trim() || null }));
    } catch (err) {
      if (ZUSTANDS_FEHLER.includes(fehlerCode(err) ?? '') || fehlerCode(err) === 'nicht_gefunden') {
        zustandGeaendert();
        return;
      }
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Paper withBorder radius="md" p="md" component="form" onSubmit={(e: FormEvent<HTMLFormElement>) => void absenden(e)} noValidate data-testid="annahme-formular">
      <Stack gap="sm">
        <Title order={2} size="h4">
          {t('annahme.formularTitel')}
        </Title>
        <Text size="sm">{t('annahme.formularHinweis')}</Text>
        <TextInput
          label={t('annahme.name')}
          description={t('annahme.nameHinweis')}
          autoComplete="name"
          required
          value={name}
          onChange={(e) => {
            setName(e.currentTarget.value);
            setPruef((p) => ({ ...p, name: undefined }));
          }}
          error={pruef.name}
          size="md"
        />
        <Textarea
          label={t('annahme.bemerkung')}
          description={t('annahme.bemerkungHinweis')}
          autosize
          minRows={2}
          value={bemerkung}
          onChange={(e) => setBemerkung(e.currentTarget.value)}
          size="md"
        />
        <Checkbox
          label={t('annahme.bestaetigen')}
          checked={bestaetigt}
          onChange={(e) => {
            setBestaetigt(e.currentTarget.checked);
            setPruef((p) => ({ ...p, bestaetigt: undefined }));
          }}
          error={pruef.bestaetigt}
          size="md"
        />
        {fehler !== null && (
          <Alert color="red" variant="light" icon={<IconAlertCircle size={18} />} role="alert">
            {fehlerCode(fehler) === 'validierung' ? t('annahme.fehler.validierung') : t('annahme.fehler.allgemein')}
          </Alert>
        )}
        <Button type="submit" size="lg" color="green" loading={sendet} fullWidth leftSection={<IconCircleCheck size={20} />}>
          {t('annahme.annehmen')}
        </Button>
      </Stack>
    </Paper>
  );
}

function Zustand({ s }: { s: AnnahmeSeite }) {
  const { t, i18n } = useTranslation();
  if (s.status === 'angenommen') {
    return (
      <Alert color="green" variant="light" icon={<IconCircleCheck size={20} />} role="status" title={t('annahme.zustand.angenommenTitel')} data-testid="annahme-zustand" data-zustand="angenommen">
        {t('annahme.zustand.angenommen', {
          name: s.angenommen_name ?? '',
          zeitpunkt: zeitpunktAnzeigen(s.angenommen_am, i18n.language),
        })}
      </Alert>
    );
  }
  if (s.status === 'abgelaufen') {
    return (
      <Alert color="orange" variant="light" icon={<IconClockX size={20} />} role="status" title={t('annahme.zustand.abgelaufenTitel')} data-testid="annahme-zustand" data-zustand="abgelaufen">
        {t('annahme.zustand.abgelaufen', { datum: datumAnzeigen(s.angebot.gueltig_bis, i18n.language) })}
      </Alert>
    );
  }
  if (s.status === 'nicht_mehr_gueltig') {
    return (
      <Alert color="gray" variant="light" icon={<IconLinkOff size={20} />} role="status" title={t('annahme.zustand.nichtMehrGueltigTitel')} data-testid="annahme-zustand" data-zustand="nicht_mehr_gueltig">
        {t('annahme.zustand.nichtMehrGueltig')}
      </Alert>
    );
  }
  return null;
}

function Kontakt({ s }: { s: AnnahmeSeite }) {
  const { t } = useTranslation();
  if (!s.kontakt) return null;
  return (
    <Text size="sm" data-testid="annahme-kontakt">
      {t('annahme.kontakt', { name: s.kontakt.name })}{' '}
      {s.kontakt.email && <Anchor href={`mailto:${s.kontakt.email}`}>{s.kontakt.email}</Anchor>}
    </Text>
  );
}

function Rahmen({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  return (
    <Box bg="gray.0" mih="100dvh" py={{ base: 'sm', sm: 'xl' }} data-ansicht="annahme">
      <Container size="md" px={{ base: 'xs', sm: 'md' }}>
        <Stack gap="md">
          <Text fw={700} c="green.8" size="lg">
            {t('app.name')}
          </Text>
          {children}
        </Stack>
      </Container>
    </Box>
  );
}

export function Annahmeseite() {
  const { t, i18n } = useTranslation();
  const { token = '' } = useParams();
  const geladen = useAnfrage(`annahme|${token}`, (signal) => annahmeLaden(token, signal));
  const [ergebnis, setErgebnis] = useState<AnnahmeSeite | null>(null);
  const s = ergebnis ?? geladen.daten;

  if (!s) {
    if (geladen.laden || geladen.fehler === null) {
      return (
        <Rahmen>
          <Loader aria-label={t('allgemein.laden')} />
        </Rahmen>
      );
    }
    const unbekannt = fehlerCode(geladen.fehler) === 'nicht_gefunden';
    return (
      <Rahmen>
        <Alert
          color={unbekannt ? 'gray' : 'red'}
          variant="light"
          icon={unbekannt ? <IconLinkOff size={20} /> : <IconAlertCircle size={20} />}
          role="alert"
          title={unbekannt ? t('annahme.zustand.unbekanntTitel') : t('annahme.fehler.ladenTitel')}
          data-testid="annahme-zustand"
          data-zustand={unbekannt ? 'unbekannt' : 'fehler'}
        >
          {unbekannt ? t('annahme.zustand.unbekannt') : t('annahme.fehler.laden')}
        </Alert>
        {!unbekannt && (
          <Button variant="light" onClick={geladen.neuLaden} w="fit-content">
            {t('annahme.nochmal')}
          </Button>
        )}
      </Rahmen>
    );
  }

  const hatOptionale = s.positionen.some((p) => p.ist_optional);
  return (
    <Rahmen>
      <Stack gap={4}>
        <Title order={1} size="h2">
          {t('annahme.titel', { nummer: s.angebot.nummer })}
        </Title>
        <Text>{t('annahme.fuer', { firma: s.firma.name })}</Text>
        <Text size="sm" c="dimmed">
          {t('annahme.datumGueltig', {
            datum: datumAnzeigen(s.angebot.datum, i18n.language),
            gueltig: s.angebot.gueltig_bis ? datumAnzeigen(s.angebot.gueltig_bis, i18n.language) : '–',
          })}
          {s.angebot.lexware_nummer ? ` · ${t('annahme.lexware', { nummer: s.angebot.lexware_nummer })}` : ''}
        </Text>
      </Stack>
      <Zustand s={s} />
      {s.einleitung && <Text style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{s.einleitung}</Text>}
      <PositionenListe positionen={s.positionen} />
      <Divider />
      <Group justify="space-between" wrap="wrap" data-testid="annahme-summe">
        <Text fw={700}>{t('annahme.summe')}</Text>
        <Text fw={700} size="lg">
          {betragAnzeigen(s.summe_netto, i18n.language)}
        </Text>
      </Group>
      <Text size="sm" c="dimmed">
        {s.hinweis_preise || t('annahme.hinweisPreise')}
        {hatOptionale ? ` ${t('annahme.optionalHinweis')}` : ''}
      </Text>
      {s.schlusstext && <Text style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{s.schlusstext}</Text>}
      {s.status === 'offen' && (
        <AnnahmeFormular
          token={token}
          fertig={setErgebnis}
          zustandGeaendert={() => {
            setErgebnis(null);
            geladen.neuLaden();
          }}
        />
      )}
      <Kontakt s={s} />
    </Rahmen>
  );
}

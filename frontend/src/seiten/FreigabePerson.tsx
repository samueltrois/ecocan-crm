// [K-21] [K-04] Freigaben für Ansprechpartner aus Sprachnotiz/MCP:
// - person_anlage: neuer Ansprechpartner. Vor dem Freigeben werden vorhandene Personen mit gleichem Namen
//   angezeigt; wird eine gewählt (person_id), legt der Server keine neue Person an (keine Doppeleinträge).
// - person_aenderung: geänderte Angaben (bisher -> neu) einer vorhandenen Beschäftigung.
// Entscheiden nur mit dem Recht aus erforderliches_recht (person.freigeben).
import { Alert, Anchor, Badge, Button, Card, Group, Loader, Radio, Stack, Table, Text, Textarea } from '@mantine/core';
import { IconCheck, IconX } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { freigabeEntscheiden, personenSuchen } from '../api/crm';
import type { FreigabeAusgabe } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { STATUS_SCHLUESSEL, Zeile } from '../komponenten/FreigabeTeile';
import { datumAnzeigen, zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode, fehlerDetails } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';

const NEUE_PERSON = 'neu';

/** Felder einer Ansprechpartner-Änderung -> Beschriftung (T-04). */
const FELD_SCHLUESSEL: Readonly<Record<string, string>> = {
  funktion: 'ansprechpartner.felder.funktion',
  abteilung: 'ansprechpartner.felder.abteilung',
  telefon: 'ansprechpartner.felder.telefon',
  email: 'ansprechpartner.felder.email',
  ist_hauptkontakt: 'ansprechpartner.hauptkontakt',
  bis: 'freigaben.person.bis',
  notiz: 'freigaben.person.notiz',
};

function text(wert: unknown): string | null {
  return typeof wert === 'string' && wert.trim() !== '' ? wert : null;
}

function zahl(wert: unknown): number | null {
  return typeof wert === 'number' ? wert : null;
}

function PersonEntscheidung({
  freigabe,
  fertig,
  veraltet,
}: {
  freigabe: FreigabeAusgabe;
  fertig: (f: FreigabeAusgabe) => void;
  veraltet: () => void;
}) {
  const { t } = useTranslation();
  const d = freigabe.daten;
  const istAnlage = freigabe.typ === 'person_anlage';
  const nachname = text(d.nachname) ?? '';
  const [kommentar, setKommentar] = useState('');
  const [personWahl, setPersonWahl] = useState(NEUE_PERSON);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState<'freigeben' | 'ablehnen' | null>(null);
  // Vorhandene Personen mit gleichem Nachnamen (R-02: nur sichtbare) – gegen Doppeleinträge.
  const kandidaten = useAnfrage(istAnlage && nachname.length >= 2 ? `personen|${nachname}` : null, (signal) =>
    personenSuchen({ suche: nachname, pro_seite: 10 }, signal),
  );
  const liste = kandidaten.daten?.eintraege ?? [];
  const code = fehlerCode(fehler);
  const vorhandenId = code === 'ansprechpartner_vorhanden' ? zahl(fehlerDetails(fehler).person_id) : null;

  async function entscheiden(entscheidung: 'freigeben' | 'ablehnen') {
    setSendet(entscheidung);
    setFehler(null);
    try {
      const ergebnis = await freigabeEntscheiden(freigabe.id, {
        entscheidung,
        kommentar: kommentar.trim() || null,
        aehnliche_bestaetigt: false,
        ...(entscheidung === 'freigeben' && istAnlage && personWahl !== NEUE_PERSON ? { person_id: Number(personWahl) } : {}),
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
      {istAnlage && kandidaten.laden && <Loader size="xs" />}
      {istAnlage && liste.length > 0 && (
        <Radio.Group
          value={personWahl}
          onChange={setPersonWahl}
          label={t('freigaben.person.vorhandene')}
          description={t('freigaben.person.vorhandeneHinweis')}
          data-testid="freigabe-personen"
        >
          <Stack gap={6} mt={6}>
            <Radio value={NEUE_PERSON} label={t('freigaben.person.neuAnlegen')} />
            {liste.map((p) => {
              const firmen = p.beschaeftigungen
                .filter((b) => b.aktuell)
                .map((b) => b.firma.name)
                .join(', ');
              return (
                <Radio
                  key={p.id}
                  value={String(p.id)}
                  label={firmen ? t('freigaben.person.personBei', { name: p.name, firmen }) : p.name}
                />
              );
            })}
          </Stack>
        </Radio.Group>
      )}
      <Textarea
        label={t('freigaben.kommentar')}
        autosize
        minRows={2}
        value={kommentar}
        onChange={(e) => setKommentar(e.currentTarget.value)}
      />
      {fehler !== null && (
        <Fehlerhinweis fehler={fehler}>
          {vorhandenId !== null && (
            <Text size="sm" mt={4}>
              <Anchor component={Link} to={`/personen/${vorhandenId}`}>
                {t('freigaben.person.vorhandeneOeffnen')}
              </Anchor>
            </Text>
          )}
        </Fehlerhinweis>
      )}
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

function Aenderungen({ daten }: { daten: FreigabeAusgabe['daten'] }) {
  const { t, i18n } = useTranslation();
  const neu = (daten.aenderungen && typeof daten.aenderungen === 'object' ? daten.aenderungen : {}) as Record<string, unknown>;
  const vorher = (daten.vorher && typeof daten.vorher === 'object' ? daten.vorher : {}) as Record<string, unknown>;
  const anzeigen = (feld: string, wert: unknown): string => {
    if (wert === null || wert === undefined || wert === '') return t('allgemein.keineAngabe');
    if (typeof wert === 'boolean') return wert ? t('allgemein.ja') : t('allgemein.nein');
    if (feld === 'bis' && typeof wert === 'string') return datumAnzeigen(wert, i18n.language);
    return String(wert);
  };
  const felder = Object.keys(neu);
  if (felder.length === 0) return null;
  return (
    <Table withTableBorder striped data-testid="freigabe-aenderungen" layout="fixed">
      <Table.Thead>
        <Table.Tr>
          <Table.Th>{t('freigaben.person.feld')}</Table.Th>
          <Table.Th>{t('freigaben.person.bisher')}</Table.Th>
          <Table.Th>{t('freigaben.person.neu')}</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {felder.map((feld) => (
          <Table.Tr key={feld}>
            <Table.Td>{FELD_SCHLUESSEL[feld] ? t(FELD_SCHLUESSEL[feld]) : feld}</Table.Td>
            <Table.Td style={{ wordBreak: 'break-word' }}>{anzeigen(feld, vorher[feld])}</Table.Td>
            <Table.Td style={{ wordBreak: 'break-word' }} fw={600}>
              {anzeigen(feld, neu[feld])}
            </Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}

export function PersonFreigabeKarte({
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
  const d = f.daten;
  const istAnlage = f.typ === 'person_anlage';
  const firmaId = zahl(d.firma_id) ?? f.bezug_id;
  const firmaName = text(d.firma_name);
  const personId = zahl(d.person_id);
  const darfEntscheiden = f.status === 'offen' && hatEinesDerRechte([f.erforderliches_recht]);

  return (
    <Card withBorder padding="sm" radius="md" data-testid="freigabe" data-freigabe-id={f.id} data-typ={f.typ}>
      <Stack gap="xs">
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Stack gap={0}>
            {!istAnlage && personId !== null ? (
              <Anchor component={Link} to={`/personen/${personId}`} fw={600} size="lg">
                {String(d.name ?? '')}
              </Anchor>
            ) : (
              <Text fw={600} size="lg" style={{ wordBreak: 'break-word' }}>
                {String(d.name ?? '')}
              </Text>
            )}
            {firmaName && firmaId !== null && (
              <Text size="sm">
                {t('freigaben.person.bei')}{' '}
                <Anchor component={Link} to={`/firmen/${firmaId}?abschnitt=ansprechpartner`}>
                  {firmaName}
                </Anchor>
              </Text>
            )}
          </Stack>
          <Badge variant="light" color={f.status === 'offen' ? 'orange' : f.status === 'freigegeben' ? 'green' : 'gray'}>
            {t(STATUS_SCHLUESSEL[f.status])}
          </Badge>
        </Group>
        <Group gap="xs">
          <Badge variant="outline" color="gray" size="sm">
            {istAnlage ? t('freigaben.typ.person_anlage') : t('freigaben.typ.person_aenderung')}
          </Badge>
          {f.entwurf_id != null && (
            <Badge variant="outline" color="gray" size="sm">
              {t('freigaben.person.ausSprachnotiz')}
            </Badge>
          )}
        </Group>
        <Text size="sm" c="dimmed">
          {t('freigaben.beantragt', {
            name: f.beantragt_von?.name ?? '',
            zeitpunkt: zeitpunktAnzeigen(f.beantragt_am, i18n.language),
          })}
        </Text>
        {istAnlage ? (
          <Stack gap={0}>
            <Zeile label={t('ansprechpartner.felder.funktion')} wert={text(d.funktion)} />
            <Zeile label={t('ansprechpartner.felder.abteilung')} wert={text(d.abteilung)} />
            <Zeile label={t('ansprechpartner.felder.telefon')} wert={text(d.telefon)} />
            <Zeile label={t('ansprechpartner.felder.mobil')} wert={text(d.mobil)} />
            <Zeile label={t('ansprechpartner.felder.email')} wert={text(d.email)} />
            <Zeile label={t('person.notiz')} wert={text(d.notiz)} />
          </Stack>
        ) : (
          <Aenderungen daten={d} />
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
        {f.status === 'freigegeben' && firmaId !== null && (
          <Anchor component={Link} to={`/firmen/${firmaId}?abschnitt=ansprechpartner`} size="sm">
            {t('freigaben.zuDenAnsprechpartnern')}
          </Anchor>
        )}
        {darfEntscheiden && <PersonEntscheidung freigabe={f} fertig={fertig} veraltet={veraltet} />}
        {f.status === 'offen' && !darfEntscheiden && (
          <Alert color="gray" variant="light">
            {t('freigaben.person.wartet')}
          </Alert>
        )}
      </Stack>
    </Card>
  );
}

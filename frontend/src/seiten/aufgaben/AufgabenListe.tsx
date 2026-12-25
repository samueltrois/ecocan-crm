// [P-14] Aufgaben und Termine: Liste mit Filter offen / fällig / erledigt / alle, anlegen, bearbeiten,
// erledigt markieren (POST /aufgaben/{id}/erledigt) und wieder öffnen (PATCH erledigt=false).
// [P-15] Outlook-Status je Aufgabe (verknüpft, zuletzt abgeglichen), „Jetzt mit Outlook abgleichen“ für das eigene
// Konto, Löschen mit Rückfrage (DELETE /aufgaben/{id}, der Outlook-Eintrag wird mitgelöscht). Konflikte meldet der
// Server als Benachrichtigung (kalender_konflikt, kalender_geloescht).
// Verwendet im Projekt-Detail, im Firma-Detail und in „Meine Wiedervorlagen und Aufgaben“.
import { Alert, Anchor, Badge, Button, Card, Group, Loader, SegmentedControl, Stack, Text } from '@mantine/core';
import { IconCalendarCheck, IconCalendarOff, IconCheck, IconPencil, IconPlus, IconRefresh, IconRotate, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { aufgabeAendern, aufgabeErledigen, aufgabeLoeschen, aufgabenLaden, kalenderAbgleichen } from '../../api/projektarbeit';
import type { Aufgabe, KalenderAbgleich } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Rueckfrage } from '../../komponenten/Rueckfrage';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { datumAnzeigen, lokalesDatum, uhrzeitAnzeigen, zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { fehlerCode } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { OutlookPostfach } from '../firma/Emails';
import { AufgabeDialog, type AufgabeBezug } from './AufgabeFormular';

const PRO_SEITE = 50;

export type AufgabenFilter = 'offen' | 'faellig' | 'erledigt' | 'alle';

/** Abfrageparameter laut Vertrag je Filter. */
export function filterParameter(filter: AufgabenFilter, heute = lokalesDatum()): Record<string, string | boolean> {
  switch (filter) {
    case 'offen':
      return { offen: true };
    case 'faellig':
      return { offen: true, faellig_bis: heute };
    case 'erledigt':
      return { offen: false };
    default:
      return {};
  }
}

/** [R-01] Recht für Schreiben: mit Projekt projekt.bearbeiten, nur mit Firma firma.bearbeiten (Vertrag). */
export function aufgabeRecht(bezug: { projekt: unknown } | AufgabeBezug): string {
  const mitProjekt = 'projekt' in bezug ? bezug.projekt !== null : Boolean(bezug.projekt_id);
  return mitProjekt ? 'projekt.bearbeiten' : 'firma.bearbeiten';
}

function Zeitangabe({ a }: { a: Aufgabe }) {
  const { t, i18n } = useTranslation();
  if (a.art === 'termin' && a.beginn) {
    const beginn = `${datumAnzeigen(a.beginn, i18n.language)} ${uhrzeitAnzeigen(a.beginn, i18n.language)}`;
    const ende = a.ende ? uhrzeitAnzeigen(a.ende, i18n.language) : '';
    return (
      <Text size="sm" c={a.ueberfaellig ? 'red.7' : undefined} fw={a.ueberfaellig ? 600 : undefined}>
        {ende ? t('aufgaben.zeitraum', { beginn, ende }) : beginn}
        {a.ort ? ` · ${a.ort}` : ''}
        {a.ueberfaellig ? ` · ${t('aufgaben.ueberfaellig')}` : ''}
      </Text>
    );
  }
  if (!a.faellig) {
    return (
      <Text size="sm" c="dimmed">
        {t('aufgaben.ohneDatum')}
      </Text>
    );
  }
  return (
    <Text size="sm" c={a.ueberfaellig ? 'red.7' : undefined} fw={a.ueberfaellig ? 600 : undefined}>
      {t('aufgaben.faelligAm', { datum: datumAnzeigen(a.faellig, i18n.language) })}
      {a.ueberfaellig ? ` · ${t('aufgaben.ueberfaellig')}` : ''}
    </Text>
  );
}

/** [P-15] Outlook-Status: Aufgaben ohne Datum werden nicht abgeglichen. */
function OutlookStatus({ a }: { a: Aufgabe }) {
  const { t, i18n } = useTranslation();
  const mitDatum = a.art === 'termin' ? Boolean(a.beginn) : Boolean(a.faellig_am);
  if (a.outlook_event_id) {
    return (
      <Group gap={4} wrap="wrap" data-testid="outlook-status" data-verknuepft="true">
        <Badge size="sm" variant="light" color="teal" leftSection={<IconCalendarCheck size={12} />} style={{ textTransform: 'none' }}>
          {t('aufgaben.outlook.verknuepft')}
        </Badge>
        {a.outlook_sync_am && (
          <Text size="xs" c="dimmed">
            {t('aufgaben.outlook.abgeglichenAm', { zeitpunkt: zeitpunktAnzeigen(a.outlook_sync_am, i18n.language) })}
          </Text>
        )}
      </Group>
    );
  }
  return (
    <Group gap={4} wrap="nowrap" data-testid="outlook-status" data-verknuepft="false">
      <IconCalendarOff size={14} color="var(--mantine-color-dimmed)" aria-hidden />
      <Text size="xs" c="dimmed">
        {t(mitDatum ? 'aufgaben.outlook.nichtVerknuepft' : 'aufgaben.outlook.ohneDatum')}
      </Text>
    </Group>
  );
}

/** [P-15] Abgleich des eigenen Kalenders; 409 nicht_verbunden bietet das Verbinden an. */
function KalenderAbgleichKnopf({ fertig }: { fertig: () => void }) {
  const { t } = useTranslation();
  const [laeuft, setLaeuft] = useState(false);
  const [ergebnis, setErgebnis] = useState<KalenderAbgleich | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const nichtVerbunden = fehlerCode(fehler) === 'nicht_verbunden';

  async function abgleichen() {
    setLaeuft(true);
    setFehler(null);
    setErgebnis(null);
    try {
      setErgebnis(await kalenderAbgleichen());
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(false);
    }
  }

  return (
    <>
      <Button variant="default" leftSection={<IconRefresh size={16} />} loading={laeuft} onClick={() => void abgleichen()}>
        {t('aufgaben.outlook.abgleichen')}
      </Button>
      {(ergebnis || fehler !== null) && (
        <Stack gap="xs" w="100%">
          {ergebnis && (
            <Alert color="green" variant="light" role="status" data-testid="kalender-ergebnis" withCloseButton onClose={() => setErgebnis(null)}>
              <Text size="sm">
                {t('aufgaben.outlook.ergebnis', {
                  count: ergebnis.in_outlook_geloescht + ergebnis.geloescht_nachgeholt,
                  angelegt: ergebnis.angelegt,
                  aktualisiert: ergebnis.aktualisiert,
                  uebernommen: ergebnis.uebernommen,
                  geloescht: ergebnis.in_outlook_geloescht + ergebnis.geloescht_nachgeholt,
                })}
              </Text>
              {ergebnis.konflikte > 0 && (
                <Text size="sm" fw={600}>
                  {t('aufgaben.outlook.konflikte', { count: ergebnis.konflikte })}
                </Text>
              )}
            </Alert>
          )}
          {nichtVerbunden ? (
            <>
              <Alert color="orange" variant="light" role="alert">
                {t('aufgaben.outlook.nichtVerbunden')}
              </Alert>
              <OutlookPostfach />
            </>
          ) : (
            <Fehlerhinweis fehler={fehler} />
          )}
        </Stack>
      )}
    </>
  );
}

export function AufgabenListe({
  bezug,
  parameter = {},
  personen,
  schluessel,
}: {
  /** null = „Meine Aufgaben“ (Firma wird beim Anlegen gewählt) */
  bezug: AufgabeBezug | null;
  /** zusätzliche Filter (z. B. meine=true oder verantwortlich_id) */
  parameter?: Record<string, string | number | boolean>;
  personen?: readonly { id: number; name: string }[];
  /** eindeutiger Teil des Anfrageschlüssels (Filter der Seite) */
  schluessel: string;
}) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [filter, setFilter] = useState<AufgabenFilter>('offen');
  const [seite, setSeite] = useState(1);
  const [dialog, setDialog] = useState<{ aufgabe: Aufgabe | null } | null>(null);
  const [aktionFehler, setAktionFehler] = useState<unknown>(null);
  const [laeuft, setLaeuft] = useState<number | null>(null);
  const [zuLoeschen, setZuLoeschen] = useState<Aufgabe | null>(null);
  const [loescht, setLoescht] = useState(false);
  const [loeschFehler, setLoeschFehler] = useState<unknown>(null);

  const alle = { ...parameter, ...filterParameter(filter), ...(bezug?.projekt_id ? { projekt_id: bezug.projekt_id } : {}), ...(bezug?.firma_id ? { firma_id: bezug.firma_id } : {}) };
  const liste = useAnfrage(`aufgaben|${schluessel}|${filter}|${seite}`, (signal) =>
    aufgabenLaden({ ...alle, seite, pro_seite: PRO_SEITE }, signal),
  );
  const eintraege = liste.daten?.eintraege ?? [];
  const darfAnlegen = bezug ? hatEinesDerRechte([aufgabeRecht(bezug)]) : hatEinesDerRechte(['firma.bearbeiten']);

  async function umschalten(a: Aufgabe) {
    setLaeuft(a.id);
    setAktionFehler(null);
    try {
      if (a.erledigt) await aufgabeAendern(a.id, { erledigt: false });
      else await aufgabeErledigen(a.id);
      liste.neuLaden();
    } catch (err) {
      setAktionFehler(err);
    } finally {
      setLaeuft(null);
    }
  }

  async function loeschenBestaetigt() {
    if (!zuLoeschen) return;
    setLoescht(true);
    setLoeschFehler(null);
    try {
      await aufgabeLoeschen(zuLoeschen.id);
      setZuLoeschen(null);
      liste.neuLaden();
    } catch (err) {
      setLoeschFehler(err);
    } finally {
      setLoescht(false);
    }
  }

  return (
    <Stack gap="sm" data-testid="aufgaben">
      <Group justify="space-between" wrap="wrap" gap="xs">
        <SegmentedControl
          value={filter}
          onChange={(v) => {
            setFilter(v as AufgabenFilter);
            setSeite(1);
          }}
          data={[
            { value: 'offen', label: t('aufgaben.filter.offen') },
            { value: 'faellig', label: t('aufgaben.filter.faellig') },
            { value: 'erledigt', label: t('aufgaben.filter.erledigt') },
            { value: 'alle', label: t('aufgaben.filter.alle') },
          ]}
          aria-label={t('aufgaben.filter.titel')}
        />
        <Group gap="xs" wrap="wrap">
          {darfAnlegen && (
            <Button variant="light" leftSection={<IconPlus size={16} />} onClick={() => setDialog({ aufgabe: null })}>
              {t('aufgaben.anlegen')}
            </Button>
          )}
        </Group>
      </Group>
      <Group gap="xs" wrap="wrap">
        <KalenderAbgleichKnopf fertig={liste.neuLaden} />
      </Group>
      <Fehlerhinweis fehler={liste.fehler} />
      <Fehlerhinweis fehler={aktionFehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('aufgaben.leer')}</Text>}
      {eintraege.map((a) => {
        const darf = hatEinesDerRechte([aufgabeRecht(a)]);
        return (
          <Card key={a.id} withBorder padding="sm" radius="md" data-testid="aufgabe" data-ueberfaellig={a.ueberfaellig ? 'true' : 'false'}
            style={a.ueberfaellig ? { borderColor: 'var(--mantine-color-red-6)' } : undefined}>
            <Stack gap={4}>
              <Group justify="space-between" wrap="nowrap" align="flex-start" gap="xs">
                <Group gap={6} wrap="wrap">
                  <Badge variant="light" color={a.art === 'termin' ? 'grape' : 'blue'}>
                    {t(a.art === 'termin' ? 'aufgaben.art.termin' : 'aufgaben.art.aufgabe')}
                  </Badge>
                  <Text fw={600} td={a.erledigt ? 'line-through' : undefined} style={{ wordBreak: 'break-word' }}>
                    {a.titel}
                  </Text>
                </Group>
                {a.erledigt && (
                  <Badge color="green" variant="light">
                    {t('aufgaben.erledigtAm', { datum: datumAnzeigen(a.erledigt_am, i18n.language) })}
                  </Badge>
                )}
              </Group>
              <Zeitangabe a={a} />
              <Text size="xs" c="dimmed">
                {[
                  t('aufgaben.verantwortlichKurz', { kuerzel: a.verantwortlich.kuerzel }),
                  a.person ? a.person.name : null,
                ]
                  .filter(Boolean)
                  .join(' · ')}
              </Text>
              {(!bezug?.projekt_id && a.projekt) || (!bezug?.firma_id && a.firma) ? (
                <Group gap="xs" wrap="wrap">
                  {!bezug?.projekt_id && a.projekt && (
                    <Anchor component={Link} to={`/projekte/${a.projekt.id}`} size="sm">
                      {a.projekt.nummer} {a.projekt.name}
                    </Anchor>
                  )}
                  {!bezug?.firma_id && a.firma && (
                    <Anchor component={Link} to={`/firmen/${a.firma.id}`} size="sm">
                      {a.firma.name}
                    </Anchor>
                  )}
                </Group>
              ) : null}
              {a.beschreibung && <Text size="sm">{a.beschreibung}</Text>}
              <OutlookStatus a={a} />
              {darf && (
                <Group gap="xs" wrap="wrap">
                  <Button
                    size="sm"
                    variant={a.erledigt ? 'default' : 'light'}
                    color={a.erledigt ? undefined : 'green'}
                    leftSection={a.erledigt ? <IconRotate size={16} /> : <IconCheck size={16} />}
                    loading={laeuft === a.id}
                    onClick={() => void umschalten(a)}
                    aria-label={t(a.erledigt ? 'aufgaben.wiederOeffnenFuer' : 'aufgaben.erledigenFuer', { titel: a.titel })}
                  >
                    {t(a.erledigt ? 'aufgaben.wiederOeffnen' : 'aufgaben.erledigen')}
                  </Button>
                  <Button
                    size="sm"
                    variant="default"
                    leftSection={<IconPencil size={16} />}
                    onClick={() => setDialog({ aufgabe: a })}
                    aria-label={t('aufgaben.bearbeitenFuer', { titel: a.titel })}
                  >
                    {t('aufgaben.bearbeiten')}
                  </Button>
                  <Button
                    size="sm"
                    variant="subtle"
                    color="red"
                    leftSection={<IconTrash size={16} />}
                    onClick={() => {
                      setLoeschFehler(null);
                      setZuLoeschen(a);
                    }}
                    aria-label={t('aufgaben.loeschenFuer', { titel: a.titel })}
                  >
                    {t('aufgaben.loeschen')}
                  </Button>
                </Group>
              )}
            </Stack>
          </Card>
        );
      })}
      {liste.daten && liste.daten.gesamt > PRO_SEITE && (
        <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />
      )}
      <Rueckfrage
        offen={zuLoeschen !== null}
        titel={t('aufgaben.loeschenTitel')}
        frage={t('aufgaben.loeschenFrage', { titel: zuLoeschen?.titel ?? '' })}
        hinweis={zuLoeschen?.outlook_event_id ? t('aufgaben.loeschenOutlook') : undefined}
        knopf={t('aufgaben.loeschen')}
        laeuft={loescht}
        fehler={loeschFehler}
        abbrechen={() => setZuLoeschen(null)}
        bestaetigen={() => void loeschenBestaetigt()}
      />
      <AufgabeDialog
        offen={dialog !== null}
        aufgabe={dialog?.aufgabe ?? null}
        bezug={dialog?.aufgabe ? { projekt_id: dialog.aufgabe.projekt?.id, firma_id: dialog.aufgabe.firma?.id } : bezug}
        personen={personen}
        schliessen={() => setDialog(null)}
        gespeichert={() => {
          setDialog(null);
          liste.neuLaden();
        }}
      />
    </Stack>
  );
}

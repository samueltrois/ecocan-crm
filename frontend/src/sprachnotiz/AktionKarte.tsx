// [K-21] Eine Aktion des Entwurfs: einzeln abwählen oder korrigieren (PATCH /entwuerfe/{id}).
// Neue/geänderte Ansprechpartner gehen nur zur Freigabe (K-04), ein Tipp wird ein Lead (Kundentipp).
import { Badge, Button, Card, Checkbox, Group, SimpleGrid, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { IconPencil } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import type { AktionAusgabe } from '../api/typen';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { ListenSelect } from '../komponenten/ListenSelect';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { datumAnzeigen } from '../werkzeuge/datum';
import { feldFehler } from '../werkzeuge/fehler';
import { aktionMit, FELDER, fehlendePflicht, werteAus, ZUR_FREIGABE, zumSenden } from './aktionen';
import type { Aktion } from '../api/typen';

const TYP_SCHLUESSEL: Readonly<Record<Aktion['typ'], string>> = {
  notiz: 'sprachnotiz.typ.notiz',
  naechster_kontakt: 'sprachnotiz.typ.naechster_kontakt',
  person_vorschlag: 'sprachnotiz.typ.person_vorschlag',
  person_aenderung_vorschlag: 'sprachnotiz.typ.person_aenderung_vorschlag',
  lead: 'sprachnotiz.typ.lead',
};

/** Ersatztext, falls der Server (noch) keine Beschreibung liefert. */
function kurzbeschreibung(a: Aktion, sprache: string): string {
  switch (a.typ) {
    case 'notiz':
      return [a.betreff, a.text].filter(Boolean).join(': ');
    case 'naechster_kontakt':
      return datumAnzeigen(a.datum, sprache);
    case 'person_vorschlag':
      return [[a.anrede, a.titel, a.vorname, a.nachname].filter(Boolean).join(' '), a.funktion].filter(Boolean).join(', ');
    case 'person_aenderung_vorschlag':
      return Object.entries(a.aenderungen)
        .filter(([, v]) => v !== null && v !== undefined)
        .map(([k, v]) => `${k}: ${String(v)}`)
        .join(', ');
    case 'lead':
      return [a.firmenname, a.nachricht].filter(Boolean).join(' – ');
  }
}

interface AktionKarteProps {
  aktion: AktionAusgabe;
  aktiv: boolean;
  gesperrt: boolean;
  umschalten: () => void;
  /** sendet die korrigierte Aktion; wirft bei Fehlern */
  korrigieren: (neu: Aktion) => Promise<void>;
}

export function AktionKarte({ aktion, aktiv, gesperrt, umschalten, korrigieren }: AktionKarteProps) {
  const { t, i18n } = useTranslation();
  const auswahl = useAuswahl();
  const [bearbeiten, setBearbeiten] = useState(false);
  const [werte, setWerte] = useState<Record<string, string>>({});
  const [pflicht, setPflicht] = useState<string[]>([]);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const ff = feldFehler(fehler);
  const roh = zumSenden(aktion);
  const titel =
    aktion.typ === 'lead'
      ? t('sprachnotiz.typ.leadMitQuelle', { quelle: auswahl.erstLaden ? t('allgemein.laden') : auswahl.bezeichnung('lead_quelle', aktion.quelle) })
      : t(TYP_SCHLUESSEL[aktion.typ]);
  const text = aktion.beschreibung || kurzbeschreibung(roh, i18n.language);

  async function speichern(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fehlend = fehlendePflicht(roh, werte);
    if (fehlend.length > 0) {
      setPflicht(fehlend);
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      await korrigieren(aktionMit(roh, werte));
      setBearbeiten(false);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Card
      withBorder
      padding="sm"
      radius="md"
      data-testid="sprachnotiz-aktion"
      data-typ={aktion.typ}
      data-aktiv={aktiv}
      style={aktiv ? undefined : { opacity: 0.6 }}
    >
      <Stack gap="xs">
        <Group gap="xs" justify="space-between" wrap="nowrap" align="flex-start">
          <Checkbox
            checked={aktiv}
            onChange={umschalten}
            disabled={gesperrt || bearbeiten}
            label={titel}
            aria-label={t('sprachnotiz.aktionUebernehmen', { aktion: titel })}
            styles={{ label: { fontWeight: 600 } }}
          />
          {ZUR_FREIGABE.has(aktion.typ) && (
            <Badge color="orange" variant="light" size="sm" style={{ flexShrink: 0 }}>
              {t('sprachnotiz.zurFreigabe')}
            </Badge>
          )}
        </Group>
        <Text size="sm" style={{ whiteSpace: 'pre-line', wordBreak: 'break-word' }} td={aktiv ? undefined : 'line-through'}>
          {text}
        </Text>
        {aktiv && !bearbeiten && (
          <Button
            size="xs"
            variant="subtle"
            leftSection={<IconPencil size={14} />}
            w="fit-content"
            disabled={gesperrt}
            onClick={() => {
              setWerte(werteAus(roh));
              setPflicht([]);
              setFehler(null);
              setBearbeiten(true);
            }}
            aria-label={t('sprachnotiz.korrigierenFuer', { aktion: titel })}
          >
            {t('sprachnotiz.korrigieren')}
          </Button>
        )}
        {bearbeiten && (
          <form onSubmit={(e) => void speichern(e)} noValidate>
            <Stack gap="xs">
              <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="xs">
                {FELDER[aktion.typ].map((f) => {
                  const fehlerText = pflicht.includes(f.feld) && !(werte[f.feld] ?? '').trim() ? t('firmaFormular.pflicht') : ff[f.feld];
                  const gemeinsam = {
                    label: t(f.schluessel),
                    value: werte[f.feld] ?? '',
                    required: f.pflicht,
                    error: fehlerText,
                  };
                  const setzen = (wert: string) => setWerte((alt) => ({ ...alt, [f.feld]: wert }));
                  if (f.art === 'textarea') {
                    return (
                      <Textarea
                        key={f.feld}
                        {...gemeinsam}
                        autosize
                        minRows={2}
                        onChange={(e) => setzen(e.currentTarget.value)}
                        style={{ gridColumn: '1 / -1' }}
                      />
                    );
                  }
                  if (f.art === 'liste' && f.liste) {
                    return (
                      <ListenSelect
                        key={f.feld}
                        laedt={auswahl.erstLaden}
                        {...gemeinsam}
                        data={auswahl.optionen(f.liste)}
                        onChange={(e) => setzen(e.currentTarget.value)}
                      />
                    );
                  }
                  return (
                    <TextInput
                      key={f.feld}
                      {...gemeinsam}
                      type={f.art === 'text' ? 'text' : f.art}
                      onChange={(e) => setzen(e.currentTarget.value)}
                    />
                  );
                })}
              </SimpleGrid>
              <Fehlerhinweis fehler={fehler} />
              <Group gap="xs" justify="flex-end">
                <Button variant="default" size="sm" onClick={() => setBearbeiten(false)} disabled={sendet}>
                  {t('allgemein.abbrechen')}
                </Button>
                <Button type="submit" size="sm" loading={sendet}>
                  {t('sprachnotiz.korrekturUebernehmen')}
                </Button>
              </Group>
            </Stack>
          </form>
        )}
      </Stack>
    </Card>
  );
}

// [K-16] Firmenanlage aus dem Internet: Name oder Website eingeben, Vorschlagsdaten mit UID-Prüfung (VIES)
// anzeigen. Es wird nichts angelegt: ein Mensch übernimmt die Daten ins Formular, prüft sie und bestätigt.
// [K-02] Bei einer Dublette (UID/Firmenbuchnummer) ist die Übernahme gesperrt. [K-03] ähnliche Firmen als Hinweis.
import { Alert, Anchor, Badge, Button, Card, Group, Paper, Stack, Text, TextInput } from '@mantine/core';
import { IconSearch, IconWorldSearch } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { firmaRecherchieren } from '../api/prio2';
import type { RechercheAntwort, RechercheVorschlag, UidPruefung } from '../api/typen';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { Fehlerhinweis } from './Fehlerhinweis';
import { TestmodusHinweis } from './Testmodus';
import { Trefferliste } from './Trefferliste';

/** Eingabe mit Punkt und ohne Leerzeichen gilt als Website (z. B. beispiel.example, https://…). */
export function istWebsite(eingabe: string): boolean {
  return /^(https?:\/\/)?[^\s/]+\.[a-z]{2,}(\/\S*)?$/i.test(eingabe.trim());
}

export function UidErgebnis({ pruefung }: { pruefung: UidPruefung }) {
  const { t, i18n } = useTranslation();
  const farbe = pruefung.gueltig === true ? 'green' : pruefung.gueltig === false ? 'red' : 'gray';
  const text =
    pruefung.gueltig === true ? t('recherche.uidGueltig') : pruefung.gueltig === false ? t('recherche.uidUngueltig') : t('recherche.uidUnbekannt');
  return (
    <Stack gap={2} data-testid="uid-pruefung" data-gueltig={String(pruefung.gueltig)}>
      <Group gap="xs" wrap="wrap">
        <Text size="sm" fw={600}>
          {pruefung.uid}
        </Text>
        <Badge color={farbe} variant="light">
          {text}
        </Badge>
        <TestmodusHinweis adapter={pruefung.adapter} />
      </Group>
      {(pruefung.name || pruefung.adresse) && (
        <Text size="xs" c="dimmed">
          {t('recherche.uidAmtlich', { name: pruefung.name ?? '', adresse: pruefung.adresse ?? '' })}
        </Text>
      )}
      <Text size="xs" c="dimmed">
        {t('recherche.uidGeprueftAm', { zeitpunkt: zeitpunktAnzeigen(pruefung.geprueft_am, i18n.language) })}
      </Text>
    </Stack>
  );
}

function VorschlagKarte({ v, uebernehmen }: { v: RechercheVorschlag; uebernehmen: (v: RechercheVorschlag) => void }) {
  const { t } = useTranslation();
  const d = v.daten;
  const adresse = [d.strasse, [d.plz, d.ort].filter(Boolean).join(' '), d.land].filter(Boolean).join(', ');
  const gesperrt = v.dublette !== null || v.uebernahme === 'keine';
  return (
    <Card withBorder padding="sm" radius="md" data-testid="recherche-vorschlag">
      <Stack gap={6}>
        <Text fw={600}>{d.name}</Text>
        {adresse && <Text size="sm">{adresse}</Text>}
        <Group gap="md" wrap="wrap">
          {d.firmenbuchnummer && <Text size="sm">{t('recherche.fn', { fn: d.firmenbuchnummer })}</Text>}
          {d.telefon && <Text size="sm">{d.telefon}</Text>}
          {d.email && <Text size="sm">{d.email}</Text>}
          {d.website && <Text size="sm">{d.website}</Text>}
        </Group>
        {v.uid_pruefung ? (
          <UidErgebnis pruefung={v.uid_pruefung} />
        ) : (
          d.uid && <Text size="sm">{t('recherche.uidNichtGeprueft', { uid: d.uid })}</Text>
        )}
        {v.quelle && (
          <Text size="xs" c="dimmed" style={{ wordBreak: 'break-all' }}>
            {t('recherche.quelle')}{' '}
            <Anchor href={v.quelle} target="_blank" rel="noopener noreferrer" size="xs">
              {v.quelle}
            </Anchor>
          </Text>
        )}
        {v.dublette && (
          <Alert color="red" variant="light" role="alert" data-testid="recherche-dublette">
            <Text size="sm">{t('recherche.dublette')}</Text>
            <Trefferliste treffer={v.dublette.treffer} />
          </Alert>
        )}
        {!v.dublette && v.aehnliche.length > 0 && (
          <Alert color="orange" variant="light" data-testid="recherche-aehnliche">
            <Text size="sm">{t('recherche.aehnliche')}</Text>
            <Trefferliste treffer={v.aehnliche} />
          </Alert>
        )}
        {!v.dublette && v.uebernahme === 'keine' && (
          <Text size="sm" c="dimmed">
            {t('recherche.keineUebernahme')}
          </Text>
        )}
        <Group justify="flex-end">
          <Button onClick={() => uebernehmen(v)} disabled={gesperrt} variant="light">
            {t('recherche.uebernehmen')}
          </Button>
        </Group>
      </Stack>
    </Card>
  );
}

export function FirmenRecherche({ uebernehmen }: { uebernehmen: (v: RechercheVorschlag) => void }) {
  const { t } = useTranslation();
  const [eingabe, setEingabe] = useState('');
  const [antwort, setAntwort] = useState<RechercheAntwort | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sucht, setSucht] = useState(false);

  async function suchen(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const text = eingabe.trim();
    if (!text) return;
    setSucht(true);
    setFehler(null);
    try {
      setAntwort(await firmaRecherchieren(istWebsite(text) ? { website: text } : { name: text }));
    } catch (err) {
      setFehler(err);
      setAntwort(null);
    } finally {
      setSucht(false);
    }
  }

  return (
    <Paper withBorder p="sm" radius="md" data-testid="firmen-recherche">
      <Stack gap="sm">
        <Group gap="xs" wrap="nowrap">
          <IconWorldSearch size={20} />
          <Text fw={600}>{t('recherche.titel')}</Text>
          {antwort && <TestmodusHinweis adapter={antwort.adapter} />}
        </Group>
        <Text size="sm" c="dimmed">
          {t('recherche.hinweis')}
        </Text>
        <form onSubmit={(e) => void suchen(e)} noValidate>
          <Group align="flex-end" gap="xs" wrap="nowrap">
            <TextInput
              label={t('recherche.eingabe')}
              placeholder={t('recherche.beispiel')}
              value={eingabe}
              onChange={(e) => setEingabe(e.currentTarget.value)}
              style={{ flex: 1 }}
            />
            <Button type="submit" leftSection={<IconSearch size={16} />} loading={sucht} disabled={!eingabe.trim()}>
              {t('recherche.suchen')}
            </Button>
          </Group>
        </form>
        <Fehlerhinweis fehler={fehler} />
        {antwort && antwort.vorschlaege.length === 0 && (
          <Text size="sm" c="dimmed">
            {t('recherche.keine')}
          </Text>
        )}
        {antwort?.vorschlaege.map((v, i) => (
          <VorschlagKarte key={`${v.daten.name}|${i}`} v={v} uebernehmen={uebernehmen} />
        ))}
      </Stack>
    </Paper>
  );
}

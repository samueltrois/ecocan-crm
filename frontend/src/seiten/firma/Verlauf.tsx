// [K-10] Kontaktverlauf je Firma (neueste zuerst) mit manuellen Notizen (POST /verlauf).
// [K-07] Einträge früherer Ansprechpartner bleiben hier sichtbar.
import { Badge, Button, Card, Group, Loader, NativeSelect, Paper, SimpleGrid, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { ansprechpartnerLaden, verlaufAnlegen, verlaufLaden } from '../../api/crm';
import type { FirmaAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

const PRO_SEITE = 20;

function NeueNotiz({ firma, fertig }: { firma: FirmaAusgabe; fertig: () => void }) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const personen = useAnfrage(`ansprechpartner|${firma.id}`, (signal) => ansprechpartnerLaden(firma.id, signal));
  const [art, setArt] = useState('notiz');
  const [personId, setPersonId] = useState('');
  const [betreff, setBetreff] = useState('');
  const [text, setText] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [leerHinweis, setLeerHinweis] = useState(false);
  const [sendet, setSendet] = useState(false);

  // Händisch wählbare Arten: ohne „import“ (nur Datenübernahme).
  const arten = auswahl.optionen('verlaufsart').filter((o) => o.value !== 'import');

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!text.trim() && !betreff.trim()) {
      setLeerHinweis(true);
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      await verlaufAnlegen({
        firma_id: firma.id,
        person_id: personId ? Number(personId) : null,
        art,
        betreff: betreff.trim() || null,
        text: text.trim() || null,
      });
      setBetreff('');
      setText('');
      setPersonId('');
      setLeerHinweis(false);
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Paper withBorder p="sm" radius="md">
      <form onSubmit={(e) => void absenden(e)} noValidate>
        <Stack gap="sm">
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <NativeSelect
              label={t('verlauf.art')}
              data={arten.length > 0 ? arten : [{ value: 'notiz', label: t('verlauf.notiz') }]}
              value={art}
              onChange={(e) => setArt(e.currentTarget.value)}
            />
            <NativeSelect
              label={t('verlauf.person')}
              data={[
                { value: '', label: t('allgemein.keineAngabe') },
                ...(personen.daten ?? [])
                  .filter((p) => p.aktuell)
                  .map((p) => ({ value: String(p.person.id), label: p.person.name })),
              ]}
              value={personId}
              onChange={(e) => setPersonId(e.currentTarget.value)}
            />
          </SimpleGrid>
          <TextInput label={t('verlauf.betreff')} value={betreff} onChange={(e) => setBetreff(e.currentTarget.value)} />
          <Textarea
            label={t('verlauf.text')}
            autosize
            minRows={3}
            value={text}
            onChange={(e) => {
              setText(e.currentTarget.value);
              setLeerHinweis(false);
            }}
            error={leerHinweis ? t('fehler.api.inhalt_fehlt') : undefined}
          />
          <Fehlerhinweis fehler={fehler} />
          <Group justify="flex-end">
            <Button type="submit" loading={sendet}>
              {t('verlauf.speichern')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}

export function VerlaufAbschnitt({ firma }: { firma: FirmaAusgabe }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [seite, setSeite] = useState(1);
  const liste = useAnfrage(`verlauf|${firma.id}|${seite}`, (signal) =>
    verlaufLaden(firma.id, { seite, pro_seite: PRO_SEITE }, signal),
  );
  const eintraege = liste.daten?.eintraege ?? [];

  return (
    <Stack gap="md">
      {hatEinesDerRechte(['firma.bearbeiten']) && (
        <NeueNotiz
          firma={firma}
          fertig={() => {
            if (seite === 1) liste.neuLaden();
            else setSeite(1);
          }}
        />
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('verlauf.leer')}</Text>}
      <Stack gap="xs" data-testid="verlauf-liste">
        {eintraege.map((v) => (
          <Card key={v.id} withBorder padding="sm" radius="md" data-testid="verlauf-eintrag">
            <Stack gap={4}>
              <Group gap="xs" wrap="wrap">
                <Badge variant="light" size="sm">
                  {v.art.bezeichnung}
                </Badge>
                <Text size="sm" c="dimmed">
                  {zeitpunktAnzeigen(v.zeitpunkt, i18n.language)}
                </Text>
                {v.erfasst_von && (
                  <Text size="sm" c="dimmed">
                    {t('verlauf.von', { kuerzel: v.erfasst_von.kuerzel })}
                  </Text>
                )}
                {v.person && (
                  <Text size="sm">{t('verlauf.mit', { name: v.person.name })}</Text>
                )}
              </Group>
              {v.betreff && <Text fw={600}>{v.betreff}</Text>}
              {v.text && (
                <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
                  {v.text}
                </Text>
              )}
            </Stack>
          </Card>
        ))}
      </Stack>
      {liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
    </Stack>
  );
}

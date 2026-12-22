// Verlauf des Projekts (GET /projekte/{id}/verlauf, neueste zuerst) mit Notiz zum Projekt (POST /verlauf mit
// projekt_id, Recht firma.bearbeiten laut Vertrag). Die Bemerkung beim Verlust [P-07] steht hier. [K-10]
import { Button, Group, Loader, NativeSelect, Paper, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { verlaufAnlegen } from '../../api/crm';
import { projektVerlaufLaden } from '../../api/projekte';
import type { ProjektAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { EmailDialog } from '../../komponenten/EmailAnzeige';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { VerlaufEintrag } from '../firma/Verlauf';

const PRO_SEITE = 20;

function NeueNotiz({ projektId, fertig }: { projektId: number; fertig: () => void }) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const [art, setArt] = useState('notiz');
  const [betreff, setBetreff] = useState('');
  const [text, setText] = useState('');
  const [leer, setLeer] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const arten = auswahl.optionen('verlaufsart').filter((o) => o.value !== 'import');

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!text.trim() && !betreff.trim()) {
      setLeer(true);
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      await verlaufAnlegen({ firma_id: null, projekt_id: projektId, person_id: null, art, betreff: betreff.trim() || null, text: text.trim() || null });
      setBetreff('');
      setText('');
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
          <Text fw={600}>{t('projekte.verlauf.neu')}</Text>
          <NativeSelect
            label={t('verlauf.art')}
            data={arten.length > 0 ? arten : [{ value: 'notiz', label: t('verlauf.notiz') }]}
            value={art}
            onChange={(e) => setArt(e.currentTarget.value)}
            maw={320}
          />
          <TextInput label={t('verlauf.betreff')} value={betreff} onChange={(e) => setBetreff(e.currentTarget.value)} />
          <Textarea
            label={t('verlauf.text')}
            autosize
            minRows={2}
            value={text}
            onChange={(e) => {
              setText(e.currentTarget.value);
              setLeer(false);
            }}
            error={leer ? t('fehler.api.inhalt_fehlt') : undefined}
          />
          <Fehlerhinweis fehler={fehler} />
          <Group justify="flex-end">
            <Button type="submit" loading={sendet}>
              {t('projekte.verlauf.speichern')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}

export function ProjektVerlauf({ p }: { p: ProjektAusgabe }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [seite, setSeite] = useState(1);
  const [mail, setMail] = useState<number | null>(null);
  const liste = useAnfrage(`projekt-verlauf|${p.id}|${seite}|${p.geaendert_am}`, (signal) =>
    projektVerlaufLaden(p.id, { seite, pro_seite: PRO_SEITE }, signal),
  );
  const eintraege = liste.daten?.eintraege ?? [];
  const darf = hatEinesDerRechte(['firma.bearbeiten']);

  return (
    <Stack gap="md">
      {darf && (
        <NeueNotiz
          projektId={p.id}
          fertig={() => {
            if (seite === 1) liste.neuLaden();
            else setSeite(1);
          }}
        />
      )}
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('projekte.verlauf.leer')}</Text>}
      <Stack gap="xs" data-testid="projekt-verlauf">
        {eintraege.map((v) => (
          <VerlaufEintrag key={`${v.id}|${v.geaendert_am ?? ''}`} v={v} darfZusammenfassen={darf} mailOeffnen={setMail} />
        ))}
      </Stack>
      {liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
      <EmailDialog id={mail} schliessen={() => setMail(null)} />
    </Stack>
  );
}

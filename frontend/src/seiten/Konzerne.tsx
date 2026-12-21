// [K-06] Konzerne: Liste mit Suche, neuen Konzern anlegen (firma.bearbeiten).
// Jede Gesellschaft bleibt eine eigene Firma; zugeordnet wird in den Stammdaten der Firma.
import { Anchor, Badge, Button, Card, Group, Loader, Modal, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { IconPlus, IconSearch } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { konzernAnlegen, konzerneLaden } from '../api/crm';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../komponenten/Seitenblaettern';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { fehlerCode, fehlerDetails } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';

const PRO_SEITE = 50;

function KonzernAnlegenDialog({ offen, schliessen }: { offen: boolean; schliessen: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [notiz, setNotiz] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const vorhandene =
    fehlerCode(fehler) === 'konzern_vorhanden' && Array.isArray(fehlerDetails(fehler).treffer)
      ? (fehlerDetails(fehler).treffer as { id?: number; name?: string }[])
      : [];

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!name.trim()) return;
    setSendet(true);
    setFehler(null);
    try {
      const k = await konzernAnlegen({ name: name.trim(), notiz: notiz.trim() || null });
      navigate(`/konzerne/${k.id}`);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Modal opened={offen} onClose={schliessen} title={t('konzerne.anlegen')}>
      <form onSubmit={(e) => void absenden(e)} noValidate>
        <Stack gap="sm">
          <TextInput label={t('konzerne.name')} required value={name} onChange={(e) => setName(e.currentTarget.value)} data-autofocus />
          <Textarea label={t('konzerne.notiz')} autosize minRows={2} value={notiz} onChange={(e) => setNotiz(e.currentTarget.value)} />
          <Fehlerhinweis fehler={fehler}>
            {vorhandene.map((k, i) =>
              k.id ? (
                <Anchor key={k.id} component={Link} to={`/konzerne/${k.id}`} display="block">
                  {k.name}
                </Anchor>
              ) : (
                <Text key={i}>{k.name}</Text>
              ),
            )}
          </Fehlerhinweis>
          <Group justify="flex-end">
            <Button variant="default" onClick={schliessen}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button type="submit" disabled={!name.trim()} loading={sendet}>
              {t('allgemein.speichern')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

export function Konzerne() {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const [suche, setSuche] = useState('');
  const [sucheEntprellt] = useDebouncedValue(suche.trim(), 300);
  const [seite, setSeite] = useState(1);
  const [anlegenOffen, setAnlegenOffen] = useState(false);
  const liste = useAnfrage(`konzerne|${sucheEntprellt}|${seite}`, (signal) =>
    konzerneLaden({ suche: sucheEntprellt, seite, pro_seite: PRO_SEITE }, signal),
  );
  const konzerne = liste.daten?.eintraege ?? [];

  return (
    <Stack gap="md" data-ansicht="konzerne">
      <Seitenkopf
        titel={t('ansichten.konzerne.titel')}
        aktionen={
          hatEinesDerRechte(['firma.bearbeiten']) && (
            <Button leftSection={<IconPlus size={18} />} onClick={() => setAnlegenOffen(true)}>
              {t('konzerne.anlegen')}
            </Button>
          )
        }
      />
      <TextInput
        type="search"
        label={t('konzerne.suche')}
        leftSection={<IconSearch size={16} />}
        value={suche}
        onChange={(e) => {
          setSuche(e.currentTarget.value);
          setSeite(1);
        }}
      />
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && konzerne.length === 0 && <Text c="dimmed">{t('konzerne.leer')}</Text>}
      <Stack gap="xs">
        {konzerne.map((k) => (
          <Card key={k.id} withBorder padding="sm" radius="md" data-testid="konzern">
            <Group justify="space-between" wrap="nowrap">
              <Anchor component={Link} to={`/konzerne/${k.id}`} fw={600}>
                {k.name}
              </Anchor>
              <Badge variant="light" color="gray">
                {t('konzerne.anzahlFirmen', { count: k.anzahl_firmen })}
              </Badge>
            </Group>
            {k.notiz && (
              <Text size="sm" c="dimmed">
                {k.notiz}
              </Text>
            )}
          </Card>
        ))}
      </Stack>
      {liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
      <KonzernAnlegenDialog offen={anlegenOffen} schliessen={() => setAnlegenOffen(false)} />
    </Stack>
  );
}

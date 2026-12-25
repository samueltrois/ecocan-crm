// [W-03] [R-01] Teams pflegen (/verwaltung/teams, Recht benutzer.verwalten; Vertrag W1, §15.9).
// Anlegen, umbenennen, löschen. Mitglieder werden im Benutzerformular gesetzt (Auswahl „Team“) und hier nur angezeigt.
// 409 team_vorhanden (Name ohne Groß/Klein), 409 team_in_verwendung mit Anzahl Benutzer und Soll-Werte.
import { Anchor, Badge, Button, Card, Group, Loader, Stack, Text, TextInput } from '@mantine/core';
import { IconPencil, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { teamAendern, teamAnlegen, teamLoeschen, teamsLaden, type Team } from '../../api/auswertungen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Rueckfrage } from '../../komponenten/Rueckfrage';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

/** 409 team_in_verwendung: Anzahl Benutzer und Soll-Werte aus details. */
function verwendungText(t: TFunction, fehler: unknown): string | null {
  if (fehlerCode(fehler) !== 'team_in_verwendung') return null;
  const d = fehlerDetails(fehler);
  return t('teams.inVerwendung', {
    mitglieder: t('teams.anzahlMitglieder', { count: typeof d.benutzer === 'number' ? d.benutzer : 0 }),
    sollWerte: t('teams.anzahlSollWerte', { count: typeof d.soll_werte === 'number' ? d.soll_werte : 0 }),
  });
}

function NameFormular({ start, knopf, speichern, abbrechen }: { start: string; knopf: string; speichern: (name: string) => Promise<void>; abbrechen?: () => void }) {
  const { t } = useTranslation();
  const [name, setName] = useState(start);
  const [fehler, setFehler] = useState<unknown>(null);
  const [pruef, setPruef] = useState<string | null>(null);
  const [sendet, setSendet] = useState(false);
  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const n = name.trim();
    if (n.length < 1 || n.length > 100) {
      setPruef(t('teams.nameLaenge'));
      return;
    }
    setPruef(null);
    setSendet(true);
    setFehler(null);
    try {
      await speichern(n);
      setName('');
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }
  const vorhanden = fehlerCode(fehler) === 'team_vorhanden';
  return (
    <form onSubmit={(e) => void absenden(e)} noValidate>
      <Stack gap={4}>
        <Group align="flex-end" gap="xs" wrap="wrap">
          <TextInput
            label={t('teams.name')}
            value={name}
            onChange={(e) => setName(e.currentTarget.value)}
            maxLength={100}
            error={pruef ?? (vorhanden ? t('fehler.api.team_vorhanden') : undefined)}
            w={260}
          />
          <Button type="submit" loading={sendet} leftSection={start ? undefined : <IconPlus size={16} />}>
            {knopf}
          </Button>
          {abbrechen && (
            <Button variant="default" onClick={abbrechen}>
              {t('allgemein.abbrechen')}
            </Button>
          )}
        </Group>
        {!vorhanden && <Fehlerhinweis fehler={fehler} />}
      </Stack>
    </form>
  );
}

function TeamKarte({ team, geaendert }: { team: Team; geaendert: () => void }) {
  const { t } = useTranslation();
  const [bearbeiten, setBearbeiten] = useState(false);
  const [loeschen, setLoeschen] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [laeuft, setLaeuft] = useState(false);
  const verwendung = verwendungText(t, fehler);
  async function loeschenBestaetigt() {
    setLaeuft(true);
    setFehler(null);
    try {
      await teamLoeschen(team.id);
      setLoeschen(false);
      geaendert();
    } catch (err) {
      setFehler(err);
    } finally {
      setLaeuft(false);
    }
  }
  return (
    <Card withBorder padding="sm" radius="md" data-testid="team">
      <Stack gap="xs">
        {bearbeiten ? (
          <NameFormular
            start={team.name}
            knopf={t('allgemein.speichern')}
            abbrechen={() => setBearbeiten(false)}
            speichern={async (name) => {
              await teamAendern(team.id, name);
              setBearbeiten(false);
              geaendert();
            }}
          />
        ) : (
          <Group justify="space-between" wrap="wrap" gap="xs">
            <Text fw={600}>{team.name}</Text>
            <Group gap="xs">
              <Button size="xs" variant="default" leftSection={<IconPencil size={14} />} onClick={() => setBearbeiten(true)} aria-label={t('teams.umbenennenFuer', { name: team.name })}>
                {t('teams.umbenennen')}
              </Button>
              <Button size="xs" color="red" variant="light" leftSection={<IconTrash size={14} />} onClick={() => setLoeschen(true)} aria-label={t('teams.loeschenFuer', { name: team.name })}>
                {t('teams.loeschen')}
              </Button>
            </Group>
          </Group>
        )}
        <Group gap={4} wrap="wrap" data-testid="team-mitglieder">
          <Text size="sm" c="dimmed">
            {t('teams.mitglieder', { count: team.mitglieder.length })}
          </Text>
          {team.mitglieder.map((m) => (
            <Badge key={m.id} variant="outline" color="gray" style={{ textTransform: 'none' }} component={Link} to={`/verwaltung/benutzer/${m.id}`}>
              {`${m.kuerzel} · ${m.name}`}
            </Badge>
          ))}
        </Group>
      </Stack>
      <Rueckfrage
        offen={loeschen}
        titel={t('teams.loeschenTitel')}
        frage={t('teams.loeschenFrage', { name: team.name })}
        hinweis={verwendung ? <span data-testid="team-in-verwendung">{verwendung}</span> : undefined}
        knopf={t('teams.loeschen')}
        laeuft={laeuft}
        fehler={verwendung ? null : fehler}
        abbrechen={() => {
          setLoeschen(false);
          setFehler(null);
        }}
        bestaetigen={() => void loeschenBestaetigt()}
      />
    </Card>
  );
}

export function Teams() {
  const { t } = useTranslation();
  const teams = useAnfrage('teams', (signal) => teamsLaden(signal));
  return (
    <Stack gap="md" data-ansicht="teams">
      <Seitenkopf titel={t('ansichten.teams.titel')} />
      <Text size="sm" c="dimmed">
        {t('teams.hinweis')}{' '}
        <Anchor component={Link} to="/verwaltung/benutzer" size="sm">
          {t('teams.zuBenutzern')}
        </Anchor>
      </Text>
      <NameFormular
        start=""
        knopf={t('teams.anlegen')}
        speichern={async (name) => {
          await teamAnlegen(name);
          teams.neuLaden();
        }}
      />
      <Fehlerhinweis fehler={teams.fehler} />
      {teams.laden && !teams.daten && <Loader aria-label={t('allgemein.laden')} />}
      {teams.daten && teams.daten.length === 0 && <Text c="dimmed">{t('teams.leer')}</Text>}
      {teams.daten?.map((team) => <TeamKarte key={`${team.id}|${team.name}`} team={team} geaendert={teams.neuLaden} />)}
    </Stack>
  );
}

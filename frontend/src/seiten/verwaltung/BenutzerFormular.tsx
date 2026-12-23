// [R-01] Benutzer anlegen (POST /benutzer) bzw. Stammdaten ändern (PATCH /benutzer/{id}, nur geänderte Felder).
// Beim Anlegen: Rollenvorlage und optional ein Passwort (ohne Passwort kein Login).
// [W-03] [R-01] Team-Auswahl aus GET /teams (Block W, W1); gesendet als team_id (422 team_unbekannt).
import { Button, Checkbox, Group, NativeSelect, PasswordInput, SimpleGrid, Stack, TextInput } from '@mantine/core';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { benutzerAendern, benutzerAnlegen, rollenvorlagenLaden, type BenutzerAenderung, type BenutzerAusgabe, type BenutzerNeu } from '../../api/verwaltung';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { fehlerCode, feldFehler } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { teamsLaden } from '../../api/auswertungen';

/** Sprachen laut Vertrag (BenutzerNeu.sprache). */
const SPRACHEN: Readonly<Record<string, string>> = { de: 'verwaltung.benutzer.sprachen.de', it: 'verwaltung.benutzer.sprachen.it' };

interface Werte {
  kuerzel: string;
  vorname: string;
  nachname: string;
  email: string;
  nebenstelle: string;
  sprache: string;
  ist_verkaeufer: boolean;
  rollenvorlage: string;
  passwort: string;
  /** '' = kein Team */
  team_id: string;
}

function werteAus(b: BenutzerAusgabe | null): Werte {
  return {
    kuerzel: b?.kuerzel ?? '',
    vorname: b?.vorname ?? '',
    nachname: b?.nachname ?? '',
    email: b?.email ?? '',
    nebenstelle: b?.nebenstelle ?? '',
    sprache: b?.sprache ?? 'de',
    ist_verkaeufer: b?.ist_verkaeufer ?? false,
    rollenvorlage: b?.rollenvorlage.code ?? '',
    passwort: '',
    team_id: b?.team_id ? String(b.team_id) : '',
  };
}

const leerZuNull = (s: string): string | null => (s.trim() === '' ? null : s.trim());

interface Props {
  /** null = neu anlegen */
  benutzer?: BenutzerAusgabe | null;
  abbrechen: () => void;
  gespeichert: (b: BenutzerAusgabe) => void;
}

export function BenutzerFormular({ benutzer = null, abbrechen, gespeichert }: Props) {
  const { t } = useTranslation();
  const neu = benutzer === null;
  const vorlagen = useAnfrage(neu ? 'rollenvorlagen' : null, (signal) => rollenvorlagenLaden(signal));
  const teams = useAnfrage('teams', (signal) => teamsLaden(signal));
  const [w, setW] = useState<Werte>(() => werteAus(benutzer));
  const [pruef, setPruef] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const setzen = (a: Partial<Werte>) => setW((alt) => ({ ...alt, ...a }));

  function pruefen(): Record<string, string> {
    const p: Record<string, string> = {};
    if (!/^[A-Za-zÄÖÜäöü]{1,6}$/.test(w.kuerzel.trim())) p.kuerzel = t('verwaltung.benutzer.pruefKuerzel');
    if (!w.vorname.trim()) p.vorname = t('verwaltung.benutzer.pflicht');
    if (!w.nachname.trim()) p.nachname = t('verwaltung.benutzer.pflicht');
    if (neu && !w.rollenvorlage) p.rollenvorlage = t('verwaltung.benutzer.pflicht');
    if (neu && w.passwort && w.passwort.length < 8) p.passwort = t('verwaltung.passwort.zuKurz');
    return p;
  }

  async function speichern(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const p = pruefen();
    setPruef(p);
    if (Object.keys(p).length > 0) return;
    setSendet(true);
    setFehler(null);
    try {
      if (neu) {
        const daten: BenutzerNeu = {
          kuerzel: w.kuerzel.trim().toUpperCase(),
          vorname: w.vorname.trim(),
          nachname: w.nachname.trim(),
          email: leerZuNull(w.email),
          passwort: w.passwort ? w.passwort : null,
          rollenvorlage: w.rollenvorlage,
          ist_verkaeufer: w.ist_verkaeufer,
          nebenstelle: leerZuNull(w.nebenstelle),
          sprache: w.sprache,
          aktiv: true,
          team_id: w.team_id ? Number(w.team_id) : null,
        };
        gespeichert(await benutzerAnlegen(daten));
      } else {
        const alt = werteAus(benutzer);
        const diff: BenutzerAenderung = {};
        if (w.kuerzel.trim().toUpperCase() !== alt.kuerzel) diff.kuerzel = w.kuerzel.trim().toUpperCase();
        if (w.vorname.trim() !== alt.vorname) diff.vorname = w.vorname.trim();
        if (w.nachname.trim() !== alt.nachname) diff.nachname = w.nachname.trim();
        if (leerZuNull(w.email) !== leerZuNull(alt.email)) diff.email = leerZuNull(w.email);
        if (leerZuNull(w.nebenstelle) !== leerZuNull(alt.nebenstelle)) diff.nebenstelle = leerZuNull(w.nebenstelle);
        if (w.sprache !== alt.sprache) diff.sprache = w.sprache;
        if (w.ist_verkaeufer !== alt.ist_verkaeufer) diff.ist_verkaeufer = w.ist_verkaeufer;
        if (w.team_id !== alt.team_id) diff.team_id = w.team_id ? Number(w.team_id) : null;
        if (Object.keys(diff).length === 0) {
          abbrechen();
          return;
        }
        gespeichert(await benutzerAendern(benutzer.id, diff));
      }
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const server = feldFehler(fehler);
  const code = fehlerCode(fehler);
  const fehlerAm = (feld: string) => pruef[feld] ?? server[feld];
  return (
    <form onSubmit={(e) => void speichern(e)} noValidate>
      <Stack gap="sm">
        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
          <TextInput
            label={t('verwaltung.benutzer.kuerzel')}
            value={w.kuerzel}
            onChange={(e) => setzen({ kuerzel: e.currentTarget.value })}
            error={fehlerAm('kuerzel') ?? (code === 'kuerzel_vergeben' ? t('fehler.api.kuerzel_vergeben') : undefined)}
            maxLength={6}
            required
          />
          <TextInput
            label={t('verwaltung.benutzer.email')}
            type="email"
            value={w.email}
            onChange={(e) => setzen({ email: e.currentTarget.value })}
            error={fehlerAm('email') ?? (code === 'email_vergeben' ? t('fehler.api.email_vergeben') : undefined)}
          />
          <TextInput label={t('verwaltung.benutzer.vorname')} value={w.vorname} onChange={(e) => setzen({ vorname: e.currentTarget.value })} error={fehlerAm('vorname')} required />
          <TextInput label={t('verwaltung.benutzer.nachname')} value={w.nachname} onChange={(e) => setzen({ nachname: e.currentTarget.value })} error={fehlerAm('nachname')} required />
          {neu && (
            <NativeSelect
              label={t('verwaltung.benutzer.rollenvorlage')}
              value={w.rollenvorlage}
              onChange={(e) => setzen({ rollenvorlage: e.currentTarget.value })}
              data={[{ value: '', label: t('allgemein.bitteWaehlen') }, ...(vorlagen.daten ?? []).map((v) => ({ value: v.code, label: v.bezeichnung }))]}
              error={fehlerAm('rollenvorlage')}
              required
            />
          )}
          <TextInput label={t('verwaltung.benutzer.nebenstelle')} value={w.nebenstelle} onChange={(e) => setzen({ nebenstelle: e.currentTarget.value })} error={fehlerAm('nebenstelle')} />
          <NativeSelect
            label={t('verwaltung.benutzer.sprache')}
            value={w.sprache}
            onChange={(e) => setzen({ sprache: e.currentTarget.value })}
            data={Object.entries(SPRACHEN).map(([value, schluessel]) => ({ value, label: t(schluessel) }))}
          />
          <NativeSelect
            label={t('verwaltung.benutzer.team')}
            value={w.team_id}
            onChange={(e) => setzen({ team_id: e.currentTarget.value })}
            data={[
              { value: '', label: t('verwaltung.benutzer.keinTeam') },
              ...(teams.daten ?? []).map((x) => ({ value: String(x.id), label: x.name })),
              // gespeichertes Team, auch wenn die Liste (noch) nicht geladen ist
              ...(w.team_id && !(teams.daten ?? []).some((x) => String(x.id) === w.team_id) ? [{ value: w.team_id, label: w.team_id }] : []),
            ]}
            error={fehlerAm('team_id') ?? (code === 'team_unbekannt' ? t('fehler.api.team_unbekannt') : undefined)}
          />
          {neu && (
            <PasswordInput
              label={t('verwaltung.benutzer.passwortStart')}
              description={t('verwaltung.benutzer.passwortStartHinweis')}
              value={w.passwort}
              onChange={(e) => setzen({ passwort: e.currentTarget.value })}
              error={fehlerAm('passwort')}
              autoComplete="new-password"
            />
          )}
        </SimpleGrid>
        <Checkbox label={t('verwaltung.benutzer.istVerkaeufer')} checked={w.ist_verkaeufer} onChange={(e) => setzen({ ist_verkaeufer: e.currentTarget.checked })} />
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet}>
            {neu ? t('verwaltung.benutzer.anlegen') : t('allgemein.speichern')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

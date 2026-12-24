// [B-01] [B-02] Bestellung anlegen und bearbeiten (§13.13): Kunde (Suche), Lieferant (GET /lieferanten), Projekt optional
// (Nachbestellung ohne Projekt), Hinweis „Kunde nicht beteiligt → beteiligen als …“, Verkäufer (vorgeschlagen), Datum,
// Liefertermin, Konditionen, VK, EK (nur mit preise.ek_sehen), Notiz. Kein Feld für die Nummer (vergibt der Server).
// Bearbeiten: nur geänderte Felder; Kunde und Lieferant fest nach der ersten Lieferung; nach Storno nur noch die Notiz.
// [R-03] Eigene Felder der Bestellung (Komponente Zusatzfelder), auch nach Storno änderbar.
import { Alert, Button, Group, SimpleGrid, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { bestellungAendern, bestellungAnlegen } from '../../api/bestellungen';
import { benutzerAuswahlLaden } from '../../api/prio2';
import { projektLaden } from '../../api/projekte';
import type { ProjektAusgabe } from '../../api/typen';
import type { Bestellung, BestellungAenderung, BestellungNeu, FirmaRef, ProjektKurz, VerkaeuferRef } from '../../api/typenBestellung';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { ZusatzfelderEingabe } from '../../komponenten/Zusatzfelder';
import { FirmaWahl } from '../../sprachnotiz/FirmaWahl';
import { useZusatzfelderFormular } from '../../werkzeuge/zusatzfelder';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { lokalesDatum } from '../../werkzeuge/datum';
import { fehlerCode, feldFehler } from '../../werkzeuge/fehler';
import { BESTELLDATUM_MAX, BESTELLDATUM_MIN, datumImBereich, geschaeftsjahrAusText, geschaeftsjahrGrenzen, geschaeftsjahrKurz } from '../../werkzeuge/geschaeftsjahr';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { zahlFuerEingabe, zahlLesen } from '../projekt/werkzeug';
import { LieferantWahl, ProjektWahl, projektTitel, type WahlEintrag } from './Wahl';

/** Vorbelegung beim Anlegen, z. B. aus dem Projekt-Detail. */
export interface BestellVorlage {
  kunde?: FirmaRef | null;
  projekt?: ProjektKurz | null;
  verkaeufer?: VerkaeuferRef | null;
}

interface Werte {
  kunde: FirmaRef | null;
  lieferant: WahlEintrag | null;
  projekt: WahlEintrag | null;
  verkaeufer_id: string;
  bestelldatum: string;
  liefertermin: string;
  konditionen: string;
  vk: string;
  ek: string;
  notiz: string;
  beteiligen_rolle: string;
}

function werteAus(b: Bestellung | null, vorlage: BestellVorlage | undefined): Werte {
  if (b) {
    return {
      kunde: b.kunde,
      lieferant: { id: b.lieferant.id, titel: b.lieferant.name },
      projekt: b.projekt ? { id: b.projekt.id, titel: projektTitel(b.projekt) } : null,
      verkaeufer_id: b.verkaeufer ? String(b.verkaeufer.id) : '',
      bestelldatum: b.bestelldatum,
      liefertermin: b.liefertermin ?? '',
      konditionen: b.konditionen ?? '',
      vk: zahlFuerEingabe(b.vk_netto),
      ek: zahlFuerEingabe(b.ek_netto),
      notiz: b.notiz ?? '',
      beteiligen_rolle: '',
    };
  }
  return {
    kunde: vorlage?.kunde ?? null,
    lieferant: null,
    projekt: vorlage?.projekt ? { id: vorlage.projekt.id, titel: projektTitel(vorlage.projekt) } : null,
    verkaeufer_id: vorlage?.verkaeufer ? String(vorlage.verkaeufer.id) : '',
    bestelldatum: lokalesDatum(),
    liefertermin: '',
    konditionen: '',
    vk: '',
    ek: '',
    notiz: '',
    beteiligen_rolle: '',
  };
}

interface Daten {
  kunde_firma_id: number | null;
  lieferant_firma_id: number | null;
  projekt_id: number | null;
  verkaeufer_id: number | null;
  bestelldatum: string;
  liefertermin: string | null;
  konditionen: string | null;
  vk_netto: number | null;
  ek_netto: number | null;
  notiz: string | null;
}

function datenAus(w: Werte): Daten {
  return {
    kunde_firma_id: w.kunde?.id ?? null,
    lieferant_firma_id: w.lieferant?.id ?? null,
    projekt_id: w.projekt?.id ?? null,
    verkaeufer_id: w.verkaeufer_id ? Number(w.verkaeufer_id) : null,
    bestelldatum: w.bestelldatum,
    liefertermin: w.liefertermin || null,
    konditionen: w.konditionen.trim() || null,
    vk_netto: zahlLesen(w.vk) ?? null,
    ek_netto: zahlLesen(w.ek) ?? null,
    notiz: w.notiz.trim() || null,
  };
}

interface BestellungFormularProps {
  bestellung?: Bestellung | null;
  vorlage?: BestellVorlage;
  fertig: (b: Bestellung) => void;
  abbrechen: () => void;
}

export function BestellungFormular({ bestellung = null, vorlage, fertig, abbrechen }: BestellungFormularProps) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const auswahl = useAuswahl();
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const darfBeteiligen = hatEinesDerRechte(['projekt.bearbeiten']);
  const [start] = useState<Werte>(() => werteAus(bestellung, vorlage));
  const [werte, setWerte] = useState<Werte>(start);
  const [pruef, setPruef] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const zusatz = useZusatzfelderFormular('bestellung', bestellung?.zusatzfelder);
  const personen = useAnfrage('benutzer-auswahl', (signal) => benutzerAuswahlLaden(false, signal));
  const projektId = werte.projekt?.id ?? null;
  const projekt = useAnfrage(projektId ? `projekt|${projektId}` : null, (signal) => projektLaden(projektId ?? 0, signal));
  const p: ProjektAusgabe | null = projekt.daten && projekt.daten.id === projektId ? projekt.daten : null;

  const storniert = bestellung?.status === 'storniert';
  const firmenFest = storniert || (bestellung?.anzahl_lieferungen ?? 0) > 0;
  const gesperrt = storniert;
  const gjGrenzen = bestellung ? geschaeftsjahrGrenzen(bestellung.geschaeftsjahr) : null;
  const kundeBeteiligt = !p || !werte.kunde || p.beteiligte.some((b) => b.firma.id === werte.kunde?.id);
  const serverNichtBeteiligt = fehlerCode(fehler) === 'kunde_nicht_beteiligt';
  const beteiligungFehlt = Boolean(p && werte.kunde && (!kundeBeteiligt || serverNichtBeteiligt));
  const server = feldFehler(fehler);
  const feld = (name: string) => (pruef[name] ? t(pruef[name] ?? '') : server[name]);
  const setzen = (a: Partial<Werte>) => {
    setWerte((alt) => ({ ...alt, ...a }));
    setPruef((alt) => Object.fromEntries(Object.entries(alt).filter(([k]) => !(k in a))));
  };

  /** [B-01] Vorschläge aus dem Projekt: Kunde = Auftraggeber, Verkäufer = Verantwortlicher (nur wenn noch leer). */
  function projektWaehlen(neu: WahlEintrag | null) {
    setzen({ projekt: neu, beteiligen_rolle: '' });
    if (!neu) return;
    void projektLaden(neu.id).then(
      (x) => {
        setWerte((alt) => {
          if (alt.projekt?.id !== x.id) return alt;
          const auftraggeber = x.beteiligte.find((b) => b.rolle.code === 'auftraggeber')?.firma ?? null;
          return {
            ...alt,
            kunde: alt.kunde ?? (bestellung ? alt.kunde : auftraggeber),
            verkaeufer_id: alt.verkaeufer_id || (x.verantwortlich ? String(x.verantwortlich.id) : ''),
          };
        });
      },
      () => undefined,
    );
  }

  const personOptionen = new Map<string, string>();
  for (const b of personen.daten ?? []) personOptionen.set(String(b.id), `${b.name} (${b.kuerzel})`);
  if (bestellung?.verkaeufer) personOptionen.set(String(bestellung.verkaeufer.id), `${bestellung.verkaeufer.name} (${bestellung.verkaeufer.kuerzel})`);
  if (p?.verantwortlich) personOptionen.set(String(p.verantwortlich.id), `${p.verantwortlich.name} (${p.verantwortlich.kuerzel})`);

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu: Record<string, string> = {};
    if (!werte.kunde) neu.kunde_firma_id = 'bestellungen.pflicht.kunde';
    if (!werte.lieferant) neu.lieferant_firma_id = 'bestellungen.pflicht.lieferant';
    if (werte.kunde && werte.lieferant && werte.kunde.id === werte.lieferant.id) neu.lieferant_firma_id = 'bestellungen.pflicht.gleicheFirma';
    const vk = zahlLesen(werte.vk);
    if (vk === null) neu.vk_netto = 'bestellungen.pflicht.vk';
    else if (vk === undefined || vk < 0) neu.vk_netto = 'bestellungen.pflicht.betrag';
    const ek = zahlLesen(werte.ek);
    if (ekSehen && (ek === undefined || (ek !== null && ek < 0))) neu.ek_netto = 'bestellungen.pflicht.betrag';
    if (!werte.bestelldatum) neu.bestelldatum = 'bestellungen.pflicht.datum';
    else if (!datumImBereich(werte.bestelldatum, BESTELLDATUM_MIN, BESTELLDATUM_MAX)) neu.bestelldatum = 'fehler.grenzen.bestelldatum';
    if (gjGrenzen && werte.bestelldatum && (werte.bestelldatum < gjGrenzen.von || werte.bestelldatum > gjGrenzen.bis)) {
      neu.bestelldatum = 'bestellungen.pflicht.geschaeftsjahr';
    }
    if (beteiligungFehlt && darfBeteiligen && !werte.beteiligen_rolle) neu.beteiligen = 'bestellungen.pflicht.rolle';
    setPruef(neu);
    const zusatzNeu = bestellung ? null : zusatz.fuerNeu();
    const zusatzAenderung = bestellung ? zusatz.fuerAenderung(bestellung.zusatzfelder) : null;
    if (Object.keys(neu).length > 0 || (!bestellung && zusatzNeu === null) || (zusatzAenderung && !zusatzAenderung.ok)) return;
    const daten = datenAus(werte);
    const beteiligen = beteiligungFehlt && werte.beteiligen_rolle ? { rolle: werte.beteiligen_rolle } : null;
    setSendet(true);
    setFehler(null);
    try {
      if (bestellung) {
        const alt = datenAus(start);
        const aenderung: Record<string, unknown> = {};
        for (const [k, v] of Object.entries(daten)) {
          if (k === 'ek_netto' && !ekSehen) continue;
          if (alt[k as keyof Daten] !== v) aenderung[k] = v;
        }
        if (beteiligen) aenderung.kunde_beteiligen = beteiligen;
        if (zusatzAenderung?.diff) aenderung.zusatzfelder = zusatzAenderung.diff;
        fertig(Object.keys(aenderung).length > 0 ? await bestellungAendern(bestellung.id, aenderung as BestellungAenderung) : bestellung);
      } else {
        const body: BestellungNeu = {
          kunde_firma_id: daten.kunde_firma_id ?? 0,
          lieferant_firma_id: daten.lieferant_firma_id ?? 0,
          projekt_id: daten.projekt_id,
          verkaeufer_id: daten.verkaeufer_id,
          bestelldatum: daten.bestelldatum,
          liefertermin: daten.liefertermin,
          konditionen: daten.konditionen,
          vk_netto: daten.vk_netto ?? 0,
          notiz: daten.notiz,
        };
        // [R-02] ohne preise.ek_sehen kein Feld ek_netto (sonst 403 ek_recht_noetig)
        if (ekSehen) body.ek_netto = daten.ek_netto;
        if (beteiligen) body.kunde_beteiligen = beteiligen;
        if (zusatzNeu && Object.keys(zusatzNeu).length > 0) body.zusatzfelder = zusatzNeu;
        fertig(await bestellungAnlegen(body));
      }
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <form onSubmit={(e) => void absenden(e)} noValidate data-testid="bestellung-formular">
      <Stack gap="sm">
        {storniert && (
          <Alert color="gray" variant="light" role="note">
            {t('bestellungen.formular.nurNotiz')}
          </Alert>
        )}
        {!storniert && firmenFest && (
          <Text size="sm" c="dimmed">
            {t('bestellungen.formular.firmenFest')}
          </Text>
        )}
        <FirmaWahl
          wert={werte.kunde}
          aendern={(kunde) => setzen({ kunde, beteiligen_rolle: '' })}
          label={t('bestellungen.felder.kunde')}
          gesperrt={firmenFest}
        />
        {feld('kunde_firma_id') && (
          <Text size="sm" c="red" role="alert">
            {feld('kunde_firma_id')}
          </Text>
        )}
        <LieferantWahl
          wert={werte.lieferant}
          aendern={(lieferant) => setzen({ lieferant })}
          label={t('bestellungen.felder.lieferant')}
          gesperrt={firmenFest}
          beschreibung={t('bestellungen.formular.lieferantHinweis')}
          error={feld('lieferant_firma_id')}
        />
        <ProjektWahl
          wert={werte.projekt}
          aendern={projektWaehlen}
          label={t('bestellungen.felder.projekt')}
          gesperrt={gesperrt}
          beschreibung={t('bestellungen.formular.projektOptional')}
          error={feld('projekt_id')}
        />
        {beteiligungFehlt && (
          <Alert color="yellow" variant="light" data-testid="kunde-nicht-beteiligt">
            <Stack gap="xs">
              <Text size="sm">{t('bestellungen.formular.nichtBeteiligt', { kunde: werte.kunde?.name ?? '' })}</Text>
              {darfBeteiligen ? (
                <ListenSelect
                  laedt={auswahl.erstLaden}
                  label={t('bestellungen.formular.beteiligenAls')}
                  value={werte.beteiligen_rolle}
                  onChange={(e) => setzen({ beteiligen_rolle: e.currentTarget.value })}
                  data={[{ value: '', label: t('allgemein.bitteWaehlen') }, ...auswahl.optionen('projektrolle')]}
                  error={feld('beteiligen')}
                />
              ) : (
                <Text size="sm">{t('bestellungen.formular.beteiligenOhneRecht')}</Text>
              )}
            </Stack>
          </Alert>
        )}
        <ListenSelect
          laedt={personen.laden && personen.daten === null && werte.verkaeufer_id !== '' && !personOptionen.has(werte.verkaeufer_id)}
          label={t('bestellungen.felder.verkaeufer')}
          description={t('bestellungen.formular.verkaeuferHinweis')}
          value={werte.verkaeufer_id}
          onChange={(e) => setzen({ verkaeufer_id: e.currentTarget.value })}
          data={[...(bestellung ? [] : [{ value: '', label: t('bestellungen.formular.verkaeuferAutomatisch') }]), ...[...personOptionen].map(([value, label]) => ({ value, label }))]}
          error={feld('verkaeufer_id')}
          disabled={gesperrt}
        />
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput
            type="date"
            label={t('bestellungen.felder.bestelldatum')}
            description={
              bestellung ? t('bestellungen.formular.datumImGj', { gj: geschaeftsjahrKurz(bestellung.geschaeftsjahr) }) : t('bestellungen.formular.datumBestimmtGj', { gj: geschaeftsjahrKurz(geschaeftsjahrAusText(werte.bestelldatum) ?? 0) })
            }
            value={werte.bestelldatum}
            min={gjGrenzen?.von ?? BESTELLDATUM_MIN}
            max={gjGrenzen?.bis ?? BESTELLDATUM_MAX}
            onChange={(e) => setzen({ bestelldatum: e.currentTarget.value })}
            error={feld('bestelldatum')}
            withAsterisk
            disabled={gesperrt}
          />
          <TextInput
            type="date"
            label={t('bestellungen.felder.liefertermin')}
            value={werte.liefertermin}
            onChange={(e) => setzen({ liefertermin: e.currentTarget.value })}
            error={feld('liefertermin')}
            disabled={gesperrt}
          />
        </SimpleGrid>
        <TextInput
          label={t('bestellungen.felder.konditionen')}
          value={werte.konditionen}
          onChange={(e) => setzen({ konditionen: e.currentTarget.value })}
          error={feld('konditionen')}
          disabled={gesperrt}
        />
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput
            label={t('bestellungen.felder.vk')}
            inputMode="decimal"
            value={werte.vk}
            onChange={(e) => setzen({ vk: e.currentTarget.value })}
            error={feld('vk_netto')}
            withAsterisk
            disabled={gesperrt}
          />
          {ekSehen && (
            <TextInput
              label={t('bestellungen.felder.ek')}
              description={t('bestellungen.formular.ekOptional')}
              inputMode="decimal"
              value={werte.ek}
              onChange={(e) => setzen({ ek: e.currentTarget.value })}
              error={feld('ek_netto')}
              disabled={gesperrt}
            />
          )}
        </SimpleGrid>
        <Textarea label={t('bestellungen.felder.notiz')} autosize minRows={2} value={werte.notiz} onChange={(e) => setzen({ notiz: e.currentTarget.value })} />
        <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} />
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet}>
            {bestellung ? t('bestellungen.formular.speichern') : t('bestellungen.anlegen')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

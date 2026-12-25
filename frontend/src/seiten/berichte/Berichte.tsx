// [W-05] [R-02] [T-01] Monatsberichte (/berichte, Vertrag W8, §15.8, §15.10): Liste, neueste zuerst, und „Bericht erstellen“.
// Nur mit bericht.empfangen, auswertung.alle und firma.lesen_alle; sonst ein Hinweis statt der Liste.
import { Anchor, Button, Checkbox, Group, Loader, Modal, NativeSelect, Stack, Text } from '@mantine/core';
import { IconFilePlus } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { berichteLaden, monatsberichtErstellen, type BerichtKurz } from '../../api/auswertungen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../../komponenten/Seitenblaettern';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { useTestmodus } from '../../komponenten/Testmodus';
import { lokalesDatum, zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { fehlerCode } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { AuswertungFehler, AuswertungTabelle, monatText, useHandy, type Spalte } from '../auswertung/teile';
import { KiStatus, OhneVolleSicht, TestmodusText, useFehlendesBerichtRecht, VersandZaehler } from './teile';

const PRO_SEITE = 24;
const MONATE_ZURUECK = 24;

/** Abgeschlossene Monate (JJJJ-MM), Vormonat zuerst. */
export function abgeschlosseneMonate(heute: Date, anzahl = MONATE_ZURUECK): string[] {
  const ersterDesMonats = new Date(heute.getFullYear(), heute.getMonth(), 1);
  return Array.from({ length: anzahl }, (_, i) => lokalesDatum(0, -(i + 1), ersterDesMonats).slice(0, 7));
}

function ErstellenDialog({ schliessen }: { schliessen: () => void }) {
  const { t, i18n } = useTranslation();
  const handy = useHandy();
  const navigate = useNavigate();
  const testmodus = useTestmodus();
  const [monate] = useState(() => abgeschlosseneMonate(new Date()));
  const [monat, setMonat] = useState(monate[0] ?? '');
  // Versand ist eine bewusste Wahl: Es gehen echte E-Mails hinaus.
  const [versenden, setVersenden] = useState(false);
  const [laeuft, setLaeuft] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const vorhanden = fehlerCode(fehler) === 'bericht_vorhanden';

  async function erstellen(neuBerechnen: boolean) {
    setLaeuft(true);
    setFehler(null);
    try {
      const b = await monatsberichtErstellen({ monat, neu_berechnen: neuBerechnen, versenden });
      void navigate(`/berichte/${b.id}`);
    } catch (err) {
      setFehler(err);
      setLaeuft(false);
    }
  }

  return (
    <Modal opened onClose={schliessen} title={t('berichte.erstellen.titel')} centered fullScreen={handy}>
      <Stack gap="sm" data-testid="bericht-erstellen">
        <NativeSelect
          label={t('berichte.erstellen.monat')}
          value={monat}
          onChange={(e) => {
            setMonat(e.currentTarget.value);
            setFehler(null);
          }}
          data={monate.map((m) => ({ value: m, label: monatText(m, i18n.language) }))}
        />
        <Checkbox label={t('berichte.erstellen.versenden')} checked={versenden} onChange={(e) => setVersenden(e.currentTarget.checked)} />
        {versenden && testmodus('mailversand') && <TestmodusText testId="mail-testmodus">{t('berichte.versenden.testmodus')}</TestmodusText>}
        <Fehlerhinweis fehler={fehler} />
        {vorhanden && (
          <Text size="sm" c="dimmed">
            {t('berichte.erstellen.neuBerechnenHinweis')}
          </Text>
        )}
        <Group justify="flex-end">
          <Button variant="default" onClick={schliessen}>
            {t('allgemein.abbrechen')}
          </Button>
          {vorhanden ? (
            <Button color="orange" loading={laeuft} onClick={() => void erstellen(true)}>
              {versenden ? t('berichte.erstellen.neuBerechnenMitVersand') : t('berichte.erstellen.neuBerechnen')}
            </Button>
          ) : (
            <Button loading={laeuft} onClick={() => void erstellen(false)}>
              {versenden ? t('berichte.erstellen.mitVersand') : t('berichte.erstellen.nur')}
            </Button>
          )}
        </Group>
      </Stack>
    </Modal>
  );
}

function BerichteListe() {
  const { t, i18n } = useTranslation();
  const [seite, setSeite] = useState(1);
  const anfrage = useAnfrage(`berichte|${seite}`, (signal) => berichteLaden({ seite, pro_seite: PRO_SEITE }, signal));
  const d = anfrage.fehler ? null : anfrage.daten;
  const spalten: Spalte<BerichtKurz>[] = [
    {
      schluessel: 'monat',
      titel: t('berichte.spalten.monat'),
      wert: (b) => (
        <Anchor component={Link} to={`/berichte/${b.id}`} size="sm" fw={600}>
          {monatText(b.monat, i18n.language)}
        </Anchor>
      ),
    },
    { schluessel: 'erstellt', titel: t('berichte.spalten.erstellt'), wert: (b) => zeitpunktAnzeigen(b.erstellt_am, i18n.language) },
    { schluessel: 'von', titel: t('berichte.spalten.von'), wert: (b) => b.erstellt_von?.name ?? t('berichte.automatisch') },
    { schluessel: 'versendet', titel: t('berichte.spalten.versendet'), wert: (b) => zeitpunktAnzeigen(b.versendet_am, i18n.language) || t('berichte.nichtVersendet') },
    { schluessel: 'empfaenger', titel: t('berichte.spalten.empfaenger'), wert: (b) => <VersandZaehler b={b} /> },
    { schluessel: 'ki', titel: t('berichte.spalten.ki'), wert: (b) => <KiStatus b={b} /> },
  ];
  return (
    <>
      <AuswertungFehler fehler={anfrage.fehler} />
      {anfrage.laden && !d && <Loader size="sm" aria-label={t('allgemein.laden')} />}
      {d && d.eintraege.length === 0 && <Text c="dimmed">{t('berichte.leer')}</Text>}
      {d && d.eintraege.length > 0 && <AuswertungTabelle spalten={spalten} zeilen={d.eintraege} schluessel={(b) => String(b.id)} zeilenTestId="bericht-zeile" minBreite={820} />}
      {d && d.gesamt > d.pro_seite && <Seitenblaettern gesamt={d.gesamt} seite={seite} proSeite={d.pro_seite} aendern={setSeite} />}
    </>
  );
}

export function Berichte() {
  const { t } = useTranslation();
  const fehlend = useFehlendesBerichtRecht();
  const [erstellen, setErstellen] = useState(false);
  return (
    <Stack gap="md" data-ansicht="berichte">
      <Seitenkopf
        titel={t('ansichten.berichte.titel')}
        aktionen={
          !fehlend && (
            <Button leftSection={<IconFilePlus size={16} />} onClick={() => setErstellen(true)}>
              {t('berichte.erstellen.knopf')}
            </Button>
          )
        }
      />
      {fehlend ? (
        <OhneVolleSicht recht={fehlend} />
      ) : (
        <>
          <Text size="sm" c="dimmed">
            {t('berichte.erklaerung')}
          </Text>
          <BerichteListe />
        </>
      )}
      {erstellen && <ErstellenDialog schliessen={() => setErstellen(false)} />}
    </Stack>
  );
}

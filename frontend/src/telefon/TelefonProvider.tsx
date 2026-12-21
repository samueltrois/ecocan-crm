// [K-17] Telefonie im ganzen Layout:
// - Wählen: POST /telefon/waehlen; Adapter `tel_link` -> tel: öffnen, sonst wählt die Anlage. Danach Dialog
//   „Telefonnotiz“ zum Anruf (POST /anrufe/{id}/notiz, Verlauf Art telefon mit anruf_id).
// - Anrufer erkennen: neue eingehende Anrufe (GET /anrufe?seit=…) werden angezeigt, mit erkannter Firma/Person.
// Fehler beim Abfragen bleiben still (Zusatzfunktion).
import { Alert, Anchor, Button, Group, Modal, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { useInterval, useMediaQuery } from '@mantine/hooks';
import { IconPhoneIncoming, IconPhoneOutgoing } from '@tabler/icons-react';
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { anrufeLaden, anrufLaden, anrufNotiz, telefonWaehlen } from '../api/prio2';
import type { AnrufAusgabe } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { TestmodusHinweis } from '../komponenten/Testmodus';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { FirmaWahl, type FirmaKurz } from '../sprachnotiz/FirmaWahl';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode } from '../werkzeuge/fehler';
import { TelefonKontext, type TelefonWert, type WaehlenBezug } from './kontext';
import { telLink } from './telLink';

/** Abfragetakt für neue Anrufe */
export const ANRUF_TAKT_MS = 15_000;

interface DialogZustand {
  art: 'gewaehlt' | 'eingehend' | 'notiz';
  nummer: string;
  anruf: AnrufAusgabe | null;
  anrufId: number | null;
  bezug: WaehlenBezug | null;
  adapter: string | null;
  fehler: unknown;
}

function anrufName(a: AnrufAusgabe | null, bezug: WaehlenBezug | null): string | null {
  if (a?.erkannt_person && a.erkannt_firma) return `${a.erkannt_person.name} · ${a.erkannt_firma.name}`;
  return a?.erkannt_person?.name ?? a?.erkannt_firma?.name ?? bezug?.name ?? null;
}

function AnrufDialog({ zustand, schliessen }: { zustand: DialogZustand | null; schliessen: () => void }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [text, setText] = useState('');
  const [betreff, setBetreff] = useState('');
  const [firma, setFirma] = useState<FirmaKurz | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const [gespeichert, setGespeichert] = useState<number | null>(null);

  const anruf = zustand?.anruf ?? null;
  const anrufId = zustand?.anrufId ?? anruf?.id ?? null;
  const bekannteFirma: FirmaKurz | null =
    anruf?.erkannt_firma ?? (zustand?.bezug?.firma_id ? { id: zustand.bezug.firma_id, name: zustand.bezug.name ?? '' } : null);
  const firmaFehlt = fehlerCode(fehler) === 'firma_fehlt';
  const zeigeFirmaWahl = !bekannteFirma || firmaFehlt;
  const darfNotiz = hatEinesDerRechte(['firma.bearbeiten']);
  const name = anrufName(anruf, zustand?.bezug ?? null);

  function zu() {
    setText('');
    setBetreff('');
    setFirma(null);
    setFehler(null);
    setGespeichert(null);
    schliessen();
  }

  async function speichern(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (anrufId === null || !text.trim()) return;
    setSendet(true);
    setFehler(null);
    try {
      const v = await anrufNotiz(anrufId, {
        text: text.trim(),
        betreff: betreff.trim() || null,
        firma_id: firma?.id ?? bekannteFirma?.id ?? null,
        person_id: anruf?.erkannt_person?.id ?? zustand?.bezug?.person_id ?? null,
      });
      setGespeichert(v.firma?.id ?? firma?.id ?? bekannteFirma?.id ?? null);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const titel =
    zustand?.art === 'eingehend'
      ? t('telefon.eingehendTitel')
      : zustand?.art === 'gewaehlt'
        ? t('telefon.gewaehltTitel')
        : t('telefon.notizTitel');

  return (
    <Modal opened={zustand !== null} onClose={zu} title={titel} fullScreen={istHandy} size="lg">
      {zustand && (
        <Stack gap="sm" data-testid="anruf-dialog" data-art={zustand.art}>
          <Group gap="xs" wrap="wrap">
            {zustand.art === 'eingehend' ? <IconPhoneIncoming size={20} /> : <IconPhoneOutgoing size={20} />}
            <Text fw={700} size="lg">
              {anruf?.rufnummer ?? zustand.nummer}
            </Text>
            <TestmodusHinweis adapter={zustand.adapter} />
          </Group>
          {name ? (
            <Text data-testid="anrufer">
              {anruf?.erkannt_firma ? (
                <Anchor component={Link} to={`/firmen/${anruf.erkannt_firma.id}`} onClick={zu}>
                  {name}
                </Anchor>
              ) : (
                name
              )}
            </Text>
          ) : (
            zustand.art === 'eingehend' && <Text c="dimmed">{t('telefon.unbekannt')}</Text>
          )}
          {anruf && (
            <Text size="sm" c="dimmed">
              {zeitpunktAnzeigen(anruf.beginn, i18n.language)}
            </Text>
          )}
          <Fehlerhinweis fehler={zustand.fehler} />
          {zustand.fehler !== null && (
            <Button component="a" href={`tel:${zustand.nummer}`} variant="light">
              {t('telefon.mitHandyWaehlen')}
            </Button>
          )}
          {gespeichert !== null ? (
            <Alert color="green" variant="light" role="status">
              {t('telefon.notizGespeichert')}{' '}
              <Anchor component={Link} to={`/firmen/${gespeichert}?abschnitt=verlauf`} onClick={zu}>
                {t('telefon.zumVerlauf')}
              </Anchor>
            </Alert>
          ) : (
            anrufId !== null &&
            darfNotiz && (
              <form onSubmit={(e) => void speichern(e)} noValidate>
                <Stack gap="xs">
                  {zeigeFirmaWahl && (
                    <FirmaWahl wert={firma} aendern={setFirma} label={t('telefon.firma')} beschreibung={t('telefon.firmaHinweis')} />
                  )}
                  <TextInput label={t('verlauf.betreff')} value={betreff} onChange={(e) => setBetreff(e.currentTarget.value)} />
                  <Textarea
                    label={t('telefon.notiz')}
                    autosize
                    minRows={3}
                    value={text}
                    onChange={(e) => setText(e.currentTarget.value)}
                    data-autofocus
                  />
                  <Fehlerhinweis fehler={fehler} />
                  <Group justify="flex-end">
                    <Button variant="default" onClick={zu}>
                      {t('allgemein.schliessen')}
                    </Button>
                    <Button type="submit" loading={sendet} disabled={!text.trim() || (zeigeFirmaWahl && !firma)}>
                      {t('telefon.notizSpeichern')}
                    </Button>
                  </Group>
                </Stack>
              </form>
            )
          )}
        </Stack>
      )}
    </Modal>
  );
}

export function TelefonProvider({ children }: { children: ReactNode }) {
  const [dialog, setDialog] = useState<DialogZustand | null>(null);
  const [seit] = useState(() => new Date().toISOString());
  const letzter = useRef<{ seit: string; gesehen: Set<number> }>({ seit, gesehen: new Set() });
  /** Nach dem ersten Wählen bekannt: wählt das Handy selbst (tel:)? */
  const telDirekt = useRef(false);

  async function neueAnrufeAbfragen() {
    try {
      const antwort = await anrufeLaden({ seit: letzter.current.seit, richtung: 'eingehend', seite: 1, pro_seite: 5 });
      const neu = antwort.eintraege.filter((a) => !letzter.current.gesehen.has(a.id));
      for (const a of antwort.eintraege) {
        letzter.current.gesehen.add(a.id);
        if (a.beginn > letzter.current.seit) letzter.current.seit = a.beginn;
      }
      const juengster = neu[0];
      if (juengster) {
        setDialog((alt) =>
          alt ?? { art: 'eingehend', nummer: juengster.rufnummer, anruf: juengster, anrufId: juengster.id, bezug: null, adapter: null, fehler: null },
        );
      }
    } catch {
      // still: Anruferkennung ist Zusatz
    }
  }

  useInterval(() => void neueAnrufeAbfragen(), ANRUF_TAKT_MS, { autoInvoke: true });
  useEffect(() => {
    void neueAnrufeAbfragen();
    // nur beim Start einmal sofort abfragen
  }, []);

  const wert = useMemo<TelefonWert>(
    () => ({
      telLinkDirekt: () => telDirekt.current,
      async waehlen(nummer, bezug, optionen) {
        try {
          const antwort = await telefonWaehlen({ nummer, firma_id: bezug?.firma_id, person_id: bezug?.person_id });
          telDirekt.current = antwort.status === 'tel_link';
          if (antwort.status === 'tel_link' && antwort.tel_link && !optionen?.telSchonOffen) {
            telLink.oeffnen(antwort.tel_link);
          }
          let anruf: AnrufAusgabe | null = null;
          if (antwort.anruf_id !== null) {
            try {
              anruf = await anrufLaden(antwort.anruf_id);
            } catch {
              anruf = null;
            }
          }
          setDialog({ art: 'gewaehlt', nummer: antwort.nummer, anruf, anrufId: antwort.anruf_id, bezug: bezug ?? null, adapter: antwort.adapter, fehler: null });
        } catch (err) {
          if (fehlerCode(err) === 'telefon_nicht_konfiguriert') {
            // Ohne Anlage: das Handy wählt selbst
            telDirekt.current = true;
            if (!optionen?.telSchonOffen) telLink.oeffnen(`tel:${nummer}`);
            return;
          }
          setDialog({ art: 'gewaehlt', nummer, anruf: null, anrufId: null, bezug: bezug ?? null, adapter: null, fehler: err });
        }
      },
      notizErfassen(anruf) {
        setDialog({ art: 'notiz', nummer: anruf.rufnummer, anruf, anrufId: anruf.id, bezug: null, adapter: null, fehler: null });
      },
    }),
    [],
  );

  return (
    <TelefonKontext.Provider value={wert}>
      {children}
      <AnrufDialog zustand={dialog} schliessen={() => setDialog(null)} />
    </TelefonKontext.Provider>
  );
}

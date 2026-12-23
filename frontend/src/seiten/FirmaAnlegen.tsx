// Firma anlegen bzw. vorschlagen.
// [K-03] Beim Tippen ähnliche Firmen (entprellt, GET /firmen/aehnliche); bei Treffern ausdrückliche
//        Bestätigung, sonst kein Speichern. Die Bestätigung gilt nur für den Namen, für den sie gesetzt wurde.
// [K-02] 409 dublette_* = harte Sperre mit Treffern.
// [K-04] Ohne firma.anlegen: „Firma vorschlagen“ -> POST /firmenvorschlaege, Freigabe durch den Innendienst.
// [K-08] Status und nächster Kontakt sind Pflicht. [K-01] Typen mehrfach.
// [R-03] Eigene Felder der Firma (Komponente Zusatzfelder); beim Vorschlag reisen sie in freigabe.daten mit.
// [K-16] Recherche aus dem Internet: Daten übernimmt ein Mensch ins Formular; die UID-Prüfung geht als
//        uid_pruefung_id mit, solange die UID im Formular noch dieselbe ist.
import { Alert, Button, Checkbox, Group, Loader, Paper, Stack, Text } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { IconAlertTriangle, IconCheck, IconInfoCircle } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { aehnlicheFirmen, firmaAnlegen, firmaVorschlagen } from '../api/crm';
import { uidPruefen } from '../api/prio2';
import type { AehnlicheFirma, RechercheVorschlag, UidPruefung } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { FirmenRecherche, UidErgebnis } from '../komponenten/FirmenRecherche';
import {
  FirmaFormular,
  LEERE_FIRMA,
  pflichtfelderPruefen,
  zuFirmaNeu,
  type FirmaWerte,
} from '../komponenten/FirmaFormular';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { Trefferliste, trefferAusDetails } from '../komponenten/Trefferliste';
import { ZusatzfelderEingabe } from '../komponenten/Zusatzfelder';
import { useZusatzfelderFormular } from '../werkzeuge/zusatzfelder';
import { fehlerCode, fehlerDetails, feldFehler } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';

const MIN_ZEICHEN = 2;

/** UID wie der Server vergleichen (ohne Leerzeichen, groß). */
export function uidNormal(uid: string | null | undefined): string {
  return (uid ?? '').replace(/[\s.-]/g, '').toUpperCase();
}
const HARTE_SPERREN = ['dublette_uid', 'dublette_firmenbuchnummer', 'dublette_gemeinde'];
/** Fehlercodes, die ein bestimmtes Feld betreffen. */
const FELD_JE_CODE: Readonly<Record<string, string>> = {
  uid_ungueltig: 'uid',
  firmenbuchnummer_ungueltig: 'firmenbuchnummer',
  dublette_uid: 'uid',
  dublette_firmenbuchnummer: 'firmenbuchnummer',
  dublette_gemeinde: 'name',
  konzern_unbekannt: 'konzern_id',
};

export function FirmaAnlegen() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { hatEinesDerRechte } = useAuth();
  const darfAnlegen = hatEinesDerRechte(['firma.anlegen']);

  const [werte, setWerte] = useState<FirmaWerte>(LEERE_FIRMA);
  const zusatz = useZusatzfelderFormular('firma');
  const [pflichtFehler, setPflichtFehler] = useState<Record<string, string>>({});
  /** Name, für den die Bestätigung gesetzt wurde (K-03); ändert sich der Name, gilt sie nicht mehr. */
  const [bestaetigtFuer, setBestaetigtFuer] = useState<string | null>(null);
  /** Treffer aus einer 409-Antwort aehnliche_firmen, je Name. */
  const [serverTreffer, setServerTreffer] = useState<{ name: string; treffer: AehnlicheFirma[] } | null>(null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const [vorschlagEingereicht, setVorschlagEingereicht] = useState<string | null>(null);
  /** [K-16] Nachweis der UID-Prüfung (aus Recherche oder „UID prüfen“) */
  const [uidPruefung, setUidPruefung] = useState<UidPruefung | null>(null);
  const [uebernommen, setUebernommen] = useState<string | null>(null);
  const [uidFehler, setUidFehler] = useState<unknown>(null);
  const [uidLaeuft, setUidLaeuft] = useState(false);
  // Die Prüfung gilt nur, solange die UID im Formular dieselbe ist (sonst 422 uid_pruefung_passt_nicht).
  const gueltigePruefung = uidPruefung && uidNormal(uidPruefung.uid) === uidNormal(werte.uid) ? uidPruefung : null;

  const name = werte.name.trim();
  const [nameEntprellt] = useDebouncedValue(name, 400);
  const pruefbar = nameEntprellt.length >= MIN_ZEICHEN;
  const aehnliche = useAnfrage(pruefbar ? `aehnliche|${nameEntprellt}` : null, (signal) =>
    aehnlicheFirmen(nameEntprellt, signal),
  );
  // Prüfung läuft, solange die Eingabe noch nicht entprellt oder die Antwort noch offen ist.
  const pruefungLaeuft = name.length >= MIN_ZEICHEN && (nameEntprellt !== name || aehnliche.laden);
  // Bei einem Fehler der Prüfung keine alten Treffer zeigen; der Server prüft beim Speichern erneut (409).
  const liveTreffer =
    pruefbar && nameEntprellt === name && !aehnliche.fehler ? (aehnliche.daten?.treffer ?? []) : [];
  const treffer = liveTreffer.length > 0 ? liveTreffer : serverTreffer?.name === name ? serverTreffer.treffer : [];
  const bestaetigt = bestaetigtFuer === name && name !== '';
  const brauchtBestaetigung = treffer.length > 0;
  const speichernGesperrt = sendet || pruefungLaeuft || (brauchtBestaetigung && !bestaetigt);

  const code = fehlerCode(fehler);
  const harteSperre = code !== null && HARTE_SPERREN.includes(code);
  const sperrTreffer = harteSperre ? trefferAusDetails(fehlerDetails(fehler)) : [];
  const feldFehlerServer = feldFehler(fehler);
  if (code && FELD_JE_CODE[code]) {
    feldFehlerServer[FELD_JE_CODE[code]] = t('firmaAnlegen.feldPruefen');
  }
  const auswahlFeld = code === 'auswahlwert_unbekannt' ? fehlerDetails(fehler).feld : undefined;
  if (typeof auswahlFeld === 'string') {
    feldFehlerServer[auswahlFeld] = t('fehler.api.auswahlwert_unbekannt');
  }
  const feldfehler: Record<string, string> = { ...feldFehlerServer };
  for (const [feld, schluessel] of Object.entries(pflichtFehler)) {
    feldfehler[feld] = t(schluessel);
  }

  function setzen(aenderung: Partial<FirmaWerte>) {
    setWerte((alt) => ({ ...alt, ...aenderung }));
    setPflichtFehler((alt) => Object.fromEntries(Object.entries(alt).filter(([feld]) => !(feld in aenderung))));
  }

  function rechercheUebernehmen(v: RechercheVorschlag) {
    const d = v.daten;
    setzen({
      name: d.name,
      strasse: d.strasse ?? '',
      plz: d.plz ?? '',
      ort: d.ort ?? '',
      land: d.land ?? 'AT',
      uid: d.uid ?? '',
      firmenbuchnummer: d.firmenbuchnummer ?? '',
      telefon: d.telefon ?? '',
      email: d.email ?? '',
      website: d.website ?? '',
    });
    setUidPruefung(v.uid_pruefung);
    setUebernommen(d.name);
    setFehler(null);
  }

  async function uidPruefenKlick() {
    setUidLaeuft(true);
    setUidFehler(null);
    try {
      setUidPruefung(await uidPruefen(uidNormal(werte.uid)));
    } catch (err) {
      setUidFehler(err);
    } finally {
      setUidLaeuft(false);
    }
  }

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const pflicht = pflichtfelderPruefen(werte);
    setPflichtFehler(pflicht);
    const zusatzfelder = zusatz.fuerNeu();
    if (Object.keys(pflicht).length > 0 || zusatzfelder === null || speichernGesperrt) {
      return;
    }
    setSendet(true);
    setFehler(null);
    const daten = { ...zuFirmaNeu(werte, bestaetigt), zusatzfelder };
    if (gueltigePruefung) {
      daten.uid_pruefung_id = gueltigePruefung.id;
    }
    try {
      if (darfAnlegen) {
        const firma = await firmaAnlegen(daten);
        navigate(`/firmen/${firma.id}`);
      } else {
        await firmaVorschlagen(daten);
        setVorschlagEingereicht(daten.name);
        setWerte(LEERE_FIRMA);
        setBestaetigtFuer(null);
        setServerTreffer(null);
        setUidPruefung(null);
        setUebernommen(null);
        zusatz.zuruecksetzen();
      }
    } catch (err) {
      zusatz.serverFehler(t, err);
      if (fehlerCode(err) === 'aehnliche_firmen') {
        // K-03: Server kennt ähnliche Firmen -> anzeigen und Bestätigung verlangen.
        setServerTreffer({ name: daten.name, treffer: trefferAusDetails(fehlerDetails(err)) });
        setBestaetigtFuer(null);
      }
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const titel = darfAnlegen ? t('firmaAnlegen.aktionAnlegen') : t('firmaAnlegen.aktionVorschlagen');

  return (
    <Stack gap="md" data-ansicht="firmaAnlegen" maw={900}>
      <Seitenkopf titel={titel} />
      {!darfAnlegen && (
        <Alert color="blue" variant="light" icon={<IconInfoCircle size={18} />} role="note" data-testid="vorschlag-hinweis">
          {t('firmaAnlegen.vorschlagHinweis')}
        </Alert>
      )}
      {vorschlagEingereicht && (
        <Alert color="green" variant="light" icon={<IconCheck size={18} />} role="status">
          {t('firmaAnlegen.vorschlagEingereicht', { name: vorschlagEingereicht })}
        </Alert>
      )}
      <FirmenRecherche uebernehmen={rechercheUebernehmen} />
      {uebernommen && (
        <Alert color="blue" variant="light" icon={<IconInfoCircle size={18} />} role="status" data-testid="recherche-uebernommen">
          {t('recherche.uebernommen', { name: uebernommen })}
        </Alert>
      )}
      <form onSubmit={(e) => void absenden(e)} noValidate>
        <Stack gap="md">
          <FirmaFormular werte={werte} setzen={setzen} feldfehler={feldfehler} />
          <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} />

          {werte.uid.trim() !== '' && (
            <Paper withBorder p="sm" radius="md" data-testid="uid-bereich">
              <Stack gap="xs">
                {gueltigePruefung ? (
                  <UidErgebnis pruefung={gueltigePruefung} />
                ) : (
                  <Group gap="xs" wrap="wrap">
                    <Text size="sm">{t('recherche.uidNochNicht')}</Text>
                    <Button size="xs" variant="light" onClick={() => void uidPruefenKlick()} loading={uidLaeuft}>
                      {t('recherche.uidPruefen')}
                    </Button>
                  </Group>
                )}
                <Fehlerhinweis fehler={uidFehler} />
              </Stack>
            </Paper>
          )}

          <Paper withBorder p="sm" radius="md" data-testid="aehnliche-firmen" aria-live="polite">
            {name.length < MIN_ZEICHEN ? (
              <Text size="sm" c="dimmed">
                {t('firmaAnlegen.aehnlicheHinweis')}
              </Text>
            ) : pruefungLaeuft ? (
              <Group gap="xs">
                <Loader size="xs" />
                <Text size="sm">{t('firmaAnlegen.aehnlichePruefung')}</Text>
              </Group>
            ) : aehnliche.fehler && treffer.length === 0 ? (
              <Fehlerhinweis fehler={aehnliche.fehler}>
                <Text size="sm">{t('firmaAnlegen.aehnlicheFehler')}</Text>
              </Fehlerhinweis>
            ) : treffer.length === 0 ? (
              <Text size="sm" c="green.8">
                {t('firmaAnlegen.keineAehnlichen')}
              </Text>
            ) : (
              <Stack gap="xs">
                <Group gap="xs" wrap="nowrap">
                  <IconAlertTriangle size={18} color="var(--mantine-color-orange-7)" />
                  <Text size="sm" fw={600}>
                    {t('firmaAnlegen.aehnlicheGefunden', { count: treffer.length })}
                  </Text>
                </Group>
                <Trefferliste treffer={treffer} testId="aehnliche-treffer" />
                <Checkbox
                  label={t('firmaAnlegen.bestaetigen')}
                  checked={bestaetigt}
                  onChange={(ev) => setBestaetigtFuer(ev.currentTarget.checked ? name : null)}
                />
              </Stack>
            )}
          </Paper>

          {fehler !== null && code !== 'aehnliche_firmen' && (
            <Fehlerhinweis fehler={fehler}>
              {harteSperre && (
                <Stack gap={4} mt="xs">
                  <Text size="sm">{t('firmaAnlegen.sperreHinweis')}</Text>
                  <Trefferliste treffer={sperrTreffer} testId="dubletten-treffer" />
                </Stack>
              )}
            </Fehlerhinweis>
          )}
          {code === 'aehnliche_firmen' && treffer.length > 0 && !bestaetigt && (
            <Alert color="orange" variant="light" role="alert">
              {t('fehler.api.aehnliche_firmen')}
            </Alert>
          )}

          <Group justify="flex-end">
            <Button component={Link} to="/firmen" variant="default">
              {t('allgemein.abbrechen')}
            </Button>
            <Button type="submit" disabled={speichernGesperrt} loading={sendet}>
              {darfAnlegen ? t('firmaAnlegen.speichern') : t('firmaAnlegen.vorschlagSenden')}
            </Button>
          </Group>
          {brauchtBestaetigung && !bestaetigt && (
            <Text size="sm" c="dimmed" ta="right">
              {t('firmaAnlegen.gesperrtBisBestaetigt')}
            </Text>
          )}
        </Stack>
      </form>
    </Stack>
  );
}

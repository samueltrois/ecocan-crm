// [K-20] [K-12] Lead umwandeln (POST /leads/{id}/umwandeln): vorhandene Firma wählen oder neue Firma anlegen.
// Neue Firma: [K-02] Dublette sperrt, [K-03] ähnliche Firmen erst nach ausdrücklicher Bestätigung,
// [K-04] ohne firma.anlegen entsteht ein Vorschlag zur Freigabe (ergebnis freigabe_beantragt).
// [K-12] [K-21] Block P: mit projekt.bearbeiten optional gleich ein Projekt (Feld `projekt`).
import { Alert, Anchor, Button, Checkbox, Group, Paper, SegmentedControl, Stack, Text } from '@mantine/core';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { leadUmwandeln } from '../api/prio2';
import type { AehnlicheFirma, LeadAusgabe, UmwandlungAntwort } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { FirmaFormular, LEERE_FIRMA, pflichtfelderPruefen, zuFirmaNeu, type FirmaWerte } from '../komponenten/FirmaFormular';
import { Trefferliste, trefferAusDetails } from '../komponenten/Trefferliste';
import { FirmaWahl, type FirmaKurz } from '../sprachnotiz/FirmaWahl';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { fehlerCode, fehlerDetails, feldFehler } from '../werkzeuge/fehler';
import { LeadProjekt, leadProjektDaten, leadProjektPruefen } from './projekt/LeadProjekt';
import { LEERES_PROJEKT, type ProjektWerte } from './projekt/ProjektFormular';

const HARTE_SPERREN = ['dublette_uid', 'dublette_firmenbuchnummer', 'dublette_gemeinde'];

export function werteAusLead(l: LeadAusgabe): FirmaWerte {
  return {
    ...LEERE_FIRMA,
    name: l.firmenname ?? '',
    telefon: l.telefon ?? '',
    email: l.email ?? '',
    lead_quelle: l.quelle.code,
  };
}

export function LeadUmwandeln({
  lead,
  vorgewaehlt,
  fertig,
}: {
  lead: LeadAusgabe;
  vorgewaehlt: FirmaKurz | null;
  fertig: (antwort: UmwandlungAntwort) => void;
}) {
  const { t } = useTranslation();
  const { benutzer, hatEinesDerRechte } = useAuth();
  const auswahl = useAuswahl();
  const darfProjekt = hatEinesDerRechte(['projekt.bearbeiten']);
  const [mitProjekt, setMitProjekt] = useState(false);
  const [projekt, setProjekt] = useState<ProjektWerte>(() => ({
    ...LEERES_PROJEKT,
    name: lead.firmenname ?? '',
    verantwortlich_id: benutzer ? String(benutzer.id) : '',
  }));
  const [projektFehler, setProjektFehler] = useState<Record<string, string>>({});
  const darfNeu = hatEinesDerRechte(['firma.anlegen', 'firma.vorschlagen']);
  const darfAnlegen = hatEinesDerRechte(['firma.anlegen']);
  const [art, setArt] = useState<'vorhanden' | 'neu'>(vorgewaehlt || !darfNeu ? 'vorhanden' : lead.firmenname ? 'neu' : 'vorhanden');
  const [firma, setFirma] = useState<FirmaKurz | null>(vorgewaehlt);
  const [werte, setWerte] = useState<FirmaWerte>(() => werteAusLead(lead));
  const [pflichtFehler, setPflichtFehler] = useState<Record<string, string>>({});
  const [notiz, setNotiz] = useState(true);
  const [treffer, setTreffer] = useState<{ name: string; liste: AehnlicheFirma[] } | null>(null);
  const [bestaetigt, setBestaetigt] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);

  const code = fehlerCode(fehler);
  const harteSperre = code !== null && HARTE_SPERREN.includes(code);
  const aktuelleTreffer = treffer && treffer.name === werte.name.trim() ? treffer.liste : [];
  const feldfehler: Record<string, string> = { ...feldFehler(fehler) };
  for (const [feld, schluessel] of Object.entries(pflichtFehler)) feldfehler[feld] = t(schluessel);

  function setzen(aenderung: Partial<FirmaWerte>) {
    setWerte((alt) => ({ ...alt, ...aenderung }));
    if ('name' in aenderung) setBestaetigt(false);
    setPflichtFehler((alt) => Object.fromEntries(Object.entries(alt).filter(([feld]) => !(feld in aenderung))));
  }

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setFehler(null);
    if (art === 'vorhanden' && !firma) return;
    if (art === 'neu') {
      const pflicht = pflichtfelderPruefen(werte);
      setPflichtFehler(pflicht);
      if (Object.keys(pflicht).length > 0) return;
      if (aktuelleTreffer.length > 0 && !bestaetigt) return;
    }
    if (mitProjekt) {
      const pruefung = leadProjektPruefen(projekt, auswahl.listen);
      setProjektFehler(pruefung);
      if (Object.keys(pruefung).length > 0) return;
    }
    setSendet(true);
    try {
      const antwort = await leadUmwandeln(lead.id, {
        firma_id: art === 'vorhanden' ? (firma?.id ?? null) : null,
        firma: art === 'neu' ? zuFirmaNeu(werte, aktuelleTreffer.length > 0 && bestaetigt) : null,
        notiz_uebernehmen: notiz,
        ...(mitProjekt ? { projekt: leadProjektDaten(projekt) } : {}),
      });
      fertig(antwort);
    } catch (err) {
      if (fehlerCode(err) === 'aehnliche_firmen') {
        setTreffer({ name: werte.name.trim(), liste: trefferAusDetails(fehlerDetails(err)) });
        setBestaetigt(false);
      }
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const gesperrt =
    sendet || (art === 'vorhanden' ? !firma : aktuelleTreffer.length > 0 && !bestaetigt);

  return (
    <Paper withBorder p="sm" radius="md" data-testid="lead-umwandeln">
      <form onSubmit={(e) => void absenden(e)} noValidate>
        <Stack gap="sm">
          <Text fw={600}>{t('leads.umwandeln.titel')}</Text>
          {darfNeu && (
            <SegmentedControl
              value={art}
              onChange={(v) => {
                setArt(v === 'neu' ? 'neu' : 'vorhanden');
                setFehler(null);
              }}
              data={[
                { value: 'vorhanden', label: t('leads.umwandeln.vorhanden') },
                { value: 'neu', label: t('leads.umwandeln.neu') },
              ]}
              aria-label={t('leads.umwandeln.art')}
              fullWidth
            />
          )}
          {art === 'vorhanden' ? (
            <FirmaWahl wert={firma} aendern={setFirma} label={t('leads.umwandeln.firma')} />
          ) : (
            <>
              {!darfAnlegen && (
                <Alert color="blue" variant="light" role="note" data-testid="umwandeln-vorschlag-hinweis">
                  {t('leads.umwandeln.vorschlagHinweis')}
                </Alert>
              )}
              <FirmaFormular werte={werte} setzen={setzen} feldfehler={feldfehler} />
              {aktuelleTreffer.length > 0 && (
                <Alert color="orange" variant="light" data-testid="umwandeln-aehnliche">
                  <Stack gap="xs">
                    <Text size="sm">{t('fehler.api.aehnliche_firmen')}</Text>
                    <Trefferliste treffer={aktuelleTreffer} />
                    <Checkbox
                      label={t('firmaAnlegen.bestaetigen')}
                      checked={bestaetigt}
                      onChange={(ev) => setBestaetigt(ev.currentTarget.checked)}
                    />
                  </Stack>
                </Alert>
              )}
            </>
          )}
          <Checkbox label={t('leads.umwandeln.notiz')} checked={notiz} onChange={(ev) => setNotiz(ev.currentTarget.checked)} />
          {darfProjekt && (
            <Checkbox
              label={t('projekte.lead.mitProjekt')}
              checked={mitProjekt}
              onChange={(ev) => setMitProjekt(ev.currentTarget.checked)}
            />
          )}
          {darfProjekt && mitProjekt && (
            <LeadProjekt
              werte={projekt}
              setzen={(a) => {
                setProjekt((alt) => ({ ...alt, ...a }));
                setProjektFehler((alt) => Object.fromEntries(Object.entries(alt).filter(([k]) => !(k in a))));
              }}
              fehler={projektFehler}
              vorschlag={art === 'neu' && !darfAnlegen}
            />
          )}
          {fehler !== null && code !== 'aehnliche_firmen' && (
            <Fehlerhinweis fehler={fehler}>
              {harteSperre && <Trefferliste treffer={trefferAusDetails(fehlerDetails(fehler))} testId="umwandeln-dublette" />}
            </Fehlerhinweis>
          )}
          <Group justify="flex-end">
            <Button type="submit" loading={sendet} disabled={gesperrt}>
              {art === 'neu' && !darfAnlegen ? t('leads.umwandeln.vorschlagen') : t('leads.umwandeln.ausfuehren')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}

export function UmwandlungErgebnis({ antwort }: { antwort: UmwandlungAntwort }) {
  const { t } = useTranslation();
  if (antwort.ergebnis === 'freigabe_beantragt') {
    return (
      <Alert color="blue" variant="light" role="status" data-testid="umwandlung-ergebnis">
        {t('leads.umwandeln.freigabeBeantragt')}{' '}
        <Anchor component={Link} to="/freigaben/meine">
          {t('ansichten.meineVorschlaege.titel')}
        </Anchor>
      </Alert>
    );
  }
  return (
    <Alert color="green" variant="light" role="status" data-testid="umwandlung-ergebnis">
      {t('leads.umwandeln.umgewandelt')}{' '}
      {antwort.firma && (
        <Anchor component={Link} to={`/firmen/${antwort.firma.id}`}>
          {antwort.firma.name}
        </Anchor>
      )}
      {antwort.projekt_id != null && (
        <>
          {' · '}
          <Anchor component={Link} to={`/projekte/${antwort.projekt_id}`}>
            {t('projekte.lead.zumProjekt')}
          </Anchor>
        </>
      )}
    </Alert>
  );
}

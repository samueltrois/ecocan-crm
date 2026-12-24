// [P-03] Projekt anlegen (POST /projekte). Die Nummer P-JJJJ-NNN vergibt das System (Z-01).
// Pflicht: Name, Phase; in offener Phase Verantwortlicher und Wiedervorlage [P-08].
// Optional gleich eine Firma mit Rolle eintragen [P-01].
// [R-03] Eigene Felder des Projekts (Komponente Zusatzfelder).
import { Alert, Button, Group, Paper, SimpleGrid, Stack } from '@mantine/core';
import type { TFunction } from 'i18next';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate } from 'react-router';
import { projektAnlegen } from '../../api/projekte';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { ZusatzfelderEingabe } from '../../komponenten/Zusatzfelder';
import { useZusatzfelderFormular } from '../../werkzeuge/zusatzfelder';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { fehlerDetails, fehlerText, feldFehler } from '../../werkzeuge/fehler';
import { LEERES_PROJEKT, ProjektFormular, projektDaten, projektPruefen, type ProjektWerte } from './ProjektFormular';
import { phaseIstOffen } from './werkzeug';

/** 422 mit details: {feld} (z. B. verantwortlich_fehlt) oder [{feld, …}] (validierung). */
export function serverFeldFehler(fehler: unknown, t: TFunction): Record<string, string> {
  const ergebnis = { ...feldFehler(fehler) };
  const feld = fehlerDetails(fehler).feld;
  if (typeof feld === 'string') {
    ergebnis[feld] = fehlerText(t, fehler);
  }
  return ergebnis;
}

export function ProjektAnlegen() {
  const { t } = useTranslation();
  const { benutzer } = useAuth();
  const auswahl = useAuswahl();
  const navigate = useNavigate();
  // aus dem Firmen-Tab „Projekte“: Firma vorgewählt [P-01] [P-02]
  const vorgewaehlt = (useLocation().state as { firma?: FirmaKurz } | null)?.firma ?? null;
  const [werte, setWerte] = useState<ProjektWerte>(() => ({
    ...LEERES_PROJEKT,
    verantwortlich_id: benutzer ? String(benutzer.id) : '',
  }));
  const [firma, setFirma] = useState<FirmaKurz | null>(vorgewaehlt);
  const [rolle, setRolle] = useState('auftraggeber');
  const [pflicht, setPflicht] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const zusatz = useZusatzfelderFormular('projekt');

  const feldfehler = { ...serverFeldFehler(fehler, t), ...pflicht };

  function setzen(a: Partial<ProjektWerte>) {
    setWerte((alt) => ({ ...alt, ...a }));
    setPflicht((alt) => Object.fromEntries(Object.entries(alt).filter(([k]) => !(k in a))));
  }

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu = projektPruefen(werte, phaseIstOffen(auswahl.listen, werte.phase));
    setPflicht(neu);
    const zusatzfelder = zusatz.fuerNeu();
    if (Object.keys(neu).length > 0 || zusatzfelder === null) return;
    setSendet(true);
    setFehler(null);
    try {
      const projekt = await projektAnlegen({
        ...projektDaten(werte),
        name: werte.name.trim(),
        phase: werte.phase,
        ...(Object.keys(zusatzfelder).length > 0 ? { zusatzfelder } : {}),
        // firma_rolle ist laut Vertrag ein Code (Standard auftraggeber), daher nur zusammen mit einer Firma senden
        ...(firma ? { firma_id: firma.id, firma_rolle: rolle } : {}),
      });
      navigate(`/projekte/${projekt.id}`, { state: { angelegt: projekt.nummer } });
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Stack gap="md" data-ansicht="projektAnlegen">
      <Seitenkopf titel={t('ansichten.projektAnlegen.titel')} />
      <Alert color="gray" variant="light" role="note">
        {t('projekte.felder.nummerAutomatisch')}
      </Alert>
      <Paper withBorder p="sm" radius="md">
        <form onSubmit={(e) => void absenden(e)} noValidate>
          <Stack gap="md">
            <ProjektFormular
              werte={werte}
              setzen={setzen}
              fehler={feldfehler}
              mitPhase
              zusatz={
                <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
                  <FirmaWahl wert={firma} aendern={setFirma} label={t('projekte.felder.firma')} />
                  {firma && (
                    <ListenSelect
                      laedt={auswahl.erstLaden}
                      label={t('projekte.felder.firmaRolle')}
                      data={auswahl.optionen('projektrolle')}
                      value={rolle}
                      onChange={(e) => setRolle(e.currentTarget.value)}
                    />
                  )}
                </SimpleGrid>
              }
            />
            <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} />
            <Fehlerhinweis fehler={fehler} />
            <Group justify="flex-end">
              <Button component={Link} to="/projekte" variant="default">
                {t('allgemein.abbrechen')}
              </Button>
              <Button type="submit" loading={sendet}>
                {t('projekte.anlegen')}
              </Button>
            </Group>
          </Stack>
        </form>
      </Paper>
    </Stack>
  );
}

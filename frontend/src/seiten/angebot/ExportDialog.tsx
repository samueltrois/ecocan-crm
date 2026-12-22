// [A-01] Lexware-Export aus dem Angebot-Editor (§12.11): Profil wählen, Datei herunterladen.
// Nach dem ersten Export sind die Positionen gesperrt. Ein erneuter Export nur ausdrücklich (erneut=true), weil ein
// zweiter Import in Lexware dort eine Dublette anlegt.
// Fehler: 409 mindestmarge_freigabe_noetig (Gründe nur mit preise.ek_sehen, R-02), 409 bereits_exportiert,
// 422 zeichen_nicht_darstellbar (Liste der Zeichen je Position und Spalte), 422 profil_fehlt, 403 ek_recht_noetig.
import { Alert, Button, Checkbox, Group, List, Modal, NativeSelect, Stack, Text } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconFileExport } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { angebotExportieren, exportprofileLaden } from '../../api/angebote';
import { ApiFehler } from '../../api/client';
import type { Angebot } from '../../api/typenAngebot';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { dateiSpeichern } from '../../werkzeuge/herunterladen';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { grundText } from './Kalkulation';

/** Status, aus denen exportiert werden darf (§12.11). */
export const EXPORT_STATUS = ['entwurf', 'freigegeben', 'versendet', 'angenommen'];

interface ZeichenFehler {
  pos_nr?: number;
  spalte?: string;
  zeichen?: string;
}

/** 422 zeichen_nicht_darstellbar: details ist eine Liste [{pos_nr, spalte, zeichen}]. */
function zeichenFehler(fehler: unknown): ZeichenFehler[] {
  if (!(fehler instanceof ApiFehler) || fehlerCode(fehler) !== 'zeichen_nicht_darstellbar') return [];
  return Array.isArray(fehler.details) ? (fehler.details.filter((d) => d && typeof d === 'object') as ZeichenFehler[]) : [];
}

function personName(wert: unknown): string {
  if (typeof wert === 'string') return wert;
  if (wert && typeof wert === 'object' && 'name' in wert && typeof wert.name === 'string') return wert.name;
  return '';
}

export function ExportDialog({
  angebot,
  ekSehen,
  offen,
  schliessen,
  exportiert,
}: {
  angebot: Angebot;
  ekSehen: boolean;
  offen: boolean;
  schliessen: () => void;
  exportiert: (dateiname: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const profile = useAnfrage('lexware-exportprofile', (signal) => exportprofileLaden(signal));
  const liste = profile.daten ?? [];
  // Vorwahl: Standardprofil, sonst das erste wählbare (nie null senden, wenn die Auswahl etwas anderes zeigt)
  const waehlbar = liste.filter((p) => ekSehen || !p.enthaelt_ek);
  const vorwahl = waehlbar.find((p) => p.ist_standard) ?? waehlbar[0];
  const [gewaehlt, setGewaehlt] = useState<string | null>(null);
  const profilId = gewaehlt ?? (vorwahl ? String(vorwahl.id) : '');
  const profil = liste.find((p) => String(p.id) === profilId) ?? null;
  const [erneut, setErneut] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const bereitsExportiert = angebot.exportiert_am !== null || fehlerCode(fehler) === 'bereits_exportiert';
  const details = fehlerDetails(fehler);
  const exportiertAm = typeof details.exportiert_am === 'string' ? details.exportiert_am : angebot.exportiert_am;
  const exportiertVon = personName(details.exportiert_von);
  const ekGesperrt = profil !== null && profil.enthaelt_ek && !ekSehen;

  async function exportieren() {
    setSendet(true);
    setFehler(null);
    try {
      const datei = await angebotExportieren(angebot.id, { profil_id: profil ? profil.id : null, erneut: bereitsExportiert && erneut });
      const name = datei.dateiname ?? `${angebot.nummer}.${profil?.format ?? 'csv'}`;
      dateiSpeichern(datei.blob, name);
      exportiert(name);
    } catch (err) {
      setFehler(err);
      if (fehlerCode(err) === 'bereits_exportiert') setErneut(false);
    } finally {
      setSendet(false);
    }
  }

  const code = fehlerCode(fehler);
  const zeichen = zeichenFehler(fehler);
  const gruende = ekSehen && code === 'mindestmarge_freigabe_noetig' && Array.isArray(details.gruende) ? details.gruende.map(String) : [];

  return (
    <Modal opened={offen} onClose={schliessen} title={t('angebote.export.titel', { nummer: angebot.nummer })} centered fullScreen={istHandy} size="lg">
      <Stack gap="sm" data-testid="export-dialog">
        <Fehlerhinweis fehler={profile.fehler} />
        {profile.daten && liste.length === 0 && (
          <Alert color="orange" variant="light" role="alert">
            {t('angebote.export.keinProfil')}
          </Alert>
        )}
        {liste.length > 0 && (
          <NativeSelect
            label={t('angebote.export.profil')}
            data={liste.map((p) => ({
              value: String(p.id),
              label: [
                p.name,
                `(${p.format.toUpperCase()})`,
                p.ist_standard ? t('angebote.export.standard') : '',
                p.enthaelt_ek && !ekSehen ? t('angebote.export.nurMitEk') : '',
              ]
                .filter(Boolean)
                .join(' '),
              disabled: p.enthaelt_ek && !ekSehen,
            }))}
            value={profilId}
            onChange={(e) => setGewaehlt(e.currentTarget.value)}
          />
        )}
        {ekGesperrt && (
          <Text size="sm" c="red.7" role="alert">
            {t('fehler.api.ek_recht_noetig')}
          </Text>
        )}
        {!bereitsExportiert ? (
          <Alert color="blue" variant="light" role="note" data-testid="export-sperr-hinweis">
            {t('angebote.export.sperrHinweis')}
          </Alert>
        ) : (
          <Alert color="orange" variant="light" role="alert" data-testid="export-erneut-hinweis">
            <Stack gap={6}>
              <Text size="sm">
                {exportiertVon
                  ? t('angebote.export.bereitsExportiertVon', { zeitpunkt: zeitpunktAnzeigen(exportiertAm, i18n.language), name: exportiertVon })
                  : t('angebote.export.bereitsExportiert', { zeitpunkt: zeitpunktAnzeigen(exportiertAm, i18n.language) })}
              </Text>
              <Text size="sm">{t('angebote.export.dublettenWarnung')}</Text>
              <Checkbox label={t('angebote.export.erneutBestaetigen')} checked={erneut} onChange={(e) => setErneut(e.currentTarget.checked)} />
            </Stack>
          </Alert>
        )}
        {code === 'mindestmarge_freigabe_noetig' && (
          <Alert color="orange" variant="light" role="alert" title={t('fehler.api.mindestmarge_freigabe_noetig')} data-testid="export-mindestmarge">
            <Text size="sm">{t('angebote.export.mindestmargeHinweis')}</Text>
            {gruende.length > 0 && (
              <List size="sm" mt={4}>
                {gruende.map((g) => (
                  <List.Item key={g}>{grundText(t, g)}</List.Item>
                ))}
              </List>
            )}
          </Alert>
        )}
        {code === 'zeichen_nicht_darstellbar' && (
          <Alert color="red" variant="light" role="alert" title={t('fehler.api.zeichen_nicht_darstellbar')} data-testid="export-zeichen">
            <Text size="sm">{t('angebote.export.zeichenHinweis', { zeichensatz: profil?.zeichensatz ?? '' })}</Text>
            {zeichen.length > 0 && (
              <List size="sm" mt={4}>
                {zeichen.map((z, i) => (
                  <List.Item key={i}>
                    {t('angebote.export.zeichenZeile', { pos: z.pos_nr ?? '–', spalte: z.spalte ?? '–', zeichen: z.zeichen ?? '' })}
                  </List.Item>
                ))}
              </List>
            )}
          </Alert>
        )}
        {code !== 'mindestmarge_freigabe_noetig' && code !== 'zeichen_nicht_darstellbar' && code !== 'bereits_exportiert' && <Fehlerhinweis fehler={fehler} />}
        <Group justify="flex-end">
          <Button variant="default" onClick={schliessen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button
            leftSection={<IconFileExport size={16} />}
            onClick={() => void exportieren()}
            loading={sendet}
            disabled={ekGesperrt || (bereitsExportiert && !erneut) || (profile.daten !== null && waehlbar.length === 0)}
          >
            {bereitsExportiert ? t('angebote.export.erneutSenden') : t('angebote.export.senden')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

// [A-06] KI liest ein Lieferanten-PDF aus (§12.8): Hochladen im Angebot-Editor, nur mit angebot.bearbeiten UND
// preise.ek_sehen (das PDF enthält Einkaufspreise, R-02) und solange das Angebot bearbeitbar ist.
// Ergebnis ist eine Freigabe `ki_angebot`: Erst wenn ein Mensch sie in „Freigaben“ prüft und freigibt, stehen die
// Positionen im Angebot. Datenschutz: externer KI-Dienst nur mit KI_DOKUMENTE_EXTERN=true (sonst 503).
// Offene KI-Freigaben des Angebots: GET /freigaben mit bezug_tabelle/bezug_id (Vertrag, Klärung 2).
// 409 pdf_vorhanden: details.freigabe_id führt direkt zur Freigabe (null = schon entschieden, Klärung 7).
import { Alert, Anchor, Button, Card, FileInput, Group, List, Stack, Text, Title } from '@mantine/core';
import { IconFileTypePdf, IconRobot, IconUpload } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { lieferantenPdfHochladen } from '../../api/angebote';
import { freigabenLaden } from '../../api/crm';
import type { FreigabeAusgabe } from '../../api/typen';
import type { Angebot, KiDaten } from '../../api/typenAngebot';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { TestmodusHinweis, useAdapterStatus } from '../../komponenten/Testmodus';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

const MAX_MB = 20;
/** Lokale KI-Adapter (§12.8): für sie gilt die Sperre KI_DOKUMENTE_EXTERN nicht. */
const LOKALE_KI = ['test', 'ollama'];
export const KI_FREIGABEN_PFAD = '/freigaben?typ=ki_angebot';

/** Direkt zu einer KI-Freigabe (Freigaben-Ansicht zeigt dann nur diese). */
export function kiFreigabePfad(id: number): string {
  return `${KI_FREIGABEN_PFAD}&id=${id}`;
}

/** Hinweise der KI (Codes) als Text; unbekannte Hinweise unverändert (z. B. „Seite 3 nicht lesbar“ vom Adapter). */
export function kiHinweisText(t: (s: string) => string, code: string): string {
  const schluessel = `angebote.ki.hinweise.${code}`;
  const text = t(schluessel);
  return text === schluessel ? code : text;
}

export function kiDaten(f: FreigabeAusgabe): KiDaten {
  return f.daten as unknown as KiDaten;
}

export function LieferantenPdf({ angebot: a }: { angebot: Angebot }) {
  const { t } = useTranslation();
  const [datei, setDatei] = useState<File | null>(null);
  const [sendet, setSendet] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [ergebnis, setErgebnis] = useState<FreigabeAusgabe | null>(null);
  const [pruef, setPruef] = useState<string | null>(null);
  const adapter = useAdapterStatus();
  const ki = adapter.daten?.adapter.find((x) => x.dienst === 'ki') ?? null;
  const externGesperrt = ki !== null && ki.dokumente_extern === false && !LOKALE_KI.includes(ki.adapter);
  const offene = useAnfrage(`ki-freigaben|${a.id}|${ergebnis?.id ?? ''}`, (signal) =>
    freigabenLaden({ typ: 'ki_angebot', status: 'offen', bezug_tabelle: 'angebot', bezug_id: a.id }, signal),
  );
  const offenAnzahl = offene.daten?.gesamt ?? 0;
  const ersteOffene = offene.daten?.eintraege[0] ?? null;

  async function hochladen() {
    if (!datei) {
      setPruef(t('angebote.ki.pruef.datei'));
      return;
    }
    if (datei.size > MAX_MB * 1024 * 1024) {
      setPruef(t('angebote.ki.pruef.groesse', { mb: MAX_MB }));
      return;
    }
    setPruef(null);
    setSendet(true);
    setFehler(null);
    setErgebnis(null);
    try {
      setErgebnis(await lieferantenPdfHochladen(a.id, datei));
      setDatei(null);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const code = fehlerCode(fehler);
  const vorhandeneFreigabe = code === 'pdf_vorhanden' ? fehlerDetails(fehler).freigabe_id : undefined;
  const daten = ergebnis ? kiDaten(ergebnis) : null;

  return (
    <Card withBorder padding="sm" radius="md" data-testid="lieferanten-pdf">
      <Stack gap="xs">
        <Group gap="xs" wrap="wrap">
          <IconRobot size={20} />
          <Title order={2} size="h4">
            {t('angebote.ki.titel')}
          </Title>
          {ki && <TestmodusHinweis adapter={ki.adapter} />}
        </Group>
        <Text size="sm">{t('angebote.ki.erklaerung')}</Text>
        <Text size="xs" c="dimmed" data-testid="ki-datenschutz">
          {t('angebote.ki.datenschutz')}
        </Text>
        {externGesperrt && (
          <Alert color="orange" variant="light" role="note" data-testid="ki-extern-gesperrt">
            {t('angebote.ki.externNichtErlaubt')}
          </Alert>
        )}
        {ki && !ki.bereit && !externGesperrt && (
          <Alert color="orange" variant="light" role="note" data-testid="ki-nicht-bereit">
            {t('angebote.ki.nichtBereit')}
          </Alert>
        )}
        {offenAnzahl > 0 && !ergebnis && (
          <Alert color="blue" variant="light" role="status" data-testid="ki-offen">
            {t('angebote.ki.offen', { count: offenAnzahl })}{' '}
            <Anchor component={Link} to={offenAnzahl === 1 && ersteOffene ? kiFreigabePfad(ersteOffene.id) : KI_FREIGABEN_PFAD}>
              {t('angebote.ki.zurFreigabe')}
            </Anchor>
          </Alert>
        )}
        <Group align="flex-end" gap="xs" wrap="wrap">
          <FileInput
            label={t('angebote.ki.datei')}
            placeholder={t('angebote.ki.dateiWaehlen')}
            accept="application/pdf"
            leftSection={<IconFileTypePdf size={16} />}
            value={datei}
            onChange={(f) => {
              setDatei(f);
              setPruef(null);
            }}
            error={pruef}
            clearable
            style={{ flex: 1, minWidth: 200 }}
          />
          <Button leftSection={<IconUpload size={16} />} onClick={() => void hochladen()} loading={sendet}>
            {t('angebote.ki.auslesen')}
          </Button>
        </Group>
        {sendet && (
          <Text size="sm" c="dimmed" role="status">
            {t('angebote.ki.liest')}
          </Text>
        )}
        {code === 'adapter_nicht_konfiguriert' ? (
          <Alert color="orange" variant="light" role="alert" data-testid="ki-gesperrt">
            {t('angebote.ki.adapterGesperrt')}
          </Alert>
        ) : code === 'pdf_vorhanden' ? (
          <Alert color="orange" variant="light" role="alert" data-testid="ki-pdf-vorhanden">
            {t('fehler.api.pdf_vorhanden')}{' '}
            {typeof vorhandeneFreigabe === 'number' ? (
              <Anchor component={Link} to={kiFreigabePfad(vorhandeneFreigabe)}>
                {t('angebote.ki.zurFreigabe')}
              </Anchor>
            ) : (
              t('angebote.ki.pdfSchonEntschieden')
            )}
          </Alert>
        ) : (
          <Fehlerhinweis fehler={fehler} />
        )}
        {ergebnis && daten && (
          <Alert color="green" variant="light" role="status" data-testid="ki-ergebnis">
            <Stack gap={4}>
              <Text size="sm">{t('angebote.ki.erkannt', { count: Array.isArray(daten.positionen) ? daten.positionen.length : 0 })}</Text>
              <Text size="sm" fw={600}>
                {t('angebote.ki.menschGibtFrei')}
              </Text>
              {Array.isArray(daten.hinweise) && daten.hinweise.length > 0 && (
                <List size="sm">
                  {daten.hinweise.map((h) => (
                    <List.Item key={h}>{kiHinweisText(t, h)}</List.Item>
                  ))}
                </List>
              )}
              <Anchor component={Link} to={kiFreigabePfad(ergebnis.id)} size="sm">
                {t('angebote.ki.zurFreigabe')}
              </Anchor>
            </Stack>
          </Alert>
        )}
      </Stack>
    </Card>
  );
}

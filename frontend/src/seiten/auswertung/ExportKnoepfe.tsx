// [W-01] [W-02] [W-03] [W-04] [R-02] Export der angezeigten Auswertung als CSV oder Excel (Vertrag W0, „Export“).
// Gleiche Filter wie die Anzeige; der Server liefert alle Zeilen und lässt EK-Spalten ohne Recht weg.
// Geladen über apiDatei statt über einen Link, damit Fehler (422 zu_viele_zeilen, 403) hier erscheinen.
import { Button, Group, Stack } from '@mantine/core';
import { IconDownload, IconFileSpreadsheet } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { auswertungExportieren, type ExportArt } from '../../api/auswertungen';
import { dateiSpeichern } from '../../werkzeuge/herunterladen';
import { AuswertungFehler } from './teile';

type Format = 'csv' | 'xlsx';

export function ExportKnoepfe({ art, parameter, titel }: { art: ExportArt; parameter: Parameters<typeof auswertungExportieren>[1]; titel: string }) {
  const { t } = useTranslation();
  const [laeuft, setLaeuft] = useState<Format | null>(null);
  const [fehler, setFehler] = useState<{ fuer: string; fehler: unknown } | null>(null);
  // Ein Fehler gilt nur für die Filter, mit denen er entstanden ist.
  const filter = JSON.stringify(parameter);

  async function exportieren(format: Format) {
    setLaeuft(format);
    setFehler(null);
    try {
      const datei = await auswertungExportieren(art, parameter, format);
      dateiSpeichern(datei.blob, datei.dateiname ?? `auswertung-${art}.${format}`);
    } catch (err) {
      setFehler({ fuer: filter, fehler: err });
    } finally {
      setLaeuft(null);
    }
  }

  return (
    <Stack gap={4} data-testid={`export-${art}`}>
      <Group gap="xs">
        <Button
          size="xs"
          variant="default"
          leftSection={<IconDownload size={14} />}
          loading={laeuft === 'csv'}
          disabled={laeuft === 'xlsx'}
          onClick={() => void exportieren('csv')}
          aria-label={t('auswertung.export.csvLabel', { titel })}
        >
          {t('auswertung.export.csv')}
        </Button>
        <Button
          size="xs"
          variant="default"
          leftSection={<IconFileSpreadsheet size={14} />}
          loading={laeuft === 'xlsx'}
          disabled={laeuft === 'csv'}
          onClick={() => void exportieren('xlsx')}
          aria-label={t('auswertung.export.xlsxLabel', { titel })}
        >
          {t('auswertung.export.xlsx')}
        </Button>
      </Group>
      {fehler?.fuer === filter && <AuswertungFehler fehler={fehler.fehler} />}
    </Stack>
  );
}

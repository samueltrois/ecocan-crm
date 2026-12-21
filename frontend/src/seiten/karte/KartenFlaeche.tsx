// [K-18] Kartenfläche mit Leaflet: Fähnchen je Firma (Farbe nach aktiv / Besuch fällig / inaktiv), Tour als Linie.
// Kacheln kommen aus GET /karte/einstellungen (kachel_url), keine fest eingebaute Kachel-Adresse.
import 'leaflet/dist/leaflet.css';
import { Anchor, Button, Stack, Text } from '@mantine/core';
import type { LatLngTuple } from 'leaflet';
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, useMap } from 'react-leaflet';
import { Link } from 'react-router';
import type { Fahne, KartenFirma } from '../../api/typen';
import { datumAnzeigen } from '../../werkzeuge/datum';

export const FAHNEN_FARBE: Readonly<Record<Fahne, string>> = {
  aktiv: '#2f9e44',
  faellig: '#f08c00',
  inaktiv: '#868e96',
};

/** Mitte Österreichs, falls keine Firma Koordinaten hat. */
const STANDARD_MITTE: LatLngTuple = [47.6, 13.8];

function Ausschnitt({ punkte }: { punkte: LatLngTuple[] }) {
  const karte = useMap();
  const schluessel = JSON.stringify(punkte);
  useEffect(() => {
    const liste = JSON.parse(schluessel) as LatLngTuple[];
    if (liste.length === 1) karte.setView(liste[0] as LatLngTuple, 12);
    else if (liste.length > 1) karte.fitBounds(liste, { padding: [24, 24] });
  }, [karte, schluessel]);
  return null;
}

export function KartenFlaeche({
  kachelUrl,
  firmen,
  ausgewaehlt,
  umschalten,
  linie,
}: {
  kachelUrl: string;
  firmen: KartenFirma[];
  ausgewaehlt: readonly number[];
  umschalten: (id: number) => void;
  linie: LatLngTuple[] | null;
}) {
  const { t, i18n } = useTranslation();
  const punkte: LatLngTuple[] = linie && linie.length > 0 ? linie : firmen.map((f) => [f.breite, f.laenge]);
  return (
    <MapContainer center={STANDARD_MITTE} zoom={7} style={{ height: '100%', width: '100%' }} scrollWheelZoom>
      <TileLayer url={kachelUrl} attribution={t('karte.kachelHinweis')} />
      <Ausschnitt punkte={punkte} />
      {firmen.map((f) => {
        const gewaehlt = ausgewaehlt.includes(f.id);
        return (
          <CircleMarker
            key={f.id}
            center={[f.breite, f.laenge]}
            radius={gewaehlt ? 11 : 8}
            pathOptions={{ color: gewaehlt ? '#1c7ed6' : FAHNEN_FARBE[f.fahne], fillColor: FAHNEN_FARBE[f.fahne], fillOpacity: 0.85, weight: gewaehlt ? 4 : 2 }}
          >
            <Popup>
              <Stack gap={4}>
                <Anchor component={Link} to={`/firmen/${f.id}`} fw={600}>
                  {f.name}
                </Anchor>
                <Text size="xs">{[f.strasse, [f.plz, f.ort].filter(Boolean).join(' ')].filter(Boolean).join(', ')}</Text>
                <Text size="xs">{f.status.bezeichnung}</Text>
                {f.letzter_besuch && <Text size="xs">{t('karte.letzterBesuch', { datum: datumAnzeigen(f.letzter_besuch, i18n.language) })}</Text>}
                {f.besuch_faellig_ab && <Text size="xs">{t('karte.faelligAb', { datum: datumAnzeigen(f.besuch_faellig_ab, i18n.language) })}</Text>}
                <Button size="compact-xs" variant="light" onClick={() => umschalten(f.id)}>
                  {gewaehlt ? t('karte.ausTour') : t('karte.zurTour')}
                </Button>
              </Stack>
            </Popup>
          </CircleMarker>
        );
      })}
      {linie && linie.length > 1 && <Polyline positions={linie} pathOptions={{ color: '#1c7ed6', weight: 4 }} />}
    </MapContainer>
  );
}

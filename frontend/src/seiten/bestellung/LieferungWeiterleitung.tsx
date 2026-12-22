// [P-18] Ziel der Garantie-Benachrichtigung (bezug_tabelle lieferung): Lieferung laden und zur Bestellung mit
// hervorgehobener Lieferung weiterleiten. Ist die Lieferung nicht (mehr) sichtbar, zum Projekt aus der
// Benachrichtigung (?projekt=) oder ein Hinweis.
import { Button, Loader, Stack } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link, Navigate, useParams, useSearchParams } from 'react-router';
import { lieferungLaden } from '../../api/bestellungen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

export function LieferungWeiterleitung() {
  const { t } = useTranslation();
  const { id = '' } = useParams();
  const [suchParameter] = useSearchParams();
  const projekt = suchParameter.get('projekt');
  const lieferung = useAnfrage(`lieferung|${id}`, (signal) => lieferungLaden(id, signal));
  const l = lieferung.daten && String(lieferung.daten.id) === id ? lieferung.daten : null;
  if (l) {
    return <Navigate to={`/bestellungen/${l.bestellung.id}?lieferung=${l.id}`} replace />;
  }
  if (lieferung.fehler && projekt && /^\d+$/.test(projekt)) {
    return <Navigate to={`/projekte/${projekt}?abschnitt=bestellungen`} replace />;
  }
  return (
    <Stack gap="md">
      <Seitenkopf titel={t('ansichten.lieferungDetail.titel')} />
      {lieferung.laden && <Loader aria-label={t('allgemein.laden')} />}
      <Fehlerhinweis fehler={lieferung.fehler} />
      {lieferung.fehler !== null && (
        <Button component={Link} to="/bestellungen" variant="light" w="fit-content">
          {t('bestellungen.zurListe')}
        </Button>
      )}
    </Stack>
  );
}

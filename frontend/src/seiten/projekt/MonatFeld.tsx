// [P-05] Monatsauswahl für den geplanten Vergabemonat: zwei Auswahlen (Monat, Jahr) statt <input type="month">,
// weil Firefox und Safari am PC dieses Feld nur als Textfeld zeigen. Wert intern „JJJJ-MM“, unvollständig „JJJJ-“ / „-MM“.
import { Group, Input, NativeSelect } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { datumSprache } from '../../werkzeuge/datum';

const JAHRE_ZURUECK = 2;
const JAHRE_VOR = 6;

export function MonatFeld({
  label,
  wert,
  setzen,
  fehler,
}: {
  label: string;
  wert: string;
  setzen: (wert: string) => void;
  fehler?: string;
}) {
  const { t, i18n } = useTranslation();
  const [jahr = '', monat = ''] = wert.split('-');
  const monatsName = new Intl.DateTimeFormat(datumSprache(i18n.language), { month: 'long' });
  const monate = Array.from({ length: 12 }, (_, i) => ({
    value: String(i + 1).padStart(2, '0'),
    label: monatsName.format(new Date(2000, i, 1)),
  }));
  const dieses = new Date().getFullYear();
  const jahre = Array.from({ length: JAHRE_ZURUECK + JAHRE_VOR + 1 }, (_, i) => String(dieses - JAHRE_ZURUECK + i));
  if (jahr && !jahre.includes(jahr)) jahre.unshift(jahr);

  function aendern(neuJahr: string, neuMonat: string) {
    setzen(neuJahr || neuMonat ? `${neuJahr}-${neuMonat}` : '');
  }

  return (
    <Input.Wrapper label={label} error={fehler}>
      <Group gap="xs" wrap="nowrap" data-testid="monat-feld">
        <NativeSelect
          aria-label={t('projekte.felder.monat', { feld: label })}
          data={[{ value: '', label: t('allgemein.keineAngabe') }, ...monate]}
          value={monat}
          onChange={(e) => aendern(jahr, e.currentTarget.value)}
          error={Boolean(fehler)}
          style={{ flex: 2 }}
        />
        <NativeSelect
          aria-label={t('projekte.felder.jahr', { feld: label })}
          data={[{ value: '', label: '–' }, ...jahre.map((j) => ({ value: j, label: j }))]}
          value={jahr}
          onChange={(e) => aendern(e.currentTarget.value, monat)}
          error={Boolean(fehler)}
          style={{ flex: 1 }}
        />
      </Group>
    </Input.Wrapper>
  );
}

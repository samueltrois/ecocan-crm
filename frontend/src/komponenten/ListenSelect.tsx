// [R-03] [T-04] Auswahlfeld, dessen Optionen vom Server kommen. Solange sie zum ersten Mal unterwegs sind, ist das Feld
// gesperrt und zeigt „Wird geladen …“: Sonst stünde die erste Option („Alle“, „Bitte wählen“) da, obwohl ein anderer
// Wert gespeichert oder eingestellt ist. Fehlt der Wert auch danach (Ladefehler, inaktiver Wert), bleibt er als eigene
// Option stehen, statt als leer zu erscheinen.
import { NativeSelect, type NativeSelectProps } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import type { AuswahlOption } from '../werkzeuge/auswahlKontext';

interface Props extends Omit<NativeSelectProps, 'value' | 'data'> {
  value: string;
  data: AuswahlOption[];
  /** Optionen zum ersten Mal unterwegs (nicht beim Neuladen) */
  laedt: boolean;
  /** Text während des Ladens, wenn die Bedeutung des Werts schon bekannt ist (z. B. „wie Vorlage: direkt“) */
  ladeText?: string;
}

export function ListenSelect({ laedt, ladeText, data, value, disabled, ...rest }: Props) {
  const { t } = useTranslation();
  const vollstaendig = value === '' || data.some((o) => o.value === value) ? data : [...data, { value, label: value }];
  return (
    <NativeSelect
      {...rest}
      value={value}
      data={laedt ? [{ value, label: ladeText ?? t('allgemein.laden') }] : vollstaendig}
      disabled={laedt || disabled}
      aria-busy={laedt || undefined}
    />
  );
}

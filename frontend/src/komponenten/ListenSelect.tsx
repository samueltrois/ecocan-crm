// [R-03] [T-04] Auswahlfeld, dessen Optionen vom Server kommen. Solange sie zum ersten Mal unterwegs sind, ist das Feld
// gesperrt und zeigt „Wird geladen …“: Sonst stünde die erste Option („Alle“, „Bitte wählen“) da, obwohl ein anderer
// Wert gespeichert oder eingestellt ist.
import { NativeSelect, type NativeSelectProps } from '@mantine/core';
import { useTranslation } from 'react-i18next';

interface Props extends Omit<NativeSelectProps, 'value'> {
  value: string;
  /** Optionen zum ersten Mal unterwegs (nicht beim Neuladen) */
  laedt: boolean;
}

export function ListenSelect({ laedt, data, value, disabled, ...rest }: Props) {
  const { t } = useTranslation();
  return (
    <NativeSelect
      {...rest}
      value={value}
      data={laedt ? [{ value, label: t('allgemein.laden') }] : data}
      disabled={laedt || disabled}
      aria-busy={laedt || undefined}
    />
  );
}

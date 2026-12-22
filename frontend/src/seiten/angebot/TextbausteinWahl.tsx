// [A-07] Textbaustein in Einleitung oder Schlusstext einfügen (§12.12): Der Text wird als bearbeitbare Fassung
// je Angebot übernommen, keine Verknüpfung. Platzhalter ersetzt der Server erst beim Versand/auf der Annahmeseite.
import { NativeSelect } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { textvorlagenLaden } from '../../api/prio2';
import type { Textvorlage } from '../../api/typen';
import { useAnfrage } from '../../werkzeuge/useAnfrage';

/** Hängt den Baustein an einen vorhandenen Text an (Leerzeile dazwischen) oder setzt ihn in ein leeres Feld. */
export function bausteinEinfuegen(text: string, baustein: string): string {
  return text.trim() ? `${text.replace(/\s+$/, '')}\n\n${baustein}` : baustein;
}

export function TextbausteinWahl({ feld, einfuegen, disabled }: { feld: string; einfuegen: (inhalt: string) => void; disabled?: boolean }) {
  const { t } = useTranslation();
  const bausteine = useAnfrage('textvorlagen|textbaustein|aktiv', (signal) => textvorlagenLaden('textbaustein', signal, true));
  const liste: Textvorlage[] = (bausteine.daten ?? []).filter((v) => v.aktiv);
  if (liste.length === 0) return null;
  return (
    <NativeSelect
      size="xs"
      aria-label={t('angebote.textbaustein.fuer', { feld })}
      data={[{ value: '', label: t('angebote.textbaustein.einfuegen') }, ...liste.map((v) => ({ value: String(v.id), label: v.name }))]}
      value=""
      disabled={disabled}
      onChange={(e) => {
        const v = liste.find((x) => String(x.id) === e.currentTarget.value);
        if (v) einfuegen(v.inhalt);
      }}
      maw={320}
    />
  );
}

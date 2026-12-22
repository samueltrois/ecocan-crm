// [B-01] [B-02] Kleine Bausteine für Bestellungen: Lieferstatus-Abzeichen, Lieferant (verlinkt nur wenn sichtbar), Marge.
import { Anchor, Badge, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import type { LieferantRef, Lieferstatus } from '../../api/typenBestellung';
import { betragAnzeigen, zahlAnzeigen } from '../projekt/werkzeug';

export const LIEFERSTATUS_SCHLUESSEL: Readonly<Record<Lieferstatus, string>> = {
  offen: 'bestellungen.lieferstatus.offen',
  teilgeliefert: 'bestellungen.lieferstatus.teilgeliefert',
  geliefert: 'bestellungen.lieferstatus.geliefert',
  storniert: 'bestellungen.lieferstatus.storniert',
};

const FARBE: Readonly<Record<Lieferstatus, string>> = {
  offen: 'blue',
  teilgeliefert: 'orange',
  geliefert: 'green',
  storniert: 'gray',
};

export function LieferstatusBadge({ status }: { status: Lieferstatus }) {
  const { t } = useTranslation();
  return (
    <Badge color={FARBE[status]} variant="light" data-testid="lieferstatus">
      {t(LIEFERSTATUS_SCHLUESSEL[status])}
    </Badge>
  );
}

/** [R-02] Der Lieferant wird immer mit Namen gezeigt, verlinkt nur, wenn die Firma sichtbar ist (§13.10). */
export function LieferantName({ lieferant }: { lieferant: LieferantRef }) {
  if (lieferant.sichtbar === false) {
    return <Text span>{lieferant.name}</Text>;
  }
  return (
    <Anchor component={Link} to={`/firmen/${lieferant.id}`}>
      {lieferant.name}
    </Anchor>
  );
}

/** [R-02] EK-Betrag; fehlt er (null), „EK fehlt“ (§13.2). Nur aufrufen, wenn die Person preise.ek_sehen hat. */
export function EkBetrag({ wert }: { wert: number | null | undefined }) {
  const { t, i18n } = useTranslation();
  if (wert === null || wert === undefined) {
    return (
      <Badge color="yellow" variant="light" data-testid="ek-fehlt">
        {t('bestellungen.ekFehlt')}
      </Badge>
    );
  }
  return <>{betragAnzeigen(wert, i18n.language)}</>;
}

export function margeText(eur: number | null | undefined, pct: number | null | undefined, sprache: string): string {
  if (eur === null || eur === undefined) return '–';
  return pct === null || pct === undefined
    ? betragAnzeigen(eur, sprache)
    : `${betragAnzeigen(eur, sprache)} (${zahlAnzeigen(pct, sprache, 1)} %)`;
}

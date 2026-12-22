// [B-02] [P-18] Projekt-Detail, Reiter „Bestellungen & Lieferungen“ (§13.13): Bestellungen des Projekts (auch solche,
// deren Teillieferung diesem Projekt gehört), je Bestellung der Wert für dieses Projekt (aus projektwerte,
// v_bestellung_projekt), dazu alle Lieferungen des Projekts mit Garantieende.
// Annahme (Vertragslücke): BestellungKurz hat keinen Projektwert; er kommt aus GET /bestellungen/{id} je Zeile.
import { Loader, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { bestellungLaden, lieferungenLaden } from '../../api/bestellungen';
import type { ProjektAusgabe } from '../../api/typen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen } from '../projekt/werkzeug';
import { BestellListe } from './BestellListe';
import { BestellungAnlegenKnopf } from './BestellungAnlegen';
import { LieferungKarte } from './Lieferungen';

/** Wert einer Bestellung für ein Projekt: Summe der projektwerte mit diesem Projekt. */
function ProjektWert({ bestellungId, projektId }: { bestellungId: number; projektId: number }) {
  const { t, i18n } = useTranslation();
  const b = useAnfrage(`bestellung|${bestellungId}`, (signal) => bestellungLaden(bestellungId, signal));
  if (!b.daten) return b.laden ? <Loader size="xs" aria-label={t('allgemein.laden')} /> : null;
  const werte = b.daten.projektwerte.filter((w) => w.projekt?.id === projektId);
  const vk = werte.reduce((summe, w) => summe + (w.vk_netto ?? 0), 0);
  return (
    <Text size="sm" span data-testid="projektwert-zelle">
      {werte.length === 0 ? t('bestellungen.projektwerte.keiner') : t('bestellungen.projektwerte.fuerProjekt', { betrag: betragAnzeigen(vk, i18n.language) })}
    </Text>
  );
}

export function ProjektBestellungen({ p }: { p: ProjektAusgabe }) {
  const { t } = useTranslation();
  const projekt = { id: p.id, nummer: p.nummer, name: p.name };
  const auftraggeber = p.beteiligte.find((b) => b.rolle.code === 'auftraggeber')?.firma ?? null;
  const lieferungen = useAnfrage(`projekt-lieferungen|${p.id}`, (signal) => lieferungenLaden({ projekt_id: p.id, pro_seite: 200 }, signal));
  const eintraege = lieferungen.daten?.eintraege ?? [];
  return (
    <Stack gap="md" data-testid="projekt-bestellungen">
      <BestellListe
        bezug={{ projekt }}
        aktionen={<BestellungAnlegenKnopf vorlage={{ kunde: auftraggeber, projekt, verkaeufer: p.verantwortlich }} />}
        zusatz={(b) => <ProjektWert bestellungId={b.id} projektId={p.id} />}
      />
      <Stack gap="xs" data-testid="projekt-lieferungen">
        <Title order={2} size="h5">
          {t('lieferungen.imProjekt')}
        </Title>
        <Fehlerhinweis fehler={lieferungen.fehler} />
        {lieferungen.laden && !lieferungen.daten && <Loader size="sm" aria-label={t('allgemein.laden')} />}
        {lieferungen.daten && eintraege.length === 0 && (
          <Text size="sm" c="dimmed">
            {t('lieferungen.leerProjekt')}
          </Text>
        )}
        {eintraege.map((l) => (
          <LieferungKarte key={l.id} l={l} mitBestellung />
        ))}
      </Stack>
    </Stack>
  );
}

// [B-02] [P-18] Projekt-Detail, Reiter „Bestellungen & Lieferungen“ (§13.13): Bestellungen des Projekts (auch solche,
// deren Teillieferung diesem Projekt gehört), je Bestellung der Wert für dieses Projekt (aus projektwerte,
// v_bestellung_projekt), dazu alle Lieferungen des Projekts mit Garantieende.
// Der Wert kommt aus BestellungKurz.projektwert (Ergänzung backend, nur bei Filter projekt_id).
import { Loader, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { lieferungenLaden } from '../../api/bestellungen';
import type { ProjektAusgabe } from '../../api/typen';
import type { BestellungKurz } from '../../api/typenBestellung';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen } from '../projekt/werkzeug';
import { BestellListe } from './BestellListe';
import { BestellungAnlegenKnopf } from './BestellungAnlegen';
import { LieferungKarte } from './Lieferungen';

/** Wert einer Bestellung für dieses Projekt aus BestellungKurz.projektwert (nur bei Filter projekt_id). */
function ProjektWert({ b }: { b: BestellungKurz }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const w = b.projektwert;
  const ek = hatEinesDerRechte(['preise.ek_sehen']) && w?.ek_netto !== undefined && w?.ek_netto !== null ? w.ek_netto : null;
  return (
    <Text size="sm" span data-testid="projektwert-zelle">
      {!w || w.vk_netto === null
        ? t('bestellungen.projektwerte.keiner')
        : t('bestellungen.projektwerte.fuerProjekt', { betrag: betragAnzeigen(w.vk_netto, i18n.language) }) +
          (ek !== null ? ` · ${t('bestellungen.projektwerte.ek', { betrag: betragAnzeigen(ek, i18n.language) })}` : '')}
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
        zusatz={(b) => <ProjektWert b={b} />}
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

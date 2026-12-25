// [A-01] [B-01] Bestellung aus einem angenommenen Angebot (§13.11): Bestellvorschlag je Lieferant mit Summe der
// Pflichtpositionen und wählbaren Optionen, vorhandene Bestellungen zum Angebot. Gibt es schon eine Bestellung bei
// diesem Lieferanten (409 bestellung_vorhanden), Hinweis mit Link und „trotzdem anlegen“ (echte Nachbestellung).
// [R-02] EK nur, wenn die API ihn liefert (preise.ek_sehen).
import { Alert, Anchor, Button, Card, Checkbox, Group, Loader, Modal, Stack, Text } from '@mantine/core';
import { IconShoppingCart } from '@tabler/icons-react';
import { useState } from 'react';
import { ZusatzfelderEingabe } from '../../komponenten/Zusatzfelder';
import { useZusatzfelderFormular } from '../../werkzeuge/zusatzfelder';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { bestellungAnlegen, bestellvorschlagLaden } from '../../api/bestellungen';
import { firmaAendern, firmaLaden } from '../../api/crm';
import { useAuth } from '../../auth/kontext';
import type { BestellvorschlagGruppe, Lieferstatus } from '../../api/typenBestellung';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen } from '../projekt/werkzeug';
import { nachAnlegen } from './BestellungAnlegen';
import { LieferstatusBadge } from './teile';
import { LieferantWahl, type WahlEintrag } from './Wahl';

interface GruppeProps {
  angebotId: number;
  g: BestellvorschlagGruppe;
  /** nach „als Lieferant kennzeichnen“ den Vorschlag neu laden */
  neuLaden: () => void;
}

/**
 * [B-01] §13.6: Wer firma.bearbeiten hat, kennzeichnet die Firma hier als Lieferant (PATCH /firmen/{id}, typen ersetzt
 * alle Typen: vorhandene Typen + lieferant). Keine stille Ergänzung beim Anlegen.
 */
function AlsLieferantKennzeichnen({ firmaId, fertig }: { firmaId: number; fertig: () => void }) {
  const { t } = useTranslation();
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  async function kennzeichnen() {
    setSendet(true);
    setFehler(null);
    try {
      const firma = await firmaLaden(firmaId);
      const typen = firma.typen.map((w) => w.code);
      if (!typen.includes('lieferant')) await firmaAendern(firmaId, { typen: [...typen, 'lieferant'] });
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }
  return (
    <Stack gap={4}>
      <Button size="xs" variant="light" color="yellow" w="fit-content" loading={sendet} onClick={() => void kennzeichnen()}>
        {t('bestellungen.ausAngebotDialog.alsLieferant')}
      </Button>
      <Fehlerhinweis fehler={fehler} />
    </Stack>
  );
}

function Gruppe({ angebotId, g, neuLaden }: GruppeProps) {
  const { hatEinesDerRechte } = useAuth();
  const { t, i18n } = useTranslation();
  const s = i18n.language;
  const navigate = useNavigate();
  const [optionen, setOptionen] = useState<number[]>([]);
  const [lieferant, setLieferant] = useState<WahlEintrag | null>(g.lieferant ? { id: g.lieferant.id, titel: g.lieferant.name } : null);
  const [fehler, setFehler] = useState<unknown>(null);
  const [pflicht, setPflicht] = useState(false);
  const [sendet, setSendet] = useState(false);
  // [R-03] eigene Felder je neuer Bestellung (Pflichtfelder prüft die API beim Anlegen)
  const zusatz = useZusatzfelderFormular('bestellung');
  const vorhanden = fehlerCode(fehler) === 'bestellung_vorhanden' ? fehlerDetails(fehler) : null;
  const gewaehlt = g.optionen.filter((o) => optionen.includes(o.position_id));
  const vk = g.vk_netto + gewaehlt.reduce((summe, o) => summe + o.vk_gesamt, 0);
  const name = g.lieferant ? g.lieferant.name : t('bestellungen.ausAngebotDialog.ohneLieferant');

  async function anlegen(trotzdem: boolean) {
    if (!lieferant) {
      setPflicht(true);
      return;
    }
    const zusatzfelder = zusatz.fuerNeu();
    if (zusatzfelder === null) return;
    setSendet(true);
    setFehler(null);
    try {
      const b = await bestellungAnlegen({
        aus_angebot: { angebot_id: angebotId, gruppe_lieferant_id: g.lieferant?.id ?? null, optionen },
        lieferant_firma_id: lieferant.id,
        ...(trotzdem ? { trotzdem: true } : {}),
        ...(Object.keys(zusatzfelder).length > 0 ? { zusatzfelder } : {}),
      });
      nachAnlegen(navigate, b);
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Card withBorder padding="sm" radius="md" data-testid="vorschlag-gruppe">
      <Stack gap="xs">
        <Group justify="space-between" wrap="wrap" gap="xs">
          <Text fw={600}>{name}</Text>
          <Text size="sm">{t('bestellungen.ausAngebotDialog.positionen', { count: g.anzahl_positionen, anzahl: g.anzahl_positionen })}</Text>
        </Group>
        {g.lieferant && !g.lieferant.ist_lieferant && (
          <Alert color="yellow" variant="light" data-testid="kein-lieferant">
            <Stack gap="xs">
              <Text size="sm">{t('bestellungen.ausAngebotDialog.keinLieferant', { name: g.lieferant.name })}</Text>
              {hatEinesDerRechte(['firma.bearbeiten']) && <AlsLieferantKennzeichnen firmaId={g.lieferant.id} fertig={neuLaden} />}
            </Stack>
          </Alert>
        )}
        {!g.lieferant && (
          <LieferantWahl
            wert={lieferant}
            aendern={(w) => {
              setLieferant(w);
              setPflicht(false);
            }}
            label={t('bestellungen.felder.lieferant')}
            error={pflicht ? t('bestellungen.pflicht.lieferant') : undefined}
            beschreibung={t('bestellungen.ausAngebotDialog.ohneLieferantHinweis')}
          />
        )}
        <Text size="sm" data-testid="gruppe-vk">
          {t('bestellungen.ausAngebotDialog.vk', { betrag: betragAnzeigen(vk, s) })}
        </Text>
        {g.ek_netto !== undefined && (
          <Text size="sm" data-testid="gruppe-ek">
            {g.ek_netto === null
              ? t('bestellungen.ausAngebotDialog.ekUnvollstaendig', { count: g.anzahl_ohne_ek ?? 0, anzahl: g.anzahl_ohne_ek ?? 0 })
              : t('bestellungen.ausAngebotDialog.ek', { betrag: betragAnzeigen(g.ek_netto, s) })}
          </Text>
        )}
        {g.optionen.length > 0 && (
          <Stack gap={4}>
            <Text size="sm" fw={500}>
              {t('bestellungen.ausAngebotDialog.optionen')}
            </Text>
            {g.optionen.map((o) => (
              <Checkbox
                key={o.position_id}
                checked={optionen.includes(o.position_id)}
                onChange={(e) => {
                  const an = e.currentTarget.checked;
                  setOptionen((alt) => (an ? [...alt, o.position_id] : alt.filter((x) => x !== o.position_id)));
                }}
                label={t('bestellungen.ausAngebotDialog.option', { pos: o.pos_nr, text: o.text, betrag: betragAnzeigen(o.vk_gesamt, s) })}
              />
            ))}
          </Stack>
        )}
        {vorhanden ? (
          <Alert color="orange" variant="light" data-testid="bestellung-vorhanden">
            <Stack gap="xs">
              <Text size="sm">
                {t('bestellungen.ausAngebotDialog.vorhanden')}{' '}
                {typeof vorhanden.bestellung_id === 'number' && (
                  <Anchor component={Link} to={`/bestellungen/${vorhanden.bestellung_id}`}>
                    {typeof vorhanden.nummer === 'string' ? vorhanden.nummer : t('bestellungen.ausAngebotDialog.zurBestellung')}
                  </Anchor>
                )}
              </Text>
              <Button size="xs" variant="light" color="orange" w="fit-content" loading={sendet} onClick={() => void anlegen(true)}>
                {t('bestellungen.ausAngebotDialog.trotzdem')}
              </Button>
            </Stack>
          </Alert>
        ) : (
          <>
            <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} />
            <Fehlerhinweis fehler={fehler} />
            <Button
              leftSection={<IconShoppingCart size={16} />}
              w="fit-content"
              loading={sendet}
              onClick={() => void anlegen(false)}
              aria-label={t('bestellungen.ausAngebotDialog.anlegenFuer', { gruppe: name })}
            >
              {t('bestellungen.anlegen')}
            </Button>
          </>
        )}
      </Stack>
    </Card>
  );
}

export function BestellungAusAngebotDialog({ angebotId, schliessen }: { angebotId: number; schliessen: () => void }) {
  const { t, i18n } = useTranslation();
  const vorschlag = useAnfrage(`bestellvorschlag|${angebotId}`, (signal) => bestellvorschlagLaden(angebotId, signal));
  const v = vorschlag.daten;
  return (
    <Modal opened onClose={schliessen} title={t('bestellungen.ausAngebotDialog.titel')} size="lg" centered>
      <Stack gap="sm" data-testid="bestellvorschlag">
        <Fehlerhinweis fehler={vorschlag.fehler} />
        {vorschlag.laden && !v && <Loader size="sm" aria-label={t('allgemein.laden')} />}
        {v && (
          <>
            <Text size="sm">{t('bestellungen.ausAngebotDialog.erklaerung', { nummer: v.angebot.nummer, kunde: v.angebot.firma.name })}</Text>
            {v.angebot.annahme_bemerkung && (
              <Alert color="blue" variant="light" data-testid="annahme-bemerkung">
                {t('bestellungen.ausAngebotDialog.bemerkung', { text: v.angebot.annahme_bemerkung })}
              </Alert>
            )}
            {v.bestehende_bestellungen.length > 0 && (
              <Stack gap={4} data-testid="bestehende-bestellungen">
                <Text size="sm" fw={500}>
                  {t('bestellungen.ausAngebotDialog.bestehende')}
                </Text>
                {v.bestehende_bestellungen.map((b) => (
                  <Group key={b.id} gap="xs" wrap="wrap">
                    <Anchor component={Link} to={`/bestellungen/${b.id}`} size="sm">
                      {b.nummer}
                    </Anchor>
                    <Text size="sm">{b.lieferant.name}</Text>
                    <Text size="sm">{betragAnzeigen(b.vk_netto, i18n.language)}</Text>
                    <LieferstatusBadge status={b.lieferstatus} />
                  </Group>
                ))}
              </Stack>
            )}
            {v.gruppen.length === 0 && <Text c="dimmed">{t('bestellungen.ausAngebotDialog.keineGruppen')}</Text>}
            {v.gruppen.map((g, i) => (
              <Gruppe key={g.lieferant?.id ?? `ohne-${i}`} angebotId={angebotId} g={g} neuLaden={vorschlag.neuLaden} />
            ))}
          </>
        )}
      </Stack>
    </Modal>
  );
}

export interface AngebotBestellung {
  id: number;
  nummer: string;
  lieferant: { id: number; name: string };
  lieferstatus: Lieferstatus;
}

interface AngebotBestellungenProps {
  angebotId: number;
  status: string;
  bestellungen: AngebotBestellung[];
  darf: boolean;
}

/** Bestellungen zum Angebot (Angebot-Antwort `bestellungen`) und Knopf „Bestellung anlegen“ bei Status angenommen. */
export function AngebotBestellungen({ angebotId, status, bestellungen, darf }: AngebotBestellungenProps) {
  const { t } = useTranslation();
  const [offen, setOffen] = useState(false);
  if (status !== 'angenommen' && bestellungen.length === 0) return null;
  return (
    <Stack gap="xs" data-testid="angebot-bestellungen">
      <Text fw={600}>{t('bestellungen.ausAngebotDialog.zumAngebot')}</Text>
      {bestellungen.length === 0 ? (
        <Text size="sm" c="dimmed">
          {t('bestellungen.ausAngebotDialog.nochKeine')}
        </Text>
      ) : (
        bestellungen.map((b) => (
          <Group key={b.id} gap="xs" wrap="wrap">
            <Anchor component={Link} to={`/bestellungen/${b.id}`} size="sm">
              {b.nummer}
            </Anchor>
            <Text size="sm">{b.lieferant.name}</Text>
            <LieferstatusBadge status={b.lieferstatus} />
          </Group>
        ))
      )}
      {status === 'angenommen' && darf && (
        <Button leftSection={<IconShoppingCart size={16} />} w="fit-content" onClick={() => setOffen(true)}>
          {t('bestellungen.anlegen')}
        </Button>
      )}
      {offen && <BestellungAusAngebotDialog angebotId={angebotId} schliessen={() => setOffen(false)} />}
    </Stack>
  );
}

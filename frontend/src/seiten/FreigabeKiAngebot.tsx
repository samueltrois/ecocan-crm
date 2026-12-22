// [A-06] Freigabe `ki_angebot` (§12.8): Vorschau der von der KI aus dem Lieferanten-PDF gelesenen Positionen
// (Text roh und geglättet, Menge, EK, Faktor, VK, Artikel-Vorschlag, Hinweise). Ein Mensch prüft, korrigiert
// (Text, Menge, Faktor, VK, weglassen) und gibt frei; danach hängen die Positionen hinten am Angebot.
// [R-02] EK und Faktor nur, wenn die API sie liefert UND die Person preise.ek_sehen hat. Entscheiden nur mit
// angebot.bearbeiten UND preise.ek_sehen (beide Rechte, nicht nur erforderliches_recht).
// Annahme (Vertrag offen): Ein geänderter Faktor rechnet den VK = EK × Faktor (2 Stellen) neu; ein direkt
// geänderter VK setzt den Faktor auf leer (manueller Preis). Zeilen ohne VK müssen ergänzt oder weggelassen werden.
import { Alert, Anchor, Badge, Button, Card, Checkbox, Group, List, SimpleGrid, Stack, Text, TextInput, Textarea } from '@mantine/core';
import { IconCheck, IconX } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { freigabeEntscheiden } from '../api/crm';
import type { FreigabeAusgabe } from '../api/typen';
import type { KiPosition, KiPositionEingabe } from '../api/typenAngebot';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { STATUS_SCHLUESSEL, Zeile } from '../komponenten/FreigabeTeile';
import { TestmodusHinweis } from '../komponenten/Testmodus';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode, fehlerDetails } from '../werkzeuge/fehler';
import { kiDaten, kiHinweisText } from './angebot/LieferantenPdf';
import { betragAnzeigen, zahlAnzeigen, zahlFuerEingabe, zahlLesen } from './projekt/werkzeug';

const FAKTOR_QUELLE: Readonly<Record<string, string>> = {
  standard: 'freigaben.ki.faktorQuelle.standard',
  projekt: 'freigaben.ki.faktorQuelle.projekt',
  manuell: 'freigaben.ki.faktorQuelle.manuell',
};

interface Bearbeitung {
  text: string;
  menge: string;
  faktor: string;
  vk: string;
  weglassen: boolean;
}

function startBearbeitung(p: KiPosition): Bearbeitung {
  return { text: p.text, menge: zahlFuerEingabe(p.menge), faktor: zahlFuerEingabe(p.faktor ?? null), vk: zahlFuerEingabe(p.vk_einzel), weglassen: false };
}

/** Eingaben lesen; `null` = ungültig. */
function zeileLesen(p: KiPosition, b: Bearbeitung): { text: string; menge: number; faktor: number | null; vk: number | null } | null {
  const menge = zahlLesen(b.menge, 3);
  const faktor = zahlLesen(b.faktor, 3, true);
  const vk = zahlLesen(b.vk, 4);
  if (!b.text.trim() || menge === undefined || menge === null || menge <= 0 || faktor === undefined || vk === undefined) return null;
  return { text: b.text.trim(), menge, faktor: p.ek_einzel === undefined ? (p.faktor ?? null) : faktor, vk };
}

function geaendert(p: KiPosition, b: Bearbeitung): boolean {
  const z = zeileLesen(p, b);
  if (b.weglassen) return true;
  if (!z) return true;
  return z.text !== p.text || z.menge !== p.menge || z.vk !== p.vk_einzel || (p.ek_einzel !== undefined && z.faktor !== (p.faktor ?? null));
}

interface Treffer {
  id: number;
  artikelnummer: string | null;
  bezeichnung: string;
  aehnlichkeit: number;
}

function trefferLesen(details: Record<string, unknown>): Treffer[] {
  return Array.isArray(details.treffer) ? (details.treffer as Treffer[]) : [];
}

function PositionKarte({
  p,
  b,
  ekSehen,
  bearbeitbar,
  aendern,
}: {
  p: KiPosition;
  b: Bearbeitung;
  ekSehen: boolean;
  bearbeitbar: boolean;
  aendern: (neu: Bearbeitung) => void;
}) {
  const { t, i18n } = useTranslation();
  const sprache = i18n.language;
  const zeigeEk = ekSehen && p.ek_einzel !== undefined;
  const ungueltig = bearbeitbar && !b.weglassen && zeileLesen(p, b) === null;
  const ohneVk = bearbeitbar && !b.weglassen && zahlLesen(b.vk, 4) === null;

  function faktorAendern(text: string) {
    const f = zahlLesen(text, 3, true);
    const ek = p.ek_einzel;
    const vk = typeof f === 'number' && typeof ek === 'number' ? zahlFuerEingabe(Math.round(ek * f * 100) / 100) : b.vk;
    aendern({ ...b, faktor: text, vk });
  }

  return (
    <Card withBorder padding="xs" radius="sm" data-testid="ki-position" data-zeile={p.zeile} style={b.weglassen ? { opacity: 0.6 } : undefined}>
      <Stack gap={6}>
        <Group justify="space-between" wrap="nowrap" align="flex-start" gap="xs">
          <Text size="sm" fw={600}>
            {t('freigaben.ki.zeile', { zeile: p.zeile })}
          </Text>
          {bearbeitbar && (
            <Checkbox
              size="sm"
              label={t('freigaben.ki.weglassen')}
              checked={b.weglassen}
              onChange={(e) => aendern({ ...b, weglassen: e.currentTarget.checked })}
              aria-label={t('freigaben.ki.weglassenZeile', { zeile: p.zeile })}
            />
          )}
        </Group>
        <Text size="xs" c="dimmed" style={{ wordBreak: 'break-word' }} data-testid="ki-text-original">
          {t('freigaben.ki.textOriginal', { text: p.text_original })}
        </Text>
        {bearbeitbar ? (
          <TextInput
            label={t('freigaben.ki.textGeglaettet')}
            value={b.text}
            disabled={b.weglassen}
            onChange={(e) => aendern({ ...b, text: e.currentTarget.value })}
            error={bearbeitbar && !b.weglassen && !b.text.trim() ? t('freigaben.ki.pruef.text') : undefined}
          />
        ) : (
          <Text size="sm" style={{ wordBreak: 'break-word' }}>
            {p.text}
          </Text>
        )}
        <Stack gap={0}>
          <Zeile label={t('freigaben.ki.artikelnummer')} wert={[p.artikelnummer, p.hersteller].filter(Boolean).join(' · ')} />
          <Zeile label={t('freigaben.ki.produktgruppe')} wert={p.produktgruppe} />
          {zeigeEk && <Zeile label={t('freigaben.ki.ek')} wert={betragAnzeigen(p.ek_einzel, sprache)} />}
        </Stack>
        {bearbeitbar ? (
          <SimpleGrid cols={{ base: 1, xs: zeigeEk ? 3 : 2 }} spacing="xs">
            <TextInput
              label={t('freigaben.ki.mengeMitEinheit', { einheit: p.einheit })}
              inputMode="decimal"
              value={b.menge}
              disabled={b.weglassen}
              onChange={(e) => aendern({ ...b, menge: e.currentTarget.value })}
            />
            {zeigeEk && (
              <TextInput
                label={t('freigaben.ki.faktor')}
                inputMode="decimal"
                value={b.faktor}
                disabled={b.weglassen}
                onChange={(e) => faktorAendern(e.currentTarget.value)}
                description={p.faktor_quelle ? t(FAKTOR_QUELLE[p.faktor_quelle] ?? '') : undefined}
              />
            )}
            <TextInput
              label={t('freigaben.ki.vk')}
              inputMode="decimal"
              value={b.vk}
              disabled={b.weglassen}
              onChange={(e) => aendern({ ...b, vk: e.currentTarget.value, faktor: '' })}
              error={ohneVk ? t('freigaben.ki.pruef.vk') : undefined}
            />
          </SimpleGrid>
        ) : (
          <Stack gap={0}>
            <Zeile label={t('freigaben.ki.menge')} wert={`${zahlAnzeigen(p.menge, sprache, 3)} ${p.einheit}`} />
            {zeigeEk && <Zeile label={t('freigaben.ki.faktor')} wert={zahlAnzeigen(p.faktor ?? null, sprache, 3)} />}
            <Zeile label={t('freigaben.ki.vk')} wert={p.vk_einzel === null ? t('freigaben.ki.keinVk') : betragAnzeigen(p.vk_einzel, sprache)} />
          </Stack>
        )}
        <Text size="xs" data-testid="ki-artikel">
          {p.artikel_aktion === 'verknuepfen'
            ? t('freigaben.ki.artikel.verknuepfen', { id: p.artikel_id ?? '' })
            : p.artikel_aktion === 'neu'
              ? t('freigaben.ki.artikel.neu')
              : t('freigaben.ki.artikel.keiner')}
        </Text>
        {p.artikel_kandidaten.length > 0 && (
          <Stack gap={0}>
            <Text size="xs" c="orange.8">
              {t('freigaben.ki.kandidaten')}
            </Text>
            <List size="xs">
              {p.artikel_kandidaten.map((k) => (
                <List.Item key={k.id}>
                  {[k.artikelnummer, k.bezeichnung].filter(Boolean).join(' · ')} ({zahlAnzeigen(k.aehnlichkeit * 100, sprache, 0)} %)
                </List.Item>
              ))}
            </List>
          </Stack>
        )}
        {p.hinweise.length > 0 && (
          <List size="xs" c="orange.8">
            {p.hinweise.map((h) => (
              <List.Item key={h}>{kiHinweisText(t, h)}</List.Item>
            ))}
          </List>
        )}
        {ungueltig && !ohneVk && (
          <Text size="xs" c="red">
            {t('freigaben.ki.pruef.zahl')}
          </Text>
        )}
      </Stack>
    </Card>
  );
}

export function KiAngebotFreigabeKarte({ f, fertig, veraltet }: { f: FreigabeAusgabe; fertig: (f: FreigabeAusgabe) => void; veraltet: () => void }) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  // [R-02] beide Rechte: angebot.bearbeiten UND preise.ek_sehen
  const darfEntscheiden = f.status === 'offen' && hatEinesDerRechte(['angebot.bearbeiten']) && ekSehen;
  const d = kiDaten(f);
  const positionen = Array.isArray(d.positionen) ? d.positionen : [];
  const angebotId = f.bezug?.id ?? f.bezug_id;
  const nummer = f.bezug?.nummer ?? '';
  const [bearbeitung, setBearbeitung] = useState<Bearbeitung[]>(() => positionen.map(startBearbeitung));
  const [lieferantBestaetigt, setLieferantBestaetigt] = useState(d.lieferant?.firma_id != null);
  const [aehnlicheBestaetigt, setAehnlicheBestaetigt] = useState(false);
  const [treffer, setTreffer] = useState<Treffer[]>([]);
  const [kommentar, setKommentar] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState<'freigeben' | 'ablehnen' | null>(null);

  const aktiv = positionen.filter((_, i) => !bearbeitung[i]?.weglassen);
  const fehlerhaft = positionen.some((p, i) => {
    const b = bearbeitung[i];
    if (!b || b.weglassen) return false;
    const z = zeileLesen(p, b);
    return z === null || z.vk === null;
  });

  async function entscheiden(entscheidung: 'freigeben' | 'ablehnen') {
    setSendet(entscheidung);
    setFehler(null);
    try {
      const eingabe: Parameters<typeof freigabeEntscheiden>[1] = { entscheidung, kommentar: kommentar.trim() || null };
      if (entscheidung === 'freigeben') {
        if (positionen.some((p, i) => geaendert(p, bearbeitung[i] as Bearbeitung))) {
          eingabe.positionen = positionen.map((p, i): KiPositionEingabe => {
            const b = bearbeitung[i] as Bearbeitung;
            const z = zeileLesen(p, b);
            const zeile: KiPositionEingabe = { ...p, weglassen: b.weglassen, artikel_preis_aktualisieren: false };
            if (z && !b.weglassen) {
              zeile.text = z.text;
              zeile.menge = z.menge;
              zeile.vk_einzel = z.vk;
              if (p.ek_einzel !== undefined) zeile.faktor = z.faktor;
            }
            return zeile;
          });
        }
        eingabe.aehnliche_bestaetigt = aehnlicheBestaetigt;
        eingabe.lieferant_firma_id = lieferantBestaetigt ? (d.lieferant?.firma_id ?? null) : null;
      }
      fertig(await freigabeEntscheiden(f.id, eingabe));
    } catch (err) {
      if (fehlerCode(err) === 'freigabe_entschieden') {
        veraltet();
        return;
      }
      if (fehlerCode(err) === 'aehnliche_artikel') {
        setTreffer(trefferLesen(fehlerDetails(err)));
        setAehnlicheBestaetigt(false);
      }
      setFehler(err);
    } finally {
      setSendet(null);
    }
  }

  const zeileImFehler = fehlerDetails(fehler).zeile;

  return (
    <Card withBorder padding="sm" radius="md" data-testid="freigabe" data-freigabe-id={f.id} data-typ="ki_angebot">
      <Stack gap="xs">
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Stack gap={0}>
            {angebotId ? (
              <Anchor component={Link} to={`/angebote/${angebotId}`} fw={600} size="lg">
                {t('freigaben.ki.angebot', { nummer })}
              </Anchor>
            ) : (
              <Text fw={600} size="lg">
                {t('freigaben.ki.angebot', { nummer })}
              </Text>
            )}
            {f.bezug?.firma && (
              <Anchor component={Link} to={`/firmen/${f.bezug.firma.id}`} size="sm">
                {f.bezug.firma.name}
              </Anchor>
            )}
          </Stack>
          <Group gap={4} wrap="nowrap">
            <TestmodusHinweis adapter={d.adapter} />
            <Badge variant="light" color={f.status === 'offen' ? 'orange' : f.status === 'freigegeben' ? 'green' : 'gray'}>
              {t(STATUS_SCHLUESSEL[f.status])}
            </Badge>
          </Group>
        </Group>
        <Text size="sm" c="dimmed">
          {t('freigaben.ki.hochgeladen', { name: f.beantragt_von?.name ?? '', zeitpunkt: zeitpunktAnzeigen(f.beantragt_am, i18n.language) })}
        </Text>
        {f.status === 'offen' && (
          <Alert color="blue" variant="light" role="note">
            {t('freigaben.ki.menschPrueft')}
          </Alert>
        )}
        {d.lieferant && (
          <Stack gap={0} data-testid="ki-lieferant">
            <Zeile label={t('freigaben.ki.lieferantErkannt')} wert={[d.lieferant.name_erkannt, d.lieferant.uid_erkannt].filter(Boolean).join(' · ')} />
            {d.lieferant.firma_id != null ? (
              darfEntscheiden ? (
                <Checkbox
                  mt={4}
                  label={t('freigaben.ki.lieferantBestaetigen')}
                  checked={lieferantBestaetigt}
                  onChange={(e) => setLieferantBestaetigt(e.currentTarget.checked)}
                />
              ) : (
                <Anchor component={Link} to={`/firmen/${d.lieferant.firma_id}`} size="sm">
                  {t('freigaben.ki.lieferantFirma')}
                </Anchor>
              )
            ) : (
              <Text size="xs" c="dimmed">
                {t('freigaben.ki.lieferantUnbekannt')}
              </Text>
            )}
          </Stack>
        )}
        {Array.isArray(d.hinweise) && d.hinweise.length > 0 && (
          <List size="sm" c="orange.8">
            {d.hinweise.map((h) => (
              <List.Item key={h}>{kiHinweisText(t, h)}</List.Item>
            ))}
          </List>
        )}
        {!ekSehen && f.status === 'offen' && (
          <Text size="sm" c="dimmed">
            {t('freigaben.ki.nurMitEk')}
          </Text>
        )}
        <Stack gap="xs">
          {positionen.map((p, i) => (
            <PositionKarte
              key={p.zeile}
              p={p}
              b={bearbeitung[i] ?? startBearbeitung(p)}
              ekSehen={ekSehen}
              bearbeitbar={darfEntscheiden}
              aendern={(neu) => setBearbeitung((alt) => alt.map((x, j) => (j === i ? neu : x)))}
            />
          ))}
        </Stack>
        {f.status !== 'offen' && f.entschieden_von && (
          <Text size="sm">
            {t('freigaben.entschieden', { name: f.entschieden_von.name, zeitpunkt: zeitpunktAnzeigen(f.entschieden_am, i18n.language) })}
            {f.kommentar ? ` – ${f.kommentar}` : ''}
          </Text>
        )}
        {f.status === 'freigegeben' && f.ergebnis_tabelle === 'angebot' && f.ergebnis_id !== null && (
          <Anchor component={Link} to={`/angebote/${f.ergebnis_id}`} size="sm">
            {t('freigaben.ki.zumAngebot')}
          </Anchor>
        )}
        {darfEntscheiden && (
          <Stack gap="xs">
            {treffer.length > 0 && (
              <Stack gap={4} data-testid="ki-aehnliche-artikel">
                <List size="sm">
                  {treffer.map((x) => (
                    <List.Item key={x.id}>
                      {[x.artikelnummer, x.bezeichnung].filter(Boolean).join(' · ')} ({zahlAnzeigen(x.aehnlichkeit * 100, i18n.language, 0)} %)
                    </List.Item>
                  ))}
                </List>
                <Checkbox label={t('freigaben.ki.aehnlicheBestaetigen')} checked={aehnlicheBestaetigt} onChange={(e) => setAehnlicheBestaetigt(e.currentTarget.checked)} />
              </Stack>
            )}
            <Textarea label={t('freigaben.kommentar')} autosize minRows={2} value={kommentar} onChange={(e) => setKommentar(e.currentTarget.value)} />
            <Fehlerhinweis fehler={fehler}>
              {typeof zeileImFehler === 'number' && <Text size="sm">{t('freigaben.ki.fehlerZeile', { zeile: zeileImFehler })}</Text>}
            </Fehlerhinweis>
            {fehlerhaft && (
              <Text size="sm" c="red" role="alert">
                {t('freigaben.ki.pruef.zeilen')}
              </Text>
            )}
            {aktiv.length === 0 && (
              <Text size="sm" c="dimmed">
                {t('freigaben.ki.alleWeggelassen')}
              </Text>
            )}
            <Group gap="xs">
              <Button
                color="green"
                leftSection={<IconCheck size={18} />}
                onClick={() => void entscheiden('freigeben')}
                loading={sendet === 'freigeben'}
                disabled={sendet !== null || fehlerhaft || aktiv.length === 0 || (treffer.length > 0 && !aehnlicheBestaetigt)}
              >
                {t('freigaben.ki.freigeben', { count: aktiv.length })}
              </Button>
              <Button color="red" variant="light" leftSection={<IconX size={18} />} onClick={() => void entscheiden('ablehnen')} loading={sendet === 'ablehnen'} disabled={sendet !== null}>
                {t('freigaben.ablehnen')}
              </Button>
            </Group>
          </Stack>
        )}
      </Stack>
    </Card>
  );
}

// [A-06] Freigabe `ki_angebot` (§12.8): Vorschau der von der KI aus dem Lieferanten-PDF gelesenen Positionen
// (Text roh und geglättet, Menge, EK, Faktor, VK, Artikel-Vorschlag, Hinweise). Ein Mensch prüft, korrigiert
// (Text, Menge, Faktor, VK, weglassen) und gibt frei; danach hängen die Positionen hinten am Angebot.
// [R-02] EK und Faktor nur, wenn die API sie liefert UND die Person preise.ek_sehen hat. Entscheiden nur mit
// angebot.bearbeiten UND preise.ek_sehen (beide Rechte, nicht nur erforderliches_recht).
// [A-04] Artikel-Aktion je Zeile wählbar (verknüpfen mit vorhandenem/ähnlichem Artikel, neu, ohne), damit keine
// Doppeleinträge im Artikelstamm entstehen; nach 409 artikel_doppelt/aehnliche_artikel werden die Treffer angeboten.
// Lieferant (Klärung 6): lieferant_firma_id wird immer gesendet. Der erkannte Lieferant ist ein Vorschlag; wurde keiner
// erkannt (oder nicht übernommen), lässt sich eine sichtbare Firma wählen (GET /firmen, R-02). 404 = nicht sichtbar.
// Preisregeln (Vertrag, Klärung 5): Ein geänderter Faktor ist `manuell`, der Server rechnet VK = EK × Faktor und
// ignoriert einen mitgesendeten VK (die Oberfläche zeigt den VK nur als Vorschau). Ein geänderter VK gilt direkt
// (ohne Faktor); der Faktor bleibt dann wie vorgeschlagen im Body, damit der Server ihn nicht als geändert wertet.
// Zeilen ohne VK müssen ergänzt oder weggelassen werden; 422 preis_fehlt (details.pos_nr) markiert die Zeile.
// [A-06] Produktgruppe je Zeile (§12.16, Befund B-A1): Herkunft `produktgruppe_quelle` („vom Artikel“ bzw. „von der KI
// vorgeschlagen, bitte prüfen“) und wählbar (GET /produktgruppen). Nur eine geänderte Gruppe geht als `produktgruppe`
// in den Body (auch `null`); sonst fehlt das Feld, damit beim Verknüpfen die Gruppe des Artikels gilt. Eine neue Gruppe
// ohne eigene Preisänderung rechnet der Server beim Übernehmen nach §12.3 (Faktor/VK der Vorschau werden geleert).
import { Alert, Anchor, Badge, Button, Card, Checkbox, Group, List, NativeSelect, SimpleGrid, Stack, Text, TextInput, Textarea } from '@mantine/core';
import { IconCheck, IconX } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { produktgruppenLaden } from '../api/angebote';
import { freigabeEntscheiden } from '../api/crm';
import type { FreigabeAusgabe } from '../api/typen';
import type { KiPosition, KiPositionEingabe, Produktgruppe } from '../api/typenAngebot';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { STATUS_SCHLUESSEL, Zeile } from '../komponenten/FreigabeTeile';
import { TestmodusHinweis } from '../komponenten/Testmodus';
import { zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode, fehlerDetails } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { FirmaWahl, type FirmaKurz } from '../sprachnotiz/FirmaWahl';
import { kiDaten, kiHinweisText } from './angebot/LieferantenPdf';
import { betragAnzeigen, zahlAnzeigen, zahlFuerEingabe, zahlLesen } from './projekt/werkzeug';

const FAKTOR_QUELLE: Readonly<Record<string, string>> = {
  standard: 'freigaben.ki.faktorQuelle.standard',
  projekt: 'freigaben.ki.faktorQuelle.projekt',
  manuell: 'freigaben.ki.faktorQuelle.manuell',
};

const GRUPPE_QUELLE: Readonly<Record<string, string>> = {
  artikel: 'freigaben.ki.gruppeQuelle.artikel',
  vorschlag: 'freigaben.ki.gruppeQuelle.vorschlag',
};

const ZUORDNUNG: Readonly<Record<string, string>> = {
  eingabe: 'freigaben.ki.zuordnung.eingabe',
  uid: 'freigaben.ki.zuordnung.uid',
  name: 'freigaben.ki.zuordnung.name',
};

interface Bearbeitung {
  text: string;
  menge: string;
  faktor: string;
  vk: string;
  weglassen: boolean;
  /** [A-04] [A-06] Artikel-Aktion (§12.9): `neu`, `keiner` oder `v:<artikel_id>` (verknüpfen) */
  artikel: string;
  /** nur beim Verknüpfen: Listen-EK des Artikels auf den EK aus dem PDF setzen */
  preisAktualisieren: boolean;
  /** Welcher Preis zuletzt von Hand geändert wurde (Klärung 5): Faktor = manuell, VK = VK direkt */
  preisModus: 'vorschlag' | 'faktor' | 'vk';
  /** [A-06] Code der Produktgruppe, '' = keine */
  gruppe: string;
}

/** [A-06] Hat die Person die Produktgruppe gegenüber dem Vorschlag geändert? */
function gruppeGeaendert(p: KiPosition, b: Bearbeitung): boolean {
  return b.gruppe !== (p.produktgruppe ?? '');
}

/** [A-06] Neue Gruppe ohne eigene Preisänderung: Faktor und VK rechnet der Server (§12.3), ein leerer VK ist dann kein Fehler. */
function serverRechnet(p: KiPosition, b: Bearbeitung): boolean {
  return gruppeGeaendert(p, b) && b.gruppe !== '' && b.preisModus === 'vorschlag';
}

function artikelWahl(p: KiPosition): string {
  return p.artikel_aktion === 'verknuepfen' && p.artikel_id !== null ? `v:${p.artikel_id}` : p.artikel_aktion === 'neu' ? 'neu' : 'keiner';
}

function artikelLesen(wahl: string): { artikel_aktion: KiPosition['artikel_aktion']; artikel_id: number | null } {
  if (wahl.startsWith('v:')) return { artikel_aktion: 'verknuepfen', artikel_id: Number(wahl.slice(2)) };
  return { artikel_aktion: wahl === 'neu' ? 'neu' : 'keiner', artikel_id: null };
}

function startBearbeitung(p: KiPosition): Bearbeitung {
  return {
    text: p.text,
    menge: zahlFuerEingabe(p.menge),
    faktor: zahlFuerEingabe(p.faktor ?? null),
    vk: zahlFuerEingabe(p.vk_einzel),
    weglassen: false,
    artikel: artikelWahl(p),
    preisAktualisieren: false,
    preisModus: 'vorschlag',
    gruppe: p.produktgruppe ?? '',
  };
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
  if (b.artikel !== artikelWahl(p) || b.preisAktualisieren || gruppeGeaendert(p, b)) return true;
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
  zusatz,
  imFehler,
  gruppen,
  aendern,
}: {
  p: KiPosition;
  b: Bearbeitung;
  ekSehen: boolean;
  bearbeitbar: boolean;
  /** Artikel aus einer 409-Antwort (artikel_doppelt / aehnliche_artikel) für diese Zeile */
  zusatz: Treffer[];
  /** Zeile aus der letzten Fehlerantwort (details.zeile bzw. details.pos_nr) */
  imFehler: boolean;
  /** [A-06] Produktgruppen aus GET /produktgruppen (leer, solange nicht geladen) */
  gruppen: Produktgruppe[];
  aendern: (neu: Bearbeitung) => void;
}) {
  const { t, i18n } = useTranslation();
  const sprache = i18n.language;
  const zeigeEk = ekSehen && p.ek_einzel !== undefined;
  const ungueltig = bearbeitbar && !b.weglassen && zeileLesen(p, b) === null;
  const ohneVk = bearbeitbar && !b.weglassen && zahlLesen(b.vk, 4) === null && !serverRechnet(p, b);
  const gruppeName = (code: string | null) => (code ? (gruppen.find((g) => g.code === code)?.name ?? code) : null);
  const gruppeQuelleText = gruppeGeaendert(p, b)
    ? t('freigaben.ki.gruppeQuelle.manuell')
    : p.produktgruppe && p.produktgruppe_quelle && GRUPPE_QUELLE[p.produktgruppe_quelle]
      ? t(GRUPPE_QUELLE[p.produktgruppe_quelle] as string)
      : null;
  const gruppenOptionen = [
    { value: '', label: t('freigaben.ki.keineGruppe') },
    ...gruppen.filter((g) => g.aktiv || g.code === p.produktgruppe).map((g) => ({ value: g.code, label: g.name })),
    ...(p.produktgruppe && !gruppen.some((g) => g.code === p.produktgruppe) ? [{ value: p.produktgruppe, label: p.produktgruppe }] : []),
  ];

  function gruppeAendern(code: string) {
    const neu = { ...b, gruppe: code };
    // Im Vorschlagsmodus passen Faktor und VK der Vorschau nicht mehr zur neuen Gruppe: leeren (der Server rechnet neu)
    // bzw. bei Rückkehr zur vorgeschlagenen Gruppe den Vorschlag wiederherstellen.
    if (b.preisModus === 'vorschlag') {
      const zurueck = code === (p.produktgruppe ?? '');
      aendern({ ...neu, faktor: zurueck ? zahlFuerEingabe(p.faktor ?? null) : '', vk: zurueck ? zahlFuerEingabe(p.vk_einzel) : '' });
      return;
    }
    aendern(neu);
  }
  const name = (x: { artikelnummer: string | null; bezeichnung: string }) => [x.artikelnummer, x.bezeichnung].filter(Boolean).join(' · ');
  const artikelOptionen = [
    ...(p.artikel_id !== null ? [{ value: `v:${p.artikel_id}`, label: t('freigaben.ki.artikel.vorhanden', { id: p.artikel_id }) }] : []),
    ...[...p.artikel_kandidaten, ...zusatz]
      .filter((k, i, alle) => k.id !== p.artikel_id && alle.findIndex((x) => x.id === k.id) === i)
      .map((k) => ({
        value: `v:${k.id}`,
        label: k.aehnlichkeit ? t('freigaben.ki.artikel.mitAehnlichkeit', { name: name(k), pct: zahlAnzeigen(k.aehnlichkeit * 100, sprache, 0) }) : t('freigaben.ki.artikel.mit', { name: name(k) }),
      })),
    { value: 'neu', label: t('freigaben.ki.artikel.neuAnlegen') },
    { value: 'keiner', label: t('freigaben.ki.artikel.ohne') },
  ];

  function faktorAendern(text: string) {
    const f = zahlLesen(text, 3, true);
    const ek = p.ek_einzel;
    const vk = typeof f === 'number' && typeof ek === 'number' ? zahlFuerEingabe(Math.round(ek * f * 100) / 100) : b.vk;
    aendern({ ...b, faktor: text, vk, preisModus: 'faktor' });
  }

  return (
    <Card
      withBorder
      padding="xs"
      radius="sm"
      data-testid="ki-position"
      data-zeile={p.zeile}
      data-fehler={imFehler ? 'true' : undefined}
      style={{ ...(b.weglassen ? { opacity: 0.6 } : {}), ...(imFehler ? { borderColor: 'var(--mantine-color-red-6)' } : {}) }}
    >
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
          {!bearbeitbar && (
            <Zeile label={t('freigaben.ki.produktgruppe')} wert={[gruppeName(p.produktgruppe), gruppeQuelleText].filter(Boolean).join(' · ') || null} />
          )}
          {zeigeEk && <Zeile label={t('freigaben.ki.ek')} wert={betragAnzeigen(p.ek_einzel, sprache)} />}
        </Stack>
        {bearbeitbar && (
          <NativeSelect
            label={t('freigaben.ki.produktgruppe')}
            value={b.gruppe}
            disabled={b.weglassen}
            onChange={(e) => gruppeAendern(e.currentTarget.value)}
            data={gruppenOptionen}
            description={gruppeQuelleText ?? undefined}
            data-testid="ki-gruppe-wahl"
            data-gruppe-quelle={gruppeGeaendert(p, b) ? 'manuell' : (p.produktgruppe_quelle ?? undefined)}
          />
        )}
        {bearbeitbar && !b.weglassen && serverRechnet(p, b) && (
          <Text size="xs" c="blue.8" data-testid="ki-gruppe-neu-rechnen">
            {t('freigaben.ki.gruppeNeuRechnen')}
          </Text>
        )}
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
                description={
                  b.preisModus === 'vk' ? t('freigaben.ki.vkDirekt') : b.preisModus === 'faktor' ? t(FAKTOR_QUELLE.manuell as string) : p.faktor_quelle ? t(FAKTOR_QUELLE[p.faktor_quelle] ?? '') : undefined
                }
              />
            )}
            <TextInput
              label={t('freigaben.ki.vk')}
              inputMode="decimal"
              value={b.vk}
              disabled={b.weglassen}
              onChange={(e) => aendern({ ...b, vk: e.currentTarget.value, faktor: '', preisModus: 'vk' })}
              description={b.preisModus === 'faktor' && zeigeEk ? t('freigaben.ki.vkVorschau') : undefined}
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
        {bearbeitbar && !b.weglassen && (
          <NativeSelect
            label={t('freigaben.ki.artikel.wahl')}
            value={b.artikel}
            onChange={(e) => aendern({ ...b, artikel: e.currentTarget.value, preisAktualisieren: e.currentTarget.value.startsWith('v:') && b.preisAktualisieren })}
            data={artikelOptionen}
            data-testid="ki-artikel-wahl"
          />
        )}
        {bearbeitbar && !b.weglassen && b.artikel.startsWith('v:') && zeigeEk && typeof p.ek_einzel === 'number' && (
          <Checkbox
            size="xs"
            label={t('freigaben.ki.preisAktualisieren')}
            checked={b.preisAktualisieren}
            onChange={(e) => aendern({ ...b, preisAktualisieren: e.currentTarget.checked })}
          />
        )}
        <Text size="xs" data-testid="ki-artikel" hidden={bearbeitbar}>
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
        {imFehler && (
          <Text size="xs" c="red" role="alert">
            {t('freigaben.ki.zeileFehler')}
          </Text>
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
  // [A-06] Namen der Produktgruppen (GET /produktgruppen, angemeldet); ohne Liste wird der Code gezeigt.
  const gruppen = useAnfrage('produktgruppen', (signal) => produktgruppenLaden(signal));
  const erkannteFirma = d.lieferant?.firma_id ?? null;
  const [lieferantBestaetigt, setLieferantBestaetigt] = useState(erkannteFirma !== null);
  const [lieferantGewaehlt, setLieferantGewaehlt] = useState<FirmaKurz | null>(null);
  const [aehnlicheBestaetigt, setAehnlicheBestaetigt] = useState(false);
  const [treffer, setTreffer] = useState<Treffer[]>([]);
  const [zusatz, setZusatz] = useState<Record<number, Treffer[]>>({});
  const [kommentar, setKommentar] = useState('');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState<'freigeben' | 'ablehnen' | null>(null);

  const aktiv = positionen.filter((_, i) => !bearbeitung[i]?.weglassen);
  const nochNeu = bearbeitung.some((b) => !b.weglassen && b.artikel === 'neu');
  const fehlerhaft = positionen.some((p, i) => {
    const b = bearbeitung[i];
    if (!b || b.weglassen) return false;
    const z = zeileLesen(p, b);
    return z === null || (z.vk === null && !serverRechnet(p, b));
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
            const zeile: KiPositionEingabe = {
              ...p,
              ...artikelLesen(b.artikel),
              weglassen: b.weglassen,
              artikel_preis_aktualisieren: b.artikel.startsWith('v:') && b.preisAktualisieren,
            };
            // [A-06] §12.16: produktgruppe nur bei Änderung senden (auch null), sonst gilt Artikel bzw. Vorschlag
            if (gruppeGeaendert(p, b)) zeile.produktgruppe = b.gruppe || null;
            else delete zeile.produktgruppe;
            if (z && !b.weglassen) {
              zeile.text = z.text;
              zeile.menge = z.menge;
              // Klärung 5: geänderter Faktor = manuell (VK nur Vorschau, der Server ignoriert ihn);
              // geänderter VK = VK direkt, der Faktor bleibt wie vorgeschlagen (aus ...p).
              if (b.preisModus === 'faktor' && p.ek_einzel !== undefined && z.faktor !== null) {
                zeile.faktor = z.faktor;
                zeile.vk_einzel = z.vk;
              } else if (b.preisModus !== 'vorschlag') {
                zeile.vk_einzel = z.vk;
              }
            }
            return zeile;
          });
        }
        eingabe.aehnliche_bestaetigt = aehnlicheBestaetigt;
        eingabe.lieferant_firma_id = erkannteFirma !== null && lieferantBestaetigt ? erkannteFirma : (lieferantGewaehlt?.id ?? null);
      }
      fertig(await freigabeEntscheiden(f.id, eingabe));
    } catch (err) {
      if (fehlerCode(err) === 'freigabe_entschieden') {
        veraltet();
        return;
      }
      const details = fehlerDetails(err);
      if (fehlerCode(err) === 'aehnliche_artikel') {
        setTreffer(trefferLesen(details));
        setAehnlicheBestaetigt(false);
      }
      // [A-04] Zeile mit vorhandenem oder ähnlichem Artikel: diese Artikel in der Auswahl der Zeile anbieten (verknüpfen statt neu)
      if (typeof details.zeile === 'number' && (fehlerCode(err) === 'aehnliche_artikel' || fehlerCode(err) === 'artikel_doppelt')) {
        const neu: Treffer[] =
          fehlerCode(err) === 'artikel_doppelt' && typeof details.artikel_id === 'number'
            ? [{ id: details.artikel_id, artikelnummer: null, bezeichnung: t('freigaben.ki.artikel.vorhandenKurz', { id: details.artikel_id }), aehnlichkeit: 0 }]
            : trefferLesen(details);
        setZusatz((alt) => ({ ...alt, [details.zeile as number]: neu }));
      }
      setFehler(err);
    } finally {
      setSendet(null);
    }
  }

  const fehlerAngaben = fehlerDetails(fehler);
  // 409 artikel_* nennen `zeile`, 422 preis_fehlt nennt `pos_nr` (beides = Zeile der Freigabe)
  const zeileImFehler = typeof fehlerAngaben.zeile === 'number' ? fehlerAngaben.zeile : typeof fehlerAngaben.pos_nr === 'number' ? fehlerAngaben.pos_nr : null;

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
        {(d.lieferant || darfEntscheiden) && (
          <Stack gap={0} data-testid="ki-lieferant">
            {d.lieferant && (d.lieferant.name_erkannt || d.lieferant.uid_erkannt) && (
              <Zeile label={t('freigaben.ki.lieferantErkannt')} wert={[d.lieferant.name_erkannt, d.lieferant.uid_erkannt].filter(Boolean).join(' · ')} />
            )}
            {erkannteFirma !== null && (
              <Zeile
                label={t('freigaben.ki.lieferantZugeordnet')}
                wert={[d.lieferant?.name, d.lieferant?.zuordnung ? t(ZUORDNUNG[d.lieferant.zuordnung] ?? '') : null].filter(Boolean).join(' · ')}
              />
            )}
            {erkannteFirma !== null && darfEntscheiden && (
              <Checkbox mt={4} label={t('freigaben.ki.lieferantBestaetigen')} checked={lieferantBestaetigt} onChange={(e) => setLieferantBestaetigt(e.currentTarget.checked)} />
            )}
            {erkannteFirma !== null && !darfEntscheiden && (
              <Anchor component={Link} to={`/firmen/${erkannteFirma}`} size="sm">
                {t('freigaben.ki.lieferantFirma')}
              </Anchor>
            )}
            {erkannteFirma === null && (
              <Text size="xs" c="dimmed">
                {t('freigaben.ki.lieferantUnbekannt')}
              </Text>
            )}
            {darfEntscheiden && (erkannteFirma === null || !lieferantBestaetigt) && (
              <Stack gap={0} mt={4} data-testid="ki-lieferant-wahl">
                <FirmaWahl
                  label={t('freigaben.ki.lieferantWaehlen')}
                  beschreibung={t('freigaben.ki.lieferantWaehlenHinweis')}
                  wert={lieferantGewaehlt}
                  aendern={setLieferantGewaehlt}
                  gesperrt={sendet !== null}
                />
              </Stack>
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
              zusatz={zusatz[p.zeile] ?? []}
              imFehler={zeileImFehler === p.zeile}
              gruppen={gruppen.daten ?? []}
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
              {zeileImFehler !== null && <Text size="sm">{t('freigaben.ki.fehlerZeile', { zeile: zeileImFehler })}</Text>}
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
                disabled={sendet !== null || fehlerhaft || aktiv.length === 0 || (treffer.length > 0 && !aehnlicheBestaetigt && nochNeu)}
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

// [P-10] Kunden- und Lieferantenrechnungen je Projekt erfassen (manuell), Gutschrift als negativer Betrag.
// [P-10] [P-11] Nachkalkulation: Kundenrechnungen − Lieferantenrechnungen = Materialmarge, aufgeteilt je Verkäufer
// bzw. Partner nach Provision; ohne Provision 100 % beim Verantwortlichen.
// [R-02] Ohne preise.ek_sehen keine Lieferantenrechnungen und keine Margenwerte (der Server entfernt sie).
// Schreiben mit rechnung.bearbeiten, Lieferantenrechnungen zusätzlich nur mit preise.ek_sehen.
// [P-10] Block B: Bestellung zur Rechnung wählbar (Bestellungen des Projekts); Kundenrechnung an den Kunden,
// Lieferantenrechnung an den Lieferanten der Bestellung (Firma wird vorgeschlagen, sonst 422 bestellung_passt_nicht).
import { Alert, Anchor, Badge, Button, Card, Group, Loader, Modal, NativeSelect, Paper, SimpleGrid, Stack, Table, Text, TextInput, Title } from '@mantine/core';
import { IconPencil, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { bestellungenLaden } from '../../api/bestellungen';
import { nachkalkulationLaden, rechnungAendern, rechnungAnlegen, rechnungLoeschen } from '../../api/projektarbeit';
import type { Nachkalkulation, ProjektAusgabe, Rechnung, RechnungAenderung, RechnungArt } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { datumAnzeigen, lokalesDatum } from '../../werkzeuge/datum';
import { fehlerCode, fehlerDetails, feldFehler } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { betragAnzeigen, zahlAnzeigen, zahlFuerEingabe, zahlLesen } from './werkzeug';

interface Werte {
  art: RechnungArt;
  nummer: string;
  firma: FirmaKurz | null;
  rechnungsdatum: string;
  betrag: string;
  bestellung_id: string;
}

/** Prüfung vor dem Senden (Werte = i18n-Schlüssel). Betrag: nicht 0, höchstens 2 Nachkommastellen, negativ = Gutschrift. */
export function rechnungPruefen(w: Werte): Record<string, string> {
  const f: Record<string, string> = {};
  if (!w.nummer.trim()) f.nummer = 'rechnungen.pflicht.nummer';
  if (!w.firma) f.firma = 'rechnungen.pflicht.firma';
  if (!w.rechnungsdatum) f.rechnungsdatum = 'rechnungen.pflicht.datum';
  const betrag = zahlLesen(w.betrag);
  if (betrag === null) f.betrag = 'rechnungen.pflicht.betrag';
  else if (betrag === undefined) f.betrag = 'rechnungen.pflicht.betragFormat';
  else if (betrag === 0) f.betrag = 'rechnungen.pflicht.betragNull';
  return f;
}

function Formular({
  p,
  rechnung,
  ekSehen,
  vorhandene,
  fertig,
  abbrechen,
}: {
  p: ProjektAusgabe;
  rechnung: Rechnung | null;
  ekSehen: boolean;
  /** ids der Rechnungen dieses Projekts (für den Hinweis bei rechnung_doppelt) */
  vorhandene: readonly number[];
  fertig: () => void;
  abbrechen: () => void;
}) {
  const { t } = useTranslation();
  const [werte, setWerte] = useState<Werte>(() =>
    rechnung
      ? { art: rechnung.art, nummer: rechnung.nummer, firma: rechnung.firma, rechnungsdatum: rechnung.rechnungsdatum, betrag: zahlFuerEingabe(rechnung.betrag_netto), bestellung_id: rechnung.bestellung ? String(rechnung.bestellung.id) : '' }
      : { art: 'ausgang', nummer: '', firma: p.rechnungsempfaenger, rechnungsdatum: lokalesDatum(), betrag: '', bestellung_id: '' },
  );
  const [pflicht, setPflicht] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const server = feldFehler(fehler);
  const code = fehlerCode(fehler);
  const bestellungen = useAnfrage(`rechnung-bestellungen|${p.id}`, (signal) => bestellungenLaden({ projekt_id: p.id, pro_seite: 200 }, signal));
  const bestellOptionen = (bestellungen.daten?.eintraege ?? []).filter((b) => b.lieferstatus !== 'storniert' || String(b.id) === werte.bestellung_id);
  if (rechnung?.bestellung && !bestellOptionen.some((b) => b.id === rechnung.bestellung?.id)) {
    bestellOptionen.push({ id: rechnung.bestellung.id, nummer: rechnung.bestellung.nummer } as (typeof bestellOptionen)[number]);
  }
  /** Firma passend zur Bestellung: Kunde (ausgang) bzw. Lieferant (eingang). */
  const firmaZurBestellung = (id: string, art: RechnungArt): FirmaKurz | null => {
    const b = bestellOptionen.find((x) => String(x.id) === id);
    if (!b?.kunde || !b.lieferant) return null;
    return art === 'eingang' ? { id: b.lieferant.id, name: b.lieferant.name } : b.kunde;
  };
  const passendeFirma = werte.bestellung_id ? firmaZurBestellung(werte.bestellung_id, werte.art) : null;
  const firmaPasstNicht = passendeFirma !== null && werte.firma !== null && werte.firma.id !== passendeFirma.id;
  const feld = (name: string, serverName = name): string | undefined =>
    pflicht[name] ? t(pflicht[name]) : (server[serverName] ?? undefined);

  function setzen(a: Partial<Werte>) {
    setWerte((alt) => ({ ...alt, ...a }));
    setPflicht({});
  }

  async function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const neu = rechnungPruefen(werte);
    setPflicht(neu);
    if (Object.keys(neu).length > 0 || !werte.firma) return;
    const betrag = zahlLesen(werte.betrag) as number;
    setSendet(true);
    setFehler(null);
    try {
      if (rechnung) {
        // art und projekt_id bleiben fest; nur Geändertes senden
        const daten: RechnungAenderung = {};
        if (werte.nummer.trim() !== rechnung.nummer) daten.nummer = werte.nummer.trim();
        if (werte.firma.id !== rechnung.firma.id) daten.firma_id = werte.firma.id;
        if (werte.rechnungsdatum !== rechnung.rechnungsdatum) daten.rechnungsdatum = werte.rechnungsdatum;
        if (betrag !== rechnung.betrag_netto) daten.betrag_netto = betrag;
        const bestellungId = werte.bestellung_id ? Number(werte.bestellung_id) : null;
        if (bestellungId !== (rechnung.bestellung?.id ?? null)) daten.bestellung_id = bestellungId;
        if (Object.keys(daten).length > 0) await rechnungAendern(rechnung.id, daten);
      } else {
        await rechnungAnlegen({
          art: werte.art,
          nummer: werte.nummer.trim(),
          firma_id: werte.firma.id,
          projekt_id: p.id,
          rechnungsdatum: werte.rechnungsdatum,
          betrag_netto: betrag,
          ...(werte.bestellung_id ? { bestellung_id: Number(werte.bestellung_id) } : {}),
        });
      }
      fertig();
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const betrag = zahlLesen(werte.betrag);
  return (
    <form onSubmit={(e) => void absenden(e)} noValidate>
      <Stack gap="sm">
        <NativeSelect
          label={t('rechnungen.art')}
          value={werte.art}
          disabled={rechnung !== null}
          onChange={(e) => setzen({ art: e.currentTarget.value === 'eingang' ? 'eingang' : 'ausgang', firma: e.currentTarget.value === 'eingang' ? null : p.rechnungsempfaenger })}
          data={[
            { value: 'ausgang', label: t('rechnungen.ausgang') },
            ...(ekSehen || rechnung?.art === 'eingang' ? [{ value: 'eingang', label: t('rechnungen.eingang') }] : []),
          ]}
        />
        <Stack gap={2}>
          <FirmaWahl
            wert={werte.firma}
            aendern={(f) => setzen({ firma: f })}
            label={t(werte.art === 'eingang' ? 'rechnungen.lieferant' : 'rechnungen.kunde')}
          />
          {feld('firma', 'firma_id') && (
            <Text size="xs" c="red.7">
              {feld('firma', 'firma_id')}
            </Text>
          )}
        </Stack>
        {bestellOptionen.length > 0 && (
          <NativeSelect
            label={t('rechnungen.bestellung')}
            description={t('rechnungen.bestellungHinweis')}
            value={werte.bestellung_id}
            onChange={(e) => {
              const id = e.currentTarget.value;
              const vorschlag = id ? firmaZurBestellung(id, werte.art) : null;
              setzen({ bestellung_id: id, ...(vorschlag ? { firma: vorschlag } : {}) });
            }}
            data={[
              { value: '', label: t('rechnungen.ohneBestellung') },
              ...bestellOptionen.map((b) => ({ value: String(b.id), label: b.lieferant ? t('rechnungen.bestellungOption', { nummer: b.nummer, lieferant: b.lieferant.name }) : b.nummer })),
            ]}
            error={feld('bestellung_id')}
          />
        )}
        {firmaPasstNicht && passendeFirma && (
          <Text size="sm" c="orange.8" data-testid="bestellung-firma-hinweis">
            {t(werte.art === 'eingang' ? 'rechnungen.bestellungLieferant' : 'rechnungen.bestellungKunde', { name: passendeFirma.name })}
          </Text>
        )}
        <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="sm">
          <TextInput label={t('rechnungen.nummer')} value={werte.nummer} onChange={(e) => setzen({ nummer: e.currentTarget.value })} error={feld('nummer')} withAsterisk />
          <TextInput type="date" label={t('rechnungen.datum')} value={werte.rechnungsdatum} onChange={(e) => setzen({ rechnungsdatum: e.currentTarget.value })} error={feld('rechnungsdatum')} withAsterisk />
          <TextInput
            label={t('rechnungen.betrag')}
            description={t('rechnungen.betragHinweis')}
            inputMode="decimal"
            value={werte.betrag}
            onChange={(e) => setzen({ betrag: e.currentTarget.value })}
            error={feld('betrag', 'betrag_netto')}
            withAsterisk
          />
        </SimpleGrid>
        {typeof betrag === 'number' && betrag < 0 && (
          <Text size="sm" c="orange.8">
            {t('rechnungen.gutschriftHinweis')}
          </Text>
        )}
        <Fehlerhinweis fehler={fehler}>
          {code === 'rechnung_doppelt' && (
            <Text size="sm">
              {vorhandene.includes(Number(fehlerDetails(fehler).rechnung_id)) ? t('rechnungen.doppeltHinweis') : t('rechnungen.doppeltAnderswo')}
            </Text>
          )}
        </Fehlerhinweis>
        <Group justify="flex-end">
          <Button variant="default" onClick={abbrechen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button type="submit" loading={sendet}>
            {t('rechnungen.speichern')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

function Nachkalkulationsblock({ n }: { n: Nachkalkulation }) {
  const { t, i18n } = useTranslation();
  // §15.14: Fehlt eine Rechnungsart ganz, ist die Marge nur ein Zwischenstand. Ohne EK-Recht fehlen die
  // Lieferantenrechnungen immer (R-02), dort darf kein Hinweis entstehen.
  const hatKunden = n.rechnungen.some((r) => r.art === 'ausgang');
  const hatLieferanten = n.rechnungen.some((r) => r.art === 'eingang');
  const vorlaeufig = n.ek_sichtbar && hatKunden !== hatLieferanten;
  const vorlaeufigBadge = vorlaeufig && (
    <Badge size="xs" variant="light" color="orange" ml={4} style={{ textTransform: 'none' }} data-testid="vorlaeufig">
      {t('rechnungen.vorlaeufig')}
    </Badge>
  );
  const anVerantwortlichen = n.aufteilung.some((a) => a.zuordnung === 'verantwortlich');
  return (
    <Paper withBorder p="sm" radius="md" data-testid="nachkalkulation">
      <Stack gap="sm">
        <Title order={3} size="h4">
          {t('rechnungen.nachkalkulation')}
        </Title>
        <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="sm">
          <Stack gap={0}>
            <Text size="xs" c="dimmed">
              {t('rechnungen.summeKunden')}
            </Text>
            <Text fw={600} data-testid="summe-kunden">
              {betragAnzeigen(n.kundenrechnungen, i18n.language)}
            </Text>
          </Stack>
          {n.ek_sichtbar && (
            <>
              <Stack gap={0}>
                <Text size="xs" c="dimmed">
                  {t('rechnungen.summeLieferanten')}
                </Text>
                <Text fw={600} data-testid="summe-lieferanten">
                  {betragAnzeigen(n.lieferantenrechnungen, i18n.language)}
                </Text>
              </Stack>
              <Stack gap={0}>
                <Text size="xs" c="dimmed" component="div">
                  {t('rechnungen.materialmarge')}
                  {vorlaeufigBadge}
                </Text>
                <Text fw={700} c={typeof n.materialmarge === 'number' && n.materialmarge < 0 ? 'red.7' : undefined} data-testid="materialmarge">
                  {betragAnzeigen(n.materialmarge, i18n.language)}
                </Text>
              </Stack>
            </>
          )}
        </SimpleGrid>
        {vorlaeufig && (
          <Alert color="orange" variant="light" role="note" data-testid="hinweis-vorlaeufig">
            {hatKunden ? t('rechnungen.vorlaeufigOhneLieferanten') : t('rechnungen.vorlaeufigOhneKunden')}
          </Alert>
        )}
        {!n.ek_sichtbar && (
          <Alert color="gray" variant="light" role="note">
            {t('rechnungen.ohneEk')}
          </Alert>
        )}
        <Text size="sm" fw={600}>
          {t('rechnungen.aufteilung')}
        </Text>
        {n.aufteilung.length === 0 ? (
          <Alert color="orange" variant="light" role="note">
            {t('rechnungen.nichtZugeordnet')}
          </Alert>
        ) : (
          <Table.ScrollContainer minWidth={320}>
            <Table data-testid="aufteilung">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('rechnungen.empfaenger')}</Table.Th>
                  <Table.Th ta="right">{t('rechnungen.anteil')}</Table.Th>
                  {n.ek_sichtbar && (
                    <Table.Th ta="right">
                      {t('rechnungen.margenanteil')}
                      {vorlaeufigBadge}
                    </Table.Th>
                  )}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {n.aufteilung.map((a, i) => (
                  <Table.Tr key={a.benutzer?.id ?? `f${a.partner_firma?.id ?? i}`}>
                    <Table.Td>{a.benutzer ? `${a.benutzer.name} (${a.benutzer.kuerzel})` : (a.partner_firma?.name ?? '')}</Table.Td>
                    <Table.Td ta="right">{t('rechnungen.prozent', { wert: zahlAnzeigen(a.anteil_pct, i18n.language) })}</Table.Td>
                    {n.ek_sichtbar && <Table.Td ta="right">{betragAnzeigen(a.materialmarge_anteil, i18n.language)}</Table.Td>}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
        {anVerantwortlichen && (
          <Alert color="blue" variant="light" role="note">
            {t('rechnungen.ohneProvision')}
          </Alert>
        )}
      </Stack>
    </Paper>
  );
}

function RechnungKarte({
  r,
  darf,
  bearbeiten,
  loeschen,
}: {
  r: Rechnung;
  darf: boolean;
  bearbeiten: (r: Rechnung) => void;
  loeschen: (r: Rechnung) => void;
}) {
  const { t, i18n } = useTranslation();
  return (
    <Card withBorder padding="sm" radius="md" data-testid={`rechnung-${r.art}`}>
      <Group justify="space-between" wrap="wrap" gap="xs">
        <Stack gap={0} style={{ minWidth: 0 }}>
          <Group gap={6}>
            <Text fw={600}>{r.nummer}</Text>
            {r.ist_gutschrift && (
              <Badge color="orange" variant="light">
                {t('rechnungen.gutschrift')}
              </Badge>
            )}
          </Group>
          <Text size="sm">{r.firma.name}</Text>
          {r.bestellung && (
            <Anchor component={Link} to={`/bestellungen/${r.bestellung.id}`} size="sm" data-testid="rechnung-bestellung">
              {t('rechnungen.zurBestellung', { nummer: r.bestellung.nummer })}
            </Anchor>
          )}
          <Text size="xs" c="dimmed">
            {datumAnzeigen(r.rechnungsdatum, i18n.language)} · {t('rechnungen.geschaeftsjahr', { von: r.geschaeftsjahr, bis: r.geschaeftsjahr + 1 })}
          </Text>
        </Stack>
        <Stack gap={4} align="flex-end">
          <Text fw={600} c={r.betrag_netto < 0 ? 'orange.8' : undefined}>
            {betragAnzeigen(r.betrag_netto, i18n.language)}
          </Text>
          {darf && (
            <Group gap={4}>
              <Button size="xs" variant="default" leftSection={<IconPencil size={14} />} onClick={() => bearbeiten(r)} aria-label={t('rechnungen.bearbeitenFuer', { nummer: r.nummer })}>
                {t('rechnungen.bearbeiten')}
              </Button>
              <Button size="xs" variant="subtle" color="red" leftSection={<IconTrash size={14} />} onClick={() => loeschen(r)} aria-label={t('rechnungen.loeschenFuer', { nummer: r.nummer })}>
                {t('rechnungen.loeschen')}
              </Button>
            </Group>
          )}
        </Stack>
      </Group>
    </Card>
  );
}

export function Rechnungen({ p }: { p: ProjektAusgabe }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const darfBearbeiten = hatEinesDerRechte(['rechnung.bearbeiten']);
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const nk = useAnfrage(`nachkalkulation|${p.id}`, (signal) => nachkalkulationLaden(p.id, signal));
  const [dialog, setDialog] = useState<{ rechnung: Rechnung | null } | null>(null);
  const [zuLoeschen, setZuLoeschen] = useState<Rechnung | null>(null);
  const [loeschFehler, setLoeschFehler] = useState<unknown>(null);
  const [loescht, setLoescht] = useState(false);
  const n = nk.daten;
  const darf = (r: Rechnung) => darfBearbeiten && (r.art === 'ausgang' || ekSehen);

  async function loeschenBestaetigt() {
    if (!zuLoeschen) return;
    setLoescht(true);
    setLoeschFehler(null);
    try {
      await rechnungLoeschen(zuLoeschen.id);
      setZuLoeschen(null);
      nk.neuLaden();
    } catch (err) {
      setLoeschFehler(err);
    } finally {
      setLoescht(false);
    }
  }

  const gruppen: { art: RechnungArt; titel: string }[] = [
    { art: 'ausgang', titel: t('rechnungen.kundenrechnungen') },
    ...(n?.ek_sichtbar ? [{ art: 'eingang' as const, titel: t('rechnungen.lieferantenrechnungen') }] : []),
  ];

  return (
    <Stack gap="md">
      <Fehlerhinweis fehler={nk.fehler} />
      {nk.laden && !n && <Loader aria-label={t('allgemein.laden')} />}
      {n && <Nachkalkulationsblock n={n} />}
      {darfBearbeiten && (
        <Button variant="light" leftSection={<IconPlus size={16} />} w="fit-content" onClick={() => setDialog({ rechnung: null })}>
          {t('rechnungen.erfassen')}
        </Button>
      )}
      {n &&
        gruppen.map((g) => {
          const liste = n.rechnungen.filter((r) => r.art === g.art);
          return (
            <Stack key={g.art} gap="xs">
              <Title order={3} size="h4">
                {g.titel}
              </Title>
              {liste.length === 0 && <Text c="dimmed">{t('rechnungen.leer')}</Text>}
              {liste.map((r) => (
                <RechnungKarte key={r.id} r={r} darf={darf(r)} bearbeiten={(x) => setDialog({ rechnung: x })} loeschen={setZuLoeschen} />
              ))}
            </Stack>
          );
        })}
      <Modal opened={dialog !== null} onClose={() => setDialog(null)} title={t(dialog?.rechnung ? 'rechnungen.bearbeitenTitel' : 'rechnungen.erfassenTitel')} centered size="lg">
        {dialog && (
          <Formular
            key={dialog.rechnung?.id ?? 'neu'}
            p={p}
            rechnung={dialog.rechnung}
            ekSehen={ekSehen}
            vorhandene={n?.rechnungen.map((r) => r.id) ?? []}
            abbrechen={() => setDialog(null)}
            fertig={() => {
              setDialog(null);
              nk.neuLaden();
            }}
          />
        )}
      </Modal>
      <Modal opened={zuLoeschen !== null} onClose={() => setZuLoeschen(null)} title={t('rechnungen.loeschenTitel')} centered>
        <Stack gap="sm">
          <Text>{t('rechnungen.loeschenFrage', { nummer: zuLoeschen?.nummer ?? '' })}</Text>
          <Fehlerhinweis fehler={loeschFehler} />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setZuLoeschen(null)}>
              {t('allgemein.abbrechen')}
            </Button>
            <Button color="red" loading={loescht} onClick={() => void loeschenBestaetigt()}>
              {t('rechnungen.loeschen')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  );
}

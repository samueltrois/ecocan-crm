// [A-05] Angebot duplizieren und Stückzahl anpassen: Zielfirma (z. B. weitere Gesellschaft eines großen Kunden),
// Mengenfaktor für alle Positionen, Menge je Position (gewinnt gegen den Mengenfaktor; 0 = weglassen).
// Neu berechnen der Preise nur mit preise.ek_sehen (§12.7). Ergebnis: neues Angebot mit neuer Nummer (Entwurf).
import { Button, Group, Modal, NativeSelect, SegmentedControl, Stack, Table, Text, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { angebotDuplizieren } from '../../api/angebote';
import { ansprechpartnerLaden } from '../../api/crm';
import type { Angebot, DuplizierenEingabe } from '../../api/typenAngebot';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { zahlAnzeigen, zahlLesen } from '../projekt/werkzeug';

const WIE_VORLAGE = '';
const LEEREN = 'leeren';

export function DuplizierenDialog({ angebot, ekSehen, offen, schliessen }: { angebot: Angebot; ekSehen: boolean; offen: boolean; schliessen: () => void }) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const auswahl = useAuswahl();
  const [firma, setFirma] = useState<FirmaKurz | null>(angebot.firma);
  // [A-05] Gleiche Firma: WIE_VORLAGE = Schlüssel weglassen, LEEREN = ausdrücklich null; sonst beschaeftigung.id
  const [ansprechpartner, setAnsprechpartner] = useState(WIE_VORLAGE);
  const [projekt, setProjekt] = useState<typeof WIE_VORLAGE | typeof LEEREN>(WIE_VORLAGE);
  const [vertriebsweg, setVertriebsweg] = useState('');
  const [mengenfaktor, setMengenfaktor] = useState('1');
  const [mengen, setMengen] = useState<Record<string, string>>({});
  const [preise, setPreise] = useState<'uebernehmen' | 'neu_berechnen'>('uebernehmen');
  const [pruefung, setPruefung] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const andereFirma = firma !== null && firma.id !== angebot.firma.id;
  const personen = useAnfrage(firma ? `dup-ap|${firma.id}` : null, (signal) => ansprechpartnerLaden(firma?.id ?? 0, signal));

  async function senden() {
    const neu: Record<string, string> = {};
    if (!firma) neu.firma = t('angebote.anlegenSeite.firmaFehlt');
    const faktor = zahlLesen(mengenfaktor, 3, true);
    if (typeof faktor !== 'number' || faktor <= 0) neu.mengenfaktor = t('angebote.duplizieren.faktorUngueltig');
    const liste: Record<string, number> = {};
    for (const [id, text] of Object.entries(mengen)) {
      if (!text.trim()) continue;
      const m = zahlLesen(text, 3);
      if (typeof m !== 'number' || m < 0) neu[`m${id}`] = t('angebote.duplizieren.mengeUngueltig');
      else liste[id] = m;
    }
    const bleibt = angebot.positionen.some((p) => liste[String(p.id)] !== 0);
    if (!bleibt) neu.alle = t('fehler.api.keine_positionen');
    setPruefung(neu);
    if (Object.keys(neu).length > 0 || typeof faktor !== 'number') return;
    const eingabe: DuplizierenEingabe = {
      firma_id: andereFirma && firma ? firma.id : null,
      vertriebsweg: vertriebsweg || null,
      mengenfaktor: faktor,
      mengen: liste,
      preise,
    };
    // [A-05] Vertrag „Fehlend oder null“: fehlender Schlüssel = wie Vorlage (gleiche Firma), null = leeren.
    // Bei anderer Firma leert der Server beides, sofern nichts mitgegeben wird.
    if (andereFirma) {
      if (ansprechpartner !== WIE_VORLAGE && ansprechpartner !== LEEREN) eingabe.ansprechpartner_id = Number(ansprechpartner);
    } else {
      if (ansprechpartner === LEEREN) eingabe.ansprechpartner_id = null;
      else if (ansprechpartner !== WIE_VORLAGE) eingabe.ansprechpartner_id = Number(ansprechpartner);
      if (projekt === LEEREN) eingabe.projekt_id = null;
    }
    setSendet(true);
    setFehler(null);
    try {
      const a = await angebotDuplizieren(angebot.id, eingabe);
      schliessen();
      navigate(`/angebote/${a.id}`, { state: { dupliziert: a.nummer } });
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Modal opened={offen} onClose={schliessen} title={t('angebote.duplizieren.titel', { nummer: angebot.nummer })} size="lg" centered>
      <Stack gap="sm" data-testid="duplizieren-dialog">
        <FirmaWahl
          wert={firma}
          aendern={(f) => {
            setFirma(f);
            setAnsprechpartner(WIE_VORLAGE);
            setProjekt(WIE_VORLAGE);
          }}
          label={t('angebote.duplizieren.zielfirma')}
        />
        {pruefung.firma && (
          <Text size="sm" c="red.7" role="alert">
            {pruefung.firma}
          </Text>
        )}
        {andereFirma && (
          <Text size="xs" c="dimmed">
            {t('angebote.duplizieren.andereFirmaHinweis')}
          </Text>
        )}
        <NativeSelect
          label={t('angebote.felder.ansprechpartner')}
          data={[
            andereFirma
              ? { value: WIE_VORLAGE, label: t('allgemein.keineAngabe') }
              : {
                  value: WIE_VORLAGE,
                  label: t('angebote.duplizieren.wieVorlage', { wert: angebot.ansprechpartner?.name ?? t('allgemein.keineAngabe') }),
                },
            ...(!andereFirma && angebot.ansprechpartner ? [{ value: LEEREN, label: t('angebote.duplizieren.ohneAnsprechpartner') }] : []),
            ...(personen.daten ?? [])
              .filter((p) => andereFirma || p.beschaeftigung_id !== angebot.ansprechpartner?.id)
              .map((p) => ({ value: String(p.beschaeftigung_id), label: p.person.name })),
          ]}
          value={ansprechpartner}
          onChange={(e) => setAnsprechpartner(e.currentTarget.value)}
        />
        {!andereFirma && angebot.projekt && (
          <NativeSelect
            label={t('angebote.felder.projekt')}
            data={[
              { value: WIE_VORLAGE, label: t('angebote.duplizieren.wieVorlage', { wert: `${angebot.projekt.nummer} · ${angebot.projekt.name}` }) },
              { value: LEEREN, label: t('angebote.duplizieren.ohneProjekt') },
            ]}
            value={projekt}
            onChange={(e) => setProjekt(e.currentTarget.value === LEEREN ? LEEREN : WIE_VORLAGE)}
          />
        )}
        <Group grow align="flex-start" wrap="wrap">
          <ListenSelect
            laedt={auswahl.erstLaden}
            ladeText={t('angebote.duplizieren.wieVorlage', { wert: angebot.vertriebsweg.bezeichnung })}
            label={t('angebote.felder.vertriebsweg')}
            data={[{ value: '', label: t('angebote.duplizieren.wieVorlage', { wert: angebot.vertriebsweg.bezeichnung }) }, ...auswahl.optionen('vertriebsweg')]}
            value={vertriebsweg}
            onChange={(e) => setVertriebsweg(e.currentTarget.value)}
            miw={200}
          />
          <TextInput
            label={t('angebote.duplizieren.mengenfaktor')}
            description={t('angebote.duplizieren.mengenfaktorHinweis')}
            inputMode="decimal"
            value={mengenfaktor}
            onChange={(e) => setMengenfaktor(e.currentTarget.value)}
            error={pruefung.mengenfaktor}
            miw={160}
          />
        </Group>
        <Text size="sm" c="dimmed">
          {t('angebote.duplizieren.mengenHinweis')}
        </Text>
        <Table.ScrollContainer minWidth={420}>
          <Table verticalSpacing={4}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('angebote.pos.nr')}</Table.Th>
                <Table.Th>{t('angebote.pos.text')}</Table.Th>
                <Table.Th ta="right">{t('angebote.duplizieren.bisher')}</Table.Th>
                <Table.Th>{t('angebote.duplizieren.neueMenge')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {angebot.positionen.map((p) => (
                <Table.Tr key={p.id} data-testid="duplizieren-position">
                  <Table.Td>{p.pos_nr}</Table.Td>
                  <Table.Td style={{ wordBreak: 'break-word' }}>{p.text}</Table.Td>
                  <Table.Td ta="right">
                    {zahlAnzeigen(p.menge, i18n.language, 3)} {p.einheit}
                  </Table.Td>
                  <Table.Td>
                    <TextInput
                      aria-label={t('angebote.duplizieren.mengeVon', { pos: p.pos_nr })}
                      placeholder={t('angebote.duplizieren.mengePlatzhalter')}
                      inputMode="decimal"
                      size="xs"
                      value={mengen[String(p.id)] ?? ''}
                      onChange={(e) => {
                        const wert = e.currentTarget.value;
                        setMengen((alt) => ({ ...alt, [String(p.id)]: wert }));
                      }}
                      error={pruefung[`m${p.id}`]}
                      maw={120}
                    />
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
        {ekSehen && (
          <Stack gap={4}>
            <Text size="sm" fw={500}>
              {t('angebote.duplizieren.preise')}
            </Text>
            <SegmentedControl
              value={preise}
              onChange={(v) => setPreise(v === 'neu_berechnen' ? 'neu_berechnen' : 'uebernehmen')}
              data={[
                { value: 'uebernehmen', label: t('angebote.duplizieren.preiseUebernehmen') },
                { value: 'neu_berechnen', label: t('angebote.duplizieren.preiseNeu') },
              ]}
              aria-label={t('angebote.duplizieren.preise')}
            />
          </Stack>
        )}
        {pruefung.alle && (
          <Text size="sm" c="red.7" role="alert">
            {pruefung.alle}
          </Text>
        )}
        <Fehlerhinweis fehler={fehler} />
        <Group justify="flex-end">
          <Button variant="default" onClick={schliessen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button onClick={() => void senden()} loading={sendet}>
            {t('angebote.duplizieren.senden')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

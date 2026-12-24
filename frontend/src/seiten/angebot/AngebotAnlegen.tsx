// [A-01] Angebot anlegen: Firma (Pflicht), optional Projekt und Ansprechpartner, Vertriebsweg (ohne Projekt Pflicht),
// Datum und Gültigkeit (Standard vom Server). Die Nummer A-JJJJ-NNN vergibt der Server (§12.2).
// [R-03] Eigene Felder des Angebots (Pflichtfelder prüft die API schon beim Anlegen).
import { Button, Group, NativeSelect, SimpleGrid, Stack, Text, TextInput, Textarea } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router';
import { angebotAnlegen } from '../../api/angebote';
import { ansprechpartnerLaden } from '../../api/crm';
import { firmaProjekteLaden } from '../../api/projekte';
import { PlatzhalterFehler } from '../../komponenten/PlatzhalterFehler';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { ZusatzfelderEingabe } from '../../komponenten/Zusatzfelder';
import { useZusatzfelderFormular } from '../../werkzeuge/zusatzfelder';
import { FirmaWahl, type FirmaKurz } from '../../sprachnotiz/FirmaWahl';
import { ListenSelect } from '../../komponenten/ListenSelect';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { fehlerCode } from '../../werkzeuge/fehler';
import { bausteinEinfuegen, TextbausteinWahl } from './TextbausteinWahl';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import type { AngebotBezug } from './AngeboteListe';

type ProjektKurz = { id: number; nummer: string; name: string };

export function AngebotAnlegen() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const auswahl = useAuswahl();
  const vorgabe = (useLocation().state as AngebotBezug | null) ?? {};
  const [firma, setFirma] = useState<FirmaKurz | null>(vorgabe.firma ?? null);
  const [projekt, setProjekt] = useState<ProjektKurz | null>(vorgabe.projekt ?? null);
  const [ansprechpartner, setAnsprechpartner] = useState('');
  const [vertriebsweg, setVertriebsweg] = useState('');
  const [datum, setDatum] = useState('');
  const [gueltigBis, setGueltigBis] = useState('');
  const [einleitung, setEinleitung] = useState('');
  const [schlusstext, setSchlusstext] = useState('');
  const [pruefung, setPruefung] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const zusatz = useZusatzfelderFormular('angebot');

  const personen = useAnfrage(firma ? `angebot-ap|${firma.id}` : null, (signal) => ansprechpartnerLaden(firma?.id ?? 0, signal));
  const projekte = useAnfrage(firma ? `angebot-pj|${firma.id}` : null, (signal) => firmaProjekteLaden(firma?.id ?? 0, signal));

  const projektOptionen = (() => {
    const liste = (projekte.daten ?? []).map((p) => ({ value: String(p.projekt_id), label: `${p.nummer} · ${p.name}` }));
    if (projekt && !liste.some((o) => o.value === String(projekt.id))) {
      liste.unshift({ value: String(projekt.id), label: `${projekt.nummer} · ${projekt.name}` });
    }
    return [{ value: '', label: t('angebote.anlegenSeite.ohneProjekt') }, ...liste];
  })();

  async function speichern() {
    const neu: Record<string, string> = {};
    if (!firma) neu.firma = t('angebote.anlegenSeite.firmaFehlt');
    if (!projekt && !vertriebsweg) neu.vertriebsweg = t('fehler.api.vertriebsweg_fehlt');
    if (datum && gueltigBis && gueltigBis < datum) neu.gueltigBis = t('angebote.anlegenSeite.gueltigVorDatum');
    setPruefung(neu);
    const zusatzfelder = zusatz.fuerNeu();
    if (Object.keys(neu).length > 0 || !firma || zusatzfelder === null) return;
    setSendet(true);
    setFehler(null);
    try {
      const a = await angebotAnlegen({
        firma_id: firma.id,
        ansprechpartner_id: ansprechpartner ? Number(ansprechpartner) : null,
        projekt_id: projekt?.id ?? null,
        vertriebsweg: vertriebsweg || null,
        datum: datum || null,
        gueltig_bis: gueltigBis || null,
        einleitung: einleitung.trim() || null,
        schlusstext: schlusstext.trim() || null,
        ...(Object.keys(zusatzfelder).length > 0 ? { zusatzfelder } : {}),
      });
      navigate(`/angebote/${a.id}`, { state: { angelegt: a.nummer } });
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  return (
    <Stack gap="md" data-ansicht="angebotAnlegen" maw={760}>
      <Seitenkopf titel={t('ansichten.angebotAnlegen.titel')} />
      <Text size="sm" c="dimmed">
        {t('angebote.anlegenSeite.hinweisNummer')}
      </Text>
      <FirmaWahl
        wert={firma}
        aendern={(f) => {
          setFirma(f);
          setAnsprechpartner('');
          if (!f) setProjekt(null);
        }}
        label={t('angebote.felder.firma')}
      />
      {pruefung.firma && (
        <Text size="sm" c="red.7" role="alert">
          {pruefung.firma}
        </Text>
      )}
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
        <NativeSelect
          label={t('angebote.felder.projekt')}
          data={projektOptionen}
          value={projekt ? String(projekt.id) : ''}
          disabled={!firma && !projekt}
          onChange={(e) => {
            const id = e.currentTarget.value;
            const p = (projekte.daten ?? []).find((x) => String(x.projekt_id) === id);
            setProjekt(p ? { id: p.projekt_id, nummer: p.nummer, name: p.name } : id && projekt && String(projekt.id) === id ? projekt : null);
          }}
        />
        <NativeSelect
          label={t('angebote.felder.ansprechpartner')}
          data={[
            { value: '', label: t('allgemein.keineAngabe') },
            ...(personen.daten ?? []).map((p) => ({ value: String(p.beschaeftigung_id), label: p.person.name })),
          ]}
          value={ansprechpartner}
          disabled={!firma}
          onChange={(e) => setAnsprechpartner(e.currentTarget.value)}
        />
        <ListenSelect
          laedt={auswahl.erstLaden}
          ladeText={projekt ? t('angebote.anlegenSeite.wieProjekt') : undefined}
          label={t('angebote.felder.vertriebsweg')}
          description={projekt ? t('angebote.anlegenSeite.vertriebswegProjekt') : t('angebote.anlegenSeite.vertriebswegPflicht')}
          data={[
            { value: '', label: projekt ? t('angebote.anlegenSeite.wieProjekt') : t('allgemein.bitteWaehlen') },
            ...auswahl.optionen('vertriebsweg'),
          ]}
          value={vertriebsweg}
          onChange={(e) => setVertriebsweg(e.currentTarget.value)}
          error={pruefung.vertriebsweg}
        />
        <TextInput type="date" label={t('angebote.felder.datum')} description={t('angebote.anlegenSeite.datumStandard')} value={datum} onChange={(e) => setDatum(e.currentTarget.value)} />
        <TextInput
          type="date"
          label={t('angebote.felder.gueltigBis')}
          description={t('angebote.anlegenSeite.gueltigStandard')}
          value={gueltigBis}
          onChange={(e) => setGueltigBis(e.currentTarget.value)}
          error={pruefung.gueltigBis}
        />
      </SimpleGrid>
      <Textarea label={t('angebote.felder.einleitung')} autosize minRows={2} value={einleitung} onChange={(e) => setEinleitung(e.currentTarget.value)} />
      <TextbausteinWahl feld={t('angebote.felder.einleitung')} einfuegen={(x) => setEinleitung((alt) => bausteinEinfuegen(alt, x))} />
      <Textarea label={t('angebote.felder.schlusstext')} autosize minRows={2} value={schlusstext} onChange={(e) => setSchlusstext(e.currentTarget.value)} />
      <TextbausteinWahl feld={t('angebote.felder.schlusstext')} einfuegen={(x) => setSchlusstext((alt) => bausteinEinfuegen(alt, x))} />
      <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} />
      {/* [A-07] 422 platzhalter_unbekannt mit Liste der unbekannten und erlaubten Platzhalter */}
      <PlatzhalterFehler fehler={fehlerCode(fehler) === 'vertriebsweg_fehlt' ? null : fehler} />
      {fehlerCode(fehler) === 'vertriebsweg_fehlt' && (
        <Text size="sm" c="red.7" role="alert">
          {t('fehler.api.vertriebsweg_fehlt')}
        </Text>
      )}
      <Group justify="flex-end">
        <Button variant="default" onClick={() => navigate(-1)}>
          {t('allgemein.abbrechen')}
        </Button>
        <Button onClick={() => void speichern()} loading={sendet}>
          {t('angebote.anlegen')}
        </Button>
      </Group>
    </Stack>
  );
}

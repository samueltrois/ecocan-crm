// [A-01] [A-02] [A-03] [A-04] [A-05] Angebot-Editor (architektur.md §6): Kopf (Nummer, Status, Firma, Projekt,
// Vertriebsweg, Gültigkeit, „dupliziert aus“), Kopfdaten ändern, Summen/Marge/Freigabe, Positionen, Duplizieren.
// [R-03] Eigene Felder im Kopf (Anzeige, Bearbeiten; PATCH nur geänderte Schlüssel, auch nach dem Versand).
// [R-02] Ohne sichtbare Firma liefert die API 404; EK, Faktor und Marge nur mit preise.ek_sehen.
import { Alert, Anchor, Badge, Button, Group, Loader, NativeSelect, SimpleGrid, Stack, Text, TextInput, Textarea, Title } from '@mantine/core';
import { IconCopy, IconFileExport, IconMail, IconPencil } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useParams } from 'react-router';
import { angebotAendern, angebotLaden, produktgruppenLaden } from '../../api/angebote';
import { ansprechpartnerLaden } from '../../api/crm';
import type { Angebot, AngebotAenderung } from '../../api/typenAngebot';
import { useAuth } from '../../auth/kontext';
import { AenderungenAbschnitt } from '../../komponenten/Aenderungen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { PlatzhalterFehler } from '../../komponenten/PlatzhalterFehler';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { ZusatzfelderAnzeige, ZusatzfelderEingabe } from '../../komponenten/Zusatzfelder';
import { useFelddefinitionen, useZusatzfelderFormular } from '../../werkzeuge/zusatzfelder';
import { useAuswahl } from '../../werkzeuge/auswahlKontext';
import { datumAnzeigen, zeitpunktAnzeigen } from '../../werkzeuge/datum';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { AngebotBestellungen } from '../bestellung/AusAngebot';
import { AngebotStatusBadge } from './AngebotStatusBadge';
import { DuplizierenDialog } from './Duplizieren';
import { EXPORT_STATUS, ExportDialog } from './ExportDialog';
import { Kalkulation } from './Kalkulation';
import { Positionen } from './Positionen';
import { bausteinEinfuegen, TextbausteinWahl } from './TextbausteinWahl';
import { AngebotMails } from './AngebotMails';
import { AngebotNachfass } from './AngebotNachfass';
import { LieferantenPdf } from './LieferantenPdf';
import { VERSAND_STATUS, VersandDialog } from './VersandDialog';

const NACH_VERSAND = ['versendet', 'angenommen', 'abgelehnt', 'storniert'];
const ENDSTATUS = ['angenommen', 'abgelehnt', 'storniert'];

function KopfFormular({ a, fertig, abbrechen }: { a: Angebot; fertig: (neu: Angebot) => void; abbrechen: () => void }) {
  const { t } = useTranslation();
  const auswahl = useAuswahl();
  const personen = useAnfrage(`angebot-ap|${a.firma.id}`, (signal) => ansprechpartnerLaden(a.firma.id, signal));
  const versendet = NACH_VERSAND.includes(a.status);
  const vertriebswegGesperrt = versendet || a.exportiert_am !== null;
  const [ansprechpartner, setAnsprechpartner] = useState(a.ansprechpartner ? String(a.ansprechpartner.id) : '');
  const [vertriebsweg, setVertriebsweg] = useState(a.vertriebsweg.code);
  const [gueltigBis, setGueltigBis] = useState(a.gueltig_bis ?? '');
  const [lexware, setLexware] = useState(a.lexware_nummer ?? '');
  const [einleitung, setEinleitung] = useState(a.einleitung ?? '');
  const [schlusstext, setSchlusstext] = useState(a.schlusstext ?? '');
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const zusatz = useZusatzfelderFormular('angebot', a.zusatzfelder);

  async function speichern() {
    const zf = zusatz.fuerAenderung(a.zusatzfelder);
    if (!zf.ok) return;
    // Nur geänderte Felder senden (gesperrte Felder ergeben sonst 409 angebot_gesperrt)
    const d: AngebotAenderung = zf.diff ? { zusatzfelder: zf.diff } : {};
    const ap = ansprechpartner ? Number(ansprechpartner) : null;
    if (ap !== (a.ansprechpartner?.id ?? null)) d.ansprechpartner_id = ap;
    if (vertriebsweg !== a.vertriebsweg.code) d.vertriebsweg = vertriebsweg;
    if ((gueltigBis || null) !== a.gueltig_bis) d.gueltig_bis = gueltigBis || null;
    if ((lexware.trim() || null) !== a.lexware_nummer) d.lexware_nummer = lexware.trim() || null;
    if ((einleitung.trim() || null) !== (a.einleitung ?? null)) d.einleitung = einleitung.trim() || null;
    if ((schlusstext.trim() || null) !== (a.schlusstext ?? null)) d.schlusstext = schlusstext.trim() || null;
    if (Object.keys(d).length === 0) {
      abbrechen();
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      fertig(await angebotAendern(a.id, d));
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const gesperrtFeld = fehlerCode(fehler) === 'angebot_gesperrt' ? fehlerDetails(fehler).feld : null;

  return (
    <Stack gap="sm" data-testid="kopf-formular">
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
        <NativeSelect
          label={t('angebote.felder.ansprechpartner')}
          data={[
            { value: '', label: t('allgemein.keineAngabe') },
            ...(personen.daten ?? []).map((p) => ({ value: String(p.beschaeftigung_id), label: p.person.name })),
            ...(a.ansprechpartner && !(personen.daten ?? []).some((p) => p.beschaeftigung_id === a.ansprechpartner?.id)
              ? [{ value: String(a.ansprechpartner.id), label: a.ansprechpartner.name }]
              : []),
          ]}
          value={ansprechpartner}
          disabled={versendet}
          onChange={(e) => setAnsprechpartner(e.currentTarget.value)}
        />
        <NativeSelect
          label={t('angebote.felder.vertriebsweg')}
          data={auswahl.optionen('vertriebsweg').length > 0 ? auswahl.optionen('vertriebsweg') : [{ value: a.vertriebsweg.code, label: a.vertriebsweg.bezeichnung }]}
          value={vertriebsweg}
          disabled={vertriebswegGesperrt}
          description={vertriebswegGesperrt ? t('angebote.kopf.vertriebswegGesperrt') : undefined}
          onChange={(e) => setVertriebsweg(e.currentTarget.value)}
        />
        <TextInput
          type="date"
          label={t('angebote.felder.gueltigBis')}
          value={gueltigBis}
          disabled={ENDSTATUS.includes(a.status)}
          onChange={(e) => setGueltigBis(e.currentTarget.value)}
        />
        <TextInput
          label={t('angebote.felder.lexwareNummer')}
          description={t('angebote.kopf.lexwareHinweis')}
          value={lexware}
          onChange={(e) => setLexware(e.currentTarget.value)}
        />
      </SimpleGrid>
      <Stack gap={4}>
        <Textarea label={t('angebote.felder.einleitung')} autosize minRows={2} value={einleitung} disabled={versendet} onChange={(e) => setEinleitung(e.currentTarget.value)} />
        {!versendet && <TextbausteinWahl feld={t('angebote.felder.einleitung')} einfuegen={(x) => setEinleitung((alt) => bausteinEinfuegen(alt, x))} />}
      </Stack>
      <Stack gap={4}>
        <Textarea label={t('angebote.felder.schlusstext')} autosize minRows={2} value={schlusstext} disabled={versendet} onChange={(e) => setSchlusstext(e.currentTarget.value)} />
        {!versendet && <TextbausteinWahl feld={t('angebote.felder.schlusstext')} einfuegen={(x) => setSchlusstext((alt) => bausteinEinfuegen(alt, x))} />}
      </Stack>
      {!versendet && (
        <Text size="xs" c="dimmed">
          {t('angebote.textbaustein.platzhalterHinweis', { beispiel: '{{angebot.nummer}}' })}
        </Text>
      )}
      <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} />
      {fehlerCode(fehler) === 'platzhalter_unbekannt' ? (
        <PlatzhalterFehler fehler={fehler} />
      ) : (
        <Fehlerhinweis fehler={fehler}>{typeof gesperrtFeld === 'string' && <Text size="sm">{t('angebote.kopf.gesperrtFeld', { feld: gesperrtFeld })}</Text>}</Fehlerhinweis>
      )}
      <Group justify="flex-end">
        <Button variant="default" onClick={abbrechen}>
          {t('allgemein.abbrechen')}
        </Button>
        <Button onClick={() => void speichern()} loading={sendet}>
          {t('allgemein.speichern')}
        </Button>
      </Group>
    </Stack>
  );
}

export function AngebotEditor() {
  const { t, i18n } = useTranslation();
  const { id = '' } = useParams();
  const location = useLocation();
  const hinweis = location.state as { angelegt?: string; dupliziert?: string } | null;
  const { hatEinesDerRechte } = useAuth();
  const ekSehen = hatEinesDerRechte(['preise.ek_sehen']);
  const darfBearbeiten = hatEinesDerRechte(['angebot.bearbeiten']);
  const geladen = useAnfrage(`angebot|${id}`, (signal) => angebotLaden(id, signal));
  const gruppen = useAnfrage(darfBearbeiten ? 'produktgruppen' : null, (signal) => produktgruppenLaden(signal));
  const [neu, setNeu] = useState<Angebot | null>(null);
  const [kopfBearbeiten, setKopfBearbeiten] = useState(false);
  const { definitionen: zusatzFelder, laden: felderLaden } = useFelddefinitionen('angebot');
  const [duplizieren, setDuplizieren] = useState(false);
  const [exportOffen, setExportOffen] = useState(false);
  const [versandOffen, setVersandOffen] = useState(false);
  const [versendetHinweis, setVersendetHinweis] = useState(false);
  const [exportDatei, setExportDatei] = useState<string | null>(null);
  const [ungespeichert, setUngespeichert] = useState(false);
  const [neuBerechnet, setNeuBerechnet] = useState<number[] | null>(null);

  const kandidat = neu && String(neu.id) === id && (!geladen.daten || neu.geaendert_am >= geladen.daten.geaendert_am) ? neu : geladen.daten;
  const a = kandidat && String(kandidat.id) === id ? kandidat : null;

  if (!a) {
    return (
      <Stack gap="md">
        <Seitenkopf titel={t('ansichten.angebotEditor.titel')} />
        <Fehlerhinweis fehler={geladen.fehler} />
        {geladen.laden && <Loader aria-label={t('allgemein.laden')} />}
        {fehlerCode(geladen.fehler) === 'nicht_gefunden' && (
          <Button component={Link} to="/angebote" variant="light" w="fit-content">
            {t('angebote.zurListe')}
          </Button>
        )}
      </Stack>
    );
  }

  const darf = darfBearbeiten && a.bearbeitbar;

  function uebernehmen(x: Angebot) {
    setNeu(x);
    setNeuBerechnet(Array.isArray(x.geaendert) ? x.geaendert : null);
    setUngespeichert(false);
  }

  return (
    <Stack gap="md" data-ansicht="angebotEditor">
      <Seitenkopf
        titel={t('angebote.titelMitNummer', { nummer: a.nummer })}
        aktionen={
          darfBearbeiten && a.positionen.length > 0 ? (
            <Group gap="xs" wrap="wrap">
              {VERSAND_STATUS.includes(a.status) && (
                <Button leftSection={<IconMail size={16} />} onClick={() => setVersandOffen(true)} disabled={ungespeichert}>
                  {a.status === 'versendet' ? t('angebote.versand.knopfErneut') : t('angebote.versand.knopf')}
                </Button>
              )}
              {EXPORT_STATUS.includes(a.status) && (
                <Button variant="light" leftSection={<IconFileExport size={16} />} onClick={() => setExportOffen(true)} disabled={ungespeichert}>
                  {t('angebote.export.knopf')}
                </Button>
              )}
              <Button variant="light" leftSection={<IconCopy size={16} />} onClick={() => setDuplizieren(true)}>
                {t('angebote.duplizieren.knopf')}
              </Button>
            </Group>
          ) : undefined
        }
      />
      {hinweis?.angelegt === a.nummer && (
        <Alert color="green" variant="light" role="status">
          {t('angebote.angelegt', { nummer: a.nummer })}
        </Alert>
      )}
      {hinweis?.dupliziert === a.nummer && a.vorlage_angebot && (
        <Alert color="green" variant="light" role="status">
          {t('angebote.duplizieren.erfolg', { nummer: a.nummer, vorlage: a.vorlage_angebot.nummer })}
        </Alert>
      )}
      <Group gap="xs" wrap="wrap">
        <AngebotStatusBadge status={a.status} abgelaufen={a.abgelaufen} />
        <Badge variant="outline" color="gray" style={{ textTransform: 'none' }}>
          {a.vertriebsweg.bezeichnung}
        </Badge>
        {a.lexware_nummer && (
          <Badge variant="outline" color="gray" style={{ textTransform: 'none' }}>
            {t('angebote.kopf.lexware', { nummer: a.lexware_nummer })}
          </Badge>
        )}
        {a.vorlage_angebot && (
          <Text size="sm" c="dimmed">
            {t('angebote.kopf.dupliziertAus')}{' '}
            <Anchor component={Link} to={`/angebote/${a.vorlage_angebot.id}`}>
              {a.vorlage_angebot.nummer}
            </Anchor>
          </Text>
        )}
      </Group>
      {!kopfBearbeiten ? (
        <Stack gap={4}>
          <Text size="sm">
            {t('angebote.felder.firma')}:{' '}
            <Anchor component={Link} to={`/firmen/${a.firma.id}`}>
              {a.firma.name}
            </Anchor>
            {a.ansprechpartner ? ` · ${a.ansprechpartner.name}` : ''}
          </Text>
          {a.projekt && (
            <Text size="sm">
              {t('angebote.felder.projekt')}:{' '}
              <Anchor component={Link} to={`/projekte/${a.projekt.id}`}>
                {a.projekt.nummer} · {a.projekt.name}
              </Anchor>
            </Text>
          )}
          <Text size="sm">
            {t('angebote.kopf.datumGueltig', {
              datum: datumAnzeigen(a.datum, i18n.language),
              gueltig: a.gueltig_bis ? datumAnzeigen(a.gueltig_bis, i18n.language) : '–',
            })}{' '}
            · {t('angebote.kopf.ersteller', { name: a.ersteller.name })}
          </Text>
          {a.einleitung && (
            <Text size="sm" style={{ whiteSpace: 'pre-wrap' }} c="dimmed">
              {a.einleitung}
            </Text>
          )}
          <ZusatzfelderAnzeige definitionen={zusatzFelder} laden={felderLaden} werte={a.zusatzfelder} inaktiv={a.zusatzfelder_inaktiv} fehlend={a.zusatzfelder_fehlend} />
          {darfBearbeiten && (
            <Button size="xs" variant="subtle" leftSection={<IconPencil size={14} />} w="fit-content" onClick={() => setKopfBearbeiten(true)}>
              {t('angebote.kopf.bearbeiten')}
            </Button>
          )}
        </Stack>
      ) : (
        <KopfFormular
          a={a}
          abbrechen={() => setKopfBearbeiten(false)}
          fertig={(x) => {
            uebernehmen(x);
            setKopfBearbeiten(false);
          }}
        />
      )}
      {versendetHinweis && a.status === 'versendet' && (
        <Alert color="green" variant="light" role="status" withCloseButton onClose={() => setVersendetHinweis(false)} data-testid="versand-erfolg">
          {t('angebote.versand.erfolg', { nummer: a.nummer })}
        </Alert>
      )}
      {exportDatei && (
        <Alert color="green" variant="light" role="status" withCloseButton onClose={() => setExportDatei(null)} data-testid="export-erfolg">
          {t('angebote.export.erfolg', { datei: exportDatei })}
        </Alert>
      )}
      {a.exportiert_am && (
        <Text size="sm" c="dimmed" data-testid="exportiert-am">
          {t('angebote.export.exportiertAm', { zeitpunkt: zeitpunktAnzeigen(a.exportiert_am, i18n.language) })}
        </Text>
      )}
      {!a.bearbeitbar && (
        <Alert color="gray" variant="light" role="note">
          {t('angebote.gesperrt')}
        </Alert>
      )}

      {/* [A-01] [B-01] Bestellungen zum Angebot; bei „angenommen“ Bestellung je Lieferant anlegen */}
      <AngebotBestellungen angebotId={a.id} status={a.status} bestellungen={a.bestellungen ?? []} darf={hatEinesDerRechte(['bestellung.bearbeiten'])} />
      <AngebotNachfass angebot={a} darf={darfBearbeiten} uebernehmen={uebernehmen} />

      <Kalkulation angebot={a} ekSehen={ekSehen} darf={darfBearbeiten} ungespeichert={ungespeichert} aktualisieren={() => {
        setNeu(null);
        geladen.neuLaden();
      }} />

      <Title order={2} size="h4">
        {t('angebote.pos.titel')}
      </Title>
      {neuBerechnet && (
        <Alert color="blue" variant="light" role="status" withCloseButton onClose={() => setNeuBerechnet(null)} data-testid="faktoren-angewendet">
          {neuBerechnet.length > 0 ? t('angebote.pos.neuBerechnet', { positionen: neuBerechnet.join(', ') }) : t('angebote.pos.nichtsNeuBerechnet')}
        </Alert>
      )}
      <Positionen
        key={`${a.id}|${a.geaendert_am}|${JSON.stringify(a.positionen)}`}
        angebot={a}
        ekSehen={ekSehen}
        darf={darf}
        produktgruppen={gruppen.daten ?? []}
        gespeichert={uebernehmen}
        geaendertMelden={setUngespeichert}
      />
      {/* [A-06] [R-02] beide Rechte nötig: angebot.bearbeiten UND preise.ek_sehen */}
      {darfBearbeiten && ekSehen && a.bearbeitbar && <LieferantenPdf angebot={a} />}
      {a.schlusstext && (
        <Text size="sm" style={{ whiteSpace: 'pre-wrap' }} c="dimmed">
          {a.schlusstext}
        </Text>
      )}
      <AngebotMails angebot={a} />
      {/* [T-06] [R-01] [R-02] Änderungen an Angebot und Positionen, nur mit protokoll.lesen; EK-Felder ohne preise.ek_sehen fehlen */}
      <AenderungenAbschnitt key={a.id} objekt="angebot" objektId={a.id} />
      {versandOffen && (
        <VersandDialog
          angebot={a}
          ekSehen={ekSehen}
          offen={versandOffen}
          schliessen={() => setVersandOffen(false)}
          versendet={(x) => {
            setVersandOffen(false);
            setVersendetHinweis(true);
            uebernehmen(x);
          }}
        />
      )}
      {exportOffen && (
        <ExportDialog
          angebot={a}
          ekSehen={ekSehen}
          offen={exportOffen}
          schliessen={() => setExportOffen(false)}
          exportiert={(datei) => {
            setExportOffen(false);
            setExportDatei(datei);
            // Die Antwort ist eine Datei: Angebot neu laden (exportiert_am, Positionen gesperrt)
            setNeu(null);
            geladen.neuLaden();
          }}
        />
      )}
      {duplizieren && <DuplizierenDialog angebot={a} ekSehen={ekSehen} offen={duplizieren} schliessen={() => setDuplizieren(false)} />}
    </Stack>
  );
}

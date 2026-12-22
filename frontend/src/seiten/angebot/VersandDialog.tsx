// [A-07] Angebot per E-Mail versenden (§12.12): Vorlage wählen (Standardvorlage vorgewählt), Empfänger aus den
// Ansprechpartnern der Firma, Vorschau (nur Text, kein HTML), optional das Lexware-PDF als Anhang.
// Das PDF lädt die Person hier mit angebot_id hoch (POST /dokumente, Kategorie angebot_pdf).
// Vorab: ohne Gültigkeitsdatum oder abgelaufen kein Versand. Fehler: 409 mindestmarge_freigabe_noetig (Gründe nur mit
// preise.ek_sehen, R-02), 409 abgelaufen, 409 bereits_versendet (erneut nur ausdrücklich), 422 empfaenger_fehlt,
// 422 platzhalter_unbekannt, 422 anhang_unbekannt, 503 mailversand_nicht_konfiguriert.
import { Alert, Button, Checkbox, FileButton, Group, List, Loader, Modal, NativeSelect, Paper, Stack, Text } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconSend, IconUpload } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { angebotVersenden, versandVorschau } from '../../api/angebote';
import { angebotDokumenteLaden, ansprechpartnerLaden, dokumentHochladen } from '../../api/crm';
import { textvorlagenLaden } from '../../api/prio2';
import type { Angebot } from '../../api/typenAngebot';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { PlatzhalterFehler } from '../../komponenten/PlatzhalterFehler';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { fehlerCode, fehlerDetails } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { grundText } from './Kalkulation';

/** Status, aus denen versendet werden kann (Erstversand entwurf/freigegeben, erneut aus versendet). */
export const VERSAND_STATUS = ['entwurf', 'freigegeben', 'versendet'];

/** Dokumentkategorie für das PDF aus Lexware (§12.12). */
const KATEGORIE_ANGEBOT_PDF = 'angebot_pdf';

export function VersandDialog({
  angebot,
  ekSehen,
  offen,
  schliessen,
  versendet,
}: {
  angebot: Angebot;
  ekSehen: boolean;
  offen: boolean;
  schliessen: () => void;
  versendet: (a: Angebot) => void;
}) {
  const { t } = useTranslation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const vorlagen = useAnfrage('textvorlagen|email|aktiv', (signal) => textvorlagenLaden('email', signal, true));
  const personen = useAnfrage(`versand-ap|${angebot.firma.id}`, (signal) => ansprechpartnerLaden(angebot.firma.id, signal));
  // Anhänge: Dokumente DIESES Angebots (GET /dokumente?angebot_id=), Kategorie angebot_pdf; Hochladen mit angebot_id
  const dokumente = useAnfrage(`versand-dok|${angebot.id}`, (signal) => angebotDokumenteLaden(angebot.id, signal));
  const [hochladen, setHochladen] = useState<{ laeuft: boolean; fehler: unknown }>({ laeuft: false, fehler: null });
  const liste = (vorlagen.daten ?? []).filter((v) => v.aktiv);
  const standard = liste.find((v) => v.ist_standard);
  const [vorlageWahl, setVorlageWahl] = useState<string | null>(null);
  const vorlageId = vorlageWahl ?? (standard ? String(standard.id) : liste[0] ? String(liste[0].id) : '');
  const [empfaenger, setEmpfaenger] = useState(angebot.ansprechpartner ? String(angebot.ansprechpartner.id) : '');
  const [anhaenge, setAnhaenge] = useState<number[]>([]);
  const [erneut, setErneut] = useState(false);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const schonVersendet = angebot.status === 'versendet';
  const ohneGueltigkeit = !angebot.gueltig_bis;
  const gesperrt = ohneGueltigkeit || angebot.abgelaufen;
  // Leere Auswahl heißt „Ansprechpartner des Angebots“; ohne ihn ist noch niemand gewählt: keine Vorschau, nur Hinweis.
  const keinEmpfaenger = !empfaenger && !angebot.ansprechpartner;
  const vorschau = useAnfrage(
    offen && !gesperrt && !keinEmpfaenger && vorlagen.daten !== null ? `versand-vorschau|${angebot.id}|${vorlageId}|${empfaenger}` : null,
    (signal) =>
      versandVorschau(angebot.id, { textvorlage_id: vorlageId ? Number(vorlageId) : null, an_beschaeftigung_id: empfaenger ? Number(empfaenger) : null }, signal),
  );
  const pdfs = (dokumente.daten?.eintraege ?? []).filter((d) => d.kategorie?.code === KATEGORIE_ANGEBOT_PDF);

  async function pdfHochladen(datei: File | null) {
    if (!datei) return;
    setHochladen({ laeuft: true, fehler: null });
    try {
      const d = await dokumentHochladen({ datei, angebot_id: angebot.id, kategorie: KATEGORIE_ANGEBOT_PDF, beschreibung: null });
      setAnhaenge((alt) => [...alt, d.id]);
      setHochladen({ laeuft: false, fehler: null });
      dokumente.neuLaden();
    } catch (err) {
      setHochladen({ laeuft: false, fehler: err });
    }
  }

  async function senden() {
    setSendet(true);
    setFehler(null);
    try {
      const a = await angebotVersenden(angebot.id, {
        textvorlage_id: vorlageId ? Number(vorlageId) : null,
        betreff: null,
        inhalt: null,
        an_beschaeftigung_id: empfaenger ? Number(empfaenger) : null,
        anhaenge,
        erneut: schonVersendet && erneut,
      });
      versendet(a);
    } catch (err) {
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  const code = fehlerCode(fehler);
  const details = fehlerDetails(fehler);
  const gruende = ekSehen && code === 'mindestmarge_freigabe_noetig' && Array.isArray(details.gruende) ? details.gruende.map(String) : [];
  const unterMarge = ekSehen && angebot.status === 'entwurf' && angebot.kalkulation.unter_mindestmarge === true;
  const brauchtErneut = schonVersendet || code === 'bereits_versendet';

  return (
    <Modal opened={offen} onClose={schliessen} title={t('angebote.versand.titel', { nummer: angebot.nummer })} centered size="lg" fullScreen={istHandy}>
      <Stack gap="sm" data-testid="versand-dialog">
        {ohneGueltigkeit && (
          <Alert color="orange" variant="light" role="alert" data-testid="versand-ohne-gueltigkeit">
            {t('angebote.versand.ohneGueltigkeit')}
          </Alert>
        )}
        {!ohneGueltigkeit && angebot.abgelaufen && (
          <Alert color="orange" variant="light" role="alert" data-testid="versand-abgelaufen">
            {t('angebote.versand.abgelaufen')}
          </Alert>
        )}
        {unterMarge && (
          <Alert color="orange" variant="light" role="note">
            {t('angebote.versand.unterMarge')}
          </Alert>
        )}
        <NativeSelect
          label={t('angebote.versand.vorlage')}
          data={
            liste.length > 0
              ? liste.map((v) => ({ value: String(v.id), label: v.ist_standard ? `${v.name} ${t('angebote.versand.standard')}` : v.name }))
              : [{ value: '', label: t('angebote.versand.keineVorlage') }]
          }
          value={vorlageId}
          onChange={(e) => setVorlageWahl(e.currentTarget.value)}
        />
        <NativeSelect
          label={t('angebote.versand.empfaenger')}
          data={[
            { value: '', label: angebot.ansprechpartner ? angebot.ansprechpartner.name : t('angebote.versand.empfaengerWaehlen') },
            ...(personen.daten ?? [])
              .filter((p) => p.aktuell && p.beschaeftigung_id !== angebot.ansprechpartner?.id)
              .map((p) => ({
                value: String(p.beschaeftigung_id),
                label: p.email ? `${p.person.name} <${p.email}>` : `${p.person.name} ${t('angebote.versand.ohneEmail')}`,
                disabled: !p.email,
              })),
          ]}
          value={empfaenger}
          onChange={(e) => setEmpfaenger(e.currentTarget.value)}
        />
        <Paper withBorder p="sm" radius="sm" data-testid="versand-vorschau">
          <Text size="xs" c="dimmed" mb={4}>
            {t('angebote.versand.vorschau')}
          </Text>
          {vorschau.laden && !vorschau.daten && <Loader size="xs" aria-label={t('allgemein.laden')} />}
          {vorschau.daten && (
            <Stack gap={4}>
              <Text size="sm">{t('angebote.versand.an', { an: vorschau.daten.an })}</Text>
              <Text size="sm" fw={600}>
                {vorschau.daten.betreff}
              </Text>
              <Text size="sm" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                {vorschau.daten.text}
              </Text>
            </Stack>
          )}
          {vorschau.fehler !== null && <PlatzhalterFehler fehler={vorschau.fehler} />}
          {gesperrt && <Text size="sm" c="dimmed">{t('angebote.versand.keineVorschau')}</Text>}
          {!gesperrt && keinEmpfaenger && (
            <Text size="sm" c="dimmed" data-testid="versand-empfaenger-waehlen">
              {t('angebote.versand.empfaengerFehltHinweis')}
            </Text>
          )}
        </Paper>
        <Stack gap={4}>
          <Text size="sm" fw={500}>
            {t('angebote.versand.anhang')}
          </Text>
          {pdfs.length === 0 && (
            <Text size="xs" c="dimmed">
              {t('angebote.versand.keinPdf')}
            </Text>
          )}
          <FileButton onChange={(f) => void pdfHochladen(f)} accept="application/pdf">
            {(props) => (
              <Button {...props} size="xs" variant="light" leftSection={<IconUpload size={14} />} loading={hochladen.laeuft} w="fit-content">
                {t('angebote.versand.pdfHochladen')}
              </Button>
            )}
          </FileButton>
          <Fehlerhinweis fehler={hochladen.fehler} />
          {pdfs.map((d) => (
              <Checkbox
                key={d.id}
                label={d.dateiname}
                checked={anhaenge.includes(d.id)}
                onChange={(e) => {
                  const an = e.currentTarget.checked;
                  setAnhaenge((alt) => (an ? [...alt, d.id] : alt.filter((x) => x !== d.id)));
                }}
              />
            ))}
        </Stack>
        {brauchtErneut && (
          <Alert color="orange" variant="light" role="alert" data-testid="versand-erneut">
            <Stack gap={6}>
              <Text size="sm">{t('angebote.versand.schonVersendet')}</Text>
              <Checkbox label={t('angebote.versand.erneutBestaetigen')} checked={erneut} onChange={(e) => setErneut(e.currentTarget.checked)} />
            </Stack>
          </Alert>
        )}
        {code === 'mindestmarge_freigabe_noetig' && (
          <Alert color="orange" variant="light" role="alert" title={t('fehler.api.mindestmarge_freigabe_noetig')} data-testid="versand-mindestmarge">
            <Text size="sm">{t('angebote.versand.mindestmargeHinweis')}</Text>
            {gruende.length > 0 && (
              <List size="sm" mt={4}>
                {gruende.map((g) => (
                  <List.Item key={g}>{grundText(t, g)}</List.Item>
                ))}
              </List>
            )}
          </Alert>
        )}
        {code === 'abgelaufen' && (
          <Alert color="orange" variant="light" role="alert">
            {t('angebote.versand.abgelaufen')}
          </Alert>
        )}
        {code !== 'mindestmarge_freigabe_noetig' && code !== 'abgelaufen' && code !== 'bereits_versendet' && <PlatzhalterFehler fehler={fehler} />}
        <Group justify="flex-end">
          <Button variant="default" onClick={schliessen}>
            {t('allgemein.abbrechen')}
          </Button>
          <Button leftSection={<IconSend size={16} />} onClick={() => void senden()} loading={sendet} disabled={gesperrt || (brauchtErneut && !erneut)}>
            {brauchtErneut ? t('angebote.versand.erneutSenden') : t('angebote.versand.senden')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

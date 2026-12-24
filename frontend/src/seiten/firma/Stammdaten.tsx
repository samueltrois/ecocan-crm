// [K-01] [K-06] [K-08] [K-11] [K-12] Stammdaten anzeigen und bearbeiten (PATCH, nur geänderte Felder).
// [R-03] Eigene Felder anzeigen (inaktive grau, fehlende Pflichtangaben) und bearbeiten (nur geänderte Schlüssel).
// [K-02] PATCH prüft doppelte UID/FN/Gemeinde erneut -> Sperre mit Treffern.
import { Alert, Anchor, Button, Group, SimpleGrid, Stack, Text } from '@mantine/core';
import { IconCheck, IconPencil } from '@tabler/icons-react';
import { useState, type FormEvent, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useWaehlen } from '../../telefon/kontext';
import { Link } from 'react-router';
import { firmaAendern } from '../../api/crm';
import type { FirmaAusgabe } from '../../api/typen';
import { useAuth } from '../../auth/kontext';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import {
  aenderungen,
  FirmaFormular,
  pflichtfelderPruefen,
  werteAusFirma,
  type FirmaWerte,
} from '../../komponenten/FirmaFormular';
import { Trefferliste, trefferAusDetails } from '../../komponenten/Trefferliste';
import { ZusatzfelderAnzeige, ZusatzfelderEingabe } from '../../komponenten/Zusatzfelder';
import { useZusatzfelderFormular } from '../../werkzeuge/zusatzfelder';
import { datumAnzeigen } from '../../werkzeuge/datum';
import { fehlerCode, fehlerDetails, feldFehler } from '../../werkzeuge/fehler';

function Feld({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Stack gap={0}>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text size="sm" component="div">
        {children || '–'}
      </Text>
    </Stack>
  );
}

export function Stammdaten({ firma, gespeichert }: { firma: FirmaAusgabe; gespeichert: () => void }) {
  const { t, i18n } = useTranslation();
  const waehlen = useWaehlen();
  const { hatEinesDerRechte } = useAuth();
  const darfBearbeiten = hatEinesDerRechte(['firma.bearbeiten']);
  const [werte, setWerte] = useState<FirmaWerte | null>(null);
  const [pflicht, setPflicht] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState(false);
  const [erfolg, setErfolg] = useState(false);
  const zusatz = useZusatzfelderFormular('firma', firma.zusatzfelder);

  async function speichern(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!werte) return;
    const p = pflichtfelderPruefen(werte);
    setPflicht(p);
    if (Object.keys(p).length > 0) return;
    const zf = zusatz.fuerAenderung(firma.zusatzfelder);
    if (!zf.ok) return;
    const diff = { ...aenderungen(werteAusFirma(firma), werte), ...(zf.diff ? { zusatzfelder: zf.diff } : {}) };
    if (Object.keys(diff).length === 0) {
      setWerte(null);
      return;
    }
    setSendet(true);
    setFehler(null);
    try {
      await firmaAendern(firma.id, diff);
      setWerte(null);
      zusatz.zuruecksetzen();
      setErfolg(true);
      gespeichert();
    } catch (err) {
      zusatz.serverFehler(t, err);
      setFehler(err);
    } finally {
      setSendet(false);
    }
  }

  if (werte) {
    const code = fehlerCode(fehler);
    const feldfehler: Record<string, string> = { ...feldFehler(fehler) };
    for (const [feld, schluessel] of Object.entries(pflicht)) feldfehler[feld] = t(schluessel);
    const sperre = code?.startsWith('dublette_') ? trefferAusDetails(fehlerDetails(fehler)) : [];
    return (
      <form onSubmit={(e) => void speichern(e)} noValidate>
        <Stack gap="md" maw={900}>
          <FirmaFormular werte={werte} setzen={(a) => setWerte({ ...werte, ...a })} feldfehler={feldfehler} />
          <ZusatzfelderEingabe definitionen={zusatz.definitionen} eingabe={zusatz.eingabe} setzen={zusatz.setzen} fehler={zusatz.fehler} />
          <Fehlerhinweis fehler={fehler}>
            {sperre.length > 0 && <Trefferliste treffer={sperre} testId="dubletten-treffer" />}
          </Fehlerhinweis>
          <Group justify="flex-end">
            <Button
              variant="default"
              onClick={() => {
                setWerte(null);
                setFehler(null);
                zusatz.zuruecksetzen();
              }}
            >
              {t('allgemein.abbrechen')}
            </Button>
            <Button type="submit" loading={sendet}>
              {t('allgemein.speichern')}
            </Button>
          </Group>
        </Stack>
      </form>
    );
  }

  const adresse = [firma.strasse, [firma.plz, firma.ort].filter(Boolean).join(' '), firma.land].filter(Boolean).join(', ');
  return (
    <Stack gap="md">
      {erfolg && (
        <Alert color="green" variant="light" icon={<IconCheck size={18} />} role="status" withCloseButton onClose={() => setErfolg(false)}>
          {t('firmaDetail.gespeichert')}
        </Alert>
      )}
      {darfBearbeiten && (
        <Button
          leftSection={<IconPencil size={18} />}
          variant="light"
          w="fit-content"
          onClick={() => {
            setErfolg(false);
            setWerte(werteAusFirma(firma));
          }}
        >
          {t('firmaDetail.stammdatenBearbeiten')}
        </Button>
      )}
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="md">
        <Feld label={t('firmaFormular.status')}>{firma.status.bezeichnung}</Feld>
        <Feld label={t('firmaFormular.naechsterKontakt')}>{datumAnzeigen(firma.naechster_kontakt, i18n.language)}</Feld>
        <Feld label={t('firmaFormular.typen')}>{firma.typen.map((x) => x.bezeichnung).join(', ')}</Feld>
        <Feld label={t('firmaFormular.klassifizierung')}>{firma.klassifizierung?.bezeichnung}</Feld>
        <Feld label={t('firmaFormular.leadQuelle')}>{firma.lead_quelle?.bezeichnung}</Feld>
        <Feld label={t('firmaFormular.konzern')}>
          {firma.konzern && (
            <Anchor component={Link} to={`/konzerne/${firma.konzern.id}`}>
              {firma.konzern.name}
            </Anchor>
          )}
        </Feld>
        <Feld label={t('firmaFormular.uid')}>{firma.uid}</Feld>
        <Feld label={t('firmaFormular.firmenbuchnummer')}>{firma.firmenbuchnummer}</Feld>
        <Feld label={t('firmaDetail.gemeinde')}>{firma.ist_gemeinde ? t('allgemein.ja') : t('allgemein.nein')}</Feld>
        <Feld label={t('firmaDetail.adresse')}>{adresse}</Feld>
        <Feld label={t('firmaFormular.telefon')}>{firma.telefon && <Anchor href={`tel:${firma.telefon}`} onClick={(ev) => waehlen(ev, firma.telefon ?? '', { firma_id: firma.id, name: firma.name })}>{firma.telefon}</Anchor>}</Feld>
        <Feld label={t('firmaFormular.email')}>{firma.email && <Anchor href={`mailto:${firma.email}`}>{firma.email}</Anchor>}</Feld>
        <Feld label={t('firmaFormular.website')}>
          {firma.website && (
            <Anchor href={/^https?:\/\//.test(firma.website) ? firma.website : `https://${firma.website}`} target="_blank" rel="noopener noreferrer">
              {firma.website}
            </Anchor>
          )}
        </Feld>
        <Feld label={t('firmaDetail.betreuer')}>{firma.betreuer ? `${firma.betreuer.name} (${firma.betreuer.kuerzel})` : ''}</Feld>
      </SimpleGrid>
      <ZusatzfelderAnzeige definitionen={zusatz.definitionen} laden={zusatz.laden} werte={firma.zusatzfelder} inaktiv={firma.zusatzfelder_inaktiv} fehlend={firma.zusatzfelder_fehlend} />
    </Stack>
  );
}

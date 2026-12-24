// [K-04] Freigaben: offene Firmenvorschläge freigeben oder ablehnen (mit Kommentar).
// Beim Freigeben gelten dieselben Prüfungen wie beim Anlegen: [K-02] harte Sperre, [K-03] ähnliche
// Firmen müssen von der entscheidenden Person ausdrücklich bestätigt werden.
// [K-21] [K-04] Ansprechpartner aus Sprachnotiz/MCP: person_anlage und person_aenderung (FreigabePerson.tsx).
// [R-03] [P-07] Neue Auswahlwerte (auswahlwert_anlage, FreigabeAuswahlwert.tsx).
import { Alert, Anchor, Badge, Button, Card, Checkbox, Group, Loader, SegmentedControl, Stack, Text, Textarea } from '@mantine/core';
import { IconCheck, IconX } from '@tabler/icons-react';
import { useMediaQuery } from '@mantine/hooks';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useSearchParams } from 'react-router';
import { aehnlicheFirmen, freigabeEntscheiden, freigabeLaden, freigabenLaden } from '../api/crm';
import type { AehnlicheFirma, FreigabeAusgabe, FreigabeStatus } from '../api/typen';
import { useAuth } from '../auth/kontext';
import { Fehlerhinweis } from '../komponenten/Fehlerhinweis';
import { Seitenblaettern } from '../komponenten/Seitenblaettern';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { Trefferliste, trefferAusDetails } from '../komponenten/Trefferliste';
import { useAuswahl } from '../werkzeuge/auswahlKontext';
import { datumAnzeigen, zeitpunktAnzeigen } from '../werkzeuge/datum';
import { fehlerCode, fehlerDetails } from '../werkzeuge/fehler';
import { useAnfrage } from '../werkzeuge/useAnfrage';
import { HANDY_MEDIA_QUERY } from '../layout/navigation';
import { AuswahlwertFreigabeKarte } from './FreigabeAuswahlwert';
import { KiAngebotFreigabeKarte } from './FreigabeKiAngebot';
import { MindestmargeFreigabeKarte } from './FreigabeMindestmarge';
import { PersonFreigabeKarte } from './FreigabePerson';
import { STATUS_SCHLUESSEL, Zeile } from '../komponenten/FreigabeTeile';

const PRO_SEITE = 20;

function Entscheidung({
  freigabe,
  fertig,
  veraltet,
}: {
  freigabe: FreigabeAusgabe;
  fertig: (f: FreigabeAusgabe) => void;
  veraltet: () => void;
}) {
  const { t } = useTranslation();
  const name = String(freigabe.daten.name ?? '');
  const [kommentar, setKommentar] = useState('');
  const [bestaetigt, setBestaetigt] = useState(false);
  const [serverTreffer, setServerTreffer] = useState<AehnlicheFirma[]>([]);
  const [fehler, setFehler] = useState<unknown>(null);
  const [sendet, setSendet] = useState<'freigeben' | 'ablehnen' | null>(null);
  const aehnliche = useAnfrage(name.length >= 2 ? `aehnliche|${name}` : null, (signal) => aehnlicheFirmen(name, signal));

  const treffer = serverTreffer.length > 0 ? serverTreffer : aehnliche.fehler ? [] : (aehnliche.daten?.treffer ?? []);
  const code = fehlerCode(fehler);
  const sperre = code?.startsWith('dublette_') ? trefferAusDetails(fehlerDetails(fehler)) : [];

  async function entscheiden(entscheidung: 'freigeben' | 'ablehnen') {
    setSendet(entscheidung);
    setFehler(null);
    try {
      const ergebnis = await freigabeEntscheiden(freigabe.id, {
        entscheidung,
        kommentar: kommentar.trim() || null,
        aehnliche_bestaetigt: bestaetigt,
      });
      fertig(ergebnis);
    } catch (err) {
      if (fehlerCode(err) === 'freigabe_entschieden') {
        veraltet();
        return;
      }
      if (fehlerCode(err) === 'aehnliche_firmen') {
        setServerTreffer(trefferAusDetails(fehlerDetails(err)));
        setBestaetigt(false);
      }
      setFehler(err);
    } finally {
      setSendet(null);
    }
  }

  return (
    <Stack gap="xs">
      {aehnliche.laden && <Loader size="xs" />}
      {aehnliche.fehler !== null && serverTreffer.length === 0 && (
        <Fehlerhinweis fehler={aehnliche.fehler}>
          <Text size="sm">{t('firmaAnlegen.aehnlicheFehler')}</Text>
        </Fehlerhinweis>
      )}
      {treffer.length > 0 && (
        <Stack gap={4} data-testid="freigabe-aehnliche">
          <Text size="sm" fw={600} c="orange.8">
            {t('firmaAnlegen.aehnlicheGefunden', { count: treffer.length })}
          </Text>
          <Trefferliste treffer={treffer} />
          <Checkbox
            label={t('freigaben.bestaetigen')}
            checked={bestaetigt}
            onChange={(e) => setBestaetigt(e.currentTarget.checked)}
          />
        </Stack>
      )}
      <Textarea
        label={t('freigaben.kommentar')}
        autosize
        minRows={2}
        value={kommentar}
        onChange={(e) => setKommentar(e.currentTarget.value)}
      />
      {fehler !== null && (
        <Fehlerhinweis fehler={fehler}>{sperre.length > 0 && <Trefferliste treffer={sperre} />}</Fehlerhinweis>
      )}
      <Group gap="xs">
        <Button
          color="green"
          leftSection={<IconCheck size={18} />}
          onClick={() => void entscheiden('freigeben')}
          loading={sendet === 'freigeben'}
          disabled={sendet !== null || aehnliche.laden || (treffer.length > 0 && !bestaetigt)}
        >
          {t('freigaben.freigeben')}
        </Button>
        <Button
          color="red"
          variant="light"
          leftSection={<IconX size={18} />}
          onClick={() => void entscheiden('ablehnen')}
          loading={sendet === 'ablehnen'}
          disabled={sendet !== null}
        >
          {t('freigaben.ablehnen')}
        </Button>
      </Group>
    </Stack>
  );
}

function FirmaFreigabeKarte({
  f,
  fertig,
  veraltet,
}: {
  f: FreigabeAusgabe;
  fertig: (f: FreigabeAusgabe) => void;
  veraltet: () => void;
}) {
  const { t, i18n } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const auswahl = useAuswahl();
  const d = f.daten;
  // Solange die Listen unterwegs sind, Ladetext statt der Codes; leere Angaben bleiben leer.
  const wert = (liste: string, code: string | null | undefined) => (code && auswahl.erstLaden ? t('allgemein.laden') : auswahl.bezeichnung(liste, code));
  const codes = Array.isArray(d.typen) ? d.typen.map(String) : [];
  const typen = auswahl.erstLaden ? wert('firmentyp', codes[0]) : codes.map((c) => wert('firmentyp', c)).join(', ');
  const darfEntscheiden = f.status === 'offen' && hatEinesDerRechte([f.erforderliches_recht]);

  return (
    <Card withBorder padding="sm" radius="md" data-testid="freigabe" data-freigabe-id={f.id}>
      <Stack gap="xs">
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Text fw={600} size="lg" style={{ wordBreak: 'break-word' }}>
            {String(d.name ?? '')}
          </Text>
          <Badge variant="light" color={f.status === 'offen' ? 'orange' : f.status === 'freigegeben' ? 'green' : 'gray'}>
            {t(STATUS_SCHLUESSEL[f.status])}
          </Badge>
        </Group>
        <Text size="sm" c="dimmed">
          {t('freigaben.beantragt', {
            name: f.beantragt_von?.name ?? '',
            zeitpunkt: zeitpunktAnzeigen(f.beantragt_am, i18n.language),
          })}
        </Text>
        <Stack gap={0}>
          <Zeile label={t('firmaFormular.status')} wert={wert('kundenstatus', d.status)} />
          <Zeile label={t('firmaFormular.naechsterKontakt')} wert={datumAnzeigen(d.naechster_kontakt, i18n.language)} />
          <Zeile label={t('firmaFormular.typen')} wert={typen} />
          <Zeile label={t('firmaFormular.uid')} wert={d.uid} />
          <Zeile label={t('firmaFormular.firmenbuchnummer')} wert={d.firmenbuchnummer} />
          <Zeile label={t('firmaDetail.adresse')} wert={[d.strasse, [d.plz, d.ort].filter(Boolean).join(' ')].filter(Boolean).join(', ')} />
          <Zeile label={t('firmaFormular.telefon')} wert={d.telefon} />
          <Zeile label={t('firmaFormular.leadQuelle')} wert={wert('lead_quelle', d.lead_quelle)} />
        </Stack>
        {f.status !== 'offen' && (
          <Text size="sm">
            {t('freigaben.entschieden', {
              name: f.entschieden_von?.name ?? '',
              zeitpunkt: zeitpunktAnzeigen(f.entschieden_am, i18n.language),
            })}
            {f.kommentar ? ` – ${f.kommentar}` : ''}
          </Text>
        )}
        {f.status === 'freigegeben' && f.ergebnis_tabelle === 'firma' && f.ergebnis_id !== null && (
          <Anchor component={Link} to={`/firmen/${f.ergebnis_id}`} size="sm">
            {t('freigaben.zurFirma')}
          </Anchor>
        )}
        {darfEntscheiden && <Entscheidung freigabe={f} fertig={fertig} veraltet={veraltet} />}
      </Stack>
    </Card>
  );
}

/** Typen, die diese Ansicht anzeigt; Standard = erster Typ, den die Person entscheiden darf. */
const TYPEN = [
  { typ: 'firma_anlage', recht: 'firma.anlegen', schluessel: 'freigaben.typ.firma_anlage', hinweis: 'freigaben.hinweis' },
  { typ: 'person_anlage', recht: 'person.freigeben', schluessel: 'freigaben.typ.person_anlage', hinweis: 'freigaben.hinweisPerson' },
  { typ: 'person_aenderung', recht: 'person.freigeben', schluessel: 'freigaben.typ.person_aenderung', hinweis: 'freigaben.hinweisPerson' },
  // [R-03] [P-07] neue Auswahlwerte, z. B. Mitbewerber
  { typ: 'auswahlwert_anlage', recht: 'felder.verwalten', schluessel: 'freigaben.typ.auswahlwert_anlage', hinweis: 'freigaben.hinweisAuswahlwert' },
  // [A-03] Angebote unter der Mindestmarge
  { typ: 'mindestmarge', recht: 'angebot.marge_freigeben', schluessel: 'freigaben.typ.mindestmarge', hinweis: 'freigaben.hinweisMindestmarge' },
  // [A-06] Positionen aus Lieferanten-PDF (sichtbar mit angebot.bearbeiten, entscheiden zusätzlich mit preise.ek_sehen)
  { typ: 'ki_angebot', recht: 'angebot.bearbeiten', schluessel: 'freigaben.typ.ki_angebot', hinweis: 'freigaben.hinweisKiAngebot' },
] as const;

function FreigabeKarte(props: { f: FreigabeAusgabe; fertig: (f: FreigabeAusgabe) => void; veraltet: () => void }) {
  if (props.f.typ === 'auswahlwert_anlage') {
    return <AuswahlwertFreigabeKarte {...props} />;
  }
  if (props.f.typ === 'mindestmarge') {
    return <MindestmargeFreigabeKarte {...props} />;
  }
  if (props.f.typ === 'ki_angebot') {
    return <KiAngebotFreigabeKarte {...props} />;
  }
  return props.f.typ === 'person_anlage' || props.f.typ === 'person_aenderung' ? (
    <PersonFreigabeKarte {...props} />
  ) : (
    <FirmaFreigabeKarte {...props} />
  );
}

export function Freigaben() {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [suchParameter, setSuchParameter] = useSearchParams();
  // [A-06] /freigaben?typ=ki_angebot&id=12: direkt eine Freigabe (z. B. aus 409 pdf_vorhanden im Angebot)
  const einzelId = Number(suchParameter.get('id')) || null;
  const [typ, setTyp] = useState<string>(() => {
    // z. B. /freigaben?typ=mindestmarge aus dem Angebot [A-03]
    const gewuenscht = TYPEN.find((x) => x.typ === suchParameter.get('typ'));
    return (gewuenscht ?? TYPEN.find((x) => hatEinesDerRechte([x.recht])) ?? TYPEN[0]).typ;
  });
  const typInfo = TYPEN.find((x) => x.typ === typ) ?? TYPEN[0];
  const [status, setStatus] = useState<FreigabeStatus>('offen');
  const [seite, setSeite] = useState(1);
  const [meldung, setMeldung] = useState<FreigabeAusgabe | null>(null);
  const [veraltetHinweis, setVeraltetHinweis] = useState(false);
  const liste = useAnfrage(einzelId ? null : `freigaben|${typ}|${status}|${seite}`, (signal) =>
    freigabenLaden({ status, typ, seite, pro_seite: PRO_SEITE }, signal),
  );
  const einzel = useAnfrage(einzelId ? `freigabe|${einzelId}` : null, (signal) => freigabeLaden(einzelId as number, signal));
  const eintraege = einzelId ? (einzel.daten ? [einzel.daten] : []) : (liste.daten?.eintraege ?? []);
  const aktuell = einzelId ? einzel : liste;

  function alleZeigen() {
    setSuchParameter((alt) => {
      const neu = new URLSearchParams(alt);
      neu.delete('id');
      return neu;
    });
  }

  return (
    <Stack gap="md" data-ansicht="freigaben">
      <Seitenkopf titel={t('ansichten.freigaben.titel')} />
      <SegmentedControl
        value={typ}
        onChange={(v) => {
          setTyp(v);
          setSeite(1);
          setMeldung(null);
          if (einzelId) alleZeigen();
        }}
        data={TYPEN.map((x) => ({ value: x.typ, label: t(x.schluessel) }))}
        aria-label={t('freigaben.typFilter')}
        maw={640}
        fullWidth
        orientation={istHandy ? 'vertical' : 'horizontal'}
      />
      <Text size="sm" c="dimmed">
        {t(typInfo.hinweis)}
      </Text>
      <SegmentedControl
        value={status}
        onChange={(v) => {
          setStatus(v as FreigabeStatus);
          setSeite(1);
          if (einzelId) alleZeigen();
        }}
        data={[
          { value: 'offen', label: t('freigaben.status.offen') },
          { value: 'freigegeben', label: t('freigaben.status.freigegeben') },
          { value: 'abgelehnt', label: t('freigaben.status.abgelehnt') },
        ]}
        aria-label={t('freigaben.filter')}
        maw={480}
      />
      {meldung && (
        <Alert color="green" variant="light" role="status" withCloseButton onClose={() => setMeldung(null)}>
          {meldung.status === 'freigegeben'
            ? meldung.ergebnis_tabelle === 'beschaeftigung'
              ? t('freigaben.personFreigegeben', { name: String(meldung.daten.name ?? '') })
              : meldung.typ === 'auswahlwert_anlage'
                ? t('freigaben.auswahlwert.freigegeben', { name: String(meldung.daten.bezeichnung ?? '') })
                : meldung.typ === 'mindestmarge'
                  ? t('freigaben.mindestmarge.freigegeben', { nummer: String(meldung.bezug?.nummer ?? meldung.daten.angebot_nummer ?? '') })
                  : meldung.typ === 'ki_angebot'
                    ? t('freigaben.ki.freigegebenMeldung', { nummer: String(meldung.bezug?.nummer ?? '') })
                    : t('freigaben.wurdeFreigegeben', { name: String(meldung.daten.name ?? '') })
            : t('freigaben.wurdeAbgelehnt', {
                name: String(meldung.daten.name ?? meldung.daten.bezeichnung ?? meldung.bezug?.nummer ?? meldung.daten.angebot_nummer ?? ''),
              })}{' '}
          {meldung.status === 'freigegeben' && meldung.ergebnis_tabelle === 'firma' && meldung.ergebnis_id !== null && (
            <Anchor component={Link} to={`/firmen/${meldung.ergebnis_id}`}>
              {t('freigaben.zurFirma')}
            </Anchor>
          )}
          {meldung.status === 'freigegeben' && meldung.ergebnis_tabelle === 'angebot' && meldung.ergebnis_id !== null && (
            <Anchor component={Link} to={`/angebote/${meldung.ergebnis_id}`}>
              {t('freigaben.ki.zumAngebot')}
            </Anchor>
          )}
          {meldung.status === 'freigegeben' && meldung.ergebnis_tabelle === 'beschaeftigung' && typeof meldung.daten.firma_id === 'number' && (
            <Anchor component={Link} to={`/firmen/${meldung.daten.firma_id}?abschnitt=ansprechpartner`}>
              {t('freigaben.zuDenAnsprechpartnern')}
            </Anchor>
          )}
        </Alert>
      )}
      {veraltetHinweis && (
        <Alert color="orange" variant="light" role="alert" withCloseButton onClose={() => setVeraltetHinweis(false)}>
          {t('fehler.api.freigabe_entschieden')}
        </Alert>
      )}
      {einzelId && (
        <Group gap="xs" data-testid="freigabe-einzeln">
          <Text size="sm" c="dimmed">
            {t('freigaben.einzeln')}
          </Text>
          <Button size="compact-sm" variant="subtle" onClick={alleZeigen}>
            {t('freigaben.alleZeigen')}
          </Button>
        </Group>
      )}
      <Fehlerhinweis fehler={aktuell.fehler} />
      {aktuell.laden && !aktuell.daten && <Loader aria-label={t('allgemein.laden')} />}
      {!einzelId && liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('freigaben.leer')}</Text>}
      <Stack gap="sm">
        {eintraege.map((f) => (
          <FreigabeKarte
            key={f.id}
            f={f}
            fertig={(ergebnis) => {
              setVeraltetHinweis(false);
              setMeldung(ergebnis);
              aktuell.neuLaden();
            }}
            veraltet={() => {
              setMeldung(null);
              setVeraltetHinweis(true);
              aktuell.neuLaden();
            }}
          />
        ))}
      </Stack>
      {!einzelId && liste.daten && <Seitenblaettern gesamt={liste.daten.gesamt} seite={seite} proSeite={PRO_SEITE} aendern={setSeite} />}
    </Stack>
  );
}

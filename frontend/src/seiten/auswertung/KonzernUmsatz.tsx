// [K-06] [W-02] Kachel „Konzernumsatz“ in Konzern-Detail (§15.5, Vertrag W4):
// GET /auswertungen/umsatz-marge?gruppe=konzern&konzern_id=… (eine Zeile = Konzernumsatz, nicht gespeichert) und
// ?gruppe=kunde&konzern_id=… (je sichtbarer Gesellschaft) für das gewählte Geschäftsjahr.
// [R-02] Ohne Auswertungsrecht keine Abfrage und keine Kachel; antwortet der Server 403, fehlt die Kachel ebenfalls.
// Ohne firma.lesen_alle zählen nur die sichtbaren Gesellschaften (Hinweis aus nur_sichtbare_firmen).
import { Card, Group, Loader, Stack, Text, Title } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { umsatzMargeLaden, type UmsatzZeile } from '../../api/auswertungen';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { fehlerCode } from '../../werkzeuge/fehler';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { groesseAusBasis } from './IstSoll';
import { RechnungsmargeWert } from './Rechnungsmarge';
import { GjWahl, Kacheln, Kennzahl, KopfHinweise, laufendesGj, useAuswertungRechte, useFormat, type Spalte, AuswertungTabelle } from './teile';
import { hatEk, UmsatzZeileName, useWerteSpalten } from './UmsatzMarge';

export function KonzernUmsatz({ konzernId }: { konzernId: string }) {
  const { t } = useTranslation();
  const f = useFormat();
  const rechte = useAuswertungRechte();
  const [gj, setGj] = useState(laufendesGj);
  const darf = rechte.irgendeins && konzernId !== '';
  const konzern = useAnfrage(darf ? `konzernumsatz|${konzernId}|${gj}` : null, (signal) =>
    umsatzMargeLaden({ gruppe: 'konzern', konzern_id: Number(konzernId), gj }, signal),
  );
  const firmen = useAnfrage(darf ? `konzernumsatz-firmen|${konzernId}|${gj}` : null, (signal) =>
    umsatzMargeLaden({ gruppe: 'kunde', konzern_id: Number(konzernId), gj, pro_seite: 200 }, signal),
  );
  const d = konzern.daten;
  const mitEk = d ? d.ek_sichtbar && hatEk(d.summe) : false;
  const werte = useWerteSpalten<UmsatzZeile>(d?.ist_basis ?? 'auftragseingang', mitEk);
  if (!darf || fehlerCode(konzern.fehler) === 'keine_berechtigung') return null;
  const g = d ? groesseAusBasis(d.ist_basis) : 'auftragseingang';
  const spalten: Spalte<UmsatzZeile>[] = [{ schluessel: 'name', titel: t('auswertung.konzern.gesellschaft'), wert: (z) => <UmsatzZeileName z={z} /> }, ...werte];
  const gesellschaften = firmen.daten?.eintraege ?? [];

  return (
    <Card withBorder padding="md" radius="md" data-testid="konzernumsatz">
      <Stack gap="sm">
        <Group justify="space-between" wrap="wrap" align="flex-end">
          <Title order={2} size="h4">
            {t('auswertung.konzern.titel')}
          </Title>
          <GjWahl gj={gj} aendern={setGj} />
        </Group>
        <Fehlerhinweis fehler={konzern.fehler} />
        {konzern.laden && !d && <Loader size="sm" aria-label={t('allgemein.laden')} />}
        {d && (
          <>
            <KopfHinweise kopf={d} />
            <Kacheln spalten={mitEk ? 3 : 2}>
              <Kennzahl
                testId="konzernumsatz-ist"
                titel={t(g === 'auftragseingang' ? 'auswertung.groesse.auftragseingang' : 'auswertung.groesse.umsatz_rechnung')}
                wert={f.euro(d.summe.ist)}
                zusatz={t('auswertung.konzern.anzahlGesellschaften', { count: gesellschaften.filter((z) => z.art === 'eintrag').length })}
              />
              <Kennzahl
                testId="konzernumsatz-andere"
                titel={t(g === 'auftragseingang' ? 'auswertung.groesse.umsatz_rechnung' : 'auswertung.groesse.auftragseingang')}
                wert={f.euro(g === 'auftragseingang' ? d.summe.umsatz_rechnung : d.summe.auftragseingang)}
              />
              {mitEk && (
                <Kennzahl
                  testId="konzernumsatz-marge"
                  titel={t('auswertung.spalten.margeBestellung')}
                  wert={f.euro(d.summe.marge_bestellung_eur)}
                  zusatz={
                    <>
                      {f.pct(d.summe.marge_bestellung_pct)} · {t('auswertung.konzern.margeRechnung')} <RechnungsmargeWert w={d.summe} />
                    </>
                  }
                />
              )}
            </Kacheln>
            <Fehlerhinweis fehler={firmen.fehler} />
            {firmen.daten && gesellschaften.length === 0 && <Text c="dimmed">{t('auswertung.konzern.keineUmsaetze')}</Text>}
            {gesellschaften.length > 0 && (
              <AuswertungTabelle
                spalten={spalten}
                zeilen={gesellschaften}
                schluessel={(z, i) => `${z.kunde?.id ?? z.art}|${i}`}
                zeilenTestId="konzernumsatz-firma"
                summe={{ art: 'summe', ...d.summe }}
                summeTitel={t('auswertung.konzern.summe')}
                minBreite={mitEk ? 1200 : 720}
              />
            )}
          </>
        )}
      </Stack>
    </Card>
  );
}

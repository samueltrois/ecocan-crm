// Auswertungen (/auswertungen, §15.10) mit Reitern [W-01] [W-02] [P-09] [P-16] [R-02] [T-01]:
// Übersicht (Kacheln, Pipeline-Ampel), Ist-Soll, Umsatz & Marge, Referenzliste.
// Der Reiter steht in der Adresse (?reiter=…), damit man ihn verlinken kann. Nur der gewählte Reiter lädt Daten.
// Die Rechte (auswertung.alle / auswertung.eigene) prüft der Server; die Oberfläche bietet mit „eigene“ keine
// Team- und Gesamtansicht an und zeigt ein 403 als neutralen Hinweis.
import { Group, Stack, Tabs } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import { Seitenkopf } from '../komponenten/Seitenkopf';
import { IstSoll } from './auswertung/IstSoll';
import { GjWahl, laufendesGj } from './auswertung/teile';
import { Uebersicht } from './auswertung/Uebersicht';
import { UmsatzMarge } from './auswertung/UmsatzMarge';
import { ReferenzlisteBereich } from './Referenzliste';

const REITER: Readonly<Record<string, string>> = {
  uebersicht: 'auswertung.reiter.uebersicht',
  istSoll: 'auswertung.reiter.istSoll',
  umsatz: 'auswertung.reiter.umsatz',
  referenzliste: 'auswertung.reiter.referenzliste',
};

export function Auswertungen() {
  const { t } = useTranslation();
  const [suche, setSuche] = useSearchParams();
  const gewaehlt = suche.get('reiter') ?? '';
  const reiter = REITER[gewaehlt] ? gewaehlt : 'uebersicht';
  const [gj, setGj] = useState(laufendesGj);
  const mitGj = reiter !== 'referenzliste';
  return (
    <Stack gap="md" data-ansicht="auswertungen">
      <Seitenkopf titel={t('ansichten.auswertungen.titel')} />
      <Tabs
        value={reiter}
        keepMounted={false}
        onChange={(w) => {
          if (w) setSuche({ reiter: w }, { replace: true });
        }}
      >
        <Tabs.List style={{ overflowX: 'auto', flexWrap: 'nowrap' }}>
          {Object.entries(REITER).map(([code, schluessel]) => (
            <Tabs.Tab key={code} value={code}>
              {t(schluessel)}
            </Tabs.Tab>
          ))}
        </Tabs.List>
        {mitGj && (
          <Group mt="sm">
            <GjWahl gj={gj} aendern={setGj} />
          </Group>
        )}
        <Tabs.Panel value="uebersicht" pt="sm">
          <Uebersicht gj={gj} />
        </Tabs.Panel>
        <Tabs.Panel value="istSoll" pt="sm">
          <IstSoll gj={gj} />
        </Tabs.Panel>
        <Tabs.Panel value="umsatz" pt="sm">
          <UmsatzMarge gj={gj} />
        </Tabs.Panel>
        <Tabs.Panel value="referenzliste" pt="sm">
          <ReferenzlisteBereich />
        </Tabs.Panel>
      </Tabs>
    </Stack>
  );
}

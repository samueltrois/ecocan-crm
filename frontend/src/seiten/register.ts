// Gebaute Ansichten je Code aus ansichten.ts. Alle anderen zeigen noch den Platzhalter.
import type { ComponentType } from 'react';
import { Anrufe } from './Anrufe';
import { FirmaAnlegen } from './FirmaAnlegen';
import { FirmaDetail } from './firma/FirmaDetail';
import { Freigaben } from './Freigaben';
import { KonzernDetail } from './KonzernDetail';
import { Konzerne } from './Konzerne';
import { FirmenListe } from './FirmenListe';
import { HeuteAnrufen } from './HeuteAnrufen';
import { Leads } from './Leads';
import { Mailings } from './mailings/Mailings';
import { MeineVorschlaege } from './MeineVorschlaege';
import { PersonDetail } from './PersonDetail';

export const SEITEN: Readonly<Record<string, ComponentType>> = {
  heute: HeuteAnrufen,
  anrufe: Anrufe,
  firmen: FirmenListe,
  firmaAnlegen: FirmaAnlegen,
  firmaDetail: FirmaDetail,
  freigaben: Freigaben,
  konzerne: Konzerne,
  konzern: KonzernDetail,
  personDetail: PersonDetail,
  leads: Leads,
  meineVorschlaege: MeineVorschlaege,
  mailings: Mailings,
};

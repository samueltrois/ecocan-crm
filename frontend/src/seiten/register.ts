// Gebaute Ansichten je Code aus ansichten.ts. Alle anderen zeigen noch den Platzhalter.
import { lazy, type ComponentType } from 'react';
import { AngebotAnlegen } from './angebot/AngebotAnlegen';
import { AngebotEditor } from './angebot/AngebotEditor';
import { Angebote } from './angebot/AngeboteListe';
import { Anrufe } from './Anrufe';
import { Auswertungen } from './Auswertungen';
import { BerichtDetail } from './berichte/BerichtDetail';
import { Berichte } from './berichte/Berichte';
import { BestellungDetail } from './bestellung/BestellungDetail';
import { Bestellungen } from './bestellung/Bestellungen';
import { LieferungWeiterleitung } from './bestellung/LieferungWeiterleitung';
import { Einstellungen } from './Einstellungen';
import { Exportprofile } from './Exportprofile';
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
import { Produktgruppen } from './Produktgruppen';
import { ProjektAnlegen } from './projekt/ProjektAnlegen';
import { ProjektDetail } from './projekt/ProjektDetail';
import { Projekte } from './projekt/Projekte';
import { ReferenzlisteSeite } from './ReferenzlisteSeite';
import { Textvorlagen } from './Textvorlagen';
import { Auswahllisten } from './verwaltung/Auswahllisten';
import { BenutzerDetail } from './verwaltung/BenutzerDetail';
import { BenutzerListe } from './verwaltung/BenutzerListe';
import { Datenschutz } from './verwaltung/Datenschutz';
import { EigeneFelder } from './verwaltung/EigeneFelder';
import { Protokoll } from './verwaltung/Protokoll';
import { Rollenvorlagen } from './verwaltung/Rollenvorlagen';
import { SollWerte } from './verwaltung/SollWerte';
import { Teams } from './verwaltung/Teams';
import { Verwaltung } from './verwaltung/Verwaltung';
import { Wiedervorlagen } from './Wiedervorlagen';

// [K-18] Die Karte (Leaflet) wird erst beim Öffnen geladen, damit die App am Handy schnell startet.
const Karte = lazy(() => import('./karte/Karte').then((m) => ({ default: m.Karte })));

// [Z-03] Handbuch und Markdown-Darstellung ebenfalls erst beim Öffnen.
const Hilfe = lazy(() => import('./hilfe/Hilfe').then((m) => ({ default: m.Hilfe })));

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
  karte: Karte,
  hilfe: Hilfe,
  projekte: Projekte,
  projektAnlegen: ProjektAnlegen,
  projektDetail: ProjektDetail,
  wiedervorlagen: Wiedervorlagen,
  auswertungen: Auswertungen,
  einstellungen: Einstellungen,
  angebote: Angebote,
  angebotAnlegen: AngebotAnlegen,
  angebotEditor: AngebotEditor,
  bestellungen: Bestellungen,
  bestellungDetail: BestellungDetail,
  lieferungDetail: LieferungWeiterleitung,
  produktgruppen: Produktgruppen,
  exportprofile: Exportprofile,
  textvorlagen: Textvorlagen,
  verwaltung: Verwaltung,
  verwaltungBenutzer: BenutzerListe,
  verwaltungBenutzerDetail: BenutzerDetail,
  rollenvorlagen: Rollenvorlagen,
  auswahllisten: Auswahllisten,
  felder: EigeneFelder,
  protokoll: Protokoll,
  datenschutz: Datenschutz,
  referenzliste: ReferenzlisteSeite,
  sollWerte: SollWerte,
  teams: Teams,
  berichte: Berichte,
  berichtDetail: BerichtDetail,
};

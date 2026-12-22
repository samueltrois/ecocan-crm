// Zentrale Konfiguration aller Ansichten (architektur.md, Abschnitt 6).
// Router, Seitenleiste (PC), untere Navigation (Handy) und Rechteprüfung lesen
// nur diese Liste. [R-01] Die Zuordnung Ansicht -> benötigtes Recht steht
// ausschließlich hier im Feld `rechte`.
import {
  IconAdjustments,
  IconBuilding,
  IconBuildingCommunity,
  IconBuildingPlus,
  IconCalendarEvent,
  IconChartBar,
  IconChecklist,
  IconFileExport,
  IconFileInvoice,
  IconFileReport,
  IconFileUpload,
  IconHelp,
  IconInbox,
  IconMail,
  IconMap2,
  IconPhone,
  IconPhoneCall,
  IconSettings,
  IconTemplate,
  IconShieldCheck,
  IconSend,
  IconShoppingCart,
  IconTimeline,
  IconUser,
  type Icon,
} from '@tabler/icons-react';

/**
 * Wo die Ansicht in der Navigation erscheint.
 * - `haupt`: am Handy in der unteren Leiste, am PC in der Seitenleiste
 * - `mehr`: am Handy unter „Mehr“, am PC in der Seitenleiste
 * - `keine`: nur über einen Link erreichbar (Detailseiten mit :id)
 */
export type NavPlatz = 'haupt' | 'mehr' | 'keine';

export interface Ansicht {
  /** eindeutiger Name, zugleich Teil der Testkennung */
  code: string;
  /** Route; Detailseiten mit :id */
  pfad: string;
  /** i18n-Schlüssel (T-04), immer vollständig ausgeschrieben */
  titelSchluessel: string;
  kurzSchluessel: string;
  beschreibungSchluessel: string;
  /** [R-01] mindestens eines dieser Rechte nötig; leer = jede angemeldete Person */
  rechte: readonly string[];
  nav: NavPlatz;
  icon: Icon;
  /** Anforderungen, die diese Ansicht abdeckt (architektur.md, Abschnitt 6) */
  kennungen: readonly string[];
  /**
   * Anderer Name in der Navigation, wenn das Recht `fehlt` nicht vorhanden ist
   * (z. B. [K-04] „Firma vorschlagen“ statt „Firma anlegen“).
   */
  ohneRecht?: { fehlt: string; titelSchluessel: string; kurzSchluessel: string };
}

/** z. B. bereich('A', 1, 3) -> ['A-01', 'A-02', 'A-03'] */
function bereich(block: string, von: number, bis: number): string[] {
  return Array.from({ length: bis - von + 1 }, (_, i) => `${block}-${String(von + i).padStart(2, '0')}`);
}

export const ANSICHTEN: readonly Ansicht[] = [
  {
    code: 'heute',
    pfad: '/',
    titelSchluessel: 'ansichten.heute.titel',
    kurzSchluessel: 'ansichten.heute.kurz',
    beschreibungSchluessel: 'ansichten.heute.beschreibung',
    rechte: [],
    nav: 'haupt',
    icon: IconPhoneCall,
    kennungen: ['K-09', 'K-08', 'K-17'],
  },
  {
    // [K-17] Anrufliste, Anrufer erkennen, Telefonnotiz
    code: 'anrufe',
    pfad: '/anrufe',
    titelSchluessel: 'ansichten.anrufe.titel',
    kurzSchluessel: 'ansichten.anrufe.kurz',
    beschreibungSchluessel: 'ansichten.anrufe.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconPhone,
    kennungen: ['K-17'],
  },
  {
    code: 'firmen',
    pfad: '/firmen',
    titelSchluessel: 'ansichten.firmen.titel',
    kurzSchluessel: 'ansichten.firmen.kurz',
    beschreibungSchluessel: 'ansichten.firmen.beschreibung',
    rechte: [],
    nav: 'haupt',
    icon: IconBuilding,
    kennungen: ['K-01', 'K-08', 'K-11', 'K-12', 'R-02'],
  },
  {
    code: 'firmaAnlegen',
    pfad: '/firmen/neu',
    titelSchluessel: 'ansichten.firmaAnlegen.titel',
    kurzSchluessel: 'ansichten.firmaAnlegen.kurz',
    beschreibungSchluessel: 'ansichten.firmaAnlegen.beschreibung',
    // [K-04] Ohne firma.anlegen wird dort ein Vorschlag eingereicht („Firma vorschlagen“).
    rechte: ['firma.anlegen', 'firma.vorschlagen'],
    nav: 'mehr',
    icon: IconBuildingPlus,
    kennungen: ['K-02', 'K-03', 'K-04', 'K-16'],
    ohneRecht: {
      fehlt: 'firma.anlegen',
      titelSchluessel: 'firmaAnlegen.aktionVorschlagen',
      kurzSchluessel: 'firmaAnlegen.aktionVorschlagen',
    },
  },
  {
    code: 'firmaDetail',
    pfad: '/firmen/:id',
    titelSchluessel: 'ansichten.firmaDetail.titel',
    kurzSchluessel: 'ansichten.firmaDetail.kurz',
    beschreibungSchluessel: 'ansichten.firmaDetail.beschreibung',
    rechte: [],
    nav: 'keine',
    icon: IconBuilding,
    kennungen: ['K-01', 'K-05', 'K-06', 'K-07', 'K-08', 'K-10', 'K-11', 'K-12', 'K-13', 'K-14', 'K-17', 'P-02', 'P-14', 'P-15', 'P-18'],
  },
  {
    code: 'personDetail',
    pfad: '/personen/:id',
    titelSchluessel: 'ansichten.personDetail.titel',
    kurzSchluessel: 'ansichten.personDetail.kurz',
    beschreibungSchluessel: 'ansichten.personDetail.beschreibung',
    rechte: [],
    nav: 'keine',
    icon: IconUser,
    kennungen: ['K-05', 'K-07', 'K-19', 'T-06'],
  },
  {
    code: 'konzerne',
    pfad: '/konzerne',
    titelSchluessel: 'ansichten.konzerne.titel',
    kurzSchluessel: 'ansichten.konzerne.kurz',
    beschreibungSchluessel: 'ansichten.konzerne.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconBuildingCommunity,
    kennungen: ['K-06'],
  },
  {
    code: 'konzern',
    pfad: '/konzerne/:id',
    titelSchluessel: 'ansichten.konzern.titel',
    kurzSchluessel: 'ansichten.konzern.kurz',
    beschreibungSchluessel: 'ansichten.konzern.beschreibung',
    rechte: [],
    nav: 'keine',
    icon: IconBuildingCommunity,
    kennungen: ['K-06', 'W-02'],
  },
  {
    code: 'projekte',
    pfad: '/projekte',
    titelSchluessel: 'ansichten.projekte.titel',
    kurzSchluessel: 'ansichten.projekte.kurz',
    beschreibungSchluessel: 'ansichten.projekte.beschreibung',
    rechte: [],
    nav: 'haupt',
    icon: IconTimeline,
    kennungen: ['P-03', 'W-03'],
  },
  {
    // [P-03] Projekt anlegen; Nummer vergibt das System (Z-01)
    code: 'projektAnlegen',
    pfad: '/projekte/neu',
    titelSchluessel: 'ansichten.projektAnlegen.titel',
    kurzSchluessel: 'ansichten.projektAnlegen.kurz',
    beschreibungSchluessel: 'ansichten.projektAnlegen.beschreibung',
    rechte: ['projekt.bearbeiten'],
    nav: 'keine',
    icon: IconTimeline,
    kennungen: ['P-03', 'P-04', 'P-05', 'K-12', 'K-21', 'Z-01'],
  },
  {
    code: 'projektDetail',
    pfad: '/projekte/:id',
    titelSchluessel: 'ansichten.projektDetail.titel',
    kurzSchluessel: 'ansichten.projektDetail.kurz',
    beschreibungSchluessel: 'ansichten.projektDetail.beschreibung',
    rechte: [],
    nav: 'keine',
    icon: IconTimeline,
    kennungen: bereich('P', 1, 19),
  },
  {
    code: 'wiedervorlagen',
    pfad: '/wiedervorlagen',
    titelSchluessel: 'ansichten.wiedervorlagen.titel',
    kurzSchluessel: 'ansichten.wiedervorlagen.kurz',
    beschreibungSchluessel: 'ansichten.wiedervorlagen.beschreibung',
    rechte: [],
    nav: 'haupt',
    icon: IconChecklist,
    kennungen: ['P-08', 'P-14', 'P-15'],
  },
  {
    // [A-01] Angebotsliste mit Filtern; Angebote sieht, wer die Firma sieht (R-02)
    code: 'angebote',
    pfad: '/angebote',
    titelSchluessel: 'ansichten.angebote.titel',
    kurzSchluessel: 'ansichten.angebote.kurz',
    beschreibungSchluessel: 'ansichten.angebote.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconFileInvoice,
    kennungen: ['A-01', 'A-03', 'R-02'],
  },
  {
    // [A-01] Angebot anlegen; Nummer vergibt das System (Z-01)
    code: 'angebotAnlegen',
    pfad: '/angebote/neu',
    titelSchluessel: 'ansichten.angebotAnlegen.titel',
    kurzSchluessel: 'ansichten.angebotAnlegen.kurz',
    beschreibungSchluessel: 'ansichten.angebotAnlegen.beschreibung',
    rechte: ['angebot.bearbeiten'],
    nav: 'keine',
    icon: IconFileInvoice,
    kennungen: ['A-01', 'A-02', 'Z-01'],
  },
  {
    code: 'angebotEditor',
    pfad: '/angebote/:id',
    titelSchluessel: 'ansichten.angebotEditor.titel',
    kurzSchluessel: 'ansichten.angebotEditor.kurz',
    beschreibungSchluessel: 'ansichten.angebotEditor.beschreibung',
    rechte: [],
    nav: 'keine',
    icon: IconFileInvoice,
    kennungen: bereich('A', 1, 8),
  },
  {
    code: 'bestellungen',
    pfad: '/bestellungen',
    titelSchluessel: 'ansichten.bestellungen.titel',
    kurzSchluessel: 'ansichten.bestellungen.kurz',
    beschreibungSchluessel: 'ansichten.bestellungen.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconShoppingCart,
    kennungen: ['B-01', 'B-02', 'B-03'],
  },
  {
    code: 'bestellungDetail',
    pfad: '/bestellungen/:id',
    titelSchluessel: 'ansichten.bestellungDetail.titel',
    kurzSchluessel: 'ansichten.bestellungDetail.kurz',
    beschreibungSchluessel: 'ansichten.bestellungDetail.beschreibung',
    rechte: [],
    nav: 'keine',
    icon: IconShoppingCart,
    kennungen: ['B-01', 'B-02', 'P-18'],
  },
  {
    code: 'lieferungDetail',
    pfad: '/lieferungen/:id',
    titelSchluessel: 'ansichten.lieferungDetail.titel',
    kurzSchluessel: 'ansichten.lieferungDetail.kurz',
    beschreibungSchluessel: 'ansichten.lieferungDetail.beschreibung',
    rechte: [],
    nav: 'keine',
    icon: IconShoppingCart,
    kennungen: ['P-18', 'B-02'],
  },
  {
    code: 'karte',
    pfad: '/karte',
    titelSchluessel: 'ansichten.karte.titel',
    kurzSchluessel: 'ansichten.karte.kurz',
    beschreibungSchluessel: 'ansichten.karte.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconMap2,
    kennungen: ['K-18'],
  },
  {
    code: 'leads',
    pfad: '/leads',
    titelSchluessel: 'ansichten.leads.titel',
    kurzSchluessel: 'ansichten.leads.kurz',
    beschreibungSchluessel: 'ansichten.leads.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconInbox,
    kennungen: ['K-20', 'K-21', 'K-12'],
  },
  {
    code: 'freigaben',
    pfad: '/freigaben',
    titelSchluessel: 'ansichten.freigaben.titel',
    kurzSchluessel: 'ansichten.freigaben.kurz',
    beschreibungSchluessel: 'ansichten.freigaben.beschreibung',
    // [R-03] [P-07] felder.verwalten entscheidet über neue Auswahlwerte (z. B. Mitbewerber)
    // [A-06] angebot.bearbeiten sieht KI-Freigaben aus Lieferanten-PDFs (entscheiden zusätzlich mit preise.ek_sehen)
    rechte: ['firma.anlegen', 'angebot.marge_freigeben', 'person.freigeben', 'felder.verwalten', 'angebot.bearbeiten'],
    nav: 'mehr',
    icon: IconShieldCheck,
    kennungen: ['K-04', 'K-21', 'A-03', 'A-06'],
  },
  {
    // [K-04] [K-21] selbst beantragte Freigaben, für alle Angemeldeten
    code: 'meineVorschlaege',
    pfad: '/freigaben/meine',
    titelSchluessel: 'ansichten.meineVorschlaege.titel',
    kurzSchluessel: 'ansichten.meineVorschlaege.kurz',
    beschreibungSchluessel: 'ansichten.meineVorschlaege.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconSend,
    kennungen: ['K-04', 'K-21'],
  },
  {
    code: 'mailings',
    pfad: '/mailings',
    titelSchluessel: 'ansichten.mailings.titel',
    kurzSchluessel: 'ansichten.mailings.kurz',
    beschreibungSchluessel: 'ansichten.mailings.beschreibung',
    rechte: ['mailing.versenden'],
    nav: 'mehr',
    icon: IconMail,
    kennungen: ['K-19'],
  },
  {
    code: 'auswertungen',
    pfad: '/auswertungen',
    titelSchluessel: 'ansichten.auswertungen.titel',
    kurzSchluessel: 'ansichten.auswertungen.kurz',
    beschreibungSchluessel: 'ansichten.auswertungen.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconChartBar,
    kennungen: ['W-01', 'W-02', 'W-03', 'W-04', 'P-09', 'P-16'],
  },
  {
    code: 'berichte',
    pfad: '/berichte',
    titelSchluessel: 'ansichten.berichte.titel',
    kurzSchluessel: 'ansichten.berichte.kurz',
    beschreibungSchluessel: 'ansichten.berichte.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconFileReport,
    kennungen: ['W-05'],
  },
  {
    code: 'veranstaltungen',
    pfad: '/veranstaltungen',
    titelSchluessel: 'ansichten.veranstaltungen.titel',
    kurzSchluessel: 'ansichten.veranstaltungen.kurz',
    beschreibungSchluessel: 'ansichten.veranstaltungen.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconCalendarEvent,
    kennungen: ['Z-04'],
  },
  {
    code: 'verwaltung',
    pfad: '/verwaltung',
    titelSchluessel: 'ansichten.verwaltung.titel',
    kurzSchluessel: 'ansichten.verwaltung.kurz',
    beschreibungSchluessel: 'ansichten.verwaltung.beschreibung',
    rechte: ['benutzer.verwalten'],
    nav: 'mehr',
    icon: IconSettings,
    kennungen: ['R-01', 'R-02', 'R-03', 'A-01', 'A-02', 'A-07', 'T-06'],
  },
  {
    // [P-08] [P-09] Einstellungen (z. B. Ampelgrenze, Warnfrist); Teil der Verwaltung, eigenes Recht
    code: 'einstellungen',
    pfad: '/verwaltung/einstellungen',
    titelSchluessel: 'ansichten.einstellungen.titel',
    kurzSchluessel: 'ansichten.einstellungen.kurz',
    beschreibungSchluessel: 'ansichten.einstellungen.beschreibung',
    rechte: ['einstellungen.verwalten'],
    nav: 'mehr',
    icon: IconAdjustments,
    kennungen: ['P-08', 'P-09', 'T-06'],
  },
  {
    // [A-02] Produktgruppen und Aufschlagsfaktoren; Faktoren zusätzlich nur mit preise.ek_sehen (R-02, §12.1)
    code: 'produktgruppen',
    pfad: '/verwaltung/produktgruppen',
    titelSchluessel: 'ansichten.produktgruppen.titel',
    kurzSchluessel: 'ansichten.produktgruppen.kurz',
    beschreibungSchluessel: 'ansichten.produktgruppen.beschreibung',
    rechte: ['einstellungen.verwalten'],
    nav: 'mehr',
    icon: IconAdjustments,
    kennungen: ['A-02', 'R-02'],
  },
  {
    // [A-01] Lexware-Exportprofile (§12.1: einstellungen.verwalten)
    code: 'exportprofile',
    pfad: '/verwaltung/exportprofile',
    titelSchluessel: 'ansichten.exportprofile.titel',
    kurzSchluessel: 'ansichten.exportprofile.kurz',
    beschreibungSchluessel: 'ansichten.exportprofile.beschreibung',
    rechte: ['einstellungen.verwalten'],
    nav: 'mehr',
    icon: IconFileExport,
    kennungen: ['A-01'],
  },
  {
    // [A-07] Textvorlagen und Textbausteine (§12.1: textvorlagen.verwalten)
    code: 'textvorlagen',
    pfad: '/verwaltung/textvorlagen',
    titelSchluessel: 'ansichten.textvorlagen.titel',
    kurzSchluessel: 'ansichten.textvorlagen.kurz',
    beschreibungSchluessel: 'ansichten.textvorlagen.beschreibung',
    rechte: ['textvorlagen.verwalten'],
    nav: 'mehr',
    icon: IconTemplate,
    kennungen: ['A-07', 'A-08', 'K-19'],
  },
  {
    code: 'import',
    pfad: '/import',
    titelSchluessel: 'ansichten.import.titel',
    kurzSchluessel: 'ansichten.import.kurz',
    beschreibungSchluessel: 'ansichten.import.beschreibung',
    rechte: ['import.ausfuehren'],
    nav: 'mehr',
    icon: IconFileUpload,
    kennungen: ['Z-01', 'Z-02'],
  },
  {
    code: 'hilfe',
    pfad: '/hilfe',
    titelSchluessel: 'ansichten.hilfe.titel',
    kurzSchluessel: 'ansichten.hilfe.kurz',
    beschreibungSchluessel: 'ansichten.hilfe.beschreibung',
    rechte: [],
    nav: 'mehr',
    icon: IconHelp,
    kennungen: ['Z-03'],
  },
];

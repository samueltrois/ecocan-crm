// Datentypen nach backend/API-VERTRAG.md, Block K Scheiben A und B.
// [K-01] [K-02] [K-03] [K-04] [K-05] [K-06] [K-07] [K-08] [K-09] [K-10] [K-11] [K-12] [K-13]

export interface Seite<T> {
  eintraege: T[];
  gesamt: number;
  seite: number;
  pro_seite: number;
}

/** Auswahlwert in Antworten: {code, bezeichnung}. */
export interface Wert {
  code: string;
  bezeichnung: string;
}

export interface BenutzerKurz {
  id: number;
  kuerzel: string;
  name: string;
}

export interface Auswahlwert {
  id: number;
  code: string;
  bezeichnung: string;
  uebersetzungen?: Record<string, string> | null;
  sortierung: number;
  aktiv: boolean;
  system?: boolean;
  merkmale?: unknown;
}

export interface Auswahlliste {
  code: string;
  bezeichnung: string;
  erweiterbar?: boolean;
  system?: boolean;
  werte: Auswahlwert[];
}

/** [R-03] Eigene Felder in Detail-Antworten (Block R, R2). Listen liefern nur `zusatzfelder`. */
export interface MitZusatzfeldern {
  /** nur aktive Felder */
  zusatzfelder?: Record<string, unknown>;
  /** gespeichert, Feld deaktiviert, nur lesend */
  zusatzfelder_inaktiv?: Record<string, unknown>;
  /** aktive Pflichtfelder ohne Wert */
  zusatzfelder_fehlend?: string[];
}

/** [R-03] PATCH: je Schlüssel zusammenführen, null entfernt. POST: vollständiges Objekt. */
export type ZusatzfelderEingabe = Record<string, unknown>;

export interface FirmaAusgabe extends MitZusatzfeldern {
  id: number;
  name: string;
  name_normalisiert?: string;
  ist_gemeinde: boolean;
  uid: string | null;
  firmenbuchnummer: string | null;
  konzern: { id: number; name: string } | null;
  strasse: string | null;
  plz: string | null;
  ort: string | null;
  land: string;
  telefon: string | null;
  email: string | null;
  website: string | null;
  geo_breite?: number | null;
  geo_laenge?: number | null;
  status: Wert;
  naechster_kontakt: string;
  klassifizierung: Wert | null;
  lead_quelle: Wert | null;
  typen: Wert[];
  tippgeber_firma_id?: number | null;
  tippgeber_person_id?: number | null;
  betreuer: BenutzerKurz | null;
  besuchsintervall_tage?: number | null;
  aktiv: boolean;
  aehnliche_bestaetigt_von?: number | null;
  aehnliche_bestaetigt_am?: string | null;
  zusatzfelder?: Record<string, unknown>;
  erstellt_am?: string;
  erstellt_von?: number | null;
  geaendert_am?: string;
}

/** FirmaNeu (POST /firmen und POST /firmenvorschlaege). */
export interface FirmaNeu {
  name: string;
  status: string;
  naechster_kontakt: string;
  typen: string[];
  klassifizierung: string | null;
  lead_quelle: string | null;
  uid: string | null;
  firmenbuchnummer: string | null;
  ist_gemeinde: boolean;
  konzern_id?: number | null;
  betreuer_id?: number | null;
  strasse: string | null;
  plz: string | null;
  ort: string | null;
  land: string;
  telefon: string | null;
  email: string | null;
  website: string | null;
  aktiv?: boolean;
  aehnliche_bestaetigt: boolean;
  /** [K-16] Nachweis der UID-Prüfung aus der Recherche; muss zur UID passen */
  uid_pruefung_id?: number | null;
  /** [R-03] eigene Felder */
  zusatzfelder?: ZusatzfelderEingabe;
}

export type FirmaAenderung = Partial<Omit<FirmaNeu, 'aehnliche_bestaetigt'>>;

export interface AehnlicheFirma {
  id: number | null;
  name: string;
  plz: string | null;
  ort: string | null;
  aehnlichkeit: number;
  sichtbar: boolean;
}

export interface AehnlicheAntwort {
  suchbegriff_normalisiert: string;
  treffer: AehnlicheFirma[];
}

export type FreigabeStatus = 'offen' | 'freigegeben' | 'abgelehnt' | 'zurueckgezogen';

export interface FreigabeAusgabe {
  id: number;
  typ: string;
  status: FreigabeStatus;
  erforderliches_recht: string;
  daten: Partial<FirmaNeu> & Record<string, unknown>;
  bezug_tabelle: string | null;
  bezug_id: number | null;
  ergebnis_tabelle: string | null;
  ergebnis_id: number | null;
  beantragt_von: BenutzerKurz | null;
  beantragt_am: string;
  entschieden_von: BenutzerKurz | null;
  entschieden_am: string | null;
  kommentar: string | null;
  /** Scheibe C: Herkunft aus einem bestätigten Entwurf [K-21] */
  entwurf_id?: number | null;
  /** Block A [A-03] [A-06]: Bezug auf ein Angebot (nur bei sichtbarer Firma) */
  bezug?: { tabelle: string; id: number; nummer?: string; firma?: { id: number; name: string } } | null;
}

export interface HeuteAnrufenEintrag {
  firma_id: number;
  name: string;
  naechster_kontakt: string;
  ueberfaellig_tage: number;
  status: Wert;
  status_sortierung: number;
  /** [K-11] wie überall {code, bezeichnung} (Vertrag Block K, Prio 2) */
  klassifizierung: Wert | null;
  /** veraltet, entfällt später; nicht verwenden */
  klassifizierung_code?: string | null;
  telefon: string | null;
  betreuer_id: number | null;
}

export interface BeschaeftigungAusgabe extends MitZusatzfeldern {
  id: number;
  person_id: number;
  firma: { id: number; name: string };
  funktion: string | null;
  abteilung: string | null;
  telefon: string | null;
  email: string | null;
  ist_hauptkontakt: boolean;
  von: string | null;
  bis: string | null;
  aktuell: boolean;
}

export interface PersonAusgabe extends MitZusatzfeldern {
  id: number;
  anrede: string | null;
  titel: string | null;
  vorname: string | null;
  nachname: string;
  name: string;
  mobil: string | null;
  notiz: string | null;
  werbung_erlaubt?: boolean;
  /** [K-19] */
  werbung_einwilligung_am?: string | null;
  werbung_widerspruch_am?: string | null;
  anonymisiert_am?: string | null;
  beschaeftigungen: BeschaeftigungAusgabe[];
  erstellt_am?: string;
  geaendert_am?: string;
}

export interface PersonNeu {
  anrede: string | null;
  titel: string | null;
  vorname: string | null;
  nachname: string;
  mobil: string | null;
  notiz: string | null;
  beschaeftigung?: {
    firma_id: number;
    funktion: string | null;
    abteilung: string | null;
    telefon: string | null;
    email: string | null;
    ist_hauptkontakt: boolean;
    von: string | null;
    /** [R-03] eigene Felder der Beschäftigung */
    zusatzfelder?: ZusatzfelderEingabe;
  };
  /** [R-03] eigene Felder der Person */
  zusatzfelder?: ZusatzfelderEingabe;
}

export interface AnsprechpartnerAusgabe {
  beschaeftigung_id: number;
  person: { id: number; name: string };
  anrede: string | null;
  titel: string | null;
  vorname: string | null;
  nachname: string;
  mobil: string | null;
  funktion: string | null;
  abteilung: string | null;
  telefon: string | null;
  email: string | null;
  ist_hauptkontakt: boolean;
  von: string | null;
  bis: string | null;
  aktuell: boolean;
}

export interface FirmenwechselEingabe {
  neue_firma_id: number;
  beschaeftigung_id: number | null;
  datum: string | null;
  funktion?: string | null;
  abteilung?: string | null;
  telefon?: string | null;
  email?: string | null;
  ist_hauptkontakt?: boolean;
  /** [R-03] eigene Felder der neuen Beschäftigung (die alte behält ihre) */
  zusatzfelder?: ZusatzfelderEingabe;
}

export interface KonzernAusgabe {
  id: number;
  name: string;
  name_normalisiert?: string;
  notiz: string | null;
  anzahl_firmen: number;
  erstellt_am?: string;
  geaendert_am?: string;
}

export interface VerlaufAusgabe {
  id: number;
  firma: { id: number; name: string } | null;
  projekt_id: number | null;
  person: { id: number; name: string } | null;
  art: Wert;
  zeitpunkt: string;
  betreff: string | null;
  text: string | null;
  ki_zusammenfassung?: string | null;
  quelle: string;
  /** [K-14] Mail im Verlauf, Text über GET /emails/{id} */
  email_nachricht_id?: number | null;
  /** [K-17] Telefonnotiz zu einem Anruf */
  anruf_id?: number | null;
  erfasst_von: BenutzerKurz | null;
  erstellt_am?: string;
  geaendert_am?: string;
}

export interface VerlaufNeu {
  firma_id: number | null;
  projekt_id?: number | null;
  person_id: number | null;
  art: string;
  zeitpunkt?: string | null;
  betreff: string | null;
  text: string | null;
}

export interface DokumentAusgabe {
  id: number;
  dateiname: string;
  mime_typ: string;
  groesse_bytes: number;
  sha256: string;
  kategorie: Wert | null;
  beschreibung: string | null;
  firma_id: number | null;
  projekt_id: number | null;
  /** Block P, Scheibe C [P-18] */
  reklamation_id: number | null;
  /** [A-07] Block A, Scheibe B: Dokument am Angebot */
  angebot_id?: number | null;
  hochgeladen_von: BenutzerKurz | null;
  hochgeladen_am: string;
}

// ---------------------------------------------------------------------------
// Block K, Scheibe C: Sprachnotiz, Entwürfe, Leads [K-21] [K-12] [K-04] [T-08]

export interface NotizAktion {
  typ: 'notiz';
  firma_id: number | null;
  person_id: number | null;
  art: string;
  betreff: string | null;
  text: string;
}

export interface NaechsterKontaktAktion {
  typ: 'naechster_kontakt';
  firma_id: number | null;
  datum: string;
}

export interface PersonVorschlagAktion {
  typ: 'person_vorschlag';
  firma_id: number | null;
  anrede: string | null;
  titel: string | null;
  vorname: string | null;
  nachname: string;
  funktion: string | null;
  abteilung: string | null;
  telefon: string | null;
  mobil: string | null;
  email: string | null;
  notiz: string | null;
}

export interface PersonAenderungen {
  funktion?: string | null;
  abteilung?: string | null;
  telefon?: string | null;
  email?: string | null;
  ist_hauptkontakt?: boolean | null;
  bis?: string | null;
  notiz?: string | null;
}

export interface PersonAenderungAktion {
  typ: 'person_aenderung_vorschlag';
  firma_id: number | null;
  person_id: number;
  beschaeftigung_id: number | null;
  aenderungen: PersonAenderungen;
}

export interface LeadAktion {
  typ: 'lead';
  quelle: string;
  firmenname: string | null;
  firma_id: number | null;
  kontaktname: string | null;
  telefon: string | null;
  email: string | null;
  nachricht: string | null;
  tippgeber_firma_id: number | null;
  tippgeber_person_id: number | null;
}

export type Aktion = NotizAktion | NaechsterKontaktAktion | PersonVorschlagAktion | PersonAenderungAktion | LeadAktion;

/** Aktion in der Antwort: zusätzlich die lesbare Beschreibung des Servers. */
export type AktionAusgabe = Aktion & { beschreibung?: string };

export interface EntferntHinweis {
  kategorie: string;
  hinweis: string;
  anzahl: number;
}

export interface EntwurfErgebnis {
  typ: string;
  tabelle: string;
  id: number;
  bereits_offen?: boolean;
  datum?: string;
}

export type EntwurfStatus = 'entwurf' | 'bestaetigt' | 'ausgefuehrt' | 'verworfen' | 'abgelaufen' | 'fehler';

export interface EntwurfAusgabe {
  id: number;
  status: EntwurfStatus;
  kanal: string;
  werkzeug: string | null;
  eingabe_text: string | null;
  erkannte_firma: { id: number; name: string } | null;
  zusammenfassung: string;
  aktionen: AktionAusgabe[];
  entfernt: EntferntHinweis[];
  hinweise: string[];
  erstellt_am: string;
  ablauf_am: string;
  bestaetigt_am: string | null;
  ausgefuehrt_am: string | null;
  ergebnis: EntwurfErgebnis[] | null;
  /**
   * [R-02] B-R1: true, wenn der Entwurf eine für die Person nicht (mehr) sichtbare Firma oder Person nennt. Dann fehlen alle
   * Inhalte (erkannte_firma, eingabe_text, ergebnis null; aktionen, entfernt, hinweise leer). Fehlt = false.
   */
  ausgeblendet?: boolean;
}

export interface EntwurfKorrektur {
  text?: string;
  firma_id?: number;
  aktionen?: Aktion[];
}

export type LeadStatus = 'neu' | 'in_bearbeitung' | 'umgewandelt' | 'verworfen';

export interface LeadAusgabe extends MitZusatzfeldern {
  id: number;
  eingang_am: string;
  kanal: string;
  quelle: Wert;
  tippgeber_firma: { id: number; name: string } | null;
  tippgeber_person: { id: number; name: string } | null;
  firmenname: string | null;
  kontaktname: string | null;
  email: string | null;
  telefon: string | null;
  nachricht: string | null;
  /** Form im Vertrag nicht beschrieben (nur null im Beispiel); defensiv als {id, name} gelesen. */
  firma: { id: number; name: string } | null;
  projekt_id: number | null;
  zugewiesen_an: BenutzerKurz | null;
  status: LeadStatus;
  /** [K-20] mögliche vorhandene Firmen (nur Leads ohne Firma, nicht umgewandelt/verworfen) */
  dubletten_hinweis?: DublettenHinweis[];
  erstellt_von: BenutzerKurz | null;
  erstellt_am: string;
  geaendert_am: string;
}

export interface LeadAenderung {
  status?: 'neu' | 'in_bearbeitung' | 'verworfen';
  /** [R-03] */
  zusatzfelder?: ZusatzfelderEingabe;
}

export interface PersonAenderung {
  anrede?: string | null;
  titel?: string | null;
  vorname?: string | null;
  nachname?: string;
  mobil?: string | null;
  notiz?: string | null;
  /** [K-19] true setzt Einwilligung (hebt Widerspruch auf), false setzt Widerspruch */
  werbung_erlaubt?: boolean;
  /** [R-03] */
  zusatzfelder?: ZusatzfelderEingabe;
}

// ---------------------------------------------------------------------------
// Block K, Prio 2 [K-14] bis [K-20] und Lücken aus dem Frontend

export interface BenutzerAuswahl {
  id: number;
  kuerzel: string;
  name: string;
  ist_verkaeufer: boolean;
  aktiv: boolean;
}

export interface Benachrichtigung {
  id: number;
  art: string;
  titel: string;
  text: string | null;
  bezug_tabelle: string | null;
  bezug_id: number | null;
  /** Block P, Scheibe C: Projekt aus dem Bezug (Ausschreibung, Förderung, Reklamation, Aufgabe, Lieferung) [P-12] [P-15] [P-17] [P-18] */
  projekt_id: number | null;
  erstellt_am: string;
  gelesen_am: string | null;
}

export interface VerlaufZusammenfassung extends VerlaufAusgabe {
  entfernt?: EntferntHinweis[];
}

// [K-14]
export interface EmailAusgabe {
  id: number;
  internet_message_id: string;
  richtung: 'eingehend' | 'ausgehend';
  herkunft: 'crm' | 'outlook_sync';
  absender: string;
  empfaenger: string[];
  betreff: string | null;
  inhalt_text: string | null;
  gesendet_am: string;
  postfach_benutzer_id: number | null;
  firmen: { id: number; name: string }[];
  verlauf_ids: number[];
}

export interface OutlookStatus {
  adapter: string;
  verbunden: boolean;
  konto: string | null;
  verbunden_am: string | null;
  delta: string | null;
  ablage: 'nur_crm' | 'alle';
}

export interface AbgleichErgebnis {
  neu: number;
  doppelt: number;
  nicht_zugeordnet: number;
  nicht_aus_crm: number;
  verlaufseintraege: number;
}

// [K-16]
export interface UidPruefung {
  id: number;
  uid: string;
  gueltig: boolean | null;
  name: string | null;
  adresse: string | null;
  geprueft_am: string;
  adapter: string;
}

export interface RechercheDaten {
  name: string;
  strasse?: string | null;
  plz?: string | null;
  ort?: string | null;
  land?: string | null;
  uid?: string | null;
  firmenbuchnummer?: string | null;
  telefon?: string | null;
  email?: string | null;
  website?: string | null;
}

export interface RechercheVorschlag {
  daten: RechercheDaten;
  quelle: string | null;
  uid_pruefung: UidPruefung | null;
  dublette: { code: string; meldung: string; treffer: AehnlicheFirma[] } | null;
  aehnliche: AehnlicheFirma[];
  uebernahme: 'anlegen' | 'vorschlagen' | 'keine';
}

export interface RechercheAntwort {
  adapter: string;
  vorschlaege: RechercheVorschlag[];
}

// [K-17]
export interface TelefonTreffer {
  art: 'person' | 'firma' | 'zentrale';
  firma: { id: number; name: string } | null;
  person: { id: number; name: string } | null;
}

export interface ErkennenAntwort {
  nummer: string;
  erkannt: TelefonTreffer | null;
  treffer: TelefonTreffer[];
}

export interface WaehlenAntwort {
  adapter: string;
  status: 'gewaehlt' | 'tel_link' | string;
  nummer: string;
  tel_link: string | null;
  anruf_id: number | null;
}

export interface AnrufAusgabe {
  id: number;
  richtung: 'eingehend' | 'ausgehend';
  rufnummer: string;
  benutzer: BenutzerKurz | null;
  beginn: string;
  dauer_sekunden: number | null;
  angenommen: boolean | null;
  anlage_ref: string | null;
  /** wie der Anruf entstanden ist: Meldung der Anlage, Wählen im CRM oder Testanruf */
  herkunft: 'ereignis' | 'waehlen' | 'testanruf';
  erkannt_firma: { id: number; name: string } | null;
  erkannt_person: { id: number; name: string } | null;
  verlauf_ids: number[];
}

// [K-18]
export type Fahne = 'aktiv' | 'faellig' | 'inaktiv';

export interface KartenEinstellungen {
  kachel_url: string;
  geo_adapter: string;
  routing_adapter: string;
}

export interface KartenFirma {
  id: number;
  name: string;
  strasse: string | null;
  plz: string | null;
  ort: string | null;
  breite: number;
  laenge: number;
  fahne: Fahne;
  status: Wert;
  klassifizierung: Wert | null;
  letzter_besuch: string | null;
  besuch_faellig_ab: string | null;
  besuchsintervall_tage: number | null;
  naechster_kontakt: string | null;
  betreuer_id: number | null;
  telefon: string | null;
}

export interface KarteAntwort {
  heute: string;
  zaehler: Record<Fahne, number>;
  firmen: KartenFirma[];
  ohne_koordinaten: { id: number; name: string; plz: string | null; ort: string | null; fahne: Fahne }[];
}

export interface GeoPunkt {
  breite: number;
  laenge: number;
}

export interface TourStopp {
  reihenfolge: number;
  firma: { id: number; name: string };
  breite: number;
  laenge: number;
  km_vom_vorherigen: number | null;
  minuten_vom_vorherigen: number | null;
}

export interface TourVorschlag {
  adapter: string;
  /** [R-02] E4: null, wenn mindestens ein Stopp für die Person ausgeblendet ist */
  gesamt_km: number | null;
  dauer_minuten: number | null;
  rueckweg_km: number | null;
  /** [R-02] E4: in TourAusgabe.route immer vorhanden; true = Stopps nicht sichtbarer Firmen fehlen */
  stopps_ausgeblendet?: boolean;
  stopps: TourStopp[];
  ohne_koordinaten: { id: number; name: string }[];
  start?: GeoPunkt | null;
  rueckkehr?: boolean;
}

export interface TourNeu {
  datum: string;
  firma_ids: number[];
  start_adresse: string | null;
  start: GeoPunkt | null;
  rueckkehr: boolean;
  optimieren: boolean;
}

export interface TourAusgabe {
  id: number;
  benutzer_id: number;
  datum: string;
  start_adresse: string | null;
  route: TourVorschlag;
  stopps: { id: number; name: string }[];
  erstellt_am: string;
}

// [K-19]
export interface Zielgruppe {
  firmentypen?: string[];
  status?: string[];
  klassifizierung?: string[];
  plz_beginnt_mit?: string[];
  laender?: string[];
  betreuer_ids?: number[];
  firma_ids?: number[];
  funktion_enthaelt?: string | null;
  nur_hauptkontakt?: boolean;
  nur_aktive_firmen?: boolean;
}

export type MailingStatus = 'entwurf' | 'geplant' | 'versendet' | 'abgebrochen';

export interface MailingNeu {
  name: string;
  textvorlage_id: number | null;
  betreff: string;
  inhalt: string;
  geplant_fuer: string | null;
  zielgruppe: Zielgruppe;
}

export interface MailingAusgabe {
  id: number;
  name: string;
  textvorlage_id: number | null;
  betreff: string;
  inhalt: string;
  zielgruppe: Zielgruppe;
  status: MailingStatus;
  geplant_fuer: string | null;
  versendet_am: string | null;
  erstellt_von: BenutzerKurz | null;
  erstellt_am: string;
  geaendert_am: string;
  zaehler: { offen: number; gesendet: number; fehler: number; ausgeschlossen: number };
}

export interface MailingVorschau {
  gesamt: number;
  anzahl_empfaenger: number;
  anzahl_ausgeschlossen: number;
  empfaenger: {
    person: { id: number; name: string };
    firma: { id: number; name: string };
    email: string;
    status: 'offen' | 'gesendet' | 'fehler' | 'ausgeschlossen';
    grund: 'kein_einverstaendnis' | 'widerspruch' | null;
  }[];
  beispiel: { an: string; betreff: string; text: string } | null;
}

export interface Textvorlage {
  id: number;
  art: 'email' | 'textbaustein' | 'nachfass';
  name: string;
  betreff: string | null;
  inhalt: string;
  sprache: string;
  aktiv: boolean;
  /** [A-07] Block A: höchstens eine Standardvorlage je Art und Sprache (beim Versand vorgeschlagen) */
  ist_standard?: boolean;
}

/** [A-07] Neue Textvorlage (POST /textvorlagen, Recht textvorlagen.verwalten) */
export type TextvorlageNeu = Omit<Textvorlage, 'id' | 'aktiv' | 'ist_standard'> & { aktiv?: boolean; ist_standard?: boolean };

// [K-20]
export interface DublettenHinweis {
  id: number | null;
  name: string;
  plz: string | null;
  ort: string | null;
  grund: 'email_ansprechpartner' | 'email_firma' | 'email_domain' | 'name';
  aehnlichkeit: number | null;
  sichtbar: boolean;
}

export interface LeadUmwandlung {
  firma_id: number | null;
  firma: FirmaNeu | null;
  notiz_uebernehmen: boolean;
  /** [K-12] [K-21] Block P: optional gleich ein Projekt anlegen (ohne firma_id/firma_rolle) */
  projekt?: Omit<ProjektNeu, 'firma_id' | 'firma_rolle'> | null;
}

export interface UmwandlungAntwort {
  lead: LeadAusgabe;
  ergebnis: 'umgewandelt' | 'freigabe_beantragt';
  firma: { id: number; name: string } | null;
  freigabe_id: number | null;
  verlauf_id: number | null;
  /** Block P: angelegtes Projekt (null ohne Projekt oder bei Firmenvorschlag) */
  projekt_id?: number | null;
}

// ---------------------------------------------------------------------------
// Block P, Scheibe A [P-01] [P-02] [P-03] [P-04] [P-05] [P-06] [P-07] [P-11] [K-12] [K-21]

export interface FirmaKurzAusgabe {
  id: number;
  name: string;
}

export interface Beteiligung {
  id: number;
  firma: FirmaKurzAusgabe;
  rolle: Wert;
  /** id = beschaeftigung.id */
  ansprechpartner: { id: number; person_id: number; name: string } | null;
  ist_rechnungsempfaenger: boolean;
  notiz: string | null;
}

export interface BeteiligungEingabe {
  firma_id: number;
  rolle: string;
  ansprechpartner_id: number | null;
  ist_rechnungsempfaenger: boolean;
  notiz: string | null;
}

export interface Provision {
  id: number;
  benutzer: BenutzerKurz | null;
  partner_firma: FirmaKurzAusgabe | null;
  anteil_pct: number;
}

export interface ProvisionEingabe {
  benutzer_id: number | null;
  partner_firma_id: number | null;
  anteil_pct: number;
}

export interface ProjektAusgabe extends MitZusatzfeldern {
  id: number;
  nummer: string;
  fremdreferenz: string | null;
  name: string;
  beschreibung: string | null;
  phase: Wert;
  phase_seit: string | null;
  ist_offen: boolean;
  ist_pipeline: boolean;
  verantwortlich: BenutzerKurz | null;
  vertriebsweg: Wert | null;
  rechnungsempfaenger: FirmaKurzAusgabe | null;
  lead_quelle: Wert | null;
  tippgeber_firma: FirmaKurzAusgabe | null;
  tippgeber_person: FirmaKurzAusgabe | null;
  budgetpreis: number | null;
  wahrscheinlichkeit_pct: number | null;
  marge_pct: number | null;
  vergabemonat: string | null;
  umsetzung_von: string | null;
  umsetzung_bis: string | null;
  gewichteter_umsatz: number | null;
  erwartete_marge: number | null;
  erwartete_marge_gewichtet: number | null;
  ki_wahrscheinlichkeit_pct: number | null;
  ki_begruendung: string | null;
  ki_bewertet_am: string | null;
  wiedervorlage_am: string | null;
  wiedervorlage_notiz: string | null;
  wiedervorlage_ueberfaellig: boolean;
  verlustgrund: Wert | null;
  mitbewerber: Wert | null;
  mitbewerber_vorschlag: { freigabe_id: number; bezeichnung: string } | null;
  vergabepreis: number | null;
  /** [P-16] Energie und CO₂ */
  verbrauch_alt_kwh_jahr: number | null;
  verbrauch_neu_kwh_jahr: number | null;
  co2_faktor_g_kwh: number | null;
  als_referenz_freigegeben: boolean;
  /** berechnet: alt − neu, sobald beide da sind */
  einsparung_kwh_jahr: number | null;
  /** berechnet, nur mit Faktor */
  einsparung_co2_kg_jahr: number | null;
  beteiligte: Beteiligung[];
  provisionen: Provision[];
  erstellt_am: string;
  erstellt_von: BenutzerKurz | null;
  geaendert_am: string;
}

/** PATCH /projekte/{id}: nur gesendete Felder ändern sich; nie `nummer` (Z-01). */
export interface ProjektAenderung {
  /** [R-03] */
  zusatzfelder?: ZusatzfelderEingabe;
  name?: string;
  phase?: string;
  verantwortlich_id?: number | null;
  wiedervorlage_am?: string | null;
  wiedervorlage_notiz?: string | null;
  beschreibung?: string | null;
  fremdreferenz?: string | null;
  vertriebsweg?: string | null;
  lead_quelle?: string | null;
  tippgeber_firma_id?: number | null;
  tippgeber_person_id?: number | null;
  budgetpreis?: number | null;
  wahrscheinlichkeit_pct?: number | null;
  marge_pct?: number | null;
  vergabemonat?: string | null;
  umsetzung_von?: string | null;
  umsetzung_bis?: string | null;
  verlustgrund?: string | null;
  mitbewerber?: string | null;
  mitbewerber_vorschlag?: string | null;
  vergabepreis?: number | null;
  verlust_bemerkung?: string | null;
  /** [P-16] nicht bei der Lead-Umwandlung */
  verbrauch_alt_kwh_jahr?: number | null;
  verbrauch_neu_kwh_jahr?: number | null;
  co2_faktor_g_kwh?: number | null;
  als_referenz_freigegeben?: boolean;
}

/** POST /projekte */
export interface ProjektNeu extends ProjektAenderung {
  name: string;
  phase: string;
  firma_id?: number | null;
  firma_rolle?: string;
}

/** GET /firmen/{id}/projekte [P-02] */
export interface FirmaProjekt {
  projekt_id: number;
  nummer: string;
  name: string;
  rolle: Wert;
  phase: Wert;
  ist_rechnungsempfaenger: boolean;
}

/** GET /auswahllisten/{liste}/aehnliche */
export interface AehnlicherWert {
  id: number;
  code: string;
  bezeichnung: string;
  aehnlichkeit: number;
}

// ---------------------------------------------------------------------------
// Block P, Scheibe B: Wiedervorlagen, Ampel, Einstellungen, Rechnungen, Nachkalkulation, Ausschreibungen, Aufgaben
// [P-08] [P-09] [P-10] [P-11] [P-12] [P-13] [P-14]

/** GET /wiedervorlagen [P-08] */
export interface WiedervorlageEintrag {
  projekt_id: number;
  nummer: string;
  name: string;
  phase: Wert;
  verantwortlich: BenutzerKurz | null;
  auftraggeber: { id: number; name: string } | null;
  wiedervorlage_am: string;
  wiedervorlage_notiz: string | null;
  ueberfaellig: boolean;
  /** heute − wiedervorlage_am (0 = heute fällig, negativ = später) */
  ueberfaellig_tage: number;
  budgetpreis: number | null;
}

/** GET /auswertungen/pipeline-ampel [P-09] */
export interface AmpelZeile {
  benutzer: BenutzerKurz;
  anzahl_pipeline: number;
  volumen_pipeline: number;
  volumen_pipeline_gewichtet: number;
  anzahl_offen: number;
  volumen: number;
  volumen_gewichtet: number;
  anzahl_ueberfaellig: number;
  rot: boolean;
}

export interface PipelineAmpel {
  schwelle_rot: number | null;
  verkaeufer: AmpelZeile[];
}

/** GET /einstellungen [P-08] [P-09] */
export interface Einstellung {
  schluessel: string;
  wert: unknown;
  beschreibung: string | null;
  kennungen: string | null;
  geaendert_am: string | null;
  geaendert_von: BenutzerKurz | null;
  startwert_unbestaetigt: boolean;
  /** Block P, Scheibe C: Typ und Grenzen (einschließlich) */
  typ: 'ganzzahl' | 'dezimal' | 'bool' | 'liste_ganzzahl' | 'text' | 'auswahl';
  /** bei liste_ganzzahl: Grenzen je Eintrag */
  min: number | null;
  max: number | null;
  /** [W-01] Block W, W10: erlaubte Werte bei typ auswahl (z. B. auswertung_ist_basis) */
  werte?: string[];
}

export type RechnungArt = 'ausgang' | 'eingang';

/** GET /rechnungen [P-10] */
export interface Rechnung {
  id: number;
  art: RechnungArt;
  nummer: string;
  firma: { id: number; name: string };
  projekt: { id: number; nummer: string; name: string } | null;
  /** [P-10] Block B: Bestellung zur Rechnung */
  bestellung?: { id: number; nummer: string } | null;
  rechnungsdatum: string;
  betrag_netto: number;
  ist_gutschrift: boolean;
  geschaeftsjahr: number;
  quelle: string;
  erstellt_am: string;
  geaendert_am: string;
}

export interface RechnungNeu {
  art: RechnungArt;
  nummer: string;
  firma_id: number;
  projekt_id: number | null;
  rechnungsdatum: string;
  betrag_netto: number;
  /** [P-10] Block B: ausgang -> firma = Kunde der Bestellung, eingang -> firma = Lieferant (sonst 422 bestellung_passt_nicht) */
  bestellung_id?: number | null;
}

/** PATCH /rechnungen/{id}: art ist fest */
export type RechnungAenderung = Partial<Omit<RechnungNeu, 'art'>>;

export interface NachkalkulationAnteil {
  benutzer: BenutzerKurz | null;
  partner_firma: { id: number; name: string } | null;
  anteil_pct: number;
  /** [R-02] E1: fehlt ohne preise.ek_sehen */
  materialmarge_anteil?: number | null;
  zuordnung: 'provision' | 'verantwortlich';
}

/** GET /projekte/{id}/nachkalkulation [P-10] [P-11] */
export interface Nachkalkulation {
  projekt_id: number;
  nummer: string;
  kundenrechnungen: number;
  /** [R-02] E1: fehlen ohne preise.ek_sehen (nicht null) */
  lieferantenrechnungen?: number | null;
  materialmarge?: number | null;
  ek_sichtbar: boolean;
  aufteilung: NachkalkulationAnteil[];
  rechnungen: Rechnung[];
}

/** GET /ausschreibungen [P-12] */
export interface Ausschreibung {
  id: number;
  projekt: { id: number; nummer: string; name: string };
  bezeichnung: string;
  ausschreibende_firma: { id: number; name: string } | null;
  abgabefrist: string;
  erinnerung_tage_vorher: number[];
  abgegeben_am: string | null;
  notiz: string | null;
  tage_bis_frist: number;
  status: 'offen' | 'abgegeben' | 'frist_abgelaufen';
  erstellt_am: string;
  geaendert_am: string;
}

export interface AusschreibungNeu {
  projekt_id: number;
  bezeichnung: string;
  ausschreibende_firma_id: number | null;
  abgabefrist: string;
  erinnerung_tage_vorher?: number[];
  notiz: string | null;
}

export interface AusschreibungAenderung {
  bezeichnung?: string;
  ausschreibende_firma_id?: number | null;
  abgabefrist?: string;
  erinnerung_tage_vorher?: number[];
  abgegeben_am?: string | null;
  notiz?: string | null;
}

export type AufgabeArt = 'aufgabe' | 'termin';

/** GET /aufgaben [P-14] */
export interface Aufgabe {
  id: number;
  art: AufgabeArt;
  titel: string;
  beschreibung: string | null;
  faellig_am: string | null;
  beginn: string | null;
  ende: string | null;
  ort: string | null;
  faellig: string | null;
  ueberfaellig: boolean;
  verantwortlich: BenutzerKurz;
  projekt: { id: number; nummer: string; name: string } | null;
  firma: { id: number; name: string } | null;
  person: { id: number; name: string } | null;
  erledigt_am: string | null;
  erledigt: boolean;
  outlook_event_id: string | null;
  outlook_sync_am: string | null;
  erstellt_am: string;
  erstellt_von: BenutzerKurz | null;
  geaendert_am: string;
}

export interface AufgabeNeu {
  art: AufgabeArt;
  titel: string;
  beschreibung: string | null;
  faellig_am: string | null;
  beginn: string | null;
  ende: string | null;
  ort: string | null;
  verantwortlich_id: number | null;
  projekt_id: number | null;
  firma_id: number | null;
  person_id: number | null;
}

export type AufgabeAenderung = Partial<AufgabeNeu> & { erledigt?: boolean };

// ---------------------------------------------------------------------------
// Block P, Scheibe C: Adapter-Status, Outlook-Kalender, Energie/CO₂, Förderungen, Reklamationen, Auswahlwerte
// [T-03] [P-15] [P-16] [P-17] [P-18] [P-19] [R-03]

/** GET /system/adapter [T-03] */
export interface AdapterEintrag {
  dienst: string;
  bezeichnung: string;
  adapter: string;
  testmodus: boolean;
  bereit: boolean;
  kennungen: string | null;
  /**
   * [A-06] nur bei dienst=ki: Dürfen Lieferanten-PDFs an einen externen KI-Dienst (KI_DOKUMENTE_EXTERN)?
   * Noch nicht im Vertrag (Backend ergänzt es gerade); fehlt es, entscheidet erst die 503-Antwort.
   */
  dokumente_extern?: boolean;
}

export interface AdapterStatus {
  adapter: AdapterEintrag[];
}

/** POST /integrationen/outlook/kalender/abgleichen [P-15] */
export interface KalenderAbgleich {
  angelegt: number;
  aktualisiert: number;
  uebernommen: number;
  konflikte: number;
  in_outlook_geloescht: number;
  geloescht_nachgeholt: number;
}

/** GET /referenzliste?format=json [P-16] */
export interface ReferenzEintrag {
  projekt_id: number;
  nummer: string;
  name: string;
  auftraggeber: { id: number; name: string } | null;
  ort: string | null;
  umsetzung_bis: string | null;
  einsparung_kwh_jahr: number | null;
  einsparung_co2_kg_jahr: number | null;
  co2_faktor_fehlt: boolean;
}

export interface Referenzliste {
  erstellt_am: string;
  eintraege: ReferenzEintrag[];
  summe: {
    einsparung_kwh_jahr: number;
    einsparung_co2_kg_jahr: number;
    projekte: number;
    projekte_mit_co2: number;
  };
}

export type FoerderungStatus = 'geplant' | 'beantragt' | 'bewilligt' | 'abgelehnt' | 'ausbezahlt';

/** GET /foerderungen [P-17] */
export interface Foerderung {
  id: number;
  projekt: { id: number; nummer: string; name: string };
  programm: Wert;
  status: FoerderungStatus;
  frist_antrag: string | null;
  frist_nachweis: string | null;
  betrag_beantragt: number | null;
  betrag_bewilligt: number | null;
  notiz: string | null;
  naechste_frist: { art: 'antrag' | 'nachweis'; datum: string; tage: number } | null;
  erstellt_am: string;
  geaendert_am: string;
}

export interface FoerderungNeu {
  projekt_id: number;
  programm: string;
  status: FoerderungStatus;
  frist_antrag: string | null;
  frist_nachweis: string | null;
  betrag_beantragt: number | null;
  betrag_bewilligt: number | null;
  notiz: string | null;
}

export type FoerderungAenderung = Partial<Omit<FoerderungNeu, 'projekt_id'>>;

export type ReklamationArt = 'reklamation' | 'garantiefall';
export type ReklamationStatus = 'offen' | 'in_bearbeitung' | 'erledigt' | 'abgelehnt';

/** GET /reklamationen [P-18] */
export interface Reklamation {
  id: number;
  art: ReklamationArt;
  firma: { id: number; name: string };
  projekt: { id: number; nummer: string; name: string } | null;
  lieferung_id: number | null;
  lieferant: { id: number; name: string } | null;
  /** [P-18] Block B: Projekt und Lieferant kommen aus der Lieferung */
  aus_lieferung?: boolean;
  lieferung?: { id: number; lieferdatum: string; lieferschein_nr: string | null; bestellung: { id: number; nummer: string }; garantie_bis: string } | null;
  /** garantie_monate > 0 und gemeldet_am <= garantie_bis; null ohne Lieferung */
  in_garantie?: boolean | null;
  gemeldet_am: string;
  beschreibung: string;
  status: ReklamationStatus;
  offen: boolean;
  erledigt_am: string | null;
  verantwortlich: BenutzerKurz | null;
  dokumente: number;
  erstellt_am: string;
  geaendert_am: string;
}

/** POST /reklamationen; mit lieferung_id kommen Projekt und Lieferant aus der Lieferung (Block B, §13.9) */
export interface ReklamationNeu {
  art: ReklamationArt;
  firma_id: number;
  projekt_id?: number | null;
  lieferant_firma_id?: number | null;
  lieferung_id?: number | null;
  gemeldet_am: string | null;
  beschreibung: string;
  status: ReklamationStatus;
  verantwortlich_id: number | null;
}

export type ReklamationAenderung = Partial<ReklamationNeu> & { erledigt_am?: string | null };

/** POST /auswahllisten/{liste}/vorschlaege [R-03] */
export interface WertVorschlagErgebnis {
  ergebnis: 'vorhanden' | 'angelegt' | 'freigabe';
  wert: { id: number; code: string; bezeichnung: string } | null;
  freigabe_id: number | null;
}

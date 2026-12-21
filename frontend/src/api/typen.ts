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

export interface FirmaAusgabe {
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
}

export interface HeuteAnrufenEintrag {
  firma_id: number;
  name: string;
  naechster_kontakt: string;
  ueberfaellig_tage: number;
  status: Wert;
  status_sortierung: number;
  /** laut Vertrag nur der Code (nicht {code, bezeichnung}) */
  klassifizierung: string | null;
  telefon: string | null;
  betreuer_id: number | null;
}

export interface BeschaeftigungAusgabe {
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

export interface PersonAusgabe {
  id: number;
  anrede: string | null;
  titel: string | null;
  vorname: string | null;
  nachname: string;
  name: string;
  mobil: string | null;
  notiz: string | null;
  werbung_erlaubt?: boolean;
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
  };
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
  hochgeladen_von: BenutzerKurz | null;
  hochgeladen_am: string;
}

// Typen Block B laut backend/API-VERTRAG.md, Abschnitt „# Block B“. [B-01] [B-02] [B-03] [P-18] [R-02]
// Ohne preise.ek_sehen entfernt die API die EK- und Margenfelder ganz; darum sind sie hier optional.

export type BestellStatus = 'offen' | 'geliefert' | 'storniert';
export type Lieferstatus = 'offen' | 'teilgeliefert' | 'geliefert' | 'storniert';
export const LIEFERSTATUS: readonly Lieferstatus[] = ['offen', 'teilgeliefert', 'geliefert', 'storniert'];

export interface ProjektKurz {
  id: number;
  nummer: string;
  name: string;
}

export interface FirmaRef {
  id: number;
  name: string;
}

/** Lieferant einer sichtbaren Bestellung: immer mit Id und Name, verlinkt nur bei `sichtbar` (§13.10). */
export interface LieferantRef extends FirmaRef {
  sichtbar?: boolean;
}

export interface VerkaeuferRef {
  id: number;
  kuerzel: string;
  name: string;
}

/** BestellungKurz (Liste) */
export interface BestellungKurz {
  id: number;
  nummer: string;
  geschaeftsjahr: number;
  bestelldatum: string;
  kunde: FirmaRef;
  lieferant: LieferantRef;
  projekt: ProjektKurz | null;
  verkaeufer: VerkaeuferRef | null;
  konditionen: string | null;
  vk_netto: number | null;
  lieferstatus: Lieferstatus;
  /** gespeicherter Status (Ergänzung backend) */
  status?: BestellStatus;
  anzahl_lieferungen: number;
  /** nur bei Filter projekt_id: Wert dieser Bestellung für dieses Projekt (v_bestellung_projekt); ek_netto nur mit preise.ek_sehen */
  projektwert?: { vk_netto: number | null; ek_netto?: number | null };
  /** nur bei Filter firma_id */
  rolle?: 'kunde' | 'lieferant';
  ek_netto?: number | null;
  marge_eur?: number | null;
  marge_pct?: number | null;
}

export interface Lieferung {
  id: number;
  bestellung: { id: number; nummer: string; kunde: FirmaRef; lieferant: FirmaRef };
  lieferdatum: string;
  lieferschein_nr: string | null;
  umfang: string | null;
  /** wirksames Projekt */
  projekt: ProjektKurz | null;
  /** eigene Zuordnung (lieferung.projekt_id gesetzt) */
  projekt_abweichend: boolean;
  vk_netto: number | null;
  ek_netto?: number | null;
  garantie_monate: number;
  garantie_bis: string;
  in_garantie: boolean;
  reklamationen: number;
  erstellt_am: string;
  geaendert_am: string;
}

export interface Projektwert {
  projekt: ProjektKurz | null;
  vk_netto: number | null;
  herkunft: 'anteil' | 'rest';
  ek_netto?: number | null;
}

export interface BestellRechnung {
  id: number;
  art: 'ausgang' | 'eingang';
  nummer: string;
  rechnungsdatum: string;
  betrag_netto: number;
}

export type BestellHinweis = 'typ_kunde_ergaenzt' | 'projekt_phase_pruefen';

export interface Bestellung {
  id: number;
  nummer: string;
  geschaeftsjahr: number;
  kunde: FirmaRef;
  lieferant: LieferantRef;
  projekt: ProjektKurz | null;
  angebot: { id: number; nummer: string; lexware_nummer: string | null } | null;
  verkaeufer: VerkaeuferRef | null;
  bestelldatum: string;
  liefertermin: string | null;
  konditionen: string | null;
  vk_netto: number | null;
  status: BestellStatus;
  lieferstatus: Lieferstatus;
  storno_grund: string | null;
  anzahl_lieferungen: number;
  letzte_lieferung: string | null;
  vk_aufgeteilt: number;
  ek_netto?: number | null;
  marge_eur?: number | null;
  marge_pct?: number | null;
  ek_aufgeteilt?: number;
  lieferungen: Lieferung[];
  projektwerte: Projektwert[];
  rechnungen: BestellRechnung[];
  dokumente: number;
  hinweise?: BestellHinweis[];
  notiz: string | null;
  zusatzfelder: Record<string, unknown>;
  /** [R-03] Werte deaktivierter Felder (nur lesend) */
  zusatzfelder_inaktiv?: Record<string, unknown>;
  /** [R-03] aktive Pflichtfelder ohne Wert */
  zusatzfelder_fehlend?: string[];
  erstellt_am: string;
  geaendert_am: string;
}

export interface AusAngebot {
  angebot_id: number;
  gruppe_lieferant_id: number | null;
  optionen: number[];
}

/** POST /bestellungen – nie `nummer`, `status` oder `garantie_*` senden. */
export interface BestellungNeu {
  kunde_firma_id?: number;
  lieferant_firma_id: number;
  projekt_id?: number | null;
  kunde_beteiligen?: { rolle: string } | null;
  verkaeufer_id?: number | null;
  bestelldatum?: string | null;
  liefertermin?: string | null;
  konditionen?: string | null;
  vk_netto?: number;
  /** nur mit preise.ek_sehen, sonst gar nicht senden (403 ek_recht_noetig) */
  ek_netto?: number | null;
  angebot_id?: number | null;
  aus_angebot?: AusAngebot | null;
  trotzdem?: boolean;
  notiz?: string | null;
  /** [R-03] eigene Felder */
  zusatzfelder?: Record<string, unknown>;
}

export interface BestellungAenderung {
  kunde_firma_id?: number;
  lieferant_firma_id?: number;
  projekt_id?: number | null;
  kunde_beteiligen?: { rolle: string } | null;
  verkaeufer_id?: number | null;
  bestelldatum?: string;
  liefertermin?: string | null;
  konditionen?: string | null;
  vk_netto?: number | null;
  ek_netto?: number | null;
  notiz?: string | null;
  status?: 'offen' | 'geliefert';
  /** [R-03] je Schlüssel zusammenführen, null entfernt (auch nach Storno erlaubt) */
  zusatzfelder?: Record<string, unknown>;
}

/** POST /bestellungen/{id}/lieferungen – nie `garantie_bis` senden. */
export interface LieferungNeu {
  lieferdatum: string;
  lieferschein_nr?: string | null;
  umfang?: string | null;
  projekt_id?: number | null;
  vk_netto?: number | null;
  ek_netto?: number | null;
  garantie_monate?: number | null;
  letzte_lieferung?: boolean;
}

/** PATCH /lieferungen/{id}: ohne `letzte_lieferung`; lieferdatum und garantie_monate nicht null. */
export type LieferungAenderung = Partial<Omit<LieferungNeu, 'letzte_lieferung' | 'lieferdatum' | 'garantie_monate'>> & {
  lieferdatum?: string;
  garantie_monate?: number;
};

export interface Kennzahlen {
  anzahl: number;
  vk_netto: number;
  ek_netto?: number;
  marge_eur?: number;
  marge_pct?: number | null;
  anzahl_ohne_ek?: number;
}

export interface Vergleich {
  gj: number;
  vorjahr: number;
  vergleich: 'zeitraum' | 'ganzes_jahr';
  stichtag: string;
  zeitraum: { von: string; bis: string };
  vorjahr_zeitraum: { von: string; bis: string };
  aktuell: Kennzahlen;
  vorjahr_werte: Kennzahlen;
  veraenderung: {
    anzahl: number;
    anzahl_pct: number | null;
    vk_netto: number;
    vk_pct: number | null;
    marge_eur?: number;
    marge_eur_pct?: number | null;
    marge_pct_punkte?: number | null;
    /** nur mit preise.ek_sehen (Ergänzung backend) */
    ek_netto?: number;
    ek_pct?: number | null;
    anzahl_ohne_ek?: number;
  };
  monate: {
    monat: string;
    aktuell: { anzahl: number; vk_netto: number; marge_eur?: number };
    vorjahr_werte: { anzahl: number; vk_netto: number; marge_eur?: number };
  }[];
}

export interface BestellvorschlagGruppe {
  lieferant: { id: number; name: string; ist_lieferant: boolean } | null;
  vk_netto: number;
  anzahl_positionen: number;
  ek_netto?: number | null;
  anzahl_ohne_ek?: number;
  optionen: { position_id: number; pos_nr: number; text: string; vk_gesamt: number; ek_gesamt?: number | null }[];
}

export interface Bestellvorschlag {
  angebot: { id: number; nummer: string; firma: FirmaRef; projekt: ProjektKurz | null; annahme_bemerkung: string | null };
  vorschlag: { kunde_firma_id: number; projekt_id: number | null; verkaeufer_id: number | null };
  gruppen: BestellvorschlagGruppe[];
  bestehende_bestellungen: { id: number; nummer: string; lieferant: FirmaRef; vk_netto: number | null; lieferstatus: Lieferstatus }[];
}

export interface LieferantAuswahl {
  id: number;
  name: string;
  ort: string | null;
}

// [K-21] Aktionen eines Entwurfs: Felder zum Korrigieren und Umwandlung zurück in die Vertragsform.
import type { Aktion, AktionAusgabe, PersonAenderungen } from '../api/typen';

export type FeldArt = 'text' | 'textarea' | 'date' | 'tel' | 'email' | 'liste';

export interface FeldDef {
  feld: string;
  /** i18n-Schlüssel der Beschriftung (T-04) */
  schluessel: string;
  art: FeldArt;
  /** Auswahlliste bei art = liste */
  liste?: string;
  pflicht?: boolean;
}

export const FELDER: Readonly<Record<Aktion['typ'], readonly FeldDef[]>> = {
  notiz: [
    { feld: 'art', schluessel: 'verlauf.art', art: 'liste', liste: 'verlaufsart', pflicht: true },
    { feld: 'betreff', schluessel: 'verlauf.betreff', art: 'text' },
    { feld: 'text', schluessel: 'verlauf.text', art: 'textarea', pflicht: true },
  ],
  naechster_kontakt: [{ feld: 'datum', schluessel: 'firmaFormular.naechsterKontakt', art: 'date', pflicht: true }],
  person_vorschlag: [
    { feld: 'anrede', schluessel: 'ansprechpartner.felder.anrede', art: 'text' },
    { feld: 'titel', schluessel: 'ansprechpartner.felder.titel', art: 'text' },
    { feld: 'vorname', schluessel: 'ansprechpartner.felder.vorname', art: 'text' },
    { feld: 'nachname', schluessel: 'ansprechpartner.felder.nachname', art: 'text', pflicht: true },
    { feld: 'funktion', schluessel: 'ansprechpartner.felder.funktion', art: 'text' },
    { feld: 'abteilung', schluessel: 'ansprechpartner.felder.abteilung', art: 'text' },
    { feld: 'telefon', schluessel: 'ansprechpartner.felder.telefon', art: 'tel' },
    { feld: 'mobil', schluessel: 'ansprechpartner.felder.mobil', art: 'tel' },
    { feld: 'email', schluessel: 'ansprechpartner.felder.email', art: 'email' },
    { feld: 'notiz', schluessel: 'person.notiz', art: 'textarea' },
  ],
  person_aenderung_vorschlag: [
    { feld: 'funktion', schluessel: 'ansprechpartner.felder.funktion', art: 'text' },
    { feld: 'abteilung', schluessel: 'ansprechpartner.felder.abteilung', art: 'text' },
    { feld: 'telefon', schluessel: 'ansprechpartner.felder.telefon', art: 'tel' },
    { feld: 'email', schluessel: 'ansprechpartner.felder.email', art: 'email' },
    { feld: 'bis', schluessel: 'freigaben.person.bis', art: 'date' },
    { feld: 'notiz', schluessel: 'freigaben.person.notiz', art: 'textarea' },
  ],
  lead: [
    { feld: 'quelle', schluessel: 'leads.filter.quelle', art: 'liste', liste: 'lead_quelle', pflicht: true },
    { feld: 'firmenname', schluessel: 'leads.felder.firma', art: 'text' },
    { feld: 'kontaktname', schluessel: 'leads.felder.kontakt', art: 'text' },
    { feld: 'telefon', schluessel: 'leads.felder.telefon', art: 'tel' },
    { feld: 'email', schluessel: 'leads.felder.email', art: 'email' },
    { feld: 'nachricht', schluessel: 'leads.felder.nachricht', art: 'textarea' },
  ],
};

/** Ausgabefelder (beschreibung) entfernen; der Rest geht unverändert per PATCH zurück. */
export function zumSenden(a: AktionAusgabe): Aktion {
  const kopie: Record<string, unknown> = { ...a };
  delete kopie.beschreibung;
  return kopie as unknown as Aktion;
}

function alsText(wert: unknown): string {
  return wert === null || wert === undefined ? '' : String(wert);
}

/** Aktuelle Werte der korrigierbaren Felder als Text. */
export function werteAus(a: Aktion): Record<string, string> {
  const quelle: Record<string, unknown> =
    a.typ === 'person_aenderung_vorschlag' ? { ...a.aenderungen } : (a as unknown as Record<string, unknown>);
  return Object.fromEntries(FELDER[a.typ].map((f) => [f.feld, alsText(quelle[f.feld])]));
}

/** Pflichtfelder ohne Wert. */
export function fehlendePflicht(a: Aktion, werte: Record<string, string>): string[] {
  return FELDER[a.typ].filter((f) => f.pflicht && !(werte[f.feld] ?? '').trim()).map((f) => f.feld);
}

/** Neue Aktion mit den korrigierten Werten (leere Felder -> null bzw. bei Änderungen weggelassen). */
export function aktionMit(a: Aktion, werte: Record<string, string>): Aktion {
  if (a.typ === 'person_aenderung_vorschlag') {
    const korrigierbar = new Set(FELDER[a.typ].map((f) => f.feld));
    // nicht korrigierbare Felder (z. B. ist_hauptkontakt) bleiben, leere korrigierbare entfallen
    const aenderungen = Object.fromEntries([
      ...Object.entries(a.aenderungen).filter(([k]) => !korrigierbar.has(k)),
      ...[...korrigierbar].map((k) => [k, (werte[k] ?? '').trim()] as const).filter(([, v]) => v !== ''),
    ]);
    return { ...a, aenderungen: aenderungen as PersonAenderungen };
  }
  const neu: Record<string, unknown> = { ...a };
  for (const f of FELDER[a.typ]) {
    const wert = (werte[f.feld] ?? '').trim();
    neu[f.feld] = wert === '' && !f.pflicht ? null : wert;
  }
  return neu as unknown as Aktion;
}

export const ZUR_FREIGABE: ReadonlySet<Aktion['typ']> = new Set(['person_vorschlag', 'person_aenderung_vorschlag']);

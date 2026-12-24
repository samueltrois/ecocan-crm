// [R-03] Eigene Felder (zusatzfelder) an Firma, Person, Beschäftigung, Projekt, Angebot, Bestellung, Lead
// (Vertrag Block R, R2): Umwandlung Eingabe <-> gespeicherter Wert, Body für POST (vollständig, ohne leere Werte) und
// PATCH (nur geänderte Schlüssel, null entfernt, nichts geändert = Schlüssel gar nicht senden), Fehler je Feld.
import i18next, { type TFunction } from 'i18next';
import { useState } from 'react';
import { ApiFehler } from '../api/client';
import { felddefinitionenLaden, type FeldDefinition, type FeldObjekt } from '../api/verwaltung';
import { zahlFuerEingabe, zahlLesen } from '../seiten/projekt/werkzeug';
import { FEHLER_SCHLUESSEL, fehlerCode, fehlerDetails } from './fehler';
import { useAnfrage } from './useAnfrage';

/** Gespeicherte Werte wie in der API (`zusatzfelder`). */
export type ZusatzWerte = Record<string, unknown>;
/** Eingabezustand je Feld: Text (text, zahl, datum, auswahl, ja_nein als 'true'/'false'/'') oder Liste (mehrfachauswahl). */
export type ZusatzEingabe = Record<string, string | string[]>;

/**
 * Felddefinitionen eines Objekts (auch inaktive, für die Bezeichnung von `zusatzfelder_inaktiv`). Fehler beim Laden
 * werden verschluckt: ohne Definitionen erscheint nichts (§14.8: kein leerer Kasten).
 * `laden` ist wahr, bis die erste Antwort (oder ein Fehler) da ist: Solange sind die Feldnamen unbekannt.
 */
export function useFelddefinitionen(objekt: FeldObjekt): { definitionen: FeldDefinition[]; laden: boolean } {
  const { daten, laden } = useAnfrage(`felddefinitionen|${objekt}|alle`, (signal) => felddefinitionenLaden(objekt, false, signal));
  const definitionen = Array.isArray(daten)
    ? daten.filter((d) => d.objekt === objekt).sort((a, b) => a.sortierung - b.sortierung || a.code.localeCompare(b.code))
    : [];
  return { definitionen, laden: laden && daten === null };
}

export function aktiveFelder(definitionen: readonly FeldDefinition[]): FeldDefinition[] {
  return definitionen.filter((d) => d.aktiv);
}

export function feldName(d: FeldDefinition, sprache: string): string {
  return d.uebersetzungen?.[sprache] ?? d.bezeichnung;
}

function eingabeWert(d: FeldDefinition, wert: unknown): string | string[] {
  if (wert === null || wert === undefined) return d.datentyp === 'mehrfachauswahl' ? [] : '';
  switch (d.datentyp) {
    case 'mehrfachauswahl':
      return Array.isArray(wert) ? wert.map(String) : [];
    case 'ja_nein':
      return wert === true ? 'true' : wert === false ? 'false' : '';
    case 'zahl':
      return typeof wert === 'number' ? zahlFuerEingabe(wert) : String(wert);
    default:
      return String(wert);
  }
}

/** Eingabezustand aus gespeicherten Werten (nur aktive Felder). */
export function eingabeAusWerten(definitionen: readonly FeldDefinition[], werte: ZusatzWerte | null | undefined): ZusatzEingabe {
  const e: ZusatzEingabe = {};
  for (const d of aktiveFelder(definitionen)) e[d.code] = eingabeWert(d, werte?.[d.code]);
  return e;
}

/** Eingabe -> Wert; null = leer (Schlüssel entfernen); undefined = ungültig. */
function wertAusEingabe(d: FeldDefinition, eingabe: string | string[] | undefined): unknown {
  if (eingabe === undefined) return null;
  if (d.datentyp === 'mehrfachauswahl') {
    const liste = Array.isArray(eingabe) ? [...new Set(eingabe)] : [];
    return liste.length > 0 ? liste : null;
  }
  const text = Array.isArray(eingabe) ? '' : eingabe.trim();
  if (text === '') return null;
  switch (d.datentyp) {
    case 'zahl': {
      const zahl = zahlLesen(text, 10);
      if (zahl === null) return null;
      return zahl === undefined || !Number.isFinite(zahl) ? undefined : zahl;
    }
    case 'ja_nein':
      return text === 'true';
    case 'datum':
      return /^\d{4}-\d{2}-\d{2}$/.test(text) && text >= '1900-01-01' && text <= '2099-12-31' ? text : undefined;
    default:
      return text;
  }
}

export interface ZusatzErgebnis {
  /** Werte aller aktiven Felder; null = leer */
  werte: Record<string, unknown>;
  /** Fehler je Code (schon übersetzt) */
  fehler: Record<string, string>;
}

/** Prüft die Eingabe: Datentyp und Pflicht (Pflicht nur, wenn `pflichtPruefen`). */
export function eingabePruefen(definitionen: readonly FeldDefinition[], eingabe: ZusatzEingabe, pflichtPruefen = true): ZusatzErgebnis {
  const werte: Record<string, unknown> = {};
  const fehler: Record<string, string> = {};
  for (const d of aktiveFelder(definitionen)) {
    const w = wertAusEingabe(d, eingabe[d.code]);
    if (w === undefined) {
      fehler[d.code] = i18next.t(d.datentyp === 'datum' ? 'zusatzfelder.ungueltigDatum' : 'zusatzfelder.ungueltigZahl');
      continue;
    }
    if (w === null && d.pflicht && pflichtPruefen) fehler[d.code] = i18next.t('fehler.api.zusatzfeld_pflicht');
    werte[d.code] = w;
  }
  return { werte, fehler };
}

/** POST: vollständiges Objekt, leere Werte weggelassen. */
export function zusatzfelderFuerNeu(werte: Record<string, unknown>): ZusatzWerte {
  return Object.fromEntries(Object.entries(werte).filter(([, w]) => w !== null && w !== undefined));
}

function gleich(a: unknown, b: unknown): boolean {
  return JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
}

/**
 * PATCH: nur geänderte Schlüssel aktiver Felder; leer -> null (entfernen). Werte inaktiver Felder werden nie gesendet.
 * Kein geänderter Schlüssel -> undefined (dann `zusatzfelder` gar nicht senden, sonst prüft die API die Pflicht).
 */
export function zusatzfelderAenderung(alt: ZusatzWerte | null | undefined, werte: Record<string, unknown>): ZusatzWerte | undefined {
  const diff: ZusatzWerte = {};
  for (const [code, neu] of Object.entries(werte)) {
    if (!gleich(alt?.[code], neu)) diff[code] = neu ?? null;
  }
  return Object.keys(diff).length > 0 ? diff : undefined;
}

/** API-Fehler, die sich auf ein Zusatzfeld beziehen (details.feld = "zusatzfelder.<code>"). */
const ZUSATZ_CODES: ReadonlySet<string> = new Set(['zusatzfeld_unbekannt', 'zusatzfeld_inaktiv', 'zusatzfeld_typ', 'zusatzfeld_pflicht', 'auswahlwert_unbekannt']);
const FELD_MUSTER = /(?:^|\.)zusatzfelder\.([a-z][a-z0-9_]*)$/;

/** 422 mit details.feld = "zusatzfelder.<code>" oder 422 validierung mit Liste -> {code: Text}. */
export function zusatzFehlerAusApi(t: TFunction, fehler: unknown): Record<string, string> {
  const ergebnis: Record<string, string> = {};
  const code = fehlerCode(fehler);
  if (code && ZUSATZ_CODES.has(code)) {
    const feld = fehlerDetails(fehler).feld;
    const treffer = typeof feld === 'string' ? feld.match(FELD_MUSTER) : null;
    const schluessel = FEHLER_SCHLUESSEL[code];
    if (treffer?.[1] && schluessel) ergebnis[treffer[1]] = t(schluessel);
  }
  if (code === 'validierung' && fehler instanceof ApiFehler && Array.isArray(fehler.details)) {
    for (const e of fehler.details as { feld?: unknown; hinweis?: unknown }[]) {
      const feld = typeof e?.feld === 'string' ? e.feld : '';
      const treffer = feld.match(FELD_MUSTER);
      if (treffer?.[1]) ergebnis[treffer[1]] = String(e.hinweis ?? t('fehler.api.zusatzfeld_typ'));
    }
  }
  return ergebnis;
}

export interface ZusatzFormular {
  definitionen: FeldDefinition[];
  /** Felddefinitionen noch unterwegs (siehe useFelddefinitionen) */
  laden: boolean;
  eingabe: ZusatzEingabe;
  setzen: (code: string, wert: string | string[]) => void;
  /** Fehler je Code (Eingabeprüfung oder Server) */
  fehler: Record<string, string>;
  /** POST: prüft Typ und Pflicht; null bei Fehlern, sonst das vollständige Objekt ohne leere Werte. */
  fuerNeu: () => ZusatzWerte | null;
  /**
   * PATCH: prüft Typ; Pflicht nur, wenn sich etwas ändert (wie die API). `ok: false` bei Fehlern; `diff` undefined,
   * wenn sich nichts geändert hat (dann `zusatzfelder` nicht senden).
   */
  fuerAenderung: (alt: ZusatzWerte | null | undefined) => { ok: boolean; diff: ZusatzWerte | undefined };
  /** API-Fehler an die Felder hängen; true, wenn er ein Zusatzfeld betrifft. */
  serverFehler: (t: TFunction, fehler: unknown) => boolean;
  zuruecksetzen: () => void;
}

/** Zustand der Zusatzfelder in einem Formular (Anlegen oder Bearbeiten). `gespeichert` = bisherige Werte. */
export function useZusatzfelderFormular(objekt: FeldObjekt, gespeichert?: ZusatzWerte | null): ZusatzFormular {
  const { definitionen, laden } = useFelddefinitionen(objekt);
  const [eingabe, setEingabe] = useState<ZusatzEingabe | null>(null);
  const [fehler, setFehler] = useState<Record<string, string>>({});
  const aktuell = eingabe ?? eingabeAusWerten(definitionen, gespeichert);
  return {
    definitionen,
    laden,
    eingabe: aktuell,
    fehler,
    setzen: (code, wert) => {
      setEingabe({ ...aktuell, [code]: wert });
      setFehler((alt) => Object.fromEntries(Object.entries(alt).filter(([c]) => c !== code)));
    },
    fuerNeu: () => {
      const r = eingabePruefen(definitionen, aktuell, true);
      setFehler(r.fehler);
      return Object.keys(r.fehler).length > 0 ? null : zusatzfelderFuerNeu(r.werte);
    },
    fuerAenderung: (alt) => {
      const ohnePflicht = eingabePruefen(definitionen, aktuell, false);
      const diff = Object.keys(ohnePflicht.fehler).length > 0 ? undefined : zusatzfelderAenderung(alt, ohnePflicht.werte);
      const r = diff === undefined ? ohnePflicht : eingabePruefen(definitionen, aktuell, true);
      setFehler(r.fehler);
      return { ok: Object.keys(r.fehler).length === 0, diff };
    },
    serverFehler: (t, err) => {
      const f = zusatzFehlerAusApi(t, err);
      setFehler(f);
      return Object.keys(f).length > 0;
    },
    zuruecksetzen: () => {
      setEingabe(null);
      setFehler({});
    },
  };
}

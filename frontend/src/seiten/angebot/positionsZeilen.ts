// [A-02] [A-04] [R-02] Bearbeitungszustand der Angebotspositionen und Umwandlung in den Body von
// PUT /angebote/{id}/positionen. Die Preisregel (welche Preisfelder gesendet werden) steht nur hier.
import type { AehnlichePosition, AngebotPosition, Artikel, PositionEingabe } from '../../api/typenAngebot';
import { zahlFuerEingabe, zahlLesen } from '../projekt/werkzeug';

/**
 * Wie der Preis einer Position entsteht (nur mit preise.ek_sehen bekannt und änderbar):
 * - `auto`: Faktor aus Projekt oder Standard, der Server ermittelt ihn (faktor_quelle standard/projekt);
 * - `manuell`: Faktor an der Position (faktor_quelle manuell);
 * - `vk_direkt`: VK direkt eingegeben (faktor null).
 */
export type Preisart = 'auto' | 'manuell' | 'vk_direkt';

export interface Reihe {
  schluessel: number;
  id: number | null;
  artikel_id: number | null;
  produktgruppe: string;
  text: string;
  menge: string;
  einheit: string;
  ek: string;
  faktor: string;
  vk: string;
  rabatt: string;
  optional: boolean;
  preisart: Preisart;
  /** [A-04] Anzeige des verknüpften Artikels (aus der Position oder der Auswahl) */
  artikelAnzeige?: { bezeichnung: string; artikelnummer: string | null } | null;
  /** Anzeigename der Produktgruppe, falls sie nicht (mehr) in der aktiven Liste steht */
  produktgruppeName?: string | null;
  /** gespeicherte Position (Anzeige von Herkunft, Gesamt, Marge) */
  original: AngebotPosition | null;
}

let naechster = 1;

export function neueReihe(): Reihe {
  return {
    schluessel: naechster++,
    id: null,
    artikel_id: null,
    produktgruppe: '',
    text: '',
    menge: '1',
    einheit: 'Stk',
    ek: '',
    faktor: '',
    vk: '',
    rabatt: '',
    optional: false,
    preisart: 'auto',
    original: null,
  };
}

export function reiheAusPosition(p: AngebotPosition, ekSehen: boolean): Reihe {
  const preisart: Preisart = !ekSehen
    ? 'vk_direkt'
    : p.faktor_quelle === 'manuell'
      ? 'manuell'
      : p.faktor_quelle === 'standard' || p.faktor_quelle === 'projekt'
        ? 'auto'
        : 'vk_direkt';
  return {
    schluessel: naechster++,
    id: p.id,
    artikel_id: p.artikel?.id ?? null,
    artikelAnzeige: p.artikel ? { bezeichnung: p.artikel.bezeichnung, artikelnummer: p.artikel.artikelnummer } : null,
    produktgruppe: p.produktgruppe?.code ?? '',
    text: p.text,
    menge: zahlFuerEingabe(p.menge),
    einheit: p.einheit,
    ek: ekSehen ? zahlFuerEingabe(p.ek_einzel) : '',
    faktor: ekSehen && preisart === 'manuell' ? zahlFuerEingabe(p.faktor) : '',
    // Bei gerechneten Positionen steht der VK nicht im Eingabefeld: er entsteht aus EK × Faktor.
    vk: preisart === 'vk_direkt' ? zahlFuerEingabe(p.vk_einzel) : '',
    rabatt: p.rabatt_pct ? zahlFuerEingabe(p.rabatt_pct) : '',
    optional: p.ist_optional,
    preisart,
    original: p,
  };
}

/** Vergleichbarer Inhalt einer Reihe (ohne Schlüssel und Original), um ungespeicherte Änderungen zu erkennen. */
export function inhalt(r: Reihe): string {
  return JSON.stringify([r.id, r.artikel_id, r.produktgruppe, r.text, r.menge, r.einheit, r.ek, r.faktor, r.vk, r.rabatt, r.optional, r.preisart]);
}

/** [A-02] Eingabe im Faktorfeld: Faktor gesetzt = manuell; geleert = wieder automatisch. */
export function faktorEingeben(r: Reihe, text: string): Reihe {
  return { ...r, faktor: text, vk: '', preisart: text.trim() ? 'manuell' : 'auto' };
}

/** [A-02] Eingabe im VK-Feld: VK gesetzt = „VK direkt“ (Faktor leer); geleert = wieder automatisch. */
export function vkEingeben(r: Reihe, text: string, ekSehen: boolean): Reihe {
  if (!ekSehen) return { ...r, vk: text };
  return { ...r, vk: text, faktor: '', preisart: text.trim() ? 'vk_direkt' : 'auto' };
}

/**
 * [A-04] Frühere Position übernehmen: Text, Einheit und Preis als „VK direkt“ (nie Faktor und VK zugleich);
 * Artikel und Produktgruppe werden mit verknüpft (artikel_id, produktgruppe-Code aus der Antwort).
 */
export function aehnlicheUebernehmen(r: Reihe, a: AehnlichePosition, ekSehen: boolean): Reihe {
  return {
    ...r,
    artikel_id: a.artikel_id ?? null,
    artikelAnzeige: null,
    produktgruppe: a.produktgruppe?.code ?? '',
    produktgruppeName: a.produktgruppe?.name ?? null,
    text: a.text,
    einheit: a.einheit,
    vk: zahlFuerEingabe(a.vk_einzel),
    rabatt: a.rabatt_pct ? zahlFuerEingabe(a.rabatt_pct) : '',
    faktor: '',
    ek: ekSehen && typeof a.ek_einzel === 'number' ? zahlFuerEingabe(a.ek_einzel) : r.ek,
    preisart: 'vk_direkt',
  };
}

export type Pruefung = { feld: 'text' | 'menge' | 'ek' | 'faktor' | 'vk' | 'rabatt'; schluessel: string };

/**
 * [A-02] [R-02] Reihe -> PositionEingabe. Regeln (Vertrag Block A, „Positionen und Faktoren“):
 * - Mit preise.ek_sehen je nach Preisart: manuell = EK + Faktor; auto = EK (Server ermittelt Faktor und VK);
 *   VK direkt = EK + VK. Nie Faktor und VK zugleich (sonst 422 validierung).
 * - Ohne preise.ek_sehen fehlen die Schlüssel `ek_einzel` und `faktor` ganz (sonst 403 ek_recht_noetig).
 *   Der VK wird immer mitgeschickt (auch unverändert), damit der Server eine Position mit direktem VK nicht neu
 *   berechnet; der Server behält bei bekannter id EK und Faktor (Vertragslücke: ob ein unveränderter VK eine
 *   gerechnete Position zu „VK direkt“ macht, regelt der Vertrag nicht ausdrücklich).
 */
export function positionFuerPut(r: Reihe, ekSehen: boolean): PositionEingabe | Pruefung {
  const text = r.text.trim();
  if (!text) return { feld: 'text', schluessel: 'angebote.pos.pruefung.text' };
  const menge = zahlLesen(r.menge, 3);
  if (typeof menge !== 'number' || menge <= 0) return { feld: 'menge', schluessel: 'angebote.pos.pruefung.menge' };
  const rabatt = zahlLesen(r.rabatt, 2);
  if (rabatt === undefined || (rabatt !== null && (rabatt < 0 || rabatt > 100))) {
    return { feld: 'rabatt', schluessel: 'angebote.pos.pruefung.rabatt' };
  }
  const vk = zahlLesen(r.vk, 4);
  if (vk === undefined || (vk !== null && vk < 0)) return { feld: 'vk', schluessel: 'angebote.pos.pruefung.vk' };
  const basis = {
    id: r.id,
    artikel_id: r.artikel_id,
    produktgruppe: r.produktgruppe || null,
    text,
    menge,
    einheit: r.einheit.trim() || 'Stk',
    rabatt_pct: rabatt ?? 0,
    ist_optional: r.optional,
  };
  if (!ekSehen) {
    return { ...basis, vk_einzel: vk };
  }
  const ek = zahlLesen(r.ek, 4);
  if (ek === undefined || (ek !== null && ek < 0)) return { feld: 'ek', schluessel: 'angebote.pos.pruefung.ek' };
  if (r.preisart === 'manuell') {
    const faktor = zahlLesen(r.faktor, 3, true);
    if (typeof faktor !== 'number' || faktor <= 0) return { feld: 'faktor', schluessel: 'angebote.pos.pruefung.faktor' };
    if (ek === null) return { feld: 'ek', schluessel: 'angebote.pos.pruefung.faktorOhneEk' };
    return { ...basis, ek_einzel: ek, faktor, vk_einzel: null };
  }
  if (r.preisart === 'vk_direkt') {
    return { ...basis, ek_einzel: ek, faktor: null, vk_einzel: vk };
  }
  return { ...basis, ek_einzel: ek, faktor: null, vk_einzel: null };
}

export function istPruefung(x: PositionEingabe | Pruefung): x is Pruefung {
  return 'feld' in x && 'schluessel' in x && !('text' in x);
}

/** Herkunft des Faktors zur Anzeige (nur mit preise.ek_sehen aufrufen). */
export function herkunftSchluessel(r: Reihe, unveraendert: boolean): string {
  if (unveraendert && r.original) {
    const q = r.original.faktor_quelle;
    if (q === 'manuell') return 'angebote.pos.herkunft.position';
    if (q === 'projekt') return 'angebote.pos.herkunft.projekt';
    if (q === 'standard') return 'angebote.pos.herkunft.standard';
    return 'angebote.pos.herkunft.vkDirekt';
  }
  if (r.preisart === 'manuell') return 'angebote.pos.herkunft.position';
  if (r.preisart === 'vk_direkt') return 'angebote.pos.herkunft.vkDirekt';
  return 'angebote.pos.herkunft.automatisch';
}

/**
 * [A-04] Artikel aus dem Stamm wählen: verknüpft artikel_id und schlägt Text (wenn leer), Einheit und Produktgruppe vor.
 * [R-02] Den Listen-EK übernimmt nur, wer preise.ek_sehen hat, und nur in ein leeres EK-Feld.
 */
export function artikelUebernehmen(r: Reihe, a: Artikel, ekSehen: boolean): Reihe {
  return {
    ...r,
    artikel_id: a.id,
    artikelAnzeige: { bezeichnung: a.bezeichnung, artikelnummer: a.artikelnummer },
    text: r.text.trim() ? r.text : a.bezeichnung,
    einheit: a.einheit || r.einheit,
    produktgruppe: a.produktgruppe?.code ?? r.produktgruppe,
    produktgruppeName: a.produktgruppe?.name ?? r.produktgruppeName ?? null,
    ek: ekSehen && !r.ek.trim() && typeof a.ek_listenpreis === 'number' ? zahlFuerEingabe(a.ek_listenpreis) : r.ek,
  };
}

/** [A-04] Verknüpfung mit dem Artikel lösen (Text, Preise bleiben). */
export function artikelLoesen(r: Reihe): Reihe {
  return { ...r, artikel_id: null, artikelAnzeige: null };
}

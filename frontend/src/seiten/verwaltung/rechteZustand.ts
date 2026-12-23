// [R-01] [R-02] [R-03] Rechte je Person: Zustand je Recht mit drei Stufen (§14.1). Grundlage ist immer
// `rechte_detail` aus der API (vorlage, abweichung, wirksam); hier wird nur die Eingabe in Abweichungen übersetzt.
import type { Abweichung, RechtDetail, RollenvorlageAusgabe } from '../../api/verwaltung';

export type RechtZustand = 'vorlage' | 'zusaetzlich' | 'entzogen';

/** Die drei Sonderrechte, die oben eigene Schalter haben (R-02, R-03). */
export const SONDERRECHTE = ['firma.lesen_alle', 'preise.ek_sehen', 'felder.verwalten'] as const;

export function zustandAusDetail(d: RechtDetail): RechtZustand {
  if (d.abweichung === true) return 'zusaetzlich';
  if (d.abweichung === false) return 'entzogen';
  return 'vorlage';
}

export function zustaendeAusDetail(detail: readonly RechtDetail[]): Record<string, RechtZustand> {
  return Object.fromEntries(detail.map((d) => [d.code, zustandAusDetail(d)]));
}

/**
 * Vollständige Liste der Abweichungen für PUT /benutzer/{id}/rechte (ersetzt alle). Nur echte Abweichungen:
 * „zusätzlich“ nur bei Rechten außerhalb der Vorlage, „entzogen“ nur bei Rechten der Vorlage.
 */
export function abweichungenAusZustand(detail: readonly RechtDetail[], zustand: Readonly<Record<string, RechtZustand>>): Abweichung[] {
  const ergebnis: Abweichung[] = [];
  for (const d of detail) {
    const z = zustand[d.code] ?? 'vorlage';
    if (z === 'zusaetzlich' && !d.vorlage) ergebnis.push({ recht_code: d.code, erlaubt: true });
    if (z === 'entzogen' && d.vorlage) ergebnis.push({ recht_code: d.code, erlaubt: false });
  }
  return ergebnis;
}

/** Gewünschter Stand (an/aus) eines Rechts aus Vorlage und Zustand – für die Schalter und die Anzeige vor dem Speichern. */
export function istAn(d: RechtDetail, z: RechtZustand | undefined): boolean {
  if (z === 'zusaetzlich') return true;
  if (z === 'entzogen') return false;
  return d.vorlage;
}

/** Schalter an/aus -> Zustand (Tabelle: an+Vorlage = wie Vorlage, an ohne Vorlage = zusätzlich, aus+Vorlage = entzogen). */
export function zustandFuerSchalter(d: RechtDetail, an: boolean): RechtZustand {
  if (an) return d.vorlage ? 'vorlage' : 'zusaetzlich';
  return d.vorlage ? 'entzogen' : 'vorlage';
}

/**
 * Vorschau beim Wechsel der Rollenvorlage (§14.1): Die Abweichungen bleiben erhalten, die API löscht nur die danach
 * überflüssigen. Wirksam neu = (Rechte der neuen Vorlage ∪ zusätzliche) − entzogene.
 */
export function vorschauVorlagenwechsel(
  detail: readonly RechtDetail[],
  neueVorlage: RollenvorlageAusgabe,
): { dazu: string[]; weg: string[] } {
  const neu = new Set(neueVorlage.rechte);
  const dazu: string[] = [];
  const weg: string[] = [];
  for (const d of detail) {
    const wirksamNeu = d.abweichung === true ? true : d.abweichung === false ? false : neu.has(d.code);
    if (wirksamNeu && !d.wirksam) dazu.push(d.code);
    if (!wirksamNeu && d.wirksam) weg.push(d.code);
  }
  return { dazu, weg };
}

/** Gruppe eines Rechts für das Akkordeon: Vorsilbe vor dem Punkt (z. B. „angebot“ aus „angebot.bearbeiten“). */
export function rechtGruppe(code: string): string {
  const i = code.indexOf('.');
  return i > 0 ? code.slice(0, i) : code;
}

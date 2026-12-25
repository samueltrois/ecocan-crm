// [Z-03] Handbuch (docs/handbuch.md) in Teile, Kapitel und Abschnitte zerlegen. Reine Textarbeit, ohne React und ohne Node,
// damit Build (handbuch-plugin.ts), Seite und Tests dieselben Regeln nutzen.

export interface HandbuchTeile {
  /** Für alle: Kapitel 1 bis n und Anhang A (Drehplan) */
  haupt: string;
  /** Anhang B, C, … (Test, Installation, Betrieb): nur mit Verwaltungsrecht */
  technik: string;
}

export interface Abschnitt {
  slug: string;
  titel: string;
  text: string;
}

export interface Kapitel extends Abschnitt {
  abschnitte: Abschnitt[];
}

export interface Treffer {
  slug: string;
  kapitel: string;
  abschnitt: string | null;
  auszug: string;
}

/** Sprungmarke wie bei GitHub, damit die Verweise im Handbuch („#2-erste-schritte“) auch hier treffen. */
export function slug(titel: string): string {
  return titel
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s_-]/gu, '')
    .trim()
    .replace(/\s/g, '-');
}

/** Text an Überschriften einer Ebene teilen; Zeilen in Codeblöcken (z. B. „# Kommentar“) zählen nicht. */
function anUeberschriften(text: string, marke: '## ' | '### '): { kopf: string; teile: { titel: string; text: string }[] } {
  const kopf: string[] = [];
  const teile: { titel: string; zeilen: string[] }[] = [];
  let imCode = false;
  for (const zeile of text.split(/\r?\n/)) {
    if (/^\s*(```|~~~)/.test(zeile)) imCode = !imCode;
    if (!imCode && zeile.startsWith(marke)) {
      teile.push({ titel: zeile.slice(marke.length).trim(), zeilen: [] });
    } else {
      (teile.at(-1)?.zeilen ?? kopf).push(zeile);
    }
  }
  return { kopf: kopf.join('\n'), teile: teile.map((t) => ({ titel: t.titel, text: t.zeilen.join('\n') })) };
}

/** Alle Anhänge außer A sind für die Technik. Ein neuer Anhang D ist damit zuerst verborgen, nicht versehentlich offen. */
export function handbuchTeilen(text: string): HandbuchTeile {
  const { kopf, teile } = anUeberschriften(text, '## ');
  const alsText = (t: { titel: string; text: string }) => `## ${t.titel}\n${t.text}`;
  const technisch = (titel: string) => /^Anhang (?!A\b)/.test(titel);
  return {
    haupt: [kopf, ...teile.filter((t) => !technisch(t.titel)).map(alsText)].join('\n'),
    technik: teile.filter((t) => technisch(t.titel)).map(alsText).join('\n'),
  };
}

const ohneTrennlinie = (text: string) => text.replace(/\n---\s*$/, '').trim();
const ohneAuszeichnung = (text: string) => text.replace(/\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/[*`]/g, '');

export function kapitelLesen(text: string): Kapitel[] {
  return anUeberschriften(text, '## ').teile.map((k) => {
    const { kopf, teile } = anUeberschriften(k.text, '### ');
    const titel = ohneAuszeichnung(k.titel);
    const marke = slug(titel);
    return {
      slug: marke,
      titel,
      text: ohneTrennlinie(kopf),
      // „Wozu“ und „Häufige Fragen“ gibt es in jedem Kapitel: Sprungmarke mit dem Kapitel eindeutig machen
      abschnitte: teile.map((a) => ({ slug: `${marke}--${slug(ohneAuszeichnung(a.titel))}`, titel: ohneAuszeichnung(a.titel), text: ohneTrennlinie(a.text) })),
    };
  });
}

/** Einleitung vor dem ersten Kapitel, ohne Haupttitel und ohne das Inhaltsverzeichnis der Datei (die Seite baut ein eigenes). */
export function einleitungLesen(text: string): string {
  const { kopf } = anUeberschriften(text, '## ');
  return ohneTrennlinie(kopf.replace(/^# .*$/m, '').replace(/\n\*\*Inhalt\*\*[\s\S]*$/, ''));
}

const AUSZUG_VOR = 40;
const AUSZUG_NACH = 100;

function fund(text: string, worte: readonly string[]): string | null {
  const klar = ohneAuszeichnung(text).replace(/\|/g, ' ').replace(/[ \t]*\n\s*/g, ' ').replace(/ {2,}/g, ' ').trim();
  const klein = klar.toLowerCase();
  if (!worte.every((w) => klein.includes(w))) return null;
  const ort = klein.indexOf(worte[0] ?? '');
  const von = Math.max(0, ort - AUSZUG_VOR);
  const bis = Math.min(klar.length, ort + AUSZUG_NACH);
  return `${von > 0 ? '… ' : ''}${klar.slice(von, bis).trim()}${bis < klar.length ? ' …' : ''}`;
}

/** Alle Wörter müssen im selben Abschnitt (Titel oder Text) vorkommen; Groß- und Kleinschreibung ist egal. */
export function suchen(kapitel: readonly Kapitel[], eingabe: string): Treffer[] {
  const worte = eingabe.toLowerCase().split(/\s+/).filter(Boolean);
  if (worte.join('').length < 2) return [];
  return kapitel.flatMap((k) => {
    const treffer: Treffer[] = [];
    const imKapitel = fund(`${k.titel}\n${k.text}`, worte);
    if (imKapitel !== null) treffer.push({ slug: k.slug, kapitel: k.titel, abschnitt: null, auszug: imKapitel });
    for (const a of k.abschnitte) {
      const imAbschnitt = fund(`${a.titel}\n${a.text}`, worte);
      if (imAbschnitt !== null) treffer.push({ slug: a.slug, kapitel: k.titel, abschnitt: a.titel, auszug: imAbschnitt });
    }
    return treffer;
  });
}

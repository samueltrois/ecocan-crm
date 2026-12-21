// [T-04] Alle sichtbaren Texte kommen aus den Sprachdateien.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';
import { ANSICHTEN } from '../ansichten';
import i18n, { verfuegbareSprachen } from '../i18n';

const SRC = resolve(process.cwd(), 'src');
const I18N = join(SRC, 'i18n');

function dateienUnter(ordner: string): string[] {
  return readdirSync(ordner).flatMap((name) => {
    const pfad = join(ordner, name);
    return statSync(pfad).isDirectory() ? dateienUnter(pfad) : [pfad];
  });
}

/** Quellcode der App ohne Tests und Testhilfen. */
const quellDateien = dateienUnter(SRC).filter(
  (p) => /\.(ts|tsx)$/.test(p) && !/\.test\.(ts|tsx)$/.test(p) && !relative(SRC, p).startsWith('test'),
);

function schluesselListe(objekt: unknown, praefix = ''): string[] {
  if (objekt === null || typeof objekt !== 'object') {
    return [praefix];
  }
  return Object.entries(objekt as Record<string, unknown>).flatMap(([k, v]) =>
    schluesselListe(v, praefix ? `${praefix}.${k}` : k),
  );
}

function sprachdatei(code: string): unknown {
  return JSON.parse(readFileSync(join(I18N, `${code}.json`), 'utf8'));
}

describe('Sprachdateien [T-04]', () => {
  it('[T-04] jeder per t(…) verwendete Schlüssel existiert in de.json', () => {
    const deSchluessel = new Set(schluesselListe(sprachdatei('de')));
    const verwendet = new Set<string>();
    for (const datei of quellDateien) {
      const text = readFileSync(datei, 'utf8');
      for (const treffer of text.matchAll(/\bt\(\s*(['"])([^'"]+)\1/g)) {
        verwendet.add(treffer[2] ?? '');
      }
    }
    expect(verwendet.size).toBeGreaterThan(20);
    const fehlend = [...verwendet].filter((s) => !deSchluessel.has(s));
    expect(fehlend).toEqual([]);
  });

  it('[T-04] alle Schlüssel aus der Ansichten-Konfiguration existieren in de.json', () => {
    const fehlend = ANSICHTEN.flatMap((a) => [
      a.titelSchluessel,
      a.kurzSchluessel,
      a.beschreibungSchluessel,
      ...(a.ohneRecht ? [a.ohneRecht.titelSchluessel, a.ohneRecht.kurzSchluessel] : []),
    ]).filter(
      (s) => !i18n.exists(s, { lng: 'de' }),
    );
    expect(fehlend).toEqual([]);
  });

  it('[T-04] keine Schlüssel als Template-String (sonst nicht prüfbar)', () => {
    const verstoesse = quellDateien.filter((d) => /\bt\(\s*`/.test(readFileSync(d, 'utf8')));
    expect(verstoesse).toEqual([]);
  });

  it('[T-04] Sprachen werden aus den Dateien in src/i18n erkannt (it.json ohne Codeänderung)', () => {
    const dateien = readdirSync(I18N)
      .filter((n) => n.endsWith('.json'))
      .map((n) => n.replace('.json', ''));
    expect(verfuegbareSprachen.sort()).toEqual(dateien.sort());
    expect(verfuegbareSprachen).toContain('de');
  });

  it('[T-04] jede weitere Sprachdatei hat dieselben Schlüssel wie de.json', () => {
    const deSchluessel = schluesselListe(sprachdatei('de')).sort();
    for (const code of verfuegbareSprachen.filter((c) => c !== 'de')) {
      expect(schluesselListe(sprachdatei(code)).sort(), code).toEqual(deSchluessel);
    }
  });
});

describe('Keine fest eingebauten Texte [T-04]', () => {
  const TEXT_ATTRIBUTE = new Set(['label', 'title', 'placeholder', 'aria-label', 'description', 'alt', 'error']);
  const hatBuchstaben = (s: string) => /\p{L}/u.test(s);

  it('[T-04] .tsx-Dateien enthalten keine sichtbaren Texte im JSX', () => {
    const verstoesse: string[] = [];
    for (const datei of quellDateien.filter((d) => d.endsWith('.tsx'))) {
      const quelle = ts.createSourceFile(datei, readFileSync(datei, 'utf8'), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
      const melden = (knoten: ts.Node, text: string) => {
        const { line } = quelle.getLineAndCharacterOfPosition(knoten.getStart());
        verstoesse.push(`${relative(SRC, datei)}:${line + 1}: ${text.trim()}`);
      };
      const besuchen = (knoten: ts.Node): void => {
        if (ts.isJsxText(knoten) && hatBuchstaben(knoten.text)) {
          melden(knoten, knoten.text);
        }
        if (ts.isJsxAttribute(knoten) && TEXT_ATTRIBUTE.has(knoten.name.getText(quelle))) {
          const wert = knoten.initializer;
          if (wert && ts.isStringLiteral(wert) && hatBuchstaben(wert.text)) {
            melden(knoten, wert.text);
          }
          if (wert && ts.isJsxExpression(wert) && wert.expression && ts.isStringLiteralLike(wert.expression) && hatBuchstaben(wert.expression.text)) {
            melden(knoten, wert.expression.text);
          }
        }
        if (
          ts.isJsxExpression(knoten) &&
          (ts.isJsxElement(knoten.parent) || ts.isJsxFragment(knoten.parent)) &&
          knoten.expression &&
          ts.isStringLiteralLike(knoten.expression) &&
          hatBuchstaben(knoten.expression.text)
        ) {
          melden(knoten, knoten.expression.text);
        }
        ts.forEachChild(knoten, besuchen);
      };
      besuchen(quelle);
    }
    expect(verstoesse).toEqual([]);
  });

  it('[T-04] der Prüftest erkennt fest eingebaute Texte (Selbsttest)', () => {
    const beispiel = ts.createSourceFile(
      'x.tsx',
      'const a = <p title="Hallo">Guten Tag</p>;',
      ts.ScriptTarget.Latest,
      true,
      ts.ScriptKind.TSX,
    );
    const funde: string[] = [];
    const besuchen = (k: ts.Node): void => {
      if (ts.isJsxText(k) && hatBuchstaben(k.text)) funde.push(k.text);
      if (ts.isJsxAttribute(k) && k.initializer && ts.isStringLiteral(k.initializer)) funde.push(k.initializer.text);
      ts.forEachChild(k, besuchen);
    };
    besuchen(beispiel);
    expect(funde).toEqual(['Hallo', 'Guten Tag']);
  });
});

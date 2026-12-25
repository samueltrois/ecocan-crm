// [T-04] Texte mit Anzahl haben eine Einzahl („1 Projekt“ statt „1 Projekte“), und jeder Aufruf übergibt `count`.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Angebot } from '../api/typenAngebot';
import i18n from '../i18n';
import { nachfassZustand } from '../seiten/angebot/AngebotNachfass';
import { apiAttrappe, appRendern, de, testBenutzer } from './hilfen';

const SRC = resolve(process.cwd(), 'src');

function quellen(ordner: string): string[] {
  return readdirSync(ordner).flatMap((name) => {
    const pfad = join(ordner, name);
    if (statSync(pfad).isDirectory()) return name === 'test' ? [] : quellen(pfad);
    return /\.tsx?$/.test(name) ? [pfad] : [];
  });
}

function flach(o: unknown, praefix = ''): [string, string][] {
  if (typeof o === 'string') return [[praefix, o]];
  return Object.entries(o as Record<string, unknown>).flatMap(([k, v]) => flach(v, praefix ? `${praefix}.${k}` : k));
}

const TEXTE = new Map(flach(de));
const MIT_EINZAHL = [...TEXTE.keys()].filter((k) => k.endsWith('_one')).map((k) => k.slice(0, -4));

describe('[T-04] Einzahl und Mehrzahl', () => {
  it('[T-04] jeder Text mit Einzahl hat auch eine Mehrzahl', () => {
    expect(MIT_EINZAHL.filter((k) => !TEXTE.has(`${k}_other`))).toEqual([]);
  });

  it('[T-04] kein Text „Anzahl + Hauptwort in der Mehrzahl“ ohne Einzahlform', () => {
    // Immer Mehrzahl: „n von 12 Monaten“ und „geladen von gesamt“ (nur gezeigt, wenn gesamt > geladen). „Min.“ ist eine Abkürzung.
    const erlaubt = ['soll.summe', 'projekte.mehrAlsGeladen', 'karte.tour.abschnitt'];
    const muster = /\{\{(anzahl|count|tage|monate|minuten|gesamt|ergaenzt|benutzer|soll|geloescht|n)\}\} [A-ZÄÖÜ][a-zäöüß-]+/;
    const ohne = [...TEXTE].filter(([k, v]) => muster.test(v) && !/_(one|other)$/.test(k) && !MIT_EINZAHL.includes(k) && !erlaubt.includes(k));
    expect(ohne.map(([k]) => k)).toEqual([]);
  });

  it('[T-04] jeder Aufruf eines solchen Textes übergibt count (sonst erscheint immer die Mehrzahl)', () => {
    const verstoesse = quellen(SRC).flatMap((datei) => {
      const text = readFileSync(datei, 'utf8');
      return [...text.matchAll(/\bt\(\s*'([^']+)'([\s\S]{0,220})/g)]
        .filter((m) => MIT_EINZAHL.includes(m[1] ?? '') && !/^,\s*\{[\s\S]*?\bcount\b/.test(m[2] ?? ''))
        .map((m) => `${datei}: ${m[1]}`);
    });
    expect(verstoesse).toEqual([]);
  });

  it.each([
    ['projekte.spalteAnzahl', { anzahl: 1 }, '1 Projekt'],
    ['referenzliste.summe', { anzahl: 1 }, 'Summe (1 Projekt)'],
    ['bestellungen.vergleich.ohneEk', { anzahl: 1 }, '1 Bestellung ohne EK (nicht in der Marge)'],
    ['foerderungen.fristIn', { art: 'Antragsfrist', tage: 1 }, 'Antragsfrist in 1 Tag'],
    ['exportprofile.spaltenformat.zahl', { n: '1' }, 'Zahl mit 1 Nachkommastelle'],
  ])('[T-04] %s in der Einzahl', (schluessel, werte, erwartet) => {
    expect(i18n.t(schluessel, { count: 1, ...werte })).toBe(erwartet);
  });

  it('[A-08] [T-04] Nachfass mit nur einer Stufe', () => {
    const zustand = nachfassZustand({ status: 'versendet', nachfass: { stufe: 1, stufen_gesamt: 1, naechstes_am: null, gestoppt_grund: 'alle_stufen' } } as unknown as Angebot);
    expect(i18n.t(zustand?.schluessel ?? '', zustand?.werte ?? {})).toBe('Kein weiterer Nachfass: Die einzige Erinnerung ist gesendet. Bitte anrufen.');
  });

  it('[P-16] [T-04] Referenzliste mit einem Projekt', async () => {
    const eintrag = { projekt_id: 7, nummer: 'P-2627-007', name: 'Halle Nord', auftraggeber: 'Testbau Nord GmbH', ort: 'Graz', umsetzung_bis: null, einsparung_kwh_jahr: 100, einsparung_co2_kg_jahr: 10 };
    apiAttrappe({
      angemeldet: testBenutzer(['firma.lesen_alle']),
      routen: (a) =>
        a.pfad === '/referenzliste'
          ? [200, { stand: '2026-12-23T10:00:00+01:00', eintraege: [eintrag], summe: { projekte: 1, projekte_mit_co2: 1, einsparung_kwh_jahr: 100, einsparung_co2_kg_jahr: 10 } }]
          : undefined,
    });
    appRendern('/referenzliste');
    await userEvent.setup().click(await screen.findByRole('button', { name: de.referenzliste.anzeigen }));
    const summe = await screen.findByTestId('referenz-summe');
    expect(summe).toHaveTextContent('Summe (1 Projekt)');
    expect(summe).toHaveTextContent('CO₂: 1 von 1 Projekt');
    expect(summe).not.toHaveTextContent(/1 Projekten/);
  });
});

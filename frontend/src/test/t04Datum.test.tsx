// [T-04] Datumsformate bei Deutsch österreichisch („Jänner“), Zahlen und Beträge unverändert.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { monatText } from '../seiten/auswertung/teile';
import { MonatFeld } from '../seiten/projekt/MonatFeld';
import { betragAnzeigen, monatAnzeigen, zahlAnzeigen } from '../seiten/projekt/werkzeug';
import { datumAnzeigen, datumSprache, uhrzeitAnzeigen, zeitpunktAnzeigen } from '../werkzeuge/datum';
import { Wurzel } from '../Wurzel';
import { apiAttrappe } from './hilfen';

const glatt = (s: string) => s.replace(/\s/g, ' ');

describe('t04: Monatsnamen und Zahlen', () => {
  it('[T-04] Monate heißen „Jänner“, lang und kurz; andere Sprachen bleiben, wie sie sind', () => {
    expect(monatText('2027-01', 'de')).toBe('Jänner 2027');
    expect(monatText('2027-01', 'de', true)).toMatch(/^Jän/);
    expect(monatAnzeigen('2027-01-01', 'de')).toBe('Jänner 2027');
    expect(datumSprache('it')).toBe('it');
    expect(monatText('2027-01', 'it')).toBe('gennaio 2027');
  });

  it('[T-04] [P-05] Monatsauswahl bietet „Jänner“ an', () => {
    apiAttrappe({ angemeldet: null });
    render(
      <MemoryRouter>
        <Wurzel>
          <MonatFeld label="Vergabemonat" wert="2027-01" setzen={vi.fn()} />
        </Wurzel>
      </MemoryRouter>,
    );
    expect(within(screen.getByTestId('monat-feld')).getByRole('option', { name: 'Jänner' })).toBeInTheDocument();
  });

  it('[T-04] Tagesdatum, Zeitpunkt und Uhrzeit sehen aus wie bisher', () => {
    expect(datumAnzeigen('2027-01-05', 'de')).toBe('05.01.2027');
    expect(zeitpunktAnzeigen('2027-01-05T14:03:00', 'de')).toBe('05.01.2027, 14:03');
    expect(uhrzeitAnzeigen('2027-01-05T14:03:00', 'de')).toBe('14:03');
  });

  it('[T-04] Beträge und Zahlen bleiben beim Format „1.234,50 €“', () => {
    expect(glatt(betragAnzeigen(-1234567.5, 'de'))).toBe('-1.234.567,50 €');
    expect(zahlAnzeigen(1234.5, 'de')).toBe('1.234,5');
  });

  it('[T-04] jede Datumsformatierung der Oberfläche nutzt datumSprache', () => {
    const dateien = (ordner: string): string[] =>
      readdirSync(ordner).flatMap((n) => {
        const p = join(ordner, n);
        return statSync(p).isDirectory() ? (n === 'test' ? [] : dateien(p)) : /\.tsx?$/.test(n) ? [p] : [];
      });
    const treffer = dateien(resolve(process.cwd(), 'src')).flatMap((p) =>
      [...readFileSync(p, 'utf8').matchAll(/(?:DateTimeFormat|toLocale(?:Date|Time)?String)\((.{0,14})/g)].map((m) => ({ p, argument: m[1] ?? '' })),
    );
    expect(treffer.length).toBeGreaterThan(5);
    expect(treffer.filter((x) => !x.argument.startsWith('datumSprache('))).toEqual([]);
  });
});

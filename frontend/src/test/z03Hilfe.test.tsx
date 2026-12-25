// [Z-03] [R-01] [T-01] Hilfe-Seite mit dem echten docs/handbuch.md (gelesen beim Bauen) und die Regeln der Zerlegung.
import { readFileSync } from 'node:fs';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { MantineProvider } from '@mantine/core';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { HANDBUCH_DATEI, handbuchPlugin } from '../../handbuch-plugin';
import { handbuchTeilen, kapitelLesen, slug, suchen } from '../seiten/hilfe/handbuch';
import { Markdown } from '../seiten/hilfe/Markdown';
import { apiAttrappe, appRendern, bildschirmSetzen, de, RECHTE_GF, RECHTE_VERKAUF, testBenutzer } from './hilfen';

const DATEI = readFileSync(HANDBUCH_DATEI, 'utf8');
const gesprungen: string[] = [];

beforeEach(() => {
  gesprungen.length = 0;
  Element.prototype.scrollIntoView = vi.fn(function (this: Element) {
    gesprungen.push(this.id);
  });
});

function hilfe(rechte: string[], pfad = '/hilfe') {
  apiAttrappe({ angemeldet: testBenutzer(rechte) });
  return appRendern(pfad);
}

const inhalt = async () => within(await screen.findByTestId('handbuch-inhalt', undefined, { timeout: 5000 }));

describe('z03: Zerlegung des Handbuchs', () => {
  it('[Z-03] Anhang B, C und spätere sind Technik; Kapitel und Anhang A für alle; nichts geht verloren', () => {
    const { haupt, technik } = handbuchTeilen('# H\n\nVor\n## 1. Eins\na\n## Anhang A: Dreh\nb\n## Anhang B: Test\nc\n## Anhang D: Neu\nd');
    expect(kapitelLesen(haupt).map((k) => k.titel)).toEqual(['1. Eins', 'Anhang A: Dreh']);
    expect(kapitelLesen(technik).map((k) => k.titel)).toEqual(['Anhang B: Test', 'Anhang D: Neu']);
    const echt = handbuchTeilen(DATEI);
    expect(kapitelLesen(echt.haupt).length + kapitelLesen(echt.technik).length).toBe(DATEI.match(/^## /gm)?.length);
    expect(echt.haupt).not.toContain('docker compose');
  });

  it('[Z-03] „## “ in einem Codeblock ist keine Überschrift', () => {
    const k = kapitelLesen('## 1. Eins\n```bash\n## Kommentar\n```\nEnde');
    expect(k).toHaveLength(1);
    expect(k[0]?.text).toContain('## Kommentar');
  });

  it('[Z-03] alle Verweise im Handbuch treffen eine Überschrift, alle Sprungmarken sind eindeutig', () => {
    const { haupt, technik } = handbuchTeilen(DATEI);
    const kapitel = [...kapitelLesen(haupt), ...kapitelLesen(technik)];
    const marken = kapitel.flatMap((k) => [k.slug, ...k.abschnitte.map((a) => a.slug)]);
    expect(new Set(marken).size).toBe(marken.length);
    const verweise = [...DATEI.matchAll(/\]\(#([^)]+)\)/g)].map((m) => m[1]);
    expect(verweise.length).toBeGreaterThan(15);
    expect(verweise.filter((v) => !marken.includes(v ?? ''))).toEqual([]);
    expect(slug('8. Wiedervorlagen, Anrufliste und Aufgaben')).toBe('8-wiedervorlagen-anrufliste-und-aufgaben');
  });

  it('[Z-03] Suche: alle Wörter im selben Abschnitt, ohne Auszeichnung, ab zwei Zeichen', () => {
    const k = kapitelLesen('## 1. Eins\n### Wozu\nDas **rote Band** hilft.\n### Fragen\nBand');
    expect(suchen(k, 'BAND rot')).toEqual([{ slug: '1-eins--wozu', kapitel: '1. Eins', abschnitt: 'Wozu', auszug: 'Wozu Das rote Band hilft.' }]);
    expect(suchen(k, 'b')).toEqual([]);
  });

  it('[Z-03] fehlt docs/ beim Bauen, warnt der Build statt abzubrechen', () => {
    const warn = vi.fn();
    const plugin = handbuchPlugin('/gibt/es/nicht.md');
    const laden = plugin.load as unknown as (this: { warn: typeof warn }, id: string) => string;
    expect(laden.call({ warn }, '\0virtual:handbuch')).toBe("export default '';");
    expect(warn).toHaveBeenCalledTimes(1);
  });

  it('[Z-03] [T-02] rohes HTML und javascript:-Verweise werden nicht ausgeführt', () => {
    const { container } = render(
      <MantineProvider>
        <MemoryRouter>
          <Markdown text={'<img src=x onerror="alert(1)">\n\n<script>alert(1)</script>\n\n[klick](javascript:alert(1)) **fett**'} />
        </MemoryRouter>
      </MantineProvider>,
    );
    expect(container.querySelector('img, script')).toBeNull();
    expect(container.querySelector('a')?.getAttribute('href') ?? '').not.toContain('javascript');
    expect(container.querySelector('strong')).toHaveTextContent('fett');
  });
});

describe('z03: Hilfe-Seite', () => {
  it('[Z-03] [R-01] ohne Verwaltungsrecht: Kapitel und Anhang A, aber weder Anhang B noch C, auch nicht über die Suche', async () => {
    hilfe(RECHTE_VERKAUF);
    const verzeichnis = await inhalt();
    expect(screen.getByRole('heading', { level: 1, name: de.ansichten.hilfe.titel })).toBeInTheDocument();
    expect(verzeichnis.getByRole('link', { name: '2. Erste Schritte' })).toBeInTheDocument();
    expect(verzeichnis.getByRole('link', { name: /^Anhang A/ })).toBeInTheDocument();
    expect(verzeichnis.queryByRole('link', { name: /^Anhang [BC]/ })).not.toBeInTheDocument();
    expect(screen.getAllByTestId('handbuch-kapitel')).toHaveLength(kapitelLesen(handbuchTeilen(DATEI).haupt).length);
    await userEvent.setup().type(screen.getByLabelText(de.hilfe.suche), 'docker');
    expect(await screen.findByText(de.hilfe.keineTreffer)).toBeInTheDocument();
  });

  it('[Z-03] [R-01] mit Verwaltungsrecht kommen die Anhänge B und C dazu, auch als direkter Sprung', async () => {
    hilfe(RECHTE_GF, '/hilfe#anhang-c-für-die-technik');
    const verzeichnis = await inhalt();
    expect(await verzeichnis.findByRole('link', { name: /^Anhang B/ })).toBeInTheDocument();
    expect(verzeichnis.getByRole('link', { name: /^Anhang C/ })).toBeInTheDocument();
    await waitFor(() => expect(gesprungen).toContain('anhang-c-für-die-technik'));
  });

  it('[Z-03] Inhaltsverzeichnis und Suchtreffer springen zur Stelle', async () => {
    hilfe(RECHTE_VERKAUF);
    const user = userEvent.setup();
    await user.click((await inhalt()).getByRole('link', { name: '6. Leads' }));
    await waitFor(() => expect(gesprungen.at(-1)).toBe('6-leads'));
    expect(document.activeElement).toHaveTextContent('6. Leads');
    await user.type(screen.getByLabelText(de.hilfe.suche), 'umwandeln');
    const treffer = within(await screen.findByTestId('handbuch-treffer'));
    await user.click(treffer.getByRole('link', { name: '6. Leads › Schritt für Schritt' }));
    await waitFor(() => expect(gesprungen.at(-1)).toBe('6-leads--schritt-für-schritt'));
  });

  it('[Z-03] [T-01] am Handy lesbar: Tabellen liegen in einem eigenen Schiebebereich', async () => {
    bildschirmSetzen('handy');
    hilfe(RECHTE_VERKAUF);
    await inhalt();
    const tabellen = [...document.querySelectorAll('[data-ansicht="hilfe"] table')];
    expect(tabellen.length).toBeGreaterThan(2);
    expect(tabellen.every((x) => x.closest('.mantine-TableScrollContainer-scrollContainer') !== null)).toBe(true);
  });
});

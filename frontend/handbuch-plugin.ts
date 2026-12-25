// [Z-03] Eine Quelle für das Handbuch: docs/handbuch.md wird beim Bauen gelesen, es gibt keine Kopie im Frontend.
// - virtual:handbuch          Kapitel und Anhang A
// - virtual:handbuch-technik  Anhänge B, C, … (eigenes Paket, wird nur mit Verwaltungsrecht geladen)
// Fehlt die Datei (Docker-Kontext ohne docs/), warnt der Build, und die Hilfe-Seite sagt es offen.
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { Plugin } from 'vite';
import { handbuchTeilen } from './src/seiten/hilfe/handbuch.ts';

export const HANDBUCH_DATEI = resolve(import.meta.dirname, '../docs/handbuch.md');
const MODULE = { 'virtual:handbuch': 'haupt', 'virtual:handbuch-technik': 'technik' } as const;

export function handbuchPlugin(datei = HANDBUCH_DATEI): Plugin {
  return {
    name: 'ecocan-handbuch',
    resolveId: (id) => (id in MODULE ? `\0${id}` : undefined),
    load(id) {
      const teil = MODULE[id.slice(1) as keyof typeof MODULE];
      if (!id.startsWith('\0') || !teil) return undefined;
      if (!existsSync(datei)) {
        this.warn(`[Z-03] ${datei} fehlt: Die Hilfe-Seite wird ohne Handbuch gebaut.`);
        return "export default '';";
      }
      this.addWatchFile(datei);
      return `export default ${JSON.stringify(handbuchTeilen(readFileSync(datei, 'utf8'))[teil])};`;
    },
  };
}

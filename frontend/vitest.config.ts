import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { handbuchPlugin } from './handbuch-plugin.ts';

// Eigene Konfiguration ohne PWA-Plugin, damit Tests nichts vom Service Worker laden.
export default defineConfig({
  plugins: [react(), handbuchPlugin()],
  test: {
    environment: 'jsdom',
    globals: false,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
});

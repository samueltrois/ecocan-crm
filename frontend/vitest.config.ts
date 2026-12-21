import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

// Eigene Konfiguration ohne PWA-Plugin, damit Tests nichts vom Service Worker laden.
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    globals: false,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
});

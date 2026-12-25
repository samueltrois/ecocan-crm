import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { VitePWA } from 'vite-plugin-pwa';
import { handbuchPlugin } from './handbuch-plugin.ts';
import de from './src/i18n/de.json' with { type: 'json' };

// [T-01] Installierbar am Handy (PWA). [T-04] Name und Beschreibung des
// Manifests kommen aus der deutschen Sprachdatei, nicht aus dem Code.
export default defineConfig({
  plugins: [
    react(),
    handbuchPlugin(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg', 'apple-touch-icon.png'],
      manifest: {
        name: de.app.name,
        short_name: de.app.kurzname,
        description: de.app.beschreibung,
        lang: 'de',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        orientation: 'portrait',
        theme_color: '#2f7d4f',
        background_color: '#ffffff',
        icons: [
          { src: 'icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: 'icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: 'icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        // Die API nie aus dem Cache bedienen und nie auf index.html umleiten.
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api\//],
        globPatterns: ['**/*.{js,css,html,svg,png,woff2}'],
      },
    }),
  ],
  build: {
    // Mantine + React + Router in einem Paket; für ein internes Werkzeug ausreichend.
    chunkSizeWarningLimit: 800,
  },
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: false },
    },
  },
});

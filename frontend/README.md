# EcoCan CRM – Oberfläche (frontend)

React + TypeScript + Vite, UI-Bibliothek Mantine, Routing mit react-router, Texte mit react-i18next.
Die App ist eine PWA, lässt sich also am Handy installieren („Zum Startbildschirm hinzufügen“).

Stand Phase 3 (Grundgerüst): Anmeldung, Rechte, Navigation und **leere Ansichten**. Die Fachfunktionen kommen in Phase 4.

## Entwicklung starten

Voraussetzung: Node.js 22.12 oder neuer (getestet mit Node 25) und npm.

```bash
cd frontend
npm install
npm run dev
```

Die Oberfläche läuft dann unter http://localhost:5173. Der Vite-Dev-Server leitet alle Aufrufe unter `/api`
an das Backend auf http://localhost:8000 weiter. Das Backend muss also laufen, sonst ist keine Anmeldung möglich.

Am Handy im selben WLAN testen: `npm run dev -- --host`, dann die angezeigte Netzwerkadresse öffnen.

## Befehle

| Befehl | Zweck |
|---|---|
| `npm run dev` | Entwicklungsserver mit Live-Neuladen |
| `npm run build` | Typprüfung und Produktions-Build nach `dist/` (inkl. Service Worker und Manifest) |
| `npm run preview` | gebauten Stand lokal ansehen |
| `npm test -- --run` | alle Tests einmal ausführen (vitest + Testing Library, `fetch` ist gemockt) |
| `npm run lint` | TypeScript (strict) und ESLint |
| `npm run icons` | PWA-Symbole in `public/` neu erzeugen |

## Betrieb mit Docker

`frontend/Dockerfile` baut die App (Node) und liefert sie mit Caddy aus (`frontend/Caddyfile`):

- Caddy lauscht auf Port 80, liefert die SPA aus (unbekannte Pfade fallen auf `index.html` zurück)
- und leitet `/api/*` an den Dienst `api:8000` weiter.

In `docker-compose.yml` ist das der Dienst `web` mit `build: ./frontend`.

## Aufbau

```
src/
  ansichten.ts        alle Ansichten: Pfad, Texte, benötigte Rechte, Platz in der Navigation (eine Stelle)
  App.tsx             Routen, Anmeldepflicht, Rechteprüfung je Ansicht
  api/                Zugriff auf die REST-API /api/v1 (credentials: 'include')
  auth/               angemeldete Person und Rechte
  layout/             Seitenleiste (PC), untere Leiste + „Mehr“ + Knopf „Sprachnotiz“ (Handy)
  seiten/             Anmeldung, Platzhalter-Ansicht, Hinweisseiten
  i18n/               Sprachdateien (de.json) und Einrichtung
  test/               Tests (Kennung der Anforderung im Testnamen)
```

### Rechte je Ansicht [R-01]

Welche Ansicht welches Recht braucht, steht nur in `src/ansichten.ts` im Feld `rechte`
(mindestens eines der Rechte; leere Liste = jede angemeldete Person). Menü und Routen lesen beide daraus.
Die eigentliche Rechteprüfung macht immer die API; die Oberfläche blendet nur aus.

### Texte und Sprachen [T-04]

Alle sichtbaren Texte stehen in `src/i18n/de.json`. Im Code werden sie nur über `t('schluessel')` verwendet.
Ein Test prüft, dass jeder verwendete Schlüssel existiert und dass keine Texte fest im JSX stehen.

**Italienisch ergänzen:** `src/i18n/de.json` nach `src/i18n/it.json` kopieren und die Werte übersetzen
(Schlüssel bleiben gleich, `sprache.name` = „Italiano“). Die Sprache erscheint dann automatisch in der
Sprachauswahl auf der Anmeldeseite. Eine Codeänderung ist nicht nötig. Ein Test prüft, dass `it.json`
dieselben Schlüssel hat wie `de.json`.

Name und Beschreibung im PWA-Manifest kommen beim Build aus `de.json` (siehe `vite.config.ts`).

### Handy [T-01] [K-21]

Unterhalb von 48em Breite (Handy) zeigt die App eine untere Navigationsleiste
(Heute, Firmen, Projekte, Aufgaben, Mehr) und einen immer sichtbaren Knopf „Sprachnotiz“.
Am PC gibt es stattdessen eine Seitenleiste; der Knopf „Sprachnotiz“ steht dort oben in der Kopfzeile.

// [T-04] Alle Texte liegen in Sprachdateien unter src/i18n/<code>.json.
// Neue Sprache (z. B. Italienisch): Datei it.json mit denselben Schlüsseln
// daneben legen. Sie wird automatisch gefunden, ohne Codeänderung.
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

type Sprachdatei = { default: Record<string, unknown> };

const dateien = import.meta.glob<Sprachdatei>('./*.json', { eager: true });

export const STANDARDSPRACHE = 'de';
const SPEICHER_SCHLUESSEL = 'ecocan.sprache';

const resources: Record<string, { translation: Record<string, unknown> }> = {};
for (const [pfad, modul] of Object.entries(dateien)) {
  const code = /\.\/([a-z]{2}(?:-[A-Z]{2})?)\.json$/.exec(pfad)?.[1];
  if (code) {
    resources[code] = { translation: modul.default };
  }
}

/** Codes aller vorhandenen Sprachdateien, Standardsprache zuerst. */
export const verfuegbareSprachen: string[] = Object.keys(resources).sort((a, b) =>
  a === STANDARDSPRACHE ? -1 : b === STANDARDSPRACHE ? 1 : a.localeCompare(b),
);

function gespeicherteSprache(): string {
  try {
    const wert = window.localStorage.getItem(SPEICHER_SCHLUESSEL);
    if (wert && wert in resources) {
      return wert;
    }
  } catch {
    // localStorage nicht verfügbar (z. B. privater Modus): Standardsprache nehmen.
  }
  return STANDARDSPRACHE;
}

export function spracheSpeichern(code: string): void {
  try {
    window.localStorage.setItem(SPEICHER_SCHLUESSEL, code);
  } catch {
    // ohne Speicher gilt die Auswahl nur bis zum Neuladen
  }
}

void i18n.use(initReactI18next).init({
  resources,
  lng: gespeicherteSprache(),
  fallbackLng: STANDARDSPRACHE,
  interpolation: { escapeValue: false },
  react: { useSuspense: false },
  returnNull: false,
});

i18n.on('languageChanged', (code) => {
  document.documentElement.lang = code;
  document.title = i18n.t('app.name');
});
document.documentElement.lang = i18n.language;
document.title = i18n.t('app.name');

export default i18n;

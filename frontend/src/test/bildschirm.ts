// [T-01] Bildschirmgröße für Tests. Eigene Datei ohne App-Import, damit setup.ts die App nicht vorab lädt
// (sonst greifen vi.mock-Aufrufe in Testdateien nicht, z. B. für react-leaflet).
import { HANDY_MEDIA_QUERY } from '../layout/navigation';

/** [T-01] matchMedia so setzen, dass nur die Handy-Abfrage passt (oder keine). */
export function bildschirmSetzen(art: 'handy' | 'pc'): void {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    configurable: true,
    value: (query: string): MediaQueryList => ({
      matches: art === 'handy' && query === HANDY_MEDIA_QUERY,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  });
}

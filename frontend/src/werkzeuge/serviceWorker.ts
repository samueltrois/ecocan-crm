// [T-01] [A-08] Wo der Service Worker (PWA) registriert wird. Auf der öffentlichen Annahmeseite nicht:
// Kunden bekommen keinen Service Worker des CRM installiert, die Seite kommt immer frisch vom Server
// und nie aus einem Cache hinter der Anmeldung.
export const OEFFENTLICHE_PFADE: readonly string[] = ['/annahme/'];

/** [A-08] Öffentliche Seite ohne Anmeldung: kein Service Worker, keine Abfrage von /auth/ich. */
export function istOeffentlicherPfad(pfad: string): boolean {
  return OEFFENTLICHE_PFADE.some((p) => pfad.startsWith(p));
}

export function serviceWorkerErlaubt(pfad: string): boolean {
  return !istOeffentlicherPfad(pfad);
}

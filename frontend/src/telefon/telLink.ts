// Öffnet einen tel:-Link (Wählprogramm des Handys bzw. Softphone am PC).
// Als Objekt, damit Tests die Methode ersetzen können (jsdom kann nicht navigieren).
export const telLink = {
  oeffnen(adresse: string): void {
    window.location.href = adresse;
  },
};

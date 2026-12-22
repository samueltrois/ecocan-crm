// Speichert eine geladene Datei im Browser (Download-Dialog). [A-01] Lexware-Export.
// Eigene Funktion, damit Tests den Download beobachten können (jsdom kennt keine Object-URLs).

export function dateiSpeichern(blob: Blob, dateiname: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = dateiname;
  link.rel = 'noopener';
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

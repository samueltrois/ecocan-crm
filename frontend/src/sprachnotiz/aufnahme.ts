// [K-21] Aufnahme per MediaRecorder. Das Audio geht nur an den eigenen CRM-Server (POST /sprachnotizen),
// die Umwandlung in Text macht dort der Transkriptions-Adapter. Die Spracherkennung der Web Speech API
// des Browsers wird bewusst NICHT verwendet: sie schickt das Audio an Dritte (DSGVO).
import { useCallback, useEffect, useRef, useState } from 'react';

export type AufnahmeZustand = 'bereit' | 'laeuft' | 'fertig';
export type AufnahmeFehler = 'nicht_verfuegbar' | 'verweigert' | 'kein_mikrofon' | 'fehler';

export interface Aufnahme {
  blob: Blob;
  dateiname: string;
}

/** Bevorzugte Formate; iOS Safari kann nur audio/mp4, Chrome/Firefox audio/webm bzw. audio/ogg. */
const MIME_KANDIDATEN = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus', 'audio/ogg'];

/** Längste Aufnahme in Sekunden (danach wird automatisch beendet). */
export const MAX_SEKUNDEN = 600;

export function aufnahmeMoeglich(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.MediaRecorder !== 'undefined' &&
    typeof navigator !== 'undefined' &&
    typeof navigator.mediaDevices?.getUserMedia === 'function'
  );
}

function endung(mime: string): string {
  if (mime.includes('mp4') || mime.includes('aac')) return 'm4a';
  if (mime.includes('ogg')) return 'ogg';
  if (mime.includes('wav')) return 'wav';
  return 'webm';
}

function fehlerArt(err: unknown): AufnahmeFehler {
  const name = err && typeof err === 'object' && 'name' in err ? String((err as { name: unknown }).name) : '';
  if (name === 'NotAllowedError' || name === 'SecurityError' || name === 'PermissionDeniedError') return 'verweigert';
  if (name === 'NotFoundError' || name === 'OverconstrainedError' || name === 'NotReadableError') return 'kein_mikrofon';
  return 'fehler';
}

export interface AufnahmeSteuerung {
  zustand: AufnahmeZustand;
  fehler: AufnahmeFehler | null;
  aufnahme: Aufnahme | null;
  sekunden: number;
  starten: () => Promise<void>;
  stoppen: () => void;
  verwerfen: () => void;
}

export function useAufnahme(): AufnahmeSteuerung {
  const [zustand, setZustand] = useState<AufnahmeZustand>('bereit');
  const [fehler, setFehler] = useState<AufnahmeFehler | null>(null);
  const [aufnahme, setAufnahme] = useState<Aufnahme | null>(null);
  const [sekunden, setSekunden] = useState(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<number | null>(null);
  const zaehlerRef = useRef(0);

  /** Mikrofon freigeben (sonst bleibt am Handy die Aufnahme-Anzeige an). */
  const freigeben = useCallback(() => {
    streamRef.current?.getTracks().forEach((spur) => spur.stop());
    streamRef.current = null;
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const stoppen = useCallback(() => {
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== 'inactive') {
      recorder.stop();
    }
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  useEffect(
    () => () => {
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== 'inactive') {
        recorder.onstop = null;
        recorder.stop();
      }
      freigeben();
    },
    [freigeben],
  );

  const starten = useCallback(async () => {
    setFehler(null);
    setAufnahme(null);
    if (!aufnahmeMoeglich()) {
      setFehler('nicht_verfuegbar');
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      setFehler(fehlerArt(err));
      return;
    }
    streamRef.current = stream;
    const unterstuetzt = typeof MediaRecorder.isTypeSupported === 'function' ? MediaRecorder.isTypeSupported.bind(MediaRecorder) : () => false;
    const mime = MIME_KANDIDATEN.find((m) => unterstuetzt(m));
    let recorder: MediaRecorder;
    try {
      recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
    } catch {
      freigeben();
      setFehler('fehler');
      return;
    }
    const teile: Blob[] = [];
    recorder.ondataavailable = (e: BlobEvent) => {
      if (e.data && e.data.size > 0) teile.push(e.data);
    };
    recorder.onstop = () => {
      const typ = recorder.mimeType || mime || 'audio/webm';
      setAufnahme({ blob: new Blob(teile, { type: typ }), dateiname: `sprachnotiz.${endung(typ)}` });
      setZustand('fertig');
      freigeben();
    };
    recorderRef.current = recorder;
    recorder.start();
    zaehlerRef.current = 0;
    setSekunden(0);
    setZustand('laeuft');
    timerRef.current = window.setInterval(() => {
      zaehlerRef.current += 1;
      setSekunden(zaehlerRef.current);
      if (zaehlerRef.current >= MAX_SEKUNDEN) {
        stoppen();
      }
    }, 1000);
  }, [freigeben, stoppen]);

  const verwerfen = useCallback(() => {
    setAufnahme(null);
    setSekunden(0);
    setZustand('bereit');
  }, []);

  return { zustand, fehler, aufnahme, sekunden, starten, stoppen, verwerfen };
}

/** 75 -> "1:15" */
export function dauerAnzeigen(sekunden: number): string {
  return `${Math.floor(sekunden / 60)}:${String(sekunden % 60).padStart(2, '0')}`;
}

// [K-21] Zusammenfassung vorlesen – nur mit einer lokalen Stimme des Geräts (localService), damit kein
// Text an einen Online-Sprachdienst geht (DSGVO). Ohne lokale Stimme wird kein Vorlesen angeboten.
import { useCallback, useEffect, useState } from 'react';

function synthese(): SpeechSynthesis | null {
  return typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined'
    ? window.speechSynthesis
    : null;
}

function lokaleStimme(sprache: string): SpeechSynthesisVoice | null {
  const s = synthese();
  if (!s) return null;
  const kurz = sprache.slice(0, 2).toLowerCase();
  return s.getVoices().find((v) => v.localService && v.lang.toLowerCase().startsWith(kurz)) ?? null;
}

export interface Vorlesen {
  verfuegbar: boolean;
  liest: boolean;
  vorlesen: (text: string) => void;
  stoppen: () => void;
}

export function useVorlesen(sprache: string): Vorlesen {
  const [stimme, setStimme] = useState<SpeechSynthesisVoice | null>(() => lokaleStimme(sprache));
  const [liest, setLiest] = useState(false);

  useEffect(() => {
    const s = synthese();
    if (!s) return;
    // Stimmen laden manche Browser verzögert.
    const neu = () => setStimme(lokaleStimme(sprache));
    s.addEventListener?.('voiceschanged', neu);
    return () => {
      s.removeEventListener?.('voiceschanged', neu);
      s.cancel();
    };
  }, [sprache]);

  const vorlesen = useCallback(
    (text: string) => {
      const s = synthese();
      if (!s || !stimme) return;
      s.cancel();
      const aeusserung = new SpeechSynthesisUtterance(text);
      aeusserung.voice = stimme;
      aeusserung.lang = stimme.lang;
      aeusserung.onend = () => setLiest(false);
      aeusserung.onerror = () => setLiest(false);
      setLiest(true);
      s.speak(aeusserung);
    },
    [stimme],
  );

  const stoppen = useCallback(() => {
    synthese()?.cancel();
    setLiest(false);
  }, []);

  return { verfuegbar: stimme !== null, liest, vorlesen, stoppen };
}

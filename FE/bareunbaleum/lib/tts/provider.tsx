"use client";

import { createContext, useCallback, useContext, useMemo, useRef, type ReactNode } from "react";

import { useSupertonicTTS } from "@/hooks/use-supertonic-tts";
import { useVoice } from "@/lib/tts/voice-context";

export interface TTSSpeakOptions {
  /**
   * Playback speed multiplier. 1.0 ≈ normal. Lower values slow speech down.
   * Routed to Supertonic's ``speed`` param when available; ignored on the
   * SpeechSynthesis fallback (browser API doesn't honor sub-second rate
   * deltas reliably for ko-KR voices).
   */
  rate?: number;
}

interface TTSContextValue {
  // Speak text. Uses Supertonic if loaded; otherwise the browser's built-in
  // SpeechSynthesis as a zero-wait fallback while the model lazy-loads in the
  // background. The first call triggers Supertonic loading.
  speak: (text: string, options?: TTSSpeakOptions) => Promise<void>;
  stop: () => void;
  isLoading: boolean;
  isReady: boolean;
  isSpeaking: boolean;
  // 0..1 while downloading Supertonic assets, null once ready.
  loadProgress: number | null;
  // Which backend produced the most recent utterance.
  lastBackend: "supertonic" | "speech-synthesis" | null;
  error: Error | null;
  /** True iff the active backend honors ``rate``. Currently means Supertonic is ready. */
  supportsRate: boolean;
}

const TTSContext = createContext<TTSContextValue | null>(null);

function speakBrowser(text: string, lang = "ko-KR"): void {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = lang;
  const koVoice = window.speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith("ko"));
  if (koVoice) utter.voice = koVoice;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utter);
}

function stopBrowser(): void {
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

export function TTSProvider({ children }: { children: ReactNode }) {
  const { voiceId } = useVoice();
  const tts = useSupertonicTTS({ voice: voiceId });
  const lastBackendRef = useRef<"supertonic" | "speech-synthesis" | null>(null);
  const loadStartedRef = useRef(false);

  const speak = useCallback(
    async (rawText: string, options?: TTSSpeakOptions) => {
      const text = rawText.trim();
      if (!text) return;

      if (tts.status === "ready") {
        lastBackendRef.current = "supertonic";
        try {
          // Supertonic interprets `speed` as a multiplier divided into per-token
          // duration (see lib/tts/engine.ts). 1.05 is the engine default; we map
          // a caller `rate` 1:1 to `speed`. Skip the key when undefined so the
          // engine default still applies.
          const synthOpts = options?.rate !== undefined ? { speed: options.rate } : undefined;
          await tts.speak(text, synthOpts);
          return;
        } catch (e) {
          console.warn("[tts] supertonic speak failed, falling back to speechSynthesis:", e);
        }
      }

      // Kick off Supertonic loading on first interaction so subsequent calls hit the model.
      if (!loadStartedRef.current && tts.status === "idle") {
        loadStartedRef.current = true;
        void tts.load();
      }

      lastBackendRef.current = "speech-synthesis";
      speakBrowser(text);
    },
    [tts],
  );

  const stop = useCallback(() => {
    tts.stop();
    stopBrowser();
  }, [tts]);

  const value = useMemo<TTSContextValue>(
    () => ({
      speak,
      stop,
      isLoading: tts.status === "loading",
      isReady: tts.status === "ready",
      isSpeaking: tts.isSpeaking,
      loadProgress: tts.status === "loading" ? tts.progress : null,
      lastBackend: lastBackendRef.current,
      error: tts.error,
      // Supertonic exposes `speed`; the speechSynthesis fallback doesn't
      // honor sub-second rate deltas reliably, so we only advertise support
      // once Supertonic is loaded.
      supportsRate: tts.status === "ready",
    }),
    [speak, stop, tts.status, tts.isSpeaking, tts.progress, tts.error],
  );

  return <TTSContext.Provider value={value}>{children}</TTSContext.Provider>;
}

export function useTTS(): TTSContextValue {
  const ctx = useContext(TTSContext);
  if (!ctx) {
    throw new Error("useTTS must be used within <TTSProvider>");
  }
  return ctx;
}

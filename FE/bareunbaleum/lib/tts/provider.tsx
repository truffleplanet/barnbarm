"use client";

import { createContext, useCallback, useContext, useMemo, useRef, type ReactNode } from "react";

import { useGeminiTTS } from "@/hooks/use-gemini-tts";
import { useVoice } from "@/lib/tts/voice-context";

export interface TTSSpeakOptions {
  /**
   * Playback speed multiplier. 1.0 ≈ normal. Lower values slow speech down.
   * For Gemini it maps to AudioBufferSourceNode.playbackRate. The browser
   * SpeechSynthesis fallback ignores it (doesn't honor sub-second rate deltas
   * reliably for ko-KR voices).
   */
  rate?: number;
}

type TTSBackendTag = "gemini" | "speech-synthesis";

interface TTSContextValue {
  // Speak text via the Gemini API (server round-trip), falling back to the
  // browser SpeechSynthesis if the Gemini request fails.
  //
  // ⚠️ ``text`` 는 **raw 한글 원문** 이어야 한다. g2pk2 의 발음 표기
  // (예: "좋아하는 음식이" → "조아하는 음시기") 또는 자모/음소 표기를
  // 넣으면 모든 백엔드가 그대로 합성해 어색한 결과를 만든다. UI 에 발음
  // 비교용으로 표시되는 ``standardPronunciation`` 필드는 TTS 입력으로
  // 부적합 — 원문 (item.original / sentence.text / refine 의 processedText
  // 등) 만 넘길 것.
  speak: (text: string, options?: TTSSpeakOptions) => Promise<void>;
  preload: (text: string) => Promise<void>;
  stop: () => void;
  isLoading: boolean;
  isReady: boolean;
  isSpeaking: boolean;
  // Reserved for progressive-load UIs; always null for the Gemini backend.
  loadProgress: number | null;
  // Which backend produced the most recent utterance.
  lastBackend: TTSBackendTag | null;
  error: Error | null;
  /** True once the Gemini backend is ready (it honours ``rate``). */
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
  // All voices route through the server-side Gemini TTS; the browser
  // SpeechSynthesis API is the offline fallback used when Gemini fails.
  const gemini = useGeminiTTS({ voiceId });

  const lastBackendRef = useRef<TTSBackendTag | null>(null);

  const speak = useCallback(
    async (rawText: string, options?: TTSSpeakOptions) => {
      const text = rawText.trim();
      if (!text) return;

      try {
        lastBackendRef.current = "gemini";
        await gemini.speak(text, options?.rate !== undefined ? { rate: options.rate } : undefined);
      } catch (e) {
        console.warn("[tts] gemini speak failed, falling back to speechSynthesis:", e);
        lastBackendRef.current = "speech-synthesis";
        speakBrowser(text);
      }
    },
    [gemini],
  );

  const preload = useCallback(
    async (rawText: string) => {
      const text = rawText.trim();
      if (!text) return;
      await gemini.preload(text);
    },
    [gemini],
  );

  const stop = useCallback(() => {
    gemini.stop();
    stopBrowser();
  }, [gemini]);

  const value = useMemo<TTSContextValue>(
    () => ({
      speak,
      preload,
      stop,
      isLoading: gemini.status === "loading",
      isReady: gemini.status === "ready",
      isSpeaking: gemini.isSpeaking,
      loadProgress: gemini.status === "loading" ? gemini.progress : null,
      lastBackend: lastBackendRef.current,
      error: gemini.error,
      // Gemini honours playbackRate once ready; the speechSynthesis fallback
      // doesn't, so consumers check supportsRate to gate the slow-mode toggle.
      supportsRate: gemini.status === "ready",
    }),
    [speak, preload, stop, gemini.status, gemini.isSpeaking, gemini.progress, gemini.error],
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

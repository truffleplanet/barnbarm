"use client";

import { createContext, useCallback, useContext, useMemo, useRef, type ReactNode } from "react";

import { useGeminiTTS } from "@/hooks/use-gemini-tts";
import { useSupertonicTTS } from "@/hooks/use-supertonic-tts";
import { findVoiceOption, useVoice, type VoiceBackend } from "@/lib/tts/voice-context";

export interface TTSSpeakOptions {
  /**
   * Playback speed multiplier. 1.0 ≈ normal. Lower values slow speech down.
   * Routed to Supertonic's ``speed`` param when available; for Gemini it
   * maps to AudioBufferSourceNode.playbackRate. The browser SpeechSynthesis
   * fallback ignores it (doesn't honor sub-second rate deltas reliably
   * for ko-KR voices).
   */
  rate?: number;
}

type TTSBackendTag = VoiceBackend | "speech-synthesis";

interface TTSContextValue {
  // Speak text. Dispatches to the backend matching the selected voice
  // (Gemini API → server round-trip; Supertonic → in-browser ONNX) and
  // falls back to the browser SpeechSynthesis if both fail.
  //
  // ⚠️ ``text`` 는 **raw 한글 원문** 이어야 한다. g2pk2 의 발음 표기
  // (예: "좋아하는 음식이" → "조아하는 음시기") 또는 자모/음소 표기를
  // 넣으면 모든 백엔드가 그대로 합성해 어색한 결과를 만든다. UI 에 발음
  // 비교용으로 표시되는 ``standardPronunciation`` 필드는 TTS 입력으로
  // 부적합 — 원문 (item.original / sentence.text / refine 의 processedText
  // 등) 만 넘길 것.
  speak: (text: string, options?: TTSSpeakOptions) => Promise<void>;
  stop: () => void;
  isLoading: boolean;
  isReady: boolean;
  isSpeaking: boolean;
  // 0..1 while downloading Supertonic assets, null once ready / for Gemini.
  loadProgress: number | null;
  // Which backend produced the most recent utterance.
  lastBackend: TTSBackendTag | null;
  error: Error | null;
  /** True iff the active backend honours ``rate`` (Gemini and ready Supertonic). */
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
  // Both hooks called unconditionally (rules of hooks).  The active hook is
  // chosen by the selected voice option's backend; the other one just sits
  // idle.  Supertonic stays gated behind a user choice — it never loads its
  // ~260MB ONNX assets unless a Supertonic voice is selected, so the cost
  // of holding the hook here is just a small state slot.
  const supertonic = useSupertonicTTS({ voice: voiceId });
  const gemini = useGeminiTTS({ voiceId });

  const activeOption = findVoiceOption(voiceId);
  const backend: VoiceBackend = activeOption?.backend ?? "gemini";

  const lastBackendRef = useRef<TTSBackendTag | null>(null);
  const supertonicLoadStartedRef = useRef(false);

  const speak = useCallback(
    async (rawText: string, options?: TTSSpeakOptions) => {
      const text = rawText.trim();
      if (!text) return;

      if (backend === "gemini") {
        try {
          lastBackendRef.current = "gemini";
          await gemini.speak(text, options?.rate !== undefined ? { rate: options.rate } : undefined);
          return;
        } catch (e) {
          console.warn("[tts] gemini speak failed, falling back to speechSynthesis:", e);
          lastBackendRef.current = "speech-synthesis";
          speakBrowser(text);
          return;
        }
      }

      // backend === "supertonic"
      if (supertonic.status === "ready") {
        lastBackendRef.current = "supertonic";
        try {
          // Supertonic interprets `speed` as a multiplier divided into per-token
          // duration (see lib/tts/engine.ts). 1.05 is the engine default; we map
          // a caller `rate` 1:1 to `speed`. Skip the key when undefined so the
          // engine default still applies.
          const synthOpts = options?.rate !== undefined ? { speed: options.rate } : undefined;
          await supertonic.speak(text, synthOpts);
          return;
        } catch (e) {
          console.warn("[tts] supertonic speak failed, falling back to speechSynthesis:", e);
        }
      }

      // Kick off Supertonic loading on first interaction so subsequent calls hit the model.
      if (!supertonicLoadStartedRef.current && supertonic.status === "idle") {
        supertonicLoadStartedRef.current = true;
        void supertonic.load();
      }

      lastBackendRef.current = "speech-synthesis";
      speakBrowser(text);
    },
    [backend, gemini, supertonic],
  );

  const stop = useCallback(() => {
    supertonic.stop();
    gemini.stop();
    stopBrowser();
  }, [supertonic, gemini]);

  const value = useMemo<TTSContextValue>(() => {
    const active = backend === "gemini" ? gemini : supertonic;
    return {
      speak,
      stop,
      isLoading: active.status === "loading",
      // Gemini path is ready as soon as the hook mounts (no warmup); Supertonic
      // path needs the engine loaded. Either way `isReady` mirrors active.status.
      isReady: active.status === "ready",
      isSpeaking: active.isSpeaking,
      loadProgress: active.status === "loading" ? active.progress : null,
      lastBackend: lastBackendRef.current,
      error: active.error,
      // Both backends honour playbackRate / speed once ready; the speechSynthesis
      // fallback path doesn't, but consumers check supportsRate to gate the
      // slow-mode toggle UI which is meaningless without honouring it.
      supportsRate: active.status === "ready",
    };
  }, [
    backend,
    speak,
    stop,
    gemini.status,
    gemini.isSpeaking,
    gemini.progress,
    gemini.error,
    supertonic.status,
    supertonic.isSpeaking,
    supertonic.progress,
    supertonic.error,
  ]);

  return <TTSContext.Provider value={value}>{children}</TTSContext.Provider>;
}

export function useTTS(): TTSContextValue {
  const ctx = useContext(TTSContext);
  if (!ctx) {
    throw new Error("useTTS must be used within <TTSProvider>");
  }
  return ctx;
}

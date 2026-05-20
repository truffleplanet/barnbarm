"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

// ──────────────────────────────────────────────────────────────────────────────
// Voice catalogue. All voices are served by the server-side Gemini API native
// TTS. `id` is the prebuilt Gemini voice name and MUST stay whitelisted in
// tts_service.ALLOWED_VOICE_IDS (BE/ai-service) — it is the wire value, never
// shown to users. `label`/`description` are the user-facing brand names.
// Add a new entry here when a new Gemini voice is whitelisted on the backend.
// ──────────────────────────────────────────────────────────────────────────────

export type VoiceBackend = "gemini";

export interface VoiceOption {
  /** Gemini prebuilt voice id sent to the backend (e.g. "Puck", "Kore").
   *  Must be whitelisted in tts_service.ALLOWED_VOICE_IDS. Never shown in UI. */
  id: string;
  /** User-facing brand name shown in the selector UI. */
  label: string;
  /** Short description shown as subtitle. */
  description: string;
  /** Gender tag for accessible label. */
  gender: "female" | "male";
  /** Which engine to dispatch the speak() call to (Gemini only). */
  backend: VoiceBackend;
}

export const VOICE_OPTIONS: readonly VoiceOption[] = [
  {
    id: "Puck",
    label: "바름",
    description: "차분하고 또렷한 남성 목소리",
    gender: "male",
    backend: "gemini",
  },
  {
    id: "Kore",
    label: "소리",
    description: "또렷하고 자연스러운 여성 목소리",
    gender: "female",
    backend: "gemini",
  },
  {
    id: "Aoede",
    label: "다정",
    description: "밝고 부드러운 여성 목소리",
    gender: "female",
    backend: "gemini",
  },
  {
    id: "Charon",
    label: "한결",
    description: "깊고 안정된 남성 목소리",
    gender: "male",
    backend: "gemini",
  },
] as const;

export const DEFAULT_VOICE_ID = "Puck";

export function findVoiceOption(id: string): VoiceOption | undefined {
  return VOICE_OPTIONS.find((v) => v.id === id);
}

const STORAGE_KEY = "tts_voice_id";

function readStoredVoice(): string {
  if (typeof window === "undefined") return DEFAULT_VOICE_ID;
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored && VOICE_OPTIONS.some((v) => v.id === stored)) return stored;
  } catch {
    /* ignore */
  }
  return DEFAULT_VOICE_ID;
}

function writeStoredVoice(id: string): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(STORAGE_KEY, id);
  } catch {
    /* ignore */
  }
}

// ──────────────────────────────────────────────────────────────────────────────

interface VoiceContextValue {
  voiceId: string;
  setVoiceId: (id: string) => void;
  voiceOptions: readonly VoiceOption[];
}

const VoiceContext = createContext<VoiceContextValue | null>(null);

export function VoiceProvider({ children }: { children: ReactNode }) {
  // Initialise from localStorage on first render (client-side only).
  const [voiceId, setVoiceIdState] = useState<string>(DEFAULT_VOICE_ID);

  // Hydrate from localStorage after mount to avoid SSR mismatch.
  useEffect(() => {
    setVoiceIdState(readStoredVoice());
  }, []);

  const setVoiceId = useCallback((id: string) => {
    if (!VOICE_OPTIONS.some((v) => v.id === id)) return; // guard
    setVoiceIdState(id);
    writeStoredVoice(id);
  }, []);

  const value = useMemo<VoiceContextValue>(
    () => ({ voiceId, setVoiceId, voiceOptions: VOICE_OPTIONS }),
    [voiceId, setVoiceId],
  );

  return <VoiceContext.Provider value={value}>{children}</VoiceContext.Provider>;
}

export function useVoice(): VoiceContextValue {
  const ctx = useContext(VoiceContext);
  if (!ctx) {
    throw new Error("useVoice must be used within <VoiceProvider>");
  }
  return ctx;
}

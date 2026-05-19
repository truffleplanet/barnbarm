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
// Voice catalogue — mirrors voice_styles/{id}.json files bundled by pnpm tts:download.
// Add new entries here when additional voice_styles/*.json are shipped.
// ──────────────────────────────────────────────────────────────────────────────

export interface VoiceOption {
  /** File stem: must match voice_styles/{id}.json */
  id: string;
  /** Display label shown in selector UI */
  label: string;
  /** Short description shown as subtitle */
  description: string;
  /** Gender tag for accessible label */
  gender: "female" | "male";
}

export const VOICE_OPTIONS: readonly VoiceOption[] = [
  {
    id: "F2",
    label: "여성 (F2)",
    description: "부드럽고 명료한 여성 목소리",
    gender: "female",
  },
  {
    id: "M1",
    label: "남성 (M1)",
    description: "차분하고 안정적인 남성 목소리",
    gender: "male",
  },
] as const;

export const DEFAULT_VOICE_ID = "F2";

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

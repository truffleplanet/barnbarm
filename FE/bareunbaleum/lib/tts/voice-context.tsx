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
// Voice catalogue.  Two backends:
//   - "supertonic" — bundled ONNX engine running in the browser. Id matches a
//                    voice_styles/{id}.json file shipped by pnpm tts:download.
//   - "gemini"     — server-side Gemini API native TTS. Id is one of the
//                    prebuilt voice ids (must be in tts_service.ALLOWED_VOICE_IDS
//                    in BE/ai-service).
// Add new entries here when additional voice_styles/*.json are shipped (supertonic)
// or when a new Gemini voice is whitelisted on the backend.
// ──────────────────────────────────────────────────────────────────────────────

export type VoiceBackend = "supertonic" | "gemini";

export interface VoiceOption {
  /** Id sent to the active backend. Supertonic: voice_styles/{id}.json stem.
   *  Gemini: prebuilt voice name (e.g. "Kore", "Puck"). */
  id: string;
  /** Display label shown in selector UI */
  label: string;
  /** Short description shown as subtitle */
  description: string;
  /** Gender tag for accessible label */
  gender: "female" | "male";
  /** Which engine to dispatch the speak() call to. */
  backend: VoiceBackend;
}

export const VOICE_OPTIONS: readonly VoiceOption[] = [
  // Gemini API voices — server-side synthesis, no client download required.
  // Default ships with these because Supertonic's bundled voices (F2/M1)
  // produced low-quality output and the QA team requested a swap.
  {
    id: "Kore",
    label: "여성 (Kore)",
    description: "또렷하고 자연스러운 여성 음성 (Gemini)",
    gender: "female",
    backend: "gemini",
  },
  {
    id: "Puck",
    label: "남성 (Puck)",
    description: "차분하고 또렷한 남성 음성 (Gemini)",
    gender: "male",
    backend: "gemini",
  },
  {
    id: "Aoede",
    label: "여성 (Aoede)",
    description: "밝고 부드러운 여성 음성 (Gemini)",
    gender: "female",
    backend: "gemini",
  },
  {
    id: "Charon",
    label: "남성 (Charon)",
    description: "깊고 안정된 남성 음성 (Gemini)",
    gender: "male",
    backend: "gemini",
  },
  // Supertonic — preserved as opt-in for users who already loaded the ONNX
  // model. Kept selectable in the voice picker so a power user can still
  // run TTS offline; not the default.
  {
    id: "F2",
    label: "여성 (Supertonic F2)",
    description: "브라우저 내 ONNX 합성 (오프라인)",
    gender: "female",
    backend: "supertonic",
  },
  {
    id: "M1",
    label: "남성 (Supertonic M1)",
    description: "브라우저 내 ONNX 합성 (오프라인)",
    gender: "male",
    backend: "supertonic",
  },
] as const;

export const DEFAULT_VOICE_ID = "Kore";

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

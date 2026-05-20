"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { requestGeminiTTS, type TTSAudioResult } from "@/features/speech/api/tts-api";

type Status = "idle" | "loading" | "ready" | "error";

export interface UseGeminiTTSOptions {
    voiceId: string;
}

export interface UseGeminiTTS {
    /** Lifecycle marker — Gemini path has no warmup. The provider surfaces this
     *  as the public `isReady`/`isLoading` flags. */
    status: Status;
    /** Always 1 once a first synth completes (no progressive loading). */
    progress: number;
    error: Error | null;
    preload: (text: string) => Promise<void>;
    isSpeaking: boolean;
    speak: (text: string, opts?: { rate?: number }) => Promise<void>;
    stop: () => void;
}

/**
 * Browser-side TTS hook that fetches synthesized WAV audio from ai-service.
 *
 * Consumed by TTSProvider as the sole TTS backend. Notable traits:
 *  - No model download — first call is a single round-trip.
 *  - playbackRate is honoured via AudioBufferSourceNode.playbackRate so the
 *    A/B-compare slow-mode toggle on the result dialog still works.
 *  - Per-(voice, text) AudioBuffer cache so re-tapping "표준 재생" doesn't
 *    re-hit the API; cleared on voice id change.
 */
export function useGeminiTTS({ voiceId }: UseGeminiTTSOptions): UseGeminiTTS {
    const audioCtxRef = useRef<AudioContext | null>(null);
    const sourceRef = useRef<AudioBufferSourceNode | null>(null);
    // Cache: text → AudioBuffer.  Cleared when voiceId changes.
    const cacheRef = useRef<Map<string, AudioBuffer>>(new Map());
    const loadedVoiceRef = useRef<string>(voiceId);

    const [status, setStatus] = useState<Status>("ready");
    const [error, setError] = useState<Error | null>(null);
    const [isSpeaking, setIsSpeaking] = useState(false);

    // Drop the cache when the user switches voices so the next speak() fetches
    // the new voice instead of replaying the old one.
    useEffect(() => {
        if (loadedVoiceRef.current !== voiceId) {
            loadedVoiceRef.current = voiceId;
            cacheRef.current.clear();
        }
    }, [voiceId]);

    const stop = useCallback(() => {
        const src = sourceRef.current;
        if (src) {
            try {
                src.stop();
            } catch {
                /* already stopped */
            }
            sourceRef.current = null;
        }
        setIsSpeaking(false);
    }, []);

    const ensureCtx = useCallback((): AudioContext | null => {
        if (typeof window === "undefined") return null;
        if (!audioCtxRef.current) {
            const Ctor: typeof AudioContext | undefined =
                (window.AudioContext as typeof AudioContext | undefined) ??
                (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
            if (!Ctor) return null;
            audioCtxRef.current = new Ctor();
        }
        return audioCtxRef.current;
    }, []);

    const loadBuffer = useCallback(
        async (text: string): Promise<AudioBuffer | null> => {
            const trimmed = text.trim();
            if (!trimmed) return null;

            const ctx = ensureCtx();
            if (!ctx) {
                throw new Error("AudioContext unavailable in this environment.");
            }

            const cached = cacheRef.current.get(trimmed);
            if (cached) return cached;

            setStatus("loading");
            setError(null);
            try {
                const result: TTSAudioResult = await requestGeminiTTS(trimmed, voiceId);
                const bytes = base64ToBytes(result.audioBase64);
                // decodeAudioData requires its own owned buffer.
                const arrayBuf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
                const buffer = await ctx.decodeAudioData(arrayBuf);
                cacheRef.current.set(trimmed, buffer);
                setStatus("ready");
                return buffer;
            } catch (e) {
                const err = e instanceof Error ? e : new Error(String(e));
                setError(err);
                setStatus("error");
                throw err;
            }
        },
        [ensureCtx, voiceId],
    );

    const preload = useCallback(
        async (text: string) => {
            await loadBuffer(text);
        },
        [loadBuffer],
    );

    const speak = useCallback(
        async (text: string, opts?: { rate?: number }) => {
            const trimmed = text.trim();
            if (!trimmed) return;
            const ctx = ensureCtx();
            if (!ctx) {
                throw new Error("AudioContext unavailable in this environment.");
            }
            stop();

            let buffer: AudioBuffer | null | undefined = cacheRef.current.get(trimmed);
            if (!buffer) {
                buffer = await loadBuffer(trimmed);
            }

            if (!buffer) {
                return;
            }

            const source = ctx.createBufferSource();
            source.buffer = buffer;
            source.playbackRate.value = opts?.rate ?? 1.0;
            source.connect(ctx.destination);
            source.onended = () => {
                if (sourceRef.current === source) {
                    sourceRef.current = null;
                }
                setIsSpeaking(false);
            };
            sourceRef.current = source;
            setIsSpeaking(true);
            source.start();
        },
        [ensureCtx, loadBuffer, stop],
    );

    // Cleanup on unmount — stop any in-flight playback so audio doesn't leak.
    useEffect(() => {
        return () => {
            const src = sourceRef.current;
            if (src) {
                try {
                    src.stop();
                } catch {
                    /* ignore */
                }
            }
            // Don't close the AudioContext — it may be shared across remounts in dev.
        };
    }, []);

    return {
        status,
        progress: 1,
        error,
        preload,
        isSpeaking,
        speak,
        stop,
    };
}

function base64ToBytes(b64: string): Uint8Array {
    const bin = atob(b64);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
}

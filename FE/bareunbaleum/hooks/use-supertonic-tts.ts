"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { SupertonicEngine, type SupertonicConfig, type SynthesizeOptions } from "@/lib/tts";

export type LoadStatus = "idle" | "loading" | "ready" | "error";

export interface UseSupertonicTTS {
  status: LoadStatus;
  progress: number; // 0..1
  error: Error | null;
  executionProvider: "webgpu" | "wasm" | null;
  isSpeaking: boolean;
  load: () => Promise<void>;
  speak: (text: string, opts?: Omit<SynthesizeOptions, "text">) => Promise<void>;
  stop: () => void;
}

export function useSupertonicTTS(config: SupertonicConfig = {}): UseSupertonicTTS {
  const engineRef = useRef<SupertonicEngine | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const sourceRef = useRef<AudioBufferSourceNode | null>(null);
  const configRef = useRef(config);
  configRef.current = config;

  // Track the voice the current engine was loaded with, so we can detect changes.
  const loadedVoiceRef = useRef<string | undefined>(undefined);

  const [status, setStatus] = useState<LoadStatus>("idle");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<Error | null>(null);
  const [executionProvider, setExecutionProvider] = useState<"webgpu" | "wasm" | null>(null);
  const [isSpeaking, setIsSpeaking] = useState(false);

  // When voice changes after the engine has already loaded, tear it down and
  // reset to "idle" so the next speak() call triggers a fresh load.
  useEffect(() => {
    const newVoice = config.voice;
    if (
      engineRef.current !== null &&
      loadedVoiceRef.current !== undefined &&
      loadedVoiceRef.current !== newVoice
    ) {
      void engineRef.current.dispose();
      engineRef.current = null;
      loadedVoiceRef.current = undefined;
      setStatus("idle");
      setProgress(0);
      setError(null);
      setExecutionProvider(null);
    }
  }, [config.voice]);

  const load = useCallback(async () => {
    if (status === "loading" || status === "ready") return;
    setStatus("loading");
    setError(null);
    setProgress(0);
    try {
      const engine = new SupertonicEngine(configRef.current);
      await engine.load((loaded, total) => {
        setProgress(total > 0 ? loaded / total : 0);
      });
      engineRef.current = engine;
      loadedVoiceRef.current = configRef.current.voice;
      setExecutionProvider(engine.executionProvider);
      setStatus("ready");
    } catch (e) {
      setError(e as Error);
      setStatus("error");
    }
  }, [status]);

  const stop = useCallback(() => {
    if (sourceRef.current) {
      try {
        sourceRef.current.stop();
      } catch {
        /* already stopped */
      }
      sourceRef.current.disconnect();
      sourceRef.current = null;
    }
    setIsSpeaking(false);
  }, []);

  const speak = useCallback(
    async (text: string, opts: Omit<SynthesizeOptions, "text"> = {}) => {
      const engine = engineRef.current;
      if (!engine || !engine.isReady) throw new Error("TTS engine not ready");

      stop();
      setIsSpeaking(true);
      try {
        const result = await engine.synthesize({ text, ...opts });

        let ctx = audioCtxRef.current;
        if (!ctx || ctx.state === "closed") {
          const Ctor = window.AudioContext ?? (window as any).webkitAudioContext;
          ctx = new Ctor({ sampleRate: result.sampleRate });
          audioCtxRef.current = ctx;
        }
        if (ctx.state === "suspended") await ctx.resume();

        const buffer = ctx.createBuffer(1, result.samples.length, result.sampleRate);
        buffer.copyToChannel(result.samples, 0);
        const source = ctx.createBufferSource();
        source.buffer = buffer;
        source.connect(ctx.destination);
        sourceRef.current = source;
        await new Promise<void>((resolve) => {
          source.onended = () => resolve();
          source.start();
        });
      } finally {
        sourceRef.current = null;
        setIsSpeaking(false);
      }
    },
    [stop],
  );

  useEffect(() => {
    return () => {
      stop();
      const engine = engineRef.current;
      if (engine) void engine.dispose();
      engineRef.current = null;
      const ctx = audioCtxRef.current;
      if (ctx && ctx.state !== "closed") void ctx.close();
      audioCtxRef.current = null;
    };
  }, [stop]);

  return { status, progress, error, executionProvider, isSpeaking, load, speak, stop };
}

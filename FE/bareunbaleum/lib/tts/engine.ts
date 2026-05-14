// Browser-side Supertonic-2 engine. Loads four ONNX sessions via
// onnxruntime-web, ports the duration → text-enc → flow-matching →
// vocoder pipeline from `supertonic.core.Supertonic.__call__`.
//
// onnxruntime-web is loaded dynamically so it doesn't bloat the main
// bundle; callers initialize the engine lazily (e.g. on first user
// interaction).

import type { InferenceSession, Tensor } from "onnxruntime-web";

import { randn } from "./noise";
import { parseVoiceStyle, type VoiceStyle } from "./style";
import { TextFrontend } from "./text-frontend";

export interface SupertonicConfig {
  // Base URL where Supertonic assets live. Files expected:
  //   {base}/onnx/duration_predictor.onnx
  //   {base}/onnx/text_encoder.onnx
  //   {base}/onnx/vector_estimator.onnx
  //   {base}/onnx/vocoder.onnx
  //   {base}/onnx/tts.json
  //   {base}/onnx/unicode_indexer.json
  //   {base}/voice_styles/{voice}.json
  assetBase?: string;
  voice?: string; // default "F2"
  preferredExecution?: "webgpu" | "wasm";
  // Optional wasmPaths override; defaults to jsdelivr CDN for the matching ort version.
  ortWasmPaths?: string;
}

export interface SynthesizeOptions {
  text: string;
  language?: string; // default "ko"
  speed?: number; // default 1.05
  totalSteps?: number; // default 5
}

export interface SynthesizeResult {
  samples: Float32Array; // float32 PCM mono in [-1, 1]
  sampleRate: number;
  durationSeconds: number;
}

interface LoadedSessions {
  dp: InferenceSession;
  textEnc: InferenceSession;
  vectorEst: InferenceSession;
  vocoder: InferenceSession;
}

interface ModelMeta {
  sampleRate: number;
  baseChunkSize: number;
  chunkCompressFactor: number;
  latentDim: number;
}

const DEFAULT_BASE = "/models/supertonic-2";
const DEFAULT_VOICE = "F2";
const ORT_VERSION = "1.20.1";
const DEFAULT_WASM_BASE = `https://cdn.jsdelivr.net/npm/onnxruntime-web@${ORT_VERSION}/dist/`;

export class SupertonicEngine {
  private readonly assetBase: string;
  private readonly voiceName: string;
  private readonly preferred: "webgpu" | "wasm";
  private readonly wasmPaths: string;

  private ort: typeof import("onnxruntime-web") | null = null;
  private sessions: LoadedSessions | null = null;
  private frontend: TextFrontend | null = null;
  private style: VoiceStyle | null = null;
  private meta: ModelMeta | null = null;
  private execProvider: "webgpu" | "wasm" = "wasm";

  constructor(config: SupertonicConfig = {}) {
    this.assetBase = (config.assetBase ?? DEFAULT_BASE).replace(/\/$/, "");
    this.voiceName = config.voice ?? DEFAULT_VOICE;
    this.preferred = config.preferredExecution ?? "webgpu";
    this.wasmPaths = config.ortWasmPaths ?? DEFAULT_WASM_BASE;
  }

  get isReady(): boolean {
    return this.sessions !== null && this.frontend !== null && this.style !== null;
  }

  get executionProvider(): "webgpu" | "wasm" {
    return this.execProvider;
  }

  async load(onProgress?: (loaded: number, total: number, file: string) => void): Promise<void> {
    if (this.isReady) return;

    const ort = await import("onnxruntime-web");
    ort.env.wasm.wasmPaths = this.wasmPaths;
    this.ort = ort;

    const files = [
      { key: "indexer", path: `${this.assetBase}/onnx/unicode_indexer.json`, kind: "json" as const },
      { key: "ttsConfig", path: `${this.assetBase}/onnx/tts.json`, kind: "json" as const },
      { key: "style", path: `${this.assetBase}/voice_styles/${this.voiceName}.json`, kind: "json" as const },
      { key: "dp", path: `${this.assetBase}/onnx/duration_predictor.onnx`, kind: "bin" as const },
      { key: "textEnc", path: `${this.assetBase}/onnx/text_encoder.onnx`, kind: "bin" as const },
      { key: "vectorEst", path: `${this.assetBase}/onnx/vector_estimator.onnx`, kind: "bin" as const },
      { key: "vocoder", path: `${this.assetBase}/onnx/vocoder.onnx`, kind: "bin" as const },
    ];

    const totals = await Promise.all(
      files.map(async (f) => {
        try {
          const r = await fetch(f.path, { method: "HEAD" });
          return Number(r.headers.get("content-length")) || 0;
        } catch {
          return 0;
        }
      }),
    );
    const totalBytes = totals.reduce((a, b) => a + b, 0);
    let loadedBytes = 0;
    const fetched: Record<string, ArrayBuffer | unknown> = {};

    for (let i = 0; i < files.length; i++) {
      const f = files[i];
      const res = await fetch(f.path);
      if (!res.ok) throw new Error(`Failed to fetch ${f.path}: ${res.status}`);
      const buf = await res.arrayBuffer();
      loadedBytes += buf.byteLength;
      onProgress?.(loadedBytes, totalBytes || loadedBytes, f.path);
      fetched[f.key] = f.kind === "json" ? JSON.parse(new TextDecoder().decode(buf)) : buf;
    }

    this.frontend = TextFrontend.fromJson(fetched.indexer);
    this.style = parseVoiceStyle(fetched.style);
    this.meta = extractMeta(fetched.ttsConfig);

    const eps = this.preferred === "webgpu" ? ["webgpu", "wasm"] : ["wasm"];
    const created = await this.createSessions(eps as Array<"webgpu" | "wasm">, fetched);
    this.sessions = created.sessions;
    this.execProvider = created.provider;
  }

  private async createSessions(
    providers: Array<"webgpu" | "wasm">,
    fetched: Record<string, ArrayBuffer | unknown>,
  ): Promise<{ sessions: LoadedSessions; provider: "webgpu" | "wasm" }> {
    if (!this.ort) throw new Error("ort not loaded");
    const ort = this.ort;
    let lastErr: unknown = null;
    for (const provider of providers) {
      try {
        const opts: InferenceSession.SessionOptions = { executionProviders: [provider] };
        const [dp, textEnc, vectorEst, vocoder] = await Promise.all([
          ort.InferenceSession.create(fetched.dp as ArrayBuffer, opts),
          ort.InferenceSession.create(fetched.textEnc as ArrayBuffer, opts),
          ort.InferenceSession.create(fetched.vectorEst as ArrayBuffer, opts),
          ort.InferenceSession.create(fetched.vocoder as ArrayBuffer, opts),
        ]);
        return { sessions: { dp, textEnc, vectorEst, vocoder }, provider };
      } catch (e) {
        lastErr = e;
        console.warn(`[supertonic] ${provider} init failed, trying next provider:`, e);
      }
    }
    throw lastErr ?? new Error("All execution providers failed");
  }

  async synthesize(opts: SynthesizeOptions): Promise<SynthesizeResult> {
    if (!this.ort || !this.sessions || !this.frontend || !this.style || !this.meta) {
      throw new Error("Engine not loaded. Call load() first.");
    }
    const ort = this.ort;
    const { dp, textEnc, vectorEst, vocoder } = this.sessions;
    const meta = this.meta;
    const language = opts.language ?? "ko";
    const speed = opts.speed ?? 1.05;
    const totalSteps = opts.totalSteps ?? 5;

    const { textIds, textMask, length: textLen } = this.frontend.encode(opts.text, language);
    const idsT = new ort.Tensor("int64", textIds, [1, textLen]);
    const maskT = new ort.Tensor("float32", textMask, [1, 1, textLen]);
    const styleDp = new ort.Tensor("float32", this.style.dp.data, this.style.dp.dims);
    const styleTtl = new ort.Tensor("float32", this.style.ttl.data, this.style.ttl.dims);

    const dpOut = await dp.run({ text_ids: idsT, style_dp: styleDp, text_mask: maskT });
    const durTensor = firstTensor(dpOut);
    const durData = new Float32Array(durTensor.data as Float32Array);
    for (let i = 0; i < durData.length; i++) durData[i] = durData[i] / speed;
    const durSpeed = new ort.Tensor("float32", durData, durTensor.dims);

    const encOut = await textEnc.run({ text_ids: idsT, style_ttl: styleTtl, text_mask: maskT });
    const textEmb = firstTensor(encOut);

    const { noisy, latentMask, wavLenMax } = sampleNoisyLatent(durData, meta, ort);

    let xt = noisy;
    const totalStepArr = Float32Array.from(durData, () => totalSteps);
    const totalStepT = new ort.Tensor("float32", totalStepArr, [durData.length]);
    for (let step = 0; step < totalSteps; step++) {
      const currentStepArr = Float32Array.from(durData, () => step);
      const currentStepT = new ort.Tensor("float32", currentStepArr, [durData.length]);
      const out = await vectorEst.run({
        noisy_latent: xt,
        text_emb: textEmb,
        style_ttl: styleTtl,
        text_mask: maskT,
        latent_mask: latentMask,
        current_step: currentStepT,
        total_step: totalStepT,
      });
      xt = firstTensor(out);
    }

    const vocOut = await vocoder.run({ latent: xt, latent_mask: latentMask });
    const wavTensor = firstTensor(vocOut);
    const wavData = wavTensor.data as Float32Array;
    // vocoder returns shape (1, N) padded to chunk boundary; supertonic.pipeline
    // returns it as-is, so do the same here.
    void wavLenMax;
    const samples = new Float32Array(wavData);

    return {
      samples,
      sampleRate: meta.sampleRate,
      durationSeconds: samples.length / meta.sampleRate,
    };
  }

  async dispose(): Promise<void> {
    if (this.sessions) {
      await Promise.allSettled([
        this.sessions.dp.release(),
        this.sessions.textEnc.release(),
        this.sessions.vectorEst.release(),
        this.sessions.vocoder.release(),
      ]);
      this.sessions = null;
    }
  }
}

function firstTensor(map: Record<string, Tensor>): Tensor {
  for (const k of Object.keys(map)) return map[k];
  throw new Error("Empty ONNX run output");
}

function extractMeta(ttsConfig: unknown): ModelMeta {
  const cfg = ttsConfig as { ae?: Record<string, number>; ttl?: Record<string, number> };
  const ae = cfg?.ae ?? {};
  const ttl = cfg?.ttl ?? {};
  return {
    sampleRate: Number(ae.sample_rate ?? 44100),
    baseChunkSize: Number(ae.base_chunk_size ?? 512),
    chunkCompressFactor: Number(ttl.chunk_compress_factor ?? 6),
    latentDim: Number(ttl.latent_dim ?? 24),
  };
}

function sampleNoisyLatent(
  duration: Float32Array,
  meta: ModelMeta,
  ort: typeof import("onnxruntime-web"),
): { noisy: Tensor; latentMask: Tensor; wavLenMax: number } {
  const bsz = duration.length;
  const sr = meta.sampleRate;
  let durMax = 0;
  for (let i = 0; i < bsz; i++) if (duration[i] > durMax) durMax = duration[i];
  const wavLenMaxFloat = durMax * sr;
  const wavLenMax = Math.floor(wavLenMaxFloat);
  const wavLengths = new Int32Array(bsz);
  for (let i = 0; i < bsz; i++) wavLengths[i] = Math.floor(duration[i] * sr);

  const chunkSize = meta.baseChunkSize * meta.chunkCompressFactor;
  const latentLen = Math.floor((wavLenMaxFloat + chunkSize - 1) / chunkSize);
  const latentDimExt = meta.latentDim * meta.chunkCompressFactor;

  // length_to_mask over base_chunk_size only — see core.get_latent_mask:
  //   latent_size = base_chunk_size * chunk_compress_factor=1 (the ae cfg's ccf is 1)
  // Per Python: get_latent_mask(wav_lengths, base_chunk_size, chunk_compress_factor)
  //   latent_size = base_chunk_size * chunk_compress_factor
  //   latent_lengths = ceil(wav_lengths / latent_size)
  // The ttl latent_len uses `base_chunk_size * chunk_compress_factor` too (chunk_size),
  // so wavLenMax / chunkSize == max(latent_lengths) for our single-sample batch.
  const latentMaskData = new Float32Array(bsz * latentLen);
  for (let b = 0; b < bsz; b++) {
    const lens = Math.ceil(wavLengths[b] / chunkSize);
    for (let i = 0; i < lens && i < latentLen; i++) {
      latentMaskData[b * latentLen + i] = 1;
    }
  }
  const latentMask = new ort.Tensor("float32", latentMaskData, [bsz, 1, latentLen]);

  const noiseSize = bsz * latentDimExt * latentLen;
  const noise = randn(noiseSize);
  // Apply latent_mask broadcast over channel dim.
  for (let b = 0; b < bsz; b++) {
    for (let c = 0; c < latentDimExt; c++) {
      const off = b * latentDimExt * latentLen + c * latentLen;
      const maskOff = b * latentLen;
      for (let i = 0; i < latentLen; i++) {
        noise[off + i] *= latentMaskData[maskOff + i];
      }
    }
  }
  const noisy = new ort.Tensor("float32", noise, [bsz, latentDimExt, latentLen]);
  return { noisy, latentMask, wavLenMax };
}

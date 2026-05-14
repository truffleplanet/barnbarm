#!/usr/bin/env node
// Download Supertonic-2 ONNX assets into public/models/supertonic-2/.
// These files are gitignored — run `pnpm tts:download` after install, or
// host them on a CDN and override SUPERTONIC_ASSET_BASE in the client.
import { createWriteStream } from "node:fs";
import { mkdir, stat } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { pipeline } from "node:stream/promises";

const __dirname = dirname(fileURLToPath(import.meta.url));
const OUT_DIR = resolve(__dirname, "..", "public", "models", "supertonic-2");
const BASE = "https://huggingface.co/Supertone/supertonic-2/resolve/main";

const FILES = [
  "onnx/duration_predictor.onnx",
  "onnx/text_encoder.onnx",
  "onnx/vector_estimator.onnx",
  "onnx/vocoder.onnx",
  "onnx/tts.json",
  "onnx/unicode_indexer.json",
  "voice_styles/F2.json",
  "voice_styles/M1.json",
];

async function fileSize(path) {
  try {
    const s = await stat(path);
    return s.size;
  } catch {
    return null;
  }
}

async function download(relPath) {
  const url = `${BASE}/${relPath}`;
  const out = join(OUT_DIR, relPath);
  await mkdir(dirname(out), { recursive: true });

  const headRes = await fetch(url, { method: "HEAD", redirect: "follow" });
  if (!headRes.ok) throw new Error(`HEAD ${url} -> ${headRes.status}`);
  const remoteSize = Number(headRes.headers.get("content-length")) || null;

  const localSize = await fileSize(out);
  if (localSize !== null && remoteSize !== null && localSize === remoteSize) {
    console.log(`✓ ${relPath} (${(localSize / 1024 / 1024).toFixed(1)} MB, cached)`);
    return;
  }

  process.stdout.write(`↓ ${relPath} ... `);
  const res = await fetch(url, { redirect: "follow" });
  if (!res.ok || !res.body) throw new Error(`GET ${url} -> ${res.status}`);
  await pipeline(res.body, createWriteStream(out));
  const written = await fileSize(out);
  console.log(`done (${(written / 1024 / 1024).toFixed(1)} MB)`);
}

async function main() {
  console.log(`Target: ${OUT_DIR}`);
  await mkdir(OUT_DIR, { recursive: true });
  let total = 0;
  for (const f of FILES) {
    await download(f);
    const s = await fileSize(join(OUT_DIR, f));
    if (s) total += s;
  }
  console.log(`\nTotal: ${(total / 1024 / 1024).toFixed(1)} MB`);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});

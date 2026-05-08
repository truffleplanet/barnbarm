# ASR Inference — Serving Handoff

Audience: BE engineers wiring the trained Korean phoneme ASR into
`BE/ai-service` (FastAPI). The inference contract is a single class +
the canonical schemas; everything else (Hydra, HF Trainer, W&B,
SpecAugment, source-weight ablation, etc.) belongs to AI training and
must not leak into service code.

## Public API

```python
from bareun_asr import PhonemeRecognizer, TranscribeOptions
from bareun_common.schemas import ASRResult  # response shape
```

### Construction (load-once, on service startup)

```python
rec = PhonemeRecognizer.from_checkpoint(
    checkpoint_dir="/path/to/checkpoint-49075",        # see "Checkpoints" below
    vocab_path="/path/to/combined/vocab.json",         # 39-token K-SAMPA vocab
    device="cpu",                                      # or "cuda:N" if GPU available
    normalize_mode="peak",                             # MUST match training
    model_id="stage3_balanced",                        # optional; for traceability
)
rec.warmup()  # optional: pay JIT + CUDA warmup cost before serving traffic
```

Model weights load in ~120 ms on warm disk; first forward pass adds
~500 ms (CUDA / kernel JIT). The recognizer is then reusable across
requests with no further setup.

### Per-request inference

```python
import soundfile as sf

audio, sr = sf.read("upload.wav", dtype="float32")
if audio.ndim > 1:
    audio = audio.mean(axis=1)                 # collapse stereo
assert sr == 16_000                            # MUST be 16 kHz; resample upstream

result: ASRResult = rec.transcribe(audio, sample_rate=sr)
# result.phoneme_tokens   list[str]            ['k0', 'xx', 'll', ...]
# result.timestamps       list[PhonemeTimestamp]   per-phoneme start/end (seconds)
# result.logits_path      str                  empty by default
# result.vocab_version    str                  'k_sampa_39' — schema fence
```

If downstream scoring needs the raw `(T, V)` CTC logits, pass
`TranscribeOptions(save_logits_to=Path("..."))`; the recognizer dumps a
`.npy` and populates `logits_path`. Default skips this for a faster
response when only the token stream is needed.

`transcribe_path(path)` is a one-liner wrapper around
`load_wav + transcribe` for cases where the file is already on disk.

## Audio contract

The recognizer expects exactly the format the model was trained on —
deviations show up as silent PER regressions, not exceptions:

| field | required | source of truth |
|---|---|---|
| sample rate | **16,000 Hz** | enforced; mismatch raises `ValueError` |
| channels | **mono** | not enforced — pre-collapse stereo on the caller side |
| dtype | float32 | enforced via `bareun_common.audio.normalize` |
| amplitude normalization | **peak −3 dBFS** | applied by `transcribe()`; do not pre-normalize |
| max duration | no hard limit | wav2vec2 memory grows with length; ~30 s is the practical ceiling |

Browser-recorded audio (MediaRecorder webm/opus) must be decoded +
resampled to 16 kHz mono WAV before reaching `transcribe()`. The demo
page (`scripts/demo_static/index.html`) does this client-side via
`OfflineAudioContext` — the same pattern can be lifted for the production
upload flow.

## Checkpoints

Trained checkpoints live under
`AI/outputs/yyyy-mm-dd/HH-MM-SS/checkpoints/checkpoint-<step>/`. Each
contains:

- `model.safetensors` — fine-tuned wav2vec2-large XLS-R weights
- `config.json` — model config (vocab=39, etc.)
- `preprocessor_config.json` — feature-extractor config
- `trainer_state.json` — training metadata (epoch, eval PER history)

The K-SAMPA vocab (`vocab.json`, 39 entries including `<pad>` / `<unk>` /
`|`) is **not** bundled with checkpoints. It lives at
`AI/data/dataset_build/artifacts/combined/vocab.json` and must be passed
explicitly to `PhonemeRecognizer.from_checkpoint`. This is intentional:
swapping the vocab without a model retrain is a contract break, and
having the vocab live alongside the dataset (not the model) prevents
silent drift.

Current best (as of 2026-05-07): `outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075`
— Stage 3 balanced, 4.63% overall PER (11.73% seoul / 1.60% zeroth).
See [asr-results.md](asr-results.md) for the full leaderboard.

For service deployment, copy the chosen checkpoint dir + the matching
`vocab.json` onto the serving host. Total footprint per checkpoint is
~1.2 GB on disk.

## Installation

`bareun-asr` ships **inference-capable by default** — no training stack
needed:

```bash
# In BE/ai-service, after Python pin matches (see "Python version" below):
pip install -e /path/to/AI/packages/asr
# or via uv add ...
```

This pulls:
- `bareun-common` (Pydantic schemas + audio utils)
- `torch>=2.2,<2.6`, `torchaudio>=2.2,<2.6`
- `transformers>=4.40,<5`

Total install ~3.5 GB (torch dominates). Heavy training-only deps —
`datasets`, `accelerate`, `jiwer`, `wandb` — live behind `[training]`
extra and are NOT installed for inference clients.

For the demo server (development): `bareun-asr[demo]` adds FastAPI +
uvicorn. For training (AI dev workspace): `bareun-asr[training,demo]`.

## Python version mismatch — open follow-up

`AI/` workspace pins **Python 3.11** (Hydra-core 1.3 compatibility,
documented in CLAUDE.md). `BE/ai-service` is on **Python 3.12**. The
two cannot share the same venv; direct `pip install -e ...` of
`bareun-asr` from `BE/ai-service`'s 3.12 venv will fail the
`requires-python = ">=3.11,<3.12"` constraint in
`AI/packages/asr/pyproject.toml`.

Three resolution options (decision pending):

1. **Relax bareun-asr to 3.11–3.12** — verify Hydra 1.3 still imports
   on 3.12 (anecdotal: works for non-pickled configs). Lowest blast
   radius if successful.
2. **Pin BE/ai-service to 3.11** — matches AI; BE has no 3.12-only
   syntax in current code so likely cheap.
3. **HTTP boundary** — BE calls a separate inference micro-service over
   HTTP (the demo server is the prototype). Cleanest separation but
   adds latency + ops overhead.

Until resolved, BE/ai-service can either copy the inference module into
its tree (acceptable as a stopgap; the public API is small) or run the
demo server as a side-car and call it over HTTP.

## Threading + concurrency

`PhonemeRecognizer.transcribe` runs a synchronous PyTorch forward
pass — it is **not** safe to call concurrently from multiple threads
on the same recognizer instance. Two patterns work:

- **Single-process serial**: FastAPI default with `uvicorn --workers 1`.
  Acceptable for low-traffic interactive use; CPU inference takes
  300–500 ms / 4 s of audio.
- **Process pool**: `uvicorn --workers N` with one recognizer per
  process. Each worker pays the load cost (~1.2 GB RAM); bounded by
  total host memory.

Async support: `transcribe()` is sync. To call from FastAPI's async
endpoints without blocking the event loop, wrap in
`anyio.to_thread.run_sync(rec.transcribe, audio)` or a thread pool
executor.

## What this surface intentionally does *not* expose

- **Hydra config plumbing** — service callers don't need DictConfig.
- **HF Trainer** — training-only; lives behind the `[training]` extra.
- **CTC metrics (`per`, `summarize`, etc.)** — eval, not inference.
- **W&B / accelerate / datasets** — training-only.
- **Model registry / multi-checkpoint switching** — the demo server's
  `MODELS` dict is a development convenience; production should
  instantiate one recognizer per deployed checkpoint.

If service code ever needs one of these, that's a signal something
training-side leaked into the inference contract — push back to the AI
team before importing.

## Debugging

- **Empty `phoneme_tokens` despite audible speech** — most often
  blank-collapse on a model that didn't finish training. Verify via the
  demo server (`scripts/ai_demo_server.py`) that the same checkpoint
  produces a full sequence on the val set; if it does there but not in
  service, inspect the audio path (sample rate, dtype, normalization).
- **Garbled tokens that don't match the audio** — most often wrong
  vocab. The recognizer fences `vocab_version` in the response;
  compare against the checkpoint's expected version (currently
  `k_sampa_39`).
- **First request slow (~10 s)** — model + processor load. Call
  `rec.warmup()` on service startup to pay this cost up-front.

## Related

- `AI/packages/asr/src/bareun_asr/inference.py` — implementation
- `AI/packages/asr/src/bareun_asr/decoding.py` — slim CTC helpers
  (no jiwer / Hydra / datasets)
- `AI/packages/common/src/bareun_common/schemas.py` — `ASRResult`
- `AI/packages/common/src/bareun_common/audio.py` — `load_wav`,
  `normalize`
- `AI/scripts/ai_demo_server.py` — reference HTTP wrapper (Phase 0+, Bareun AI 종합 데모)

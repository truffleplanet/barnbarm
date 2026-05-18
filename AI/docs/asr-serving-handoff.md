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

Current best (as of 2026-05-12): `outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075`
— Stage 3 balanced. Real PER on the held-out test split (4,353 utts):

| decoder | overall | seoul | zeroth |
|---|---:|---:|---:|
| greedy (CTC argmax) | 7.42% | 9.70% | 2.93% |
| **beam+LM α=0.3** (Stage 7) | **7.07%** | **9.36%** | **2.58%** |

LM rescoring is a Stage 7 decoding-time intervention — no retraining,
no new checkpoint. See [asr-results.md](asr-results.md) "Stage 7" and
the next section ("LM rescoring decoder") for how to enable it.

> NB: the earlier 4.63% val / 8.41% test figure conflated padded-frame
> spurious tokens (Trainer/eval_split.py didn't trim by audio length).
> The numbers above are trim-aware and reflect the actual model output.

For service deployment, copy the chosen checkpoint dir + the matching
`vocab.json` onto the serving host. Total footprint per checkpoint is
~1.2 GB on disk.

## LM rescoring decoder (Stage 7)

Beam search with a phoneme 4-gram LM gives a small but consistent PER
win (~0.3–0.4 pp on test) for ~50 ms/utt extra CPU cost.
**Integrated into `PhonemeRecognizer` as a `TranscribeOptions(decoder='beam+lm')`
flag (2026-05). Default is greedy; serving-side adoption is a follow-up decision.**

### Usage

```python
from bareun_asr import PhonemeRecognizer, TranscribeOptions

# Load recognizer with LM once at service startup
rec = PhonemeRecognizer.from_checkpoint(
    checkpoint_dir="/path/to/checkpoint-49075",
    vocab_path="/path/to/vocab.json",
    device="cpu",
    lm_path="outputs/stage7/phoneme_4gram_lm.json",  # Stage 7 — new param
)

# Greedy (default, unchanged) — fast, no LM needed
result = rec.transcribe(audio, sample_rate=16_000)

# Beam + LM — diagnosis paths only, ~10–20% extra latency
result = rec.transcribe(
    audio,
    sample_rate=16_000,
    options=TranscribeOptions(
        decoder="beam+lm",
        beam_width=16,   # default
        lm_alpha=0.3,    # default — LM weight
        lm_beta=0.0,     # default — length bonus
        top_k=6,         # default — per-frame vocab prune
    ),
)
```

If `decoder="beam+lm"` is requested but no LM was loaded
(`lm_path=None` in `from_checkpoint`), `transcribe()` raises
`ValueError` immediately with a descriptive message — no silent
degradation to greedy.

All existing call sites that do not pass `options` or pass
`options=None` are unaffected; they receive greedy results exactly
as before.

For batch eval, [`scripts/run_stage7_beam_lm.py`](../scripts/run_stage7_beam_lm.py)
already drives the full pipeline (LM build → forward → decode).

**LM artifact**:
[`outputs/stage7/phoneme_4gram_lm.json`](../outputs/stage7/phoneme_4gram_lm.json)
— pure-Python `PhonemeNgramLM` snapshot (stupid back-off, 95 k 4-grams,
trained from the combined train manifest). Copy alongside `vocab.json`
and the checkpoint dir for production deploys.

**Cost ranking** (4-second utt, CPU):
- greedy: 300 ms (one-shot argmax)
- beam-noLM (w=16): 350 ms (~no benefit; skip)
- beam+LM (w=16, α=0.3): 400 ms (~0.35 pp PER win on test)

For interactive use the greedy default is right; reserve LM rescoring
for diagnosis flows where the extra accuracy is worth ~10–20% latency.

### speech-worker environment variables (BE/speech-worker)

Set these in `docker-compose` or RunPod Pod environment to enable LM rescoring
in production without redeploying the image:

| Env var | Default | Description |
|---|---|---|
| `MODEL_LM_PATH` | _(none)_ | Absolute path to `phoneme_4gram_lm.json` inside the container. Mount the artifact alongside `vocab.json` and the checkpoint dir. |
| `DECODER_MODE` | `auto` | `auto` = beam+lm when LM file is present, greedy otherwise. `greedy` = always greedy (disable LM without removing the mount). |

Example Docker run / compose override:
```yaml
environment:
  MODEL_LM_PATH: /app/models/phoneme_4gram_lm.json
  DECODER_MODE: auto
volumes:
  - /host/models/phoneme_4gram_lm.json:/app/models/phoneme_4gram_lm.json:ro
```

**Graceful fallback**: if `MODEL_LM_PATH` is set but the file is absent at
startup (e.g. volume mount missed), speech-worker emits a `WARN` log entry
with `action=fallback_greedy` and continues with greedy decoding — the service
does not crash. The warning is visible in the startup log and should be wired
to an operational alert so the ops team can correct the mount.

**Healthcheck recommendation**: verify the LM file is readable before
traffic arrives:
```yaml
healthcheck:
  test: ["CMD", "sh", "-c", "test -r ${MODEL_LM_PATH:-/dev/null}"]
  interval: 30s
  start_period: 60s
```

**Latency impact** (4-second utterance, CPU; Stage 7 measurements):

| Decoder | Latency | PER (test) |
|---|---|---|
| greedy (default) | ~300 ms | 7.42% |
| beam+LM (w=16, α=0.3) | ~400 ms (+~100–250 ms) | 7.07% |

Reserve beam+LM for diagnosis flows; interactive paths should stay on greedy
(`DECODER_MODE=greedy` or keep `MODEL_LM_PATH` unset).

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

## Production worker (BE/speech-worker)

The actual serving worker — built in `AI/Feat/113-Integration` — is at
[BE/speech-worker/](../../BE/speech-worker/). It wraps `PhonemeRecognizer` behind a
transport-agnostic core (`app/core/pipeline.py`) so the same image can
run as either a Kafka consumer (default, mirrors `mock-ai-worker`) or a
FastAPI HTTP service (placeholder for RunPod Pod-HTTP / Serverless).

- Singleton recognizer loader: `app/core/recognizer.py` (lazy, asyncio
  lock, auto device detection).
- Transports: `app/transports/{kafka_worker,http_handler}.py`.
- Adapter to BE response contract: `app/adapters/feedback_adapter.py`
  + `app/adapters/labels.py` (single source for L1/Process → 한국어 type
  라벨, mirrors [be-ai-contract.md](be-ai-contract.md)).

### Measured latency (in-process smoke, AI/Feat/113-Integration)

| Scenario | Device | Audio length | E2E (G2P + ASR + scoring + adapter) |
|---|---|---|---|
| 12-word native Korean utterance | CPU | ~10 s | ~5.0 s |

GPU / L4 numbers TBD — Pod deployment is the next milestone
(`Infra/Feat/runpod-deploy`).

"""Extend the GOP cache with additional native utterances for calibration.

The existing ``gop-realogit-sweep-2026-05-19`` cache holds 1500 native +
1500 L2 utterances.  Per-phoneme native sample sizes are thin for some
phonemes (e.g. ``cc``, ``hh``, ``kh``, ``yo``) — only 10-25 substitute
ops, below the n>=30 we want for a reliable p85 estimate.

This script performs an additional forward pass over a larger native
sample (excluding ids already in the cache) and writes additional .npz
files into the *same* cache directory.  Then re-running
``calibrate_gop_thresholds.py`` with an extended sample_meta picks up
the larger pool automatically.

Usage::

    cd AI && CUDA_VISIBLE_DEVICES=3 uv run python \\
        scripts/extend_native_cache.py --extra 4000

The extended sample meta lands at
``outputs/gop-threshold-calibration-2026-05-19/sample_meta_extended.json``.
"""

from __future__ import annotations

import argparse
import io
import json
import random
import time
import zipfile
from pathlib import Path

import numpy as np

REPO_AI = Path(__file__).resolve().parents[1]
DATA_REPO_AI = Path("/home/j-k14a302/S14P31A302/AI")

NATIVE_VAL = (
    DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "manifest_val.jsonl"
)
NATIVE_TEST = (
    DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "manifest_test.jsonl"
)
NATIVE_VOCAB = DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "vocab.json"
NATIVE_DATA_ROOT = DATA_REPO_AI / "data"
SEOUL_PREFIX = DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "seoul_processed"
DEFAULT_CHECKPOINT = (
    DATA_REPO_AI / "outputs" / "2026-05-07" / "10-51-08" / "checkpoints" / "checkpoint-49075"
)
SWEEP_CACHE = DATA_REPO_AI / "outputs" / "gop-realogit-sweep-2026-05-19" / "cache"
SWEEP_META = DATA_REPO_AI / "outputs" / "gop-realogit-sweep-2026-05-19" / "sample_meta.json"


def _resolve_wav(rec: dict) -> str:
    wav = rec["wav"]
    if wav.startswith("zip://") or wav.startswith("/"):
        return wav
    src = rec.get("source")
    if src == "seoul":
        return str(SEOUL_PREFIX / wav)
    return str(NATIVE_DATA_ROOT / wav)


def _load_audio(path: str, target_sr: int) -> np.ndarray:
    import soundfile as sf
    import torch
    import torchaudio.functional as taf

    if path.startswith("zip://"):
        zip_part, inner = path[len("zip://") :].split("!/", 1)
        with zipfile.ZipFile(zip_part) as z:
            try:
                raw = z.read("/" + inner)
            except KeyError:
                raw = z.read(inner)
        audio, sr = sf.read(io.BytesIO(raw), dtype="float32")
    else:
        audio, sr = sf.read(path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != target_sr:
        t = torch.from_numpy(audio).unsqueeze(0)
        t = taf.resample(t, sr, target_sr)
        audio = t.squeeze(0).numpy().astype(np.float32)
    return audio


def _safe(uid: str) -> str:
    return uid.replace("/", "_")


def _save_cache(cache_root: Path, uid: str, out) -> None:
    npz = cache_root / f"{_safe(uid)}.npz"
    meta = cache_root / f"{_safe(uid)}.json"
    np.savez(
        npz,
        logits=out.logits.astype(np.float32, copy=False),
        emission_frames=np.asarray(out.emission_frames, dtype=np.int32),
        phoneme_posteriors=np.asarray(out.result.phoneme_posteriors, dtype=np.float32),
        timestamps_start=np.asarray(
            [t.start for t in out.result.timestamps], dtype=np.float32
        ),
        timestamps_end=np.asarray(
            [t.end for t in out.result.timestamps], dtype=np.float32
        ),
    )
    meta.write_text(
        json.dumps({"phoneme_tokens": list(out.result.phoneme_tokens)}, ensure_ascii=False)
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra", type=int, default=4000, help="additional native utterances to cache")
    ap.add_argument("--seed", type=int, default=20260520)
    ap.add_argument("--device", default=None)
    ap.add_argument(
        "--out-meta",
        type=Path,
        default=DATA_REPO_AI
        / "outputs"
        / "gop-threshold-calibration-2026-05-19"
        / "sample_meta_extended.json",
    )
    args = ap.parse_args()

    args.out_meta.parent.mkdir(parents=True, exist_ok=True)

    import torch
    from bareun_asr import PhonemeRecognizer

    # Load existing meta.
    existing = json.loads(SWEEP_META.read_text())
    existing_ids = set(existing["native_ids"])

    # Load native manifest rows.
    rows: list[dict] = []
    for p in (NATIVE_VAL, NATIVE_TEST):
        with p.open() as f:
            for line in f:
                rec = json.loads(line)
                if rec.get("id") in existing_ids:
                    continue
                rows.append(rec)
    print(f"[meta] {len(existing_ids)} existing native; pool of {len(rows)} new candidates")

    # Stratified sample by source.
    rng = random.Random(args.seed)
    by_src: dict[str, list[dict]] = {"seoul": [], "zeroth_korean": []}
    for r in rows:
        src = r.get("source")
        if src in by_src:
            by_src[src].append(r)
    per_src = args.extra // 2
    new_rows: list[dict] = []
    for _src, pool in by_src.items():
        rng.shuffle(pool)
        new_rows.extend(pool[:per_src])
    print(f"[sample] {len(new_rows)} new native rows")

    # Recognizer.
    device = args.device or ("cuda:0" if torch.cuda.is_available() else "cpu")
    print(f"[model] loading {DEFAULT_CHECKPOINT} on {device}")
    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=DEFAULT_CHECKPOINT, vocab_path=NATIVE_VOCAB, device=device
    )

    SWEEP_CACHE.mkdir(parents=True, exist_ok=True)
    n_done = 0
    n_fail = 0
    n_hit = 0
    t0 = time.time()
    for i, r in enumerate(new_rows, 1):
        uid = r["id"]
        npz = SWEEP_CACHE / f"{_safe(uid)}.npz"
        if npz.exists():
            n_hit += 1
            continue
        try:
            audio = _load_audio(_resolve_wav(r), target_sr=rec.sample_rate)
            out = rec.transcribe_full(audio, sample_rate=rec.sample_rate)
            _save_cache(SWEEP_CACHE, uid, out)
            n_done += 1
        except Exception as e:
            n_fail += 1
            if n_fail <= 10:
                print(f"  [fail] {uid}: {type(e).__name__}: {e}")
        if i % 200 == 0:
            el = time.time() - t0
            print(
                f"  [fwd] {i}/{len(new_rows)} done={n_done} hit={n_hit} fail={n_fail} "
                f"rate={i / max(1e-3, el):.1f}/s",
                flush=True,
            )
    print(
        f"[done] new={n_done} hits={n_hit} fails={n_fail} in {time.time() - t0:.1f}s",
        flush=True,
    )

    extended = {
        "seed": args.seed,
        "extends": str(SWEEP_META),
        "l2_per_cohort": existing["l2_per_cohort"],
        "native_per_source": existing["native_per_source"] + per_src,
        "l2_ids": existing["l2_ids"],
        "native_ids": existing["native_ids"] + [r["id"] for r in new_rows],
    }
    args.out_meta.write_text(json.dumps(extended, ensure_ascii=False, indent=2))
    print(f"[write] {args.out_meta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

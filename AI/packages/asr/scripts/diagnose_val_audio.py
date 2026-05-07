"""Stage 1.5: diagnose val-set audio for volume/noise distribution.

Question being answered: is the audio quality uneven enough to warrant a
shared preprocessing module before fine-tuning? Measures per-utterance
RMS (dBFS) and a coarse percentile-based SNR estimate, then buckets
utterances into clean / mid / noisy tiers and breaks down by source.

Output (gitignored, in AI/outputs/asr_diagnosis/):
  - val_stats.jsonl  one row per utt: {id, source, speaker, duration,
                                       rms_db, snr_db, tier}
  - val_summary.md   distribution + tier-cut + per-source tables

Run from AI/:
    uv run python packages/asr/scripts/diagnose_val_audio.py
"""

from __future__ import annotations

import json
import multiprocessing as mp
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from bareun_common.audio import load_wav

AI_ROOT = Path(__file__).resolve().parents[3]
DATA_ROOT = AI_ROOT / "data"
ARTIFACTS = DATA_ROOT / "dataset_build/artifacts/combined"
SEOUL_PREFIX = DATA_ROOT / "dataset_build/artifacts/seoul_processed"
OUT_DIR = AI_ROOT / "outputs/asr_diagnosis"

# Frame-energy VAD: split audio into FRAME_MS windows, take per-frame RMS,
# treat top SPEECH_PCTL of frames as speech and bottom NOISE_PCTL as noise floor.
# Heuristic — fine for distribution-level diagnosis, not per-file accuracy.
FRAME_MS = 25
SPEECH_PCTL = 75
NOISE_PCTL = 25

# Initial tier thresholds (dB SNR). Revise after seeing the actual distribution.
SNR_CLEAN_THR = 25.0
SNR_NOISY_THR = 15.0

NUM_WORKERS = 16


def resolve_wav(rec: dict[str, Any]) -> Path:
    if rec["source"] == "seoul":
        return SEOUL_PREFIX / rec["wav"]
    return DATA_ROOT / rec["wav"]


def _rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(x.astype(np.float64) ** 2) + 1e-12))


def _db(amp: float) -> float:
    return 20.0 * np.log10(max(amp, 1e-9))


def estimate_snr_db(audio: np.ndarray, sr: int) -> float:
    """Percentile-based SNR estimate.

    Splits the waveform into ~25ms frames, sorts frame RMS, and takes the
    top quartile as 'speech' and bottom quartile as 'noise floor'. Returns
    NaN if the utterance is too short to host both regions reliably.
    """
    frame_len = int(sr * FRAME_MS / 1000)
    n_frames = len(audio) // frame_len
    if n_frames < 8:  # need enough frames for stable percentile
        return float("nan")
    frames = audio[: n_frames * frame_len].reshape(n_frames, frame_len)
    frame_rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1) + 1e-12)
    speech_thr = np.percentile(frame_rms, SPEECH_PCTL)
    noise_thr = np.percentile(frame_rms, NOISE_PCTL)
    speech_rms = frame_rms[frame_rms >= speech_thr].mean()
    noise_rms = frame_rms[frame_rms <= noise_thr].mean()
    return float(20.0 * np.log10(speech_rms / max(noise_rms, 1e-9)))


def assign_tier(snr_db: float) -> str:
    if not np.isfinite(snr_db):
        return "unknown"
    if snr_db >= SNR_CLEAN_THR:
        return "clean"
    if snr_db < SNR_NOISY_THR:
        return "noisy"
    return "mid"


def process_one(rec: dict[str, Any]) -> dict[str, Any] | None:
    try:
        wav_path = resolve_wav(rec)
        # Diagnosis measures *raw* audio quality — never normalize here.
        audio, sr = load_wav(wav_path)
        snr = estimate_snr_db(audio, sr)
        return {
            "id": rec["id"],
            "source": rec["source"],
            "speaker": rec.get("speaker", "unknown"),
            "duration": float(len(audio) / sr),
            "rms_db": _db(_rms(audio)),
            "snr_db": snr,
            "tier": assign_tier(snr),
        }
    except Exception as e:  # noqa: BLE001 — diagnostic, want to keep going
        return {"id": rec.get("id", "?"), "error": repr(e)}


def _percentile_row(label: str, vals: np.ndarray) -> str:
    pcts = [5, 25, 50, 75, 95]
    cells = [f"{np.percentile(vals, p):.1f}" for p in pcts]
    return f"| {label} | {cells[0]} | {cells[1]} | {cells[2]} | {cells[3]} | {cells[4]} | {vals.mean():.1f} | {vals.std():.1f} |"


def render_summary(stats: list[dict[str, Any]]) -> str:
    valid = [s for s in stats if "error" not in s]
    errors = [s for s in stats if "error" in s]

    rms = np.array([s["rms_db"] for s in valid])
    snr_finite = np.array([s["snr_db"] for s in valid if np.isfinite(s["snr_db"])])
    durs = np.array([s["duration"] for s in valid])

    lines: list[str] = []
    lines.append(f"# Val audio diagnosis ({len(valid)} valid / {len(stats)} total, "
                 f"{len(errors)} errors)\n")

    lines.append("## Distributions\n")
    lines.append("| metric | p5 | p25 | p50 | p75 | p95 | mean | std |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    lines.append(_percentile_row("duration (s)", durs))
    lines.append(_percentile_row("RMS (dBFS)", rms))
    lines.append(_percentile_row("SNR (dB)", snr_finite))
    lines.append("")

    lines.append(f"## Tier cuts (clean ≥ {SNR_CLEAN_THR} dB, noisy < {SNR_NOISY_THR} dB)\n")
    counts = Counter(s["tier"] for s in valid)
    lines.append("| tier | count | pct |")
    lines.append("|---|---:|---:|")
    total = len(valid)
    for tier in ("clean", "mid", "noisy", "unknown"):
        c = counts.get(tier, 0)
        lines.append(f"| {tier} | {c} | {c / total * 100:.1f}% |")
    lines.append("")

    lines.append("## Per-source distributions\n")
    lines.append("| source | count | rms p50 | rms IQR | snr p50 | snr IQR |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for src in sorted({s["source"] for s in valid}):
        sub = [s for s in valid if s["source"] == src]
        sub_rms = np.array([s["rms_db"] for s in sub])
        sub_snr = np.array([s["snr_db"] for s in sub if np.isfinite(s["snr_db"])])
        lines.append(
            f"| {src} | {len(sub)} | "
            f"{np.percentile(sub_rms, 50):.1f} | "
            f"{np.percentile(sub_rms, 75) - np.percentile(sub_rms, 25):.1f} | "
            f"{np.percentile(sub_snr, 50):.1f} | "
            f"{np.percentile(sub_snr, 75) - np.percentile(sub_snr, 25):.1f} |"
        )
    lines.append("")

    lines.append("## Per-source tier breakdown\n")
    lines.append("| source | clean | mid | noisy | unknown |")
    lines.append("|---|---:|---:|---:|---:|")
    for src in sorted({s["source"] for s in valid}):
        sub = [s for s in valid if s["source"] == src]
        c = Counter(s["tier"] for s in sub)
        lines.append(f"| {src} | {c.get('clean', 0)} | {c.get('mid', 0)} | "
                     f"{c.get('noisy', 0)} | {c.get('unknown', 0)} |")
    lines.append("")

    if errors:
        lines.append(f"## Errors ({len(errors)})\n")
        for e in errors[:10]:
            lines.append(f"- {e['id']}: {e['error']}")
        if len(errors) > 10:
            lines.append(f"- ... ({len(errors) - 10} more)")
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    val_path = ARTIFACTS / "manifest_val.jsonl"
    print(f"loading {val_path}")
    records: list[dict[str, Any]] = []
    with val_path.open() as f:
        for line in f:
            records.append(json.loads(line))
    print(f"  {len(records)} val records")

    print(f"processing audio in parallel ({NUM_WORKERS} workers)...")
    with mp.Pool(NUM_WORKERS) as pool:
        stats = []
        for i, s in enumerate(pool.imap_unordered(process_one, records, chunksize=32)):
            if s is not None:
                stats.append(s)
            if (i + 1) % 1000 == 0:
                print(f"  {i + 1}/{len(records)}")

    out_jsonl = OUT_DIR / "val_stats.jsonl"
    with out_jsonl.open("w") as f:
        for s in stats:
            f.write(json.dumps(s) + "\n")
    print(f"wrote {out_jsonl} ({len(stats)} rows)")

    summary = render_summary(stats)
    out_md = OUT_DIR / "val_summary.md"
    out_md.write_text(summary)
    print(f"wrote {out_md}")

    print("\n=== summary ===\n")
    print(summary)


if __name__ == "__main__":
    main()

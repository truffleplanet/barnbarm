"""Pipeline latency benchmark — track N (analysis speedup).

Measures the wall-clock cost of each phase of the speech-worker pipeline
so we can pin down which one to optimize. Targets:

* G2P cold start (g2pk2 + mecab init) vs warm calls.
* ASR forward pass cold vs warm on CPU and CUDA (when available).
* Scoring + feedback (sub-ms per utterance — kept as a regression
  baseline only).
* End-to-end ``process_speech_request`` (when a real recognizer
  checkpoint is mounted via ``MODEL_CHECKPOINT_DIR``).

The bench is dependency-light: it skips any phase whose model isn't
available locally and reports what it actually measured. CI doesn't run
this — the script is for hand-runs during a perf sweep. Output is a
small JSON blob to stdout suitable for piping into a doc table.

Usage::

    # Default: G2P + scoring + (if checkpoint env vars set) ASR + e2e.
    uv run python scripts/bench_pipeline.py

    # Force CPU even when CUDA is available (worst-case latency check):
    uv run python scripts/bench_pipeline.py --device cpu

    # Limit utterances measured per phase:
    uv run python scripts/bench_pipeline.py --reps 30

The script intentionally re-imports between cold-vs-warm phases by
clearing module caches when measuring cold paths; this approximates the
worker boot sequence without spawning a subprocess.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from dataclasses import asdict, dataclass


@dataclass
class PhaseStat:
    """Summary statistic for one bench phase.

    ``cold_ms`` is a single sample of the first call after any cache
    reset (None if not measured). ``warm_*`` is the distribution after
    the model has been resident in memory long enough that JIT /
    autograd / mecab dict / CTranslate2 buffers are all hot.
    """

    phase: str
    cold_ms: float | None
    warm_count: int
    warm_min_ms: float | None
    warm_median_ms: float | None
    warm_mean_ms: float | None
    warm_max_ms: float | None
    note: str = ""


def _stats(samples: list[float]) -> tuple[float, float, float, float]:
    return (
        min(samples),
        statistics.median(samples),
        statistics.fmean(samples),
        max(samples),
    )


def _bench_g2p(reps: int) -> PhaseStat:
    """Measure G2P cold + warm latency.

    Cold = first ``to_g2p_result`` call (triggers g2pk2 + mecab + table
    init). Warm = subsequent calls after the singleton is in place.
    """
    try:
        from bareun_g2p import to_g2p_result, reset_g2pk_cache
    except ImportError as e:
        return PhaseStat(
            phase="g2p",
            cold_ms=None,
            warm_count=0,
            warm_min_ms=None,
            warm_median_ms=None,
            warm_mean_ms=None,
            warm_max_ms=None,
            note=f"skipped: import error: {e!r}",
        )

    # Make sure the singleton isn't carried over from another bench.
    reset_g2pk_cache()

    texts = [
        "안녕하세요",
        "오늘 날씨가 좋습니다",
        "한국어 발음을 연습합니다",
        "학교에 가요",
        "음식이 맛있어요",
    ]

    t0 = time.perf_counter()
    to_g2p_result(texts[0])
    cold_ms = (time.perf_counter() - t0) * 1000.0

    warm: list[float] = []
    for i in range(reps):
        t0 = time.perf_counter()
        to_g2p_result(texts[i % len(texts)])
        warm.append((time.perf_counter() - t0) * 1000.0)

    lo, med, mean, hi = _stats(warm)
    return PhaseStat(
        phase="g2p",
        cold_ms=cold_ms,
        warm_count=len(warm),
        warm_min_ms=lo,
        warm_median_ms=med,
        warm_mean_ms=mean,
        warm_max_ms=hi,
    )


def _bench_g2p_cached(reps: int) -> PhaseStat:
    """Measure G2P with the input-text LRU cache applied.

    Repeated identical text should hit the cache and skip all of g2pk2
    + mecab. We only meaningfully care about *repeats* — the cache adds
    nothing on unique-text streams.
    """
    try:
        from bareun_g2p import to_g2p_result, reset_g2pk_cache
        from bareun_g2p.frontend import to_g2p_result_cached
    except ImportError as e:
        return PhaseStat(
            phase="g2p_cached",
            cold_ms=None,
            warm_count=0,
            warm_min_ms=None,
            warm_median_ms=None,
            warm_mean_ms=None,
            warm_max_ms=None,
            note=f"skipped: import error: {e!r}",
        )

    reset_g2pk_cache()
    text = "안녕하세요 오늘은 한국어 발음을 연습합니다"

    # Prime the singleton with a different sentence so cold-start cost
    # isn't counted toward the cache hit timing.
    to_g2p_result("오늘 날씨가 좋습니다")

    # First call populates the cache.
    t0 = time.perf_counter()
    to_g2p_result_cached(text)
    cold_ms = (time.perf_counter() - t0) * 1000.0

    warm: list[float] = []
    for _ in range(reps):
        t0 = time.perf_counter()
        to_g2p_result_cached(text)
        warm.append((time.perf_counter() - t0) * 1000.0)

    lo, med, mean, hi = _stats(warm)
    return PhaseStat(
        phase="g2p_cached_hit",
        cold_ms=cold_ms,
        warm_count=len(warm),
        warm_min_ms=lo,
        warm_median_ms=med,
        warm_mean_ms=mean,
        warm_max_ms=hi,
        note="repeated identical text — same cache key",
    )


def _bench_asr(device: str, reps: int) -> PhaseStat:
    """Measure ASR forward pass on a synthetic 5 s utterance.

    Uses ``kresnik/wav2vec2-large-xlsr-korean`` for the architecture
    only — the weights aren't trained on K-SAMPA, but the forward-pass
    cost is identical to our fine-tuned head. Falls back to a "skipped"
    stat when transformers / torch isn't available.
    """
    try:
        import numpy as np
        import torch
        from transformers import (
            Wav2Vec2FeatureExtractor,
            Wav2Vec2ForCTC,
        )
    except ImportError as e:
        return PhaseStat(
            phase=f"asr.{device}",
            cold_ms=None,
            warm_count=0,
            warm_min_ms=None,
            warm_median_ms=None,
            warm_mean_ms=None,
            warm_max_ms=None,
            note=f"skipped: import error: {e!r}",
        )

    if device.startswith("cuda") and not torch.cuda.is_available():
        return PhaseStat(
            phase=f"asr.{device}",
            cold_ms=None,
            warm_count=0,
            warm_min_ms=None,
            warm_median_ms=None,
            warm_mean_ms=None,
            warm_max_ms=None,
            note="skipped: CUDA unavailable",
        )

    model_id = "kresnik/wav2vec2-large-xlsr-korean"
    fe = Wav2Vec2FeatureExtractor.from_pretrained(model_id)
    model = Wav2Vec2ForCTC.from_pretrained(model_id).eval().to(device)

    audio = np.zeros(16_000 * 5, dtype=np.float32)
    inputs = fe(audio, sampling_rate=16_000, return_tensors="pt", padding=True)
    input_values = inputs.input_values.to(device)

    # Cold forward pass — first call after model.to(device).
    t0 = time.perf_counter()
    with torch.no_grad():
        _ = model(input_values).logits
    if device.startswith("cuda"):
        torch.cuda.synchronize(device)
    cold_ms = (time.perf_counter() - t0) * 1000.0

    warm: list[float] = []
    for _ in range(reps):
        t0 = time.perf_counter()
        with torch.no_grad():
            _ = model(input_values).logits
        if device.startswith("cuda"):
            torch.cuda.synchronize(device)
        warm.append((time.perf_counter() - t0) * 1000.0)

    lo, med, mean, hi = _stats(warm)
    return PhaseStat(
        phase=f"asr.{device}",
        cold_ms=cold_ms,
        warm_count=len(warm),
        warm_min_ms=lo,
        warm_median_ms=med,
        warm_mean_ms=mean,
        warm_max_ms=hi,
        note="synthetic 5 s zeros; backbone forward-pass only",
    )


def _bench_scoring(reps: int) -> PhaseStat:
    """Measure ``diagnose_utterance`` + ``build_feedback`` together.

    These are pure CPU / numpy and should stay sub-ms; we include them
    so regressions in the scoring path show up against a baseline.
    """
    try:
        import numpy as np
        from bareun_common.schemas import PhonemeTimestamp
        from bareun_feedback import build_feedback
        from bareun_g2p import to_g2p_result
        from bareun_scoring import diagnose_utterance
    except ImportError as e:
        return PhaseStat(
            phase="scoring_plus_feedback",
            cold_ms=None,
            warm_count=0,
            warm_min_ms=None,
            warm_median_ms=None,
            warm_mean_ms=None,
            warm_max_ms=None,
            note=f"skipped: import error: {e!r}",
        )

    g2p_out = to_g2p_result("안녕하세요")
    canonical = ["k0", "aa", "nn", "ii", "ee", "yo", "hh", "aa", "ss", "ee", "yo"]
    realized = ["k0", "aa", "nn", "ii", "ee", "yo", "hh", "aa", "xx", "ee", "yo"]
    timestamps = [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(realized)
    ]
    posteriors = [0.8] * len(realized)
    logits = np.random.randn(250, 40).astype(np.float32)
    emission_frames = [i * 15 for i in range(len(realized))]
    vocab = {p: i for i, p in enumerate({*canonical, *realized, "<pad>", "<unk>", "|"})}

    # warm
    for _ in range(3):
        diag = diagnose_utterance(
            canonical_phonemes=canonical,
            realized_phonemes=realized,
            realized_timestamps=timestamps,
            canonical_pronunciation=g2p_out.pronunciation,
            rule_traces=g2p_out.rule_traces,
            realized_posteriors=posteriors,
            logits=logits,
            emission_frames=emission_frames,
            vocab=vocab,
        )
        build_feedback(
            errors=diag.errors, input_text="안녕하세요", surface_policy="all"
        )

    warm: list[float] = []
    for _ in range(reps):
        t0 = time.perf_counter()
        diag = diagnose_utterance(
            canonical_phonemes=canonical,
            realized_phonemes=realized,
            realized_timestamps=timestamps,
            canonical_pronunciation=g2p_out.pronunciation,
            rule_traces=g2p_out.rule_traces,
            realized_posteriors=posteriors,
            logits=logits,
            emission_frames=emission_frames,
            vocab=vocab,
        )
        build_feedback(
            errors=diag.errors, input_text="안녕하세요", surface_policy="all"
        )
        warm.append((time.perf_counter() - t0) * 1000.0)

    lo, med, mean, hi = _stats(warm)
    return PhaseStat(
        phase="scoring_plus_feedback",
        cold_ms=None,
        warm_count=len(warm),
        warm_min_ms=lo,
        warm_median_ms=med,
        warm_mean_ms=mean,
        warm_max_ms=hi,
    )


def _render_markdown(stats: list[PhaseStat]) -> str:
    """Render a small markdown table from a list of PhaseStat objects."""
    header = (
        "| phase | cold_ms | warm_min | warm_med | warm_mean | warm_max | n | note |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"
    )

    def _fmt(x: float | None) -> str:
        if x is None:
            return "—"
        return f"{x:.1f}"

    lines = [header]
    for s in stats:
        lines.append(
            "| "
            + " | ".join(
                [
                    s.phase,
                    _fmt(s.cold_ms),
                    _fmt(s.warm_min_ms),
                    _fmt(s.warm_median_ms),
                    _fmt(s.warm_mean_ms),
                    _fmt(s.warm_max_ms),
                    str(s.warm_count),
                    s.note,
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reps", type=int, default=20, help="warm-call repetition count per phase."
    )
    parser.add_argument(
        "--device",
        default="auto",
        help="ASR device to bench. 'auto' picks cuda when available, else cpu. "
        "Use 'cpu' or 'cuda:N' explicitly to override.",
    )
    parser.add_argument(
        "--skip-asr",
        action="store_true",
        help="Don't run the ASR forward-pass bench. Use this when the host "
        "doesn't have transformers installed or the model can't be downloaded.",
    )
    parser.add_argument(
        "--json", action="store_true", help="Also dump the raw JSON below the table."
    )
    args = parser.parse_args(argv)

    stats: list[PhaseStat] = []
    stats.append(_bench_g2p(args.reps))
    stats.append(_bench_g2p_cached(args.reps))
    stats.append(_bench_scoring(args.reps))

    if not args.skip_asr:
        if args.device == "auto":
            try:
                import torch

                device = "cuda:1" if torch.cuda.is_available() else "cpu"
            except ImportError:
                device = "cpu"
        else:
            device = args.device
        stats.append(_bench_asr(device, min(args.reps, 5)))
        # Also measure the CPU path so we can compare cold-start budgets.
        if device != "cpu":
            stats.append(_bench_asr("cpu", min(args.reps, 5)))

    print(_render_markdown(stats))
    if args.json:
        print()
        print(json.dumps([asdict(s) for s in stats], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

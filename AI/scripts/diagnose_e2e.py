"""End-to-end pronunciation diagnosis: G2P → ASR → Scoring → Feedback.

Drives one or many (text, wav) pairs through the full pipeline and dumps
the final FeedbackResult — same shape BE/FE will see in production.

Usage
-----
    # Single utterance
    cd AI && VIRTUAL_ENV= uv run python scripts/diagnose_e2e.py \\
        --checkpoint outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075 \\
        --text "국물" \\
        --wav data/dataset_build/artifacts/seoul_processed/wav/s01m16f1/s01m16f1_0004.wav

    # Audit native false-positive rate on a manifest sample
    cd AI && VIRTUAL_ENV= uv run python scripts/diagnose_e2e.py \\
        --checkpoint outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075 \\
        --manifest data/dataset_build/artifacts/combined/manifest_val.jsonl \\
        --sample 50 --l1 VI --audit

The default checkpoint path points at the most-recent stage-1 model;
override with --checkpoint when newer checkpoints land.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path

# ---- project imports (lazy after Hydra-free working dir setup) -------------

REPO_AI = Path(__file__).resolve().parents[1]
DATA_ROOT = REPO_AI / "data"
SEOUL_WAV_ROOT = DATA_ROOT / "dataset_build" / "artifacts" / "seoul_processed"


@dataclass
class E2ECase:
    text: str
    wav: Path
    expected_phonemes: str | None = None
    source: str | None = None


def resolve_wav(record: dict) -> Path:
    """Resolve manifest 'wav' field to an absolute path.

    See CLAUDE.md "ASR Dataset" gotcha: source determines the prefix.
    """
    wav_rel = record["wav"]
    src = record.get("source", "")
    if src == "seoul":
        return SEOUL_WAV_ROOT / wav_rel
    if src == "zeroth_korean":
        return DATA_ROOT / wav_rel
    return Path(wav_rel)


def load_recognizer(checkpoint_dir: Path, vocab_path: Path):
    """Load the phoneme recognizer + return (recognizer, vocab)."""
    from bareun_asr import PhonemeRecognizer

    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=checkpoint_dir,
        vocab_path=vocab_path,
        device="cpu",
    )
    return rec, rec.vocab


def diagnose_one(rec, vocab, text: str, wav: Path, l1: str | None) -> dict:
    """Run a single utterance end-to-end and return a serializable dict."""
    from bareun_common.taxonomy import L1
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_g2p import hangul_to_ksampa, to_g2p_result
    from bareun_scoring import diagnose_utterance

    g2p_out = to_g2p_result(text)
    canonical_phonemes = hangul_to_ksampa(g2p_out.pronunciation)

    asr_out = rec.transcribe_full_path(wav) if hasattr(rec, "transcribe_full_path") else None
    if asr_out is None:
        # transcribe_full takes a numpy waveform; build that path explicitly.
        from bareun_common.audio import load_wav

        audio, sr = load_wav(wav, target_sr=rec.sample_rate)
        asr_out = rec.transcribe_full(audio, sample_rate=sr)

    diag = diagnose_utterance(
        canonical_phonemes=canonical_phonemes,
        realized_phonemes=asr_out.result.phoneme_tokens,
        realized_timestamps=asr_out.result.timestamps,
        canonical_pronunciation=g2p_out.pronunciation,
        rule_traces=g2p_out.rule_traces,
        realized_posteriors=asr_out.result.phoneme_posteriors,
        logits=asr_out.logits,
        emission_frames=asr_out.emission_frames,
        vocab=vocab,
    )

    enriched = (
        attach_l1_signatures(diag.errors, L1(l1)) if l1 else diag.errors
    )
    feedback = build_feedback(errors=enriched, input_text=text)

    return {
        "text": text,
        "wav": str(wav),
        "g2p_pronunciation": g2p_out.pronunciation,
        "canonical_phonemes": canonical_phonemes,
        "realized_phonemes": asr_out.result.phoneme_tokens,
        "skipped_reason": diag.skipped_reason,
        "n_errors": len(diag.errors),
        "errors": [
            {
                "form": e.tags.error_form.value if e.tags.error_form else None,
                "domain": e.tags.error_domain.value if e.tags.error_domain else None,
                "process": (
                    e.tags.phonological_process.value
                    if e.tags.phonological_process
                    else None
                ),
                "l1_sig": (
                    e.tags.l1_signature.value if e.tags.l1_signature else None
                ),
                "canon": e.op.canon,
                "realized": e.op.realized,
                "asr_post": e.asr_posterior,
                "canon_post": e.canonical_posterior,
                "syllable_idx": e.canonical_syllable_index,
            }
            for e in enriched
        ],
        "feedback": {
            "messages": [
                {"text": m.text, "severity": m.severity} for m in feedback.messages
            ],
            "highlights": [
                {"start": h.char_start, "end": h.char_end, "kind": h.kind}
                for h in feedback.highlights
            ],
            "drills": [
                {
                    "canonical": d.canonical,
                    "realized": d.realized,
                    "examples": d.example_words,
                }
                for d in feedback.drills
            ],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument(
        "--vocab",
        type=Path,
        default=DATA_ROOT / "dataset_build" / "artifacts" / "combined" / "vocab.json",
    )
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--text", type=str, help="single utterance text")
    src.add_argument("--manifest", type=Path, help="manifest jsonl to sample from")
    parser.add_argument("--wav", type=Path, help="paired with --text")
    parser.add_argument("--sample", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--source",
        choices=["seoul", "zeroth_korean", "all"],
        default="all",
        help="manifest source filter",
    )
    parser.add_argument("--l1", choices=["ZH", "JA", "VI"], default=None)
    parser.add_argument(
        "--audit",
        action="store_true",
        help="Print summary stats for false-positive monitoring on native data.",
    )
    args = parser.parse_args()

    rec, vocab = load_recognizer(args.checkpoint, args.vocab)

    cases: list[E2ECase] = []
    if args.text:
        if not args.wav:
            print("--text requires --wav", file=sys.stderr)
            return 2
        cases.append(E2ECase(text=args.text, wav=args.wav))
    else:
        rng = random.Random(args.seed)
        records = []
        with args.manifest.open() as f:
            for line in f:
                r = json.loads(line)
                if args.source != "all" and r.get("source") != args.source:
                    continue
                records.append(r)
        rng.shuffle(records)
        for r in records[: args.sample]:
            cases.append(
                E2ECase(
                    text=r["ortho"],
                    wav=resolve_wav(r),
                    expected_phonemes=r.get("phonemes"),
                    source=r.get("source"),
                )
            )

    results = []
    for i, case in enumerate(cases, 1):
        if not case.wav.exists():
            print(f"[{i}] missing wav: {case.wav}", file=sys.stderr)
            continue
        try:
            result = diagnose_one(rec, vocab, case.text, case.wav, args.l1)
        except Exception as e:
            print(f"[{i}] {case.text!r} → error: {e}", file=sys.stderr)
            continue
        result["expected_phonemes"] = case.expected_phonemes
        result["source"] = case.source
        results.append(result)
        if not args.audit:
            _print_case(i, result)

    if args.audit:
        _print_audit(results)

    return 0


def _print_case(i: int, r: dict) -> None:
    print(f"\n=== [{i}] {r['text']!r} ===")
    print(f"  G2P:       {r['g2p_pronunciation']!r}")
    print(f"  canonical: {' '.join(r['canonical_phonemes'])}")
    print(f"  realized:  {' '.join(r['realized_phonemes'])}")
    if r["skipped_reason"]:
        print(f"  ⚠ skipped: {r['skipped_reason']}")
        return
    if r["n_errors"] == 0:
        print("  ✓ no errors")
        return
    for e in r["errors"]:
        post_a = f"{e['asr_post']:.2f}" if e["asr_post"] is not None else "n/a"
        post_c = f"{e['canon_post']:.2f}" if e["canon_post"] is not None else "n/a"
        print(
            f"  • {e['form']:>13s} canon={e['canon']!r:>5s} → real={e['realized']!r:>5s} "
            f"asr={post_a} canon={post_c} | {e['domain']} | {e['process']} | {e['l1_sig']}"
        )
    for m in r["feedback"]["messages"]:
        print(f"    [{m['severity']}] {m['text']}")
    for d in r["feedback"]["drills"]:
        print(f"    drill: {d['canonical']} ↔ {d['realized']} → {d['examples']}")


def _print_audit(results: list[dict]) -> None:
    """Native false-positive audit: every diagnosis here is by definition
    a false positive (native speakers don't make L2 errors). The rates
    below should be near-zero; any spike means a guard needs tuning.
    """
    n = len(results)
    if n == 0:
        print("no results")
        return
    n_skipped = sum(1 for r in results if r["skipped_reason"])
    n_with_errors = sum(1 for r in results if r["n_errors"] > 0)
    n_total_errors = sum(r["n_errors"] for r in results)
    n_with_l1 = sum(
        1 for r in results if any(e["l1_sig"] for e in r["errors"])
    )
    print(f"\n=== Native FP audit on {n} samples ===")
    print(f"  skipped:                   {n_skipped:>3d}/{n} ({n_skipped/n*100:5.1f}%)")
    print(f"  utterances with ≥1 error:  {n_with_errors:>3d}/{n} ({n_with_errors/n*100:5.1f}%)")
    print(f"  total errors emitted:      {n_total_errors:>3d}")
    print(
        f"  utterances with L1 sig:    {n_with_l1:>3d}/{n} ({n_with_l1/n*100:5.1f}%)"
    )
    print(
        f"  errors per utterance avg:  {n_total_errors/max(1,n-n_skipped):.2f}"
    )

    # Worst offenders for inspection.
    offenders = sorted(
        [r for r in results if r["n_errors"] > 0],
        key=lambda r: -r["n_errors"],
    )[:5]
    if offenders:
        print("\n  Top 5 noisy utterances (likely guard-tuning targets):")
        for r in offenders:
            print(
                f"    [{r['n_errors']} errs] {r['text']!r}\n"
                f"        canonical={r['canonical_phonemes']}\n"
                f"        realized ={r['realized_phonemes']}"
            )


if __name__ == "__main__":
    sys.exit(main())

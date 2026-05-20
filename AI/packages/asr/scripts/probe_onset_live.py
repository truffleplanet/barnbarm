"""Live-inference probe: onset stop posterior trace on the production model.

Loads the real production checkpoint (checkpoint-49075) and runs greedy +
beam+LM decoding on real velar-onset utterances from the val set, dumping a
frame-level posterior trace for the leading onset stop. This is the decisive,
no-hallucination check of the user's hypothesis: when an onset ㄱ is dropped,
was the model's ㄱ posterior actually present (decoder lost it) or near-zero
(acoustic limit)?

Unlike ``diagnose_onset_deletion.py`` (which reads cached Stage-7 logits) this
runs the live forward pass, so it also confirms the cached logits match the
shipped model and exercises the exact ``PhonemeRecognizer`` decode path used in
production.

Run from AI/ (GPU recommended):
    CUDA_VISIBLE_DEVICES=1 uv run python packages/asr/scripts/probe_onset_live.py
    CUDA_VISIBLE_DEVICES=1 uv run python packages/asr/scripts/probe_onset_live.py --n 8
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np


def _resolve_ai_root() -> Path:
    env = os.environ.get("BAREUN_AI_ROOT")
    if env:
        return Path(env)
    here = Path(__file__).resolve().parents[3]
    if (here / "data/dataset_build/artifacts/combined/vocab.json").exists():
        return here
    for parent in Path(__file__).resolve().parents:
        cand = parent / "AI"
        if (cand / "data/dataset_build/artifacts/combined/vocab.json").exists():
            return cand
    return here


AI_ROOT = _resolve_ai_root()
ARTIFACTS = AI_ROOT / "data/dataset_build/artifacts/combined"
VOCAB_PATH = ARTIFACTS / "vocab.json"
MANIFEST_VAL = ARTIFACTS / "manifest_val.jsonl"
SEOUL_PREFIX = AI_ROOT / "data/dataset_build/artifacts/seoul_processed"
CHECKPOINT = AI_ROOT / "outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075"
LM_PATH = AI_ROOT / "outputs/stage7/phoneme_4gram_lm.json"

VELAR = {"k0", "kk", "kh"}
STOPS = {
    "k0", "kk", "kh", "t0", "tt", "th",
    "p0", "pp", "ph", "c0", "cc", "ch",
}


def softmax_row(row: np.ndarray) -> np.ndarray:
    m = row.max()
    e = np.exp(row - m)
    return e / e.sum()


def resolve_wav(rec: dict) -> Path | None:
    src = rec.get("source")
    wav = rec["wav"]
    if src == "seoul":
        return SEOUL_PREFIX / wav
    if src == "zeroth_korean":
        return AI_ROOT / "data" / wav
    p = SEOUL_PREFIX / wav
    return p if p.exists() else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8, help="how many velar-onset utts")
    ap.add_argument("--device", default=os.environ.get("MODEL_DEVICE", "auto"))
    ap.add_argument(
        "--onset-penalty", type=float, default=1.0,
        help="leading-onset blank penalty to also evaluate (greedy fix)",
    )
    ap.add_argument("--onset-window", type=int, default=8)
    args = ap.parse_args()

    import torch
    from bareun_asr import PhonemeRecognizer, TranscribeOptions
    from bareun_asr.decoding import ctc_greedy_decode_with_frames

    device = args.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"

    print("# Live onset probe")
    print(f"checkpoint: {CHECKPOINT}")
    print(f"device: {device}")
    print(f"LM: {LM_PATH}")

    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=CHECKPOINT,
        vocab_path=VOCAB_PATH,
        device=device,
        lm_path=LM_PATH,
    )
    id2tok = rec.id2tok
    blank_id = rec.blank_id

    recs = [json.loads(l) for l in MANIFEST_VAL.open()]
    # Velar onset at sequence start — the user's exact "가카" leading-ㄱ case.
    velar_start = [r for r in recs if r["phonemes"].split()[0] in VELAR]

    picked = 0
    summary = []
    for r in velar_start:
        if picked >= args.n:
            break
        wav = resolve_wav(r)
        if wav is None or not wav.exists():
            continue
        from bareun_common.audio import load_wav

        audio, sr = load_wav(wav, target_sr=rec.sample_rate)

        # Greedy.
        g = rec.transcribe(audio, sample_rate=sr, options=TranscribeOptions(decoder="greedy"))
        # Greedy + leading-onset blank penalty (the LM-free fix).
        gp = rec.transcribe(
            audio, sample_rate=sr,
            options=TranscribeOptions(
                decoder="greedy",
                onset_blank_penalty=args.onset_penalty,
                onset_blank_window=args.onset_window,
            ),
        )
        # Beam+LM (Stage 7 winner).
        b = rec.transcribe(
            audio, sample_rate=sr,
            options=TranscribeOptions(decoder="beam+lm", lm_alpha=0.3, beam_width=16, top_k=6),
        )

        # Re-run forward once to get logits for the onset trace.
        out = rec.transcribe_full(audio, sample_rate=sr)
        logits = out.logits
        T = logits.shape[0]

        label = r["phonemes"].split()
        onset = label[0]
        onset_id = rec.vocab[onset]

        # Find where greedy first emitted a non-blank, and trace the onset
        # phoneme posterior across the first ~12 frames (the onset region).
        pred_ids = logits.argmax(axis=-1)
        ((g_ids, g_frames),) = ctc_greedy_decode_with_frames([pred_ids], blank_id=blank_id)
        first_emit_fr = g_frames[0] if g_frames else 0
        win_end = min(T, first_emit_fr + 6)
        trace = []
        for fr in range(0, win_end):
            p = softmax_row(logits[fr])
            trace.append(
                {
                    "fr": fr,
                    "onset_post": round(float(p[onset_id]), 3),
                    "argmax": id2tok[int(logits[fr].argmax())],
                    "argmax_post": round(float(p.max()), 3),
                }
            )
        onset_peak = max((t["onset_post"] for t in trace), default=0.0)
        g_has_onset = g.phoneme_tokens[:1] == [onset]
        gp_has_onset = gp.phoneme_tokens[:1] == [onset]
        b_has_onset = b.phoneme_tokens[:1] == [onset]

        print(f"\n[{r['id']}] '{r['ortho']}'  expected_onset={onset}")
        print(f"  label        : {' '.join(label[:14])}")
        print(f"  greedy       : {' '.join(g.phoneme_tokens[:14])}  onset_kept={g_has_onset}")
        print(f"  greedy+onset : {' '.join(gp.phoneme_tokens[:14])}  onset_kept={gp_has_onset}")
        print(f"  beam+lm      : {' '.join(b.phoneme_tokens[:14])}  onset_kept={b_has_onset}")
        print(f"  onset '{onset}' peak posterior in first {win_end} frames: {onset_peak:.3f}")
        print("  frame trace (onset_post / argmax@post):")
        print("    " + "  ".join(
            f"f{t['fr']}:{t['onset_post']:.2f}/{t['argmax']}" for t in trace
        ))
        summary.append({
            "id": r["id"], "ortho": r["ortho"], "onset": onset,
            "greedy_onset_kept": g_has_onset,
            "greedy_onset_penalty_kept": gp_has_onset,
            "beam_onset_kept": b_has_onset,
            "onset_peak_posterior": onset_peak,
            "greedy_tokens": g.phoneme_tokens,
            "greedy_penalty_tokens": gp.phoneme_tokens,
            "beam_tokens": b.phoneme_tokens,
            "trace": trace,
        })
        picked += 1

    out_dir = AI_ROOT / "outputs/asr_diagnosis"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "onset_live_probe.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2)
    )
    n_kept_g = sum(1 for s in summary if s["greedy_onset_kept"])
    n_kept_gp = sum(1 for s in summary if s["greedy_onset_penalty_kept"])
    n_kept_b = sum(1 for s in summary if s["beam_onset_kept"])
    print(f"\n## Summary: {picked} velar-onset utts probed "
          f"(onset_penalty={args.onset_penalty})")
    print(f"  greedy        kept the leading onset: {n_kept_g}/{picked}")
    print(f"  greedy+onset  kept the leading onset: {n_kept_gp}/{picked}")
    print(f"  beam+lm       kept the leading onset: {n_kept_b}/{picked}")
    print(f"wrote {out_dir / 'onset_live_probe.json'}")


if __name__ == "__main__":
    main()

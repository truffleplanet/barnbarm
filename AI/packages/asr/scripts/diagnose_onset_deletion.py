"""Diagnose onset-consonant deletion in greedy CTC decoding.

Bug under investigation
-----------------------
A learner says "가카" (k0 aa kh aa) but the ASR reports "아카" (aa kh aa) —
the leading onset ㄱ (k0) is dropped. User intuition: the ㄱ acoustic
evidence should be present in the logits at least weakly, so why does the
greedy decoder never emit it?

This script answers that with the real model's logits — no hallucination.
We use the cached Stage 7 logits (``outputs/stage7/manifest_val_logits*.pkl``,
the production checkpoint-49075 over the val manifest) aligned with the
ground-truth phoneme labels, so we can:

  1. Greedy-decode each utterance and find ground-truth onset stops
     (k0/kk/kh and the other lenis/fortis/aspirated obstruents) that the
     greedy output DROPPED (CTC deletion).
  2. For each dropped onset, CTC-forced-align the *label* sequence to find
     which frames the dropped phoneme should occupy, then inspect the logit
     row at those frames: was the dropped phoneme's posterior non-trivial
     (the model "saw" it but argmax went to blank / the next vowel), or was
     it genuinely near-zero (acoustic limit)?
  3. Re-decode the same logits with beam+LM (Stage 7 winner) and check
     whether the onset is recovered.

Run from AI/:
    uv run python packages/asr/scripts/diagnose_onset_deletion.py
    uv run python packages/asr/scripts/diagnose_onset_deletion.py --limit 200 --test

Output: prints a structured report to stdout and writes a JSON summary to
``outputs/asr_diagnosis/onset_deletion.json``.
"""

from __future__ import annotations

import argparse
import json
import pickle
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from bareun_asr.beam_decoding import beam_decode
from bareun_asr.decoding import ctc_greedy_decode_with_frames
from bareun_asr.lm import PhonemeNgramLM
from bareun_scoring.alignment import align_phonemes


def _resolve_ai_root() -> Path:
    """Locate the AI root that actually carries the gitignored data/outputs.

    The script's own AI root (a git worktree) does NOT carry the gitignored
    ``data/`` and ``outputs/`` trees, so we fall back to a sibling main
    checkout when the local artifacts are missing. Override with
    ``BAREUN_AI_ROOT`` env if your layout differs.
    """
    import os

    env = os.environ.get("BAREUN_AI_ROOT")
    if env:
        return Path(env)
    here = Path(__file__).resolve().parents[3]
    if (here / "data/dataset_build/artifacts/combined/vocab.json").exists():
        return here
    # Worktree fallback: .../<repo>/.claude/worktrees/<wt>/AI → <repo>/AI
    for parent in Path(__file__).resolve().parents:
        cand = parent / "AI"
        if (cand / "data/dataset_build/artifacts/combined/vocab.json").exists():
            return cand
    return here


AI_ROOT = _resolve_ai_root()
ARTIFACTS = AI_ROOT / "data/dataset_build/artifacts/combined"
VOCAB_PATH = ARTIFACTS / "vocab.json"
MANIFEST_VAL = ARTIFACTS / "manifest_val.jsonl"
MANIFEST_TEST = ARTIFACTS / "manifest_test.jsonl"
LOGITS_VAL = AI_ROOT / "outputs/stage7/manifest_val_logits.pkl"
LOGITS_VAL_LIM = AI_ROOT / "outputs/stage7/manifest_val_logits_limit200.pkl"
LOGITS_TEST = AI_ROOT / "outputs/stage7/manifest_test_logits.pkl"
LM_PATH = AI_ROOT / "outputs/stage7/phoneme_4gram_lm.json"
OUT_DIR = AI_ROOT / "outputs/asr_diagnosis"

# Onset obstruents whose VOT/burst is short and prone to greedy under-emit.
# Velar stops are the user's reported case (ㄱ/ㅋ/ㄲ); we widen to the full
# lenis/fortis/aspirated stop+affricate set so the statistic isn't a sample
# of one phoneme.
STOP_GROUPS = {
    "velar": {"k0", "kk", "kh"},
    "alveolar": {"t0", "tt", "th"},
    "bilabial": {"p0", "pp", "ph"},
    "affricate": {"c0", "cc", "ch"},
}
ALL_STOPS = {p for grp in STOP_GROUPS.values() for p in grp}
VOWELS = {
    "aa", "ee", "ii", "oo", "uu", "vv", "xx",
    "ya", "ye", "yo", "yu", "yv", "wa", "we", "wi", "wv", "xi",
}


def load_vocab() -> tuple[dict[str, int], dict[int, str], int]:
    with VOCAB_PATH.open() as f:
        vocab: dict[str, int] = json.load(f)
    id2tok = {i: t for t, i in vocab.items()}
    return vocab, id2tok, vocab["<pad>"]


def load_manifest(path: Path) -> list[dict[str, Any]]:
    out = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def softmax_row(row: np.ndarray) -> np.ndarray:
    m = row.max()
    e = np.exp(row - m)
    return e / e.sum()


def is_onset(phon_ids: list[int], idx: int, id2tok: dict[int, str]) -> bool:
    """A stop is in onset position if it starts the utterance or follows a
    vowel (i.e. begins a new syllable). Stops following another consonant or
    a coda are not the 'leading onset' case the user reported but are still
    syllable onsets in CV; we treat utterance-initial OR post-vowel as onset
    to capture the '가카' middle-onset (kh after aa) too."""
    if idx == 0:
        return True
    prev = id2tok[phon_ids[idx - 1]]
    return prev in VOWELS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="use test manifest+logits")
    ap.add_argument("--limit", type=int, default=0, help="cap utterances (0=all)")
    ap.add_argument("--lm-alpha", type=float, default=0.3)
    ap.add_argument("--beam-width", type=int, default=16)
    ap.add_argument("--top-k", type=int, default=6)
    args = ap.parse_args()

    vocab, id2tok, blank_id = load_vocab()

    if args.test:
        manifest = load_manifest(MANIFEST_TEST)
        logits_path = LOGITS_TEST
    else:
        manifest = load_manifest(MANIFEST_VAL)
        logits_path = LOGITS_VAL if LOGITS_VAL.exists() else LOGITS_VAL_LIM

    print("# Onset deletion diagnosis")
    print(f"logits: {logits_path}")
    print(f"manifest: {'test' if args.test else 'val'} ({len(manifest)} records)")

    with logits_path.open("rb") as f:
        cached = pickle.load(f)
    logits_list = cached["logits"]
    labels_list = cached["labels"]
    n = len(logits_list)
    print(f"cached logits: {n}")

    lm = PhonemeNgramLM.load(LM_PATH)
    print(f"LM loaded: order={lm.order}, {LM_PATH}")

    if args.limit:
        n = min(n, args.limit)

    # Per-stop-group deletion counters.
    total_onset_stops = Counter()  # group -> count of onset stops in labels
    greedy_deleted = Counter()     # group -> onset stops missing from greedy
    beam_deleted = Counter()       # group -> onset stops missing from beam+lm
    beam_recovered = Counter()     # group -> deleted-by-greedy but recovered by beam

    # For each greedy-deleted onset stop, record the posterior the model
    # assigned to that phoneme at its forced-aligned frames + what won argmax.
    deletion_traces: list[dict[str, Any]] = []

    # Aggregate: how often was the dropped phoneme's posterior actually
    # non-trivial somewhere in its span (model "saw" it) vs near-zero?
    saw_but_dropped = 0     # peak posterior of dropped phon >= 0.10 in its span
    truly_absent = 0        # peak posterior < 0.10 (acoustic limit)
    blank_stole = 0         # the argmax at the phon's peak frame was blank
    vowel_stole = 0         # the argmax at the phon's peak frame was a vowel
    rank1_collapsed = 0     # phon WAS argmax at its peak frame yet got dropped
    peaks_all: list[float] = []  # peak posterior of every dropped onset

    # Posterior peak threshold above which we say the model "saw" the phoneme.
    SAW_THRESHOLD = 0.10

    for i in range(n):
        logits = np.asarray(logits_list[i], dtype=np.float32)
        label_ids = [int(x) for x in labels_list[i]]
        if logits.ndim != 2 or len(label_ids) < 2:
            continue
        T = int(logits.shape[0])
        label_toks = [id2tok[pid] for pid in label_ids]

        # Greedy decode with per-emission frame indices (anchors for the trace).
        pred_ids = logits.argmax(axis=-1)
        ((g_ids, g_frames),) = ctc_greedy_decode_with_frames(
            [pred_ids], blank_id=blank_id
        )
        g_toks = [id2tok[t] for t in g_ids]
        # Beam+LM decode (Stage 7 winner config from caller).
        b_ids = beam_decode(
            logits,
            blank_id=blank_id,
            id2tok=id2tok,
            beam_width=args.beam_width,
            lm=lm,
            alpha=args.lm_alpha,
            beta=0.0,
            top_k=args.top_k,
        )
        b_toks = [id2tok[t] for t in b_ids]

        # Robust label→greedy alignment (edit distance). ``delete`` ops are
        # label phonemes the greedy decoder dropped. We map each greedy real_idx
        # to its emission frame so we can anchor the posterior trace without
        # torchaudio forced alignment.
        g_align = align_phonemes(label_toks, g_toks)
        b_align = align_phonemes(label_toks, b_toks)

        # Which label positions did greedy / beam drop? (set of canon_idx)
        g_deleted_pos = {
            op.canon_idx for op in g_align if op.op == "delete" and op.canon_idx is not None
        }
        b_deleted_pos = {
            op.canon_idx for op in b_align if op.op == "delete" and op.canon_idx is not None
        }
        # canon_idx -> greedy emission frame, for surviving (equal/substitute) ops.
        canon_to_gframe: dict[int, int] = {}
        for op in g_align:
            if op.op in ("equal", "substitute") and op.canon_idx is not None and op.real_idx is not None:
                if op.real_idx < len(g_frames):
                    canon_to_gframe[op.canon_idx] = g_frames[op.real_idx]

        for pos, pid in enumerate(label_ids):
            tok = label_toks[pos]
            if tok not in ALL_STOPS:
                continue
            if not is_onset(label_ids, pos, id2tok):
                continue
            grp = next(g for g, s in STOP_GROUPS.items() if tok in s)
            total_onset_stops[grp] += 1

            g_dropped = pos in g_deleted_pos
            b_dropped = pos in b_deleted_pos
            if g_dropped:
                greedy_deleted[grp] += 1
            if b_dropped:
                beam_deleted[grp] += 1
            if g_dropped and not b_dropped:
                beam_recovered[grp] += 1

            # Trace only the greedy-dropped onsets.
            if not g_dropped:
                continue

            # Anchor the search window for the dropped onset's frame region.
            # Left anchor = greedy frame of the nearest surviving label phoneme
            # before `pos`; right anchor = nearest surviving one after `pos`.
            left_fr = 0
            for j in range(pos - 1, -1, -1):
                if j in canon_to_gframe:
                    left_fr = canon_to_gframe[j]
                    break
            right_fr = T
            for j in range(pos + 1, len(label_ids)):
                if j in canon_to_gframe:
                    right_fr = canon_to_gframe[j]
                    break
            s0 = max(0, int(left_fr))
            s1 = min(T, max(s0 + 1, int(right_fr) + 1))

            # Posterior of the dropped phoneme across the window + what won.
            phon_posts: list[float] = []
            argmax_toks: list[str] = []
            for fr in range(s0, s1):
                p = softmax_row(logits[fr])
                phon_posts.append(float(p[pid]))
                argmax_toks.append(id2tok[int(logits[fr].argmax())])
            if not phon_posts:
                continue
            peak = max(phon_posts)
            peak_fr_local = int(np.argmax(phon_posts))
            won_at_peak = argmax_toks[peak_fr_local]

            if peak >= SAW_THRESHOLD:
                saw_but_dropped += 1
            else:
                truly_absent += 1
            if won_at_peak == "<pad>":
                blank_stole += 1
            elif won_at_peak in VOWELS:
                vowel_stole += 1
            peaks_all.append(peak)

            # Rank of the dropped phoneme in the softmax at its own peak frame
            # (1 = it WAS the argmax but got CTC-collapsed; 2 = runner-up; ...).
            peak_fr_global = s0 + peak_fr_local
            order = np.argsort(-logits[peak_fr_global])
            rank = int(np.where(order == pid)[0][0]) + 1
            if rank == 1:
                rank1_collapsed += 1

            rec = manifest[i] if i < len(manifest) else {}
            deletion_traces.append(
                {
                    "utt_id": rec.get("id", f"idx{i}"),
                    "ortho": rec.get("ortho", ""),
                    "phon": tok,
                    "group": grp,
                    "window_frames": [s0, s1],
                    "peak_posterior": round(peak, 4),
                    "mean_posterior": round(float(np.mean(phon_posts)), 4),
                    "peak_frame_rank": rank,
                    "won_at_peak_frame": won_at_peak,
                    "argmax_in_window": argmax_toks,
                    "phon_posts_in_window": [round(x, 4) for x in phon_posts],
                    "recovered_by_beam_lm": (not b_dropped),
                }
            )

    # ---- Report ----
    print("\n## Onset-stop deletion rate (greedy vs beam+lm)")
    print(f"{'group':<10} {'onset_n':>8} {'greedy_del':>11} {'g_del%':>8} "
          f"{'beam_del':>9} {'b_del%':>8} {'recovered':>10}")
    for grp in STOP_GROUPS:
        tot = total_onset_stops[grp]
        gd = greedy_deleted[grp]
        bd = beam_deleted[grp]
        rec = beam_recovered[grp]
        gpct = (gd / tot * 100) if tot else 0.0
        bpct = (bd / tot * 100) if tot else 0.0
        print(f"{grp:<10} {tot:>8} {gd:>11} {gpct:>7.2f}% "
              f"{bd:>9} {bpct:>7.2f}% {rec:>10}")
    tot_all = sum(total_onset_stops.values())
    gd_all = sum(greedy_deleted.values())
    bd_all = sum(beam_deleted.values())
    rec_all = sum(beam_recovered.values())
    print(f"{'ALL':<10} {tot_all:>8} {gd_all:>11} "
          f"{(gd_all/tot_all*100 if tot_all else 0):>7.2f}% "
          f"{bd_all:>9} {(bd_all/tot_all*100 if tot_all else 0):>7.2f}% {rec_all:>10}")

    analyzed = saw_but_dropped + truly_absent
    print("\n## Why did greedy drop the onset stop? (user hypothesis test)")
    print(f"dropped onset stops analyzed: {analyzed}")
    if analyzed:
        print(f"  model SAW it (peak posterior >= 0.10 in window): "
              f"{saw_but_dropped} ({saw_but_dropped/analyzed*100:.1f}%)")
        print(f"  truly absent  (peak posterior <  0.10 in window): "
              f"{truly_absent} ({truly_absent/analyzed*100:.1f}%)")
        print(f"  phon WAS argmax at its peak frame, still dropped "
              f"(pure CTC collapse): {rank1_collapsed} "
              f"({rank1_collapsed/analyzed*100:.1f}%)")
        print(f"  at the phoneme's peak frame, argmax was BLANK:  "
              f"{blank_stole} ({blank_stole/analyzed*100:.1f}%)")
        print(f"  at the phoneme's peak frame, argmax was a VOWEL: "
              f"{vowel_stole} ({vowel_stole/analyzed*100:.1f}%)")
    if peaks_all:
        arr = np.array(peaks_all)
        print(f"  peak posterior of dropped onset — "
              f"mean={arr.mean():.3f} median={np.median(arr):.3f} "
              f"p25={np.percentile(arr,25):.3f} p75={np.percentile(arr,75):.3f} "
              f"max={arr.max():.3f}")

    print("\n## Sample deletion traces (first 15)")
    for t in deletion_traces[:15]:
        print(f"  [{t['utt_id']}] '{t['ortho']}' drop={t['phon']} "
              f"peak_post={t['peak_posterior']} rank@peak={t['peak_frame_rank']} "
              f"won={t['won_at_peak_frame']} recovered_beam={t['recovered_by_beam_lm']}")
        print(f"      posts={t['phon_posts_in_window']} "
              f"argmax={t['argmax_in_window']}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_json = OUT_DIR / "onset_deletion.json"
    summary = {
        "logits_path": str(logits_path),
        "n_utts": n,
        "lm_alpha": args.lm_alpha,
        "beam_width": args.beam_width,
        "top_k": args.top_k,
        "onset_stops": dict(total_onset_stops),
        "greedy_deleted": dict(greedy_deleted),
        "beam_deleted": dict(beam_deleted),
        "beam_recovered": dict(beam_recovered),
        "saw_but_dropped": saw_but_dropped,
        "truly_absent": truly_absent,
        "rank1_collapsed": rank1_collapsed,
        "blank_stole_at_peak": blank_stole,
        "vowel_stole_at_peak": vowel_stole,
        "peak_posterior_mean": (float(np.mean(peaks_all)) if peaks_all else None),
        "peak_posterior_median": (float(np.median(peaks_all)) if peaks_all else None),
        "deletion_traces": deletion_traces,
    }
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nwrote {out_json}")


if __name__ == "__main__":
    main()

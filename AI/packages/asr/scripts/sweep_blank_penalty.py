"""Sweep a greedy-CTC blank penalty to recover dropped onset stops.

Motivation
----------
``diagnose_onset_deletion.py`` + ``probe_onset_live.py`` showed that a
sizable share of dropped onset stops (the user's "가카"→"아카" case) are
*blank-collapse* deletions: the onset consonant carried real posterior mass
(0.2–0.4) but the CTC blank token narrowly won the argmax frame, so greedy
collapse erased it. Beam+LM recovers some of these but adds latency and
requires shipping the LM artifact.

A lighter, LM-free lever is a **blank penalty**: subtract a constant from the
blank logit at every frame before argmax. Frames where a phoneme is a close
runner-up to blank flip to emitting the phoneme; frames where blank wins
decisively are unaffected. This is the standard CTC "blank bias" knob.

This script sweeps the penalty over cached Stage-7 logits and reports, per
penalty value:
  - PER vs the ground-truth labels (regression guard — must not balloon),
  - onset-stop deletion rate (should drop),
  - spurious-insertion proxy: extra tokens emitted beyond the label length
    on utterances that greedy already decoded at/under length.

Run from AI/:
    uv run python packages/asr/scripts/sweep_blank_penalty.py --limit 1000
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
from collections import Counter
from pathlib import Path

import numpy as np
from bareun_asr.decoding import ctc_greedy_decode
from bareun_scoring.alignment import align_phonemes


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
VOCAB_PATH = AI_ROOT / "data/dataset_build/artifacts/combined/vocab.json"
LOGITS_VAL = AI_ROOT / "outputs/stage7/manifest_val_logits.pkl"
LOGITS_TEST = AI_ROOT / "outputs/stage7/manifest_test_logits.pkl"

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


def greedy_with_blank_penalty(
    logits: np.ndarray,
    blank_id: int,
    penalty: float,
    *,
    onset_only: bool = False,
    onset_window: int = 8,
) -> list[int]:
    """Greedy CTC decode after subtracting ``penalty`` from the blank logit.

    penalty=0.0 reproduces vanilla greedy. A positive penalty makes the
    decoder less eager to emit blank, so close runner-up phonemes win.

    When ``onset_only`` is set, the penalty is applied ONLY to the leading
    frames up to the first non-blank argmax emission plus ``onset_window``
    frames. This targets the utterance-initial onset stop (the user's
    "가카"→"아카" leading-ㄱ case) while leaving the rest of the utterance —
    where a global penalty piles up spurious insertions — untouched.
    """
    if penalty != 0.0:
        logits = logits.copy()
        if onset_only:
            base_pred = logits.argmax(axis=-1)
            first_emit = next(
                (t for t, p in enumerate(base_pred) if int(p) != blank_id),
                0,
            )
            hi = min(logits.shape[0], first_emit + onset_window)
            logits[:hi, blank_id] -= penalty
        else:
            logits[:, blank_id] -= penalty
    pred_ids = logits.argmax(axis=-1)
    (ids,) = ctc_greedy_decode([pred_ids], blank_id=blank_id)
    return ids


def per(ref: list[str], hyp: list[str]) -> tuple[int, int]:
    """Return (edit_distance, ref_len) using the alignment ops."""
    ops = align_phonemes(ref, hyp)
    dist = sum(1 for o in ops if o.op != "equal")
    return dist, len(ref)


def is_onset(label_toks: list[str], idx: int) -> bool:
    if idx == 0:
        return True
    return label_toks[idx - 1] in VOWELS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument(
        "--penalties",
        type=str,
        default="0.0,0.5,1.0,1.5,2.0,2.5,3.0",
        help="comma-separated blank penalties to sweep",
    )
    ap.add_argument(
        "--onset-only",
        action="store_true",
        help="apply the blank penalty only to the leading-onset region",
    )
    ap.add_argument("--onset-window", type=int, default=8)
    args = ap.parse_args()

    with VOCAB_PATH.open() as f:
        vocab = json.load(f)
    id2tok = {i: t for t, i in vocab.items()}
    blank_id = vocab["<pad>"]

    logits_path = LOGITS_TEST if args.test else LOGITS_VAL
    with logits_path.open("rb") as f:
        cached = pickle.load(f)
    logits_list = cached["logits"]
    labels_list = cached["labels"]
    n = len(logits_list)
    if args.limit:
        n = min(n, args.limit)

    penalties = [float(x) for x in args.penalties.split(",")]
    print("# Blank-penalty sweep")
    print(f"logits: {logits_path}  n={n}")
    print(f"penalties: {penalties}")

    print(f"mode: {'ONSET-ONLY (window=%d)' % args.onset_window if args.onset_only else 'GLOBAL'}")

    rows = []
    for pen in penalties:
        tot_dist = 0
        tot_ref = 0
        onset_total = Counter()
        onset_del = Counter()
        # Leading-onset (utterance-initial stop) — the user's exact case.
        lead_total = 0
        lead_del = 0
        # Spurious-insertion proxy: count insert ops vs the label.
        total_inserts = 0
        for i in range(n):
            logits = np.asarray(logits_list[i], dtype=np.float32)
            if logits.ndim != 2:
                continue
            label_ids = [int(x) for x in labels_list[i]]
            label_toks = [id2tok[x] for x in label_ids]

            ids = greedy_with_blank_penalty(
                logits, blank_id, pen,
                onset_only=args.onset_only, onset_window=args.onset_window,
            )
            hyp_toks = [id2tok[t] for t in ids if id2tok[t] not in ("<pad>", "<unk>", "|")]

            d, r = per(label_toks, hyp_toks)
            tot_dist += d
            tot_ref += r

            ops = align_phonemes(label_toks, hyp_toks)
            total_inserts += sum(1 for o in ops if o.op == "insert")
            deleted_pos = {
                o.canon_idx for o in ops if o.op == "delete" and o.canon_idx is not None
            }
            for pos, tok in enumerate(label_toks):
                if tok not in ALL_STOPS or not is_onset(label_toks, pos):
                    continue
                grp = next(g for g, s in STOP_GROUPS.items() if tok in s)
                onset_total[grp] += 1
                if pos in deleted_pos:
                    onset_del[grp] += 1
            # Leading onset stop = label position 0 is a stop.
            if label_toks and label_toks[0] in ALL_STOPS:
                lead_total += 1
                if 0 in deleted_pos:
                    lead_del += 1

        per_val = tot_dist / tot_ref if tot_ref else 0.0
        ot = sum(onset_total.values())
        od = sum(onset_del.values())
        vd = onset_del["velar"]
        vt = onset_total["velar"]
        rows.append({
            "penalty": pen,
            "per": round(per_val, 5),
            "onset_del_rate": round(od / ot, 5) if ot else 0.0,
            "velar_onset_del_rate": round(vd / vt, 5) if vt else 0.0,
            "lead_onset_del_rate": round(lead_del / lead_total, 5) if lead_total else 0.0,
            "total_inserts": total_inserts,
        })

    print(f"\n{'penalty':>8} {'PER':>9} {'onset_del%':>11} {'velar_del%':>11} "
          f"{'lead_del%':>10} {'inserts':>9}")
    base = rows[0]
    for r in rows:
        print(f"{r['penalty']:>8.2f} {r['per']*100:>8.3f}% "
              f"{r['onset_del_rate']*100:>10.3f}% "
              f"{r['velar_onset_del_rate']*100:>10.3f}% "
              f"{r['lead_onset_del_rate']*100:>9.3f}% "
              f"{r['total_inserts']:>9}")
    print(f"\nbaseline (penalty=0): PER={base['per']*100:.3f}% "
          f"onset_del={base['onset_del_rate']*100:.3f}% "
          f"velar_del={base['velar_onset_del_rate']*100:.3f}% "
          f"lead_del={base['lead_onset_del_rate']*100:.3f}% "
          f"inserts={base['total_inserts']}")

    out_dir = AI_ROOT / "outputs/asr_diagnosis"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "blank_penalty_sweep.json").write_text(
        json.dumps({"logits_path": str(logits_path), "n": n, "rows": rows},
                   ensure_ascii=False, indent=2)
    )
    print(f"wrote {out_dir / 'blank_penalty_sweep.json'}")


if __name__ == "__main__":
    main()

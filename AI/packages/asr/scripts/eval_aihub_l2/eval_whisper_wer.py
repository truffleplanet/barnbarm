"""Speech 트랙 WER (단어 단위) 평가 — faster-whisper KO.

[[stt_no_training]] 정책에 따라 외부 KO-fine-tuned 체크포인트 사용.
``ghost613/faster-whisper-large-v3-turbo-korean`` 가 로컬 캐시에 있어 기본값.

PER 평가와 동일한 stratification (L1 × proficiency)을 ``jiwer.wer`` 위에
얹어 그룹별 WER + per-utterance WER을 산출.

사용 예:
    CUDA_VISIBLE_DEVICES=3 uv run python eval_whisper_wer.py \
        --manifest AI/datasets/aihub_l2_korean/manifest_speech.jsonl \
        --out AI/outputs/eval_aihub_l2/whisper_wer.json
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

from faster_whisper import WhisperModel
from jiwer import process_words


def normalize_text(s: str) -> str:
    """공백 정규화 + 양끝 trim. 구두점은 jiwer가 알아서 토큰화하지 않으므로
    간단히 한국어 문장부호만 제거."""
    import re
    s = re.sub(r"[.,?!;:\"'`~()\[\]{}…“”‘’]", " ", s)
    return " ".join(s.split())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument(
        "--model",
        default="ghost613/faster-whisper-large-v3-turbo-korean",
        help="faster-whisper CT2 모델 ID (또는 로컬 경로)",
    )
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--compute_type", default="float16")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    print(f"loading manifest: {args.manifest}")
    records: list[dict] = []
    with args.manifest.open() as f:
        for i, line in enumerate(f):
            if args.limit and i >= args.limit:
                break
            records.append(json.loads(line))
    print(f"  → {len(records)} utterances")

    print(f"loading whisper: {args.model}")
    model = WhisperModel(args.model, device=args.device, compute_type=args.compute_type)
    print("  ready")

    refs: list[str] = []
    hyps: list[str] = []
    rows: list[dict] = []
    t0 = time.time()
    for i, r in enumerate(records):
        ref = normalize_text(r["orthographic"])
        try:
            segments, _info = model.transcribe(
                r["wav"], language="ko", beam_size=1, vad_filter=False
            )
            hyp = normalize_text("".join(s.text for s in segments))
        except Exception as e:
            print(f"  [skip] {r['id']}: {e}")
            continue
        refs.append(ref or "<empty>")
        hyps.append(hyp or "<empty>")
        rows.append(
            {
                "id": r["id"],
                "ref": ref,
                "hyp": hyp,
                "l1": r["l1_code"],
                "proficiency": r["proficiency"],
                "topik_level": r["topik_level"],
                "duration": r["duration"],
            }
        )
        if (i + 1) % 100 == 0:
            elapsed = time.time() - t0
            rate = (i + 1) / elapsed
            eta = (len(records) - i - 1) / rate if rate > 0 else 0
            print(f"  [{i+1}/{len(records)}]  {rate:.2f} utt/s  ETA {eta/60:.1f} min")
    print(f"finished {len(rows)} utts in {(time.time()-t0)/60:.1f} min")

    print("aggregating ...")
    overall = process_words(refs, hyps).wer

    by_l1: dict[str, list[int]] = defaultdict(list)
    by_prof: dict[str, list[int]] = defaultdict(list)
    by_l1_prof: dict[str, list[int]] = defaultdict(list)
    for idx, row in enumerate(rows):
        by_l1[row["l1"]].append(idx)
        by_prof[row["proficiency"] or "unknown"].append(idx)
        by_l1_prof[f"{row['l1']}:{row['proficiency'] or 'unknown'}"].append(idx)

    def wer_of(idxs: list[int]) -> float:
        return process_words([refs[i] for i in idxs], [hyps[i] for i in idxs]).wer

    out = {
        "manifest": str(args.manifest),
        "model": args.model,
        "n": len(rows),
        "wer_overall": overall,
        "wer_by_l1": {k: wer_of(v) for k, v in by_l1.items() if len(v) >= 5},
        "wer_by_proficiency": {k: wer_of(v) for k, v in by_prof.items() if len(v) >= 5},
        "wer_by_l1_prof": {k: wer_of(v) for k, v in by_l1_prof.items() if len(v) >= 5},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    # also dump per-utt rows for downstream slicing
    rows_path = args.out.with_suffix(".rows.jsonl")
    with rows_path.open("w") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"\noverall WER: {overall:.4f}  (n={len(rows)})")
    print("WER by L1 (n>=5):")
    for k, v in sorted(out["wer_by_l1"].items(), key=lambda kv: -kv[1]):
        print(f"  {k:5s}  {v:.4f}")
    print("WER by proficiency:")
    for k, v in sorted(out["wer_by_proficiency"].items(), key=lambda kv: -kv[1]):
        print(f"  {k:18s}  {v:.4f}")


if __name__ == "__main__":
    main()

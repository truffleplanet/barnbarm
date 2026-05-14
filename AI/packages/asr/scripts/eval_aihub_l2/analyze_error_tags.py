"""error_tags ↔ 모델 출력 cross-check.

각 utterance에서 annotator가 표시한 발음오류 구간(error_tag)에 대해, 우리
wav2vec2가 동일 위치에서 substitution/deletion을 내는지 정렬해 검증.

핵심 질문:
- TPR = P(모델 sub/del | annotator 발음오류 표시 구간) — 모델이 오류를
  잡아내는 비율
- FPR = P(모델 sub/del | 정상 구간) — 모델의 false alarm 비율
- 둘의 비(odds ratio)가 1보다 크면 우리 ASR 출력 자체가 발음 일탈 신호로
  쓸 만함을 의미. scoring/feedback 모듈의 배경 가정 검증.

알고리즘:
  1. error_tags 가 있는 utt만 대상 (~2.6k)
  2. 각 utt에 대해 wav2vec2 추론 → hyp 토큰 시퀀스
  3. ref↔hyp jiwer alignment → ref-token별 (equal / sub / del) 라벨
  4. 라벨 JSON의 phonemic.phones[i].start/end 와 error_tag 구간 overlap →
     ref-token별 is_in_error_tag_region
  5. 2x2 contingency table 집계 + per-tag-type breakdown

사용:
    CUDA_VISIBLE_DEVICES=3 uv run python analyze_error_tags.py \
        --manifest AI/datasets/aihub_l2_korean/manifest.jsonl \
        --checkpoint AI/outputs/2026-05-07/15-47-25/checkpoints/checkpoint-49075 \
        --vocab AI/data/dataset_build/artifacts/combined/vocab.json \
        --out AI/outputs/eval_aihub_l2/error_tags_analysis.json
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
import torchaudio.functional as AF
from jiwer import process_words

from bareun_asr.inference import PhonemeRecognizer

import sys

sys.path.insert(0, str(Path(__file__).parent))
from compat_jamo import COMPAT_JAMO_TO_KSAMPA  # noqa: E402


def load_resampled(path: str, target_sr: int = 16000) -> np.ndarray:
    audio, sr = sf.read(path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != target_sr:
        t = torch.from_numpy(audio).unsqueeze(0)
        t = AF.resample(t, sr, target_sr)
        audio = t.squeeze(0).numpy().astype(np.float32)
    return audio


def load_label_phonemic(label_path: Path) -> dict | None:
    """원본 라벨 JSON에서 phone 시간정렬과 error_tag 구간을 가져온다."""
    with label_path.open() as f:
        d = json.load(f)
    return d["RecordingMetadata"].get("phonemic")


def build_ref_with_times(
    phonemic: dict,
) -> tuple[list[str], list[tuple[float, float]]]:
    """compat-jamo phones → K-SAMPA + per-token (start, end). silent skips
    유지 — None 매핑된 ㅇ-onset/spn 등은 여기서 함께 드랍."""
    tokens: list[str] = []
    times: list[tuple[float, float]] = []
    for entry in phonemic["phones"]:
        ks = COMPAT_JAMO_TO_KSAMPA.get(entry["phone"])
        if ks is None:
            continue
        tokens.append(ks)
        times.append((float(entry["start"]), float(entry["end"])))
    return tokens, times


def label_path_for(manifest_rec: dict) -> Path:
    """manifest 의 wav 경로에서 라벨 JSON 경로 역산."""
    wav = Path(manifest_rec["wav"])
    # .../01.원천데이터/pronunciation/sound/<id>.wav
    # .../02.라벨링데이터/pronunciation/lab/<id>.json
    # wav: .../Sample/01.원천데이터/pronunciation/sound/<id>.wav
    #              parents[3]
    sample_root = wav.parents[3]
    return sample_root / "02.라벨링데이터" / "pronunciation" / "lab" / f"{wav.stem}.json"


def in_any_interval(t0: float, t1: float, intervals: list[tuple[float, float]]) -> bool:
    """[t0,t1] 가 어떤 (s,e) 와도 교집합이 있으면 True."""
    for s, e in intervals:
        if t0 < e and s < t1:
            return True
    return False


def per_token_status(ref: list[str], hyp: list[str]) -> list[str]:
    """jiwer alignment → ref-token별 'equal' / 'substitute' / 'delete'."""
    out = process_words([" ".join(ref) or "<empty>"], [" ".join(hyp) or "<empty>"])
    statuses: list[str] = ["?"] * len(ref)
    if not out.alignments:
        return statuses
    for chunk in out.alignments[0]:
        for j in range(chunk.ref_start_idx, chunk.ref_end_idx):
            if j < len(statuses):
                statuses[j] = chunk.type if chunk.type in ("equal", "substitute", "delete") else "equal"
    # insert chunks have no ref idx → ignored
    return statuses


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--checkpoint", type=Path, required=True)
    ap.add_argument("--vocab", type=Path, required=True)
    ap.add_argument("--device", default="cuda:0")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    print(f"loading manifest: {args.manifest}")
    records = [json.loads(l) for l in args.manifest.open()]
    tagged = [r for r in records if r.get("error_tags")]
    if args.limit:
        tagged = tagged[: args.limit]
    print(f"  total {len(records)}, with error_tags {len(tagged)}")

    print(f"loading checkpoint: {args.checkpoint}")
    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=args.checkpoint, vocab_path=args.vocab, device=args.device,
    )
    print(f"  warmup {rec.warmup()} ms")

    # 2x2 contingency
    # rows: in_tag region (1) / not (0)
    # cols: model error (sub or del) (1) / equal (0)
    cont = np.zeros((2, 2), dtype=np.int64)
    # per tag type
    type_cont: dict[str, np.ndarray] = defaultdict(lambda: np.zeros((2, 2), dtype=np.int64))
    # per-utt PER vs tag count
    utt_rows: list[dict] = []
    skipped = 0

    t0 = time.time()
    for i, r in enumerate(tagged):
        try:
            audio = load_resampled(r["wav"], target_sr=rec.sample_rate)
            asr = rec.transcribe(audio, sample_rate=rec.sample_rate)
        except Exception as e:
            skipped += 1
            continue
        hyp = asr.phoneme_tokens

        lp = label_path_for(r)
        phonemic = load_label_phonemic(lp)
        if phonemic is None:
            skipped += 1
            continue
        ref_tokens, ref_times = build_ref_with_times(phonemic)
        if not ref_tokens:
            skipped += 1
            continue

        statuses = per_token_status(ref_tokens, hyp)

        # error_tag 구간 (and per-type intervals)
        all_intervals = [(float(t["start"]), float(t["end"])) for t in phonemic.get("error_tags", [])]
        type_intervals: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for t in phonemic.get("error_tags", []):
            type_intervals[t.get("error_tag", "기타")].append(
                (float(t["start"]), float(t["end"]))
            )

        utt_n_err = utt_n = 0
        for j, (s, e) in enumerate(ref_times):
            in_tag = in_any_interval(s, e, all_intervals)
            model_err = statuses[j] in ("substitute", "delete")
            cont[int(in_tag), int(model_err)] += 1
            for tag_type, ivals in type_intervals.items():
                if in_any_interval(s, e, ivals):
                    type_cont[tag_type][1, int(model_err)] += 1
            if statuses[j] != "equal":
                utt_n_err += 1
            utt_n += 1

        utt_rows.append(
            {
                "id": r["id"],
                "n_ref": utt_n,
                "n_err": utt_n_err,
                "n_tags": len(all_intervals),
                "tag_types": [t.get("error_tag") for t in phonemic.get("error_tags", [])],
                "l1": r["l1_code"],
                "proficiency": r["proficiency"],
            }
        )

        if (i + 1) % 200 == 0:
            elapsed = time.time() - t0
            rate = (i + 1) / elapsed
            print(f"  [{i+1}/{len(tagged)}]  {rate:.1f} utt/s  ETA {(len(tagged)-i-1)/rate/60:.1f} min")

    elapsed = time.time() - t0
    print(f"finished in {elapsed/60:.1f} min, skipped {skipped}")

    # contingency stats
    n_tag, n_no_tag = cont[1].sum(), cont[0].sum()
    tpr = cont[1, 1] / max(n_tag, 1)
    fpr = cont[0, 1] / max(n_no_tag, 1)
    odds_ratio = (tpr / max(1 - tpr, 1e-9)) / (fpr / max(1 - fpr, 1e-9))
    print(f"\noverall  TPR={tpr:.3f}  FPR={fpr:.3f}  OR={odds_ratio:.2f}")

    type_summary: dict[str, dict] = {}
    for tag_type, c in type_cont.items():
        n = c[1].sum()
        if n < 30:
            continue
        type_summary[tag_type] = {
            "n_positions": int(n),
            "model_err_rate_at_tag": float(c[1, 1] / n),
            # 비교용 baseline은 전체 FPR 사용
            "fpr_baseline": float(fpr),
            "lift": float((c[1, 1] / n) / max(fpr, 1e-9)),
        }

    payload = {
        "manifest": str(args.manifest),
        "checkpoint": str(args.checkpoint),
        "n_utts_with_tags": len(tagged) - skipped,
        "contingency": {
            "n_in_tag_positions": int(n_tag),
            "n_no_tag_positions": int(n_no_tag),
            "tpr": float(tpr),
            "fpr": float(fpr),
            "odds_ratio": float(odds_ratio),
        },
        "by_tag_type": type_summary,
        "utt_summary_size": len(utt_rows),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    rows_path = args.out.with_suffix(".rows.jsonl")
    with rows_path.open("w") as f:
        for row in utt_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {args.out} and {rows_path}")

    print("\n=== per-tag-type model agreement (lift > 1 → 모델이 해당 오류를 더 잘 잡음) ===")
    for k, v in sorted(type_summary.items(), key=lambda kv: -kv[1]["lift"]):
        print(f"  {k:12s}  n={v['n_positions']:5d}  err@tag={v['model_err_rate_at_tag']:.3f}  lift={v['lift']:.2f}")


if __name__ == "__main__":
    main()

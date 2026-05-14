"""AIHub L2-Korean Speech 트랙 manifest 빌더 (문장 낭독, WER용).

pronunciation 트랙은 단어/짧은 어휘 + phone 정렬이 있는 반면, Speech 트랙은
**문장 단위** (예: "어느 나라 사람이에요?") 로 구성. phone tier 없음.
``orthographic`` 필드 = 화자가 실제로 발화한 한글 전사 → WER ground truth.

각 record:
    {
      "id": ..., "wav": ..., "prompt": ..., "orthographic": ...,
      "speaker", "l1", "l1_code", "proficiency", "topik_level", "duration",
      "split"
    }
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

_FILENAME_RE = re.compile(r"^(\d+)-([FMO])-([\dA-Z]+)-([A-Z]{2,4})-")


def _l1_from_filename(stem: str) -> str | None:
    m = _FILENAME_RE.match(stem)
    return m.group(4) if m else None


def build_record(label_path: Path, split_name: str) -> dict | None:
    with label_path.open() as f:
        d = json.load(f)
    rec = d["RecordingMetadata"]
    ref = (rec.get("orthographic") or "").strip()
    if not ref:
        return None  # 빈 reference는 WER 계산 불가 → 스킵

    stem = label_path.stem
    wav_path = (
        label_path.parents[3] / "01.원천데이터" / "Speech" / "sound" / f"{stem}.wav"
    )
    if not wav_path.exists():
        return None

    spk = d["SpeakerMetadata"]
    return {
        "id": stem,
        "wav": str(wav_path.resolve()),
        "prompt": rec.get("prompt", ""),
        "orthographic": ref,
        "speaker": d["UserID"],
        "l1": spk.get("language", ""),
        "l1_code": _l1_from_filename(stem) or "",
        "proficiency": spk.get("proficiency", ""),
        "topik_level": spk.get("topik_level"),
        "topik_score": spk.get("topik_score"),
        "duration": rec.get("RecordedTime"),
        "split": split_name,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("AI/datasets/aihub_l2_korean"))
    ap.add_argument(
        "--out",
        type=Path,
        default=Path("AI/datasets/aihub_l2_korean/manifest_speech.jsonl"),
    )
    args = ap.parse_args()

    n_total = n_kept = n_skip = 0
    with args.out.open("w") as out:
        for split_name in ("asia", "cn_jp"):
            label_dir = (
                args.root / split_name / "Sample" / "02.라벨링데이터" / "Speech" / "lab"
            )
            for label_path in sorted(label_dir.glob("*.json")):
                n_total += 1
                rec = build_record(label_path, split_name)
                if rec is None:
                    n_skip += 1
                    continue
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n_kept += 1

    print(f"manifest written: {args.out}")
    print(f"  total: {n_total}  kept: {n_kept}  skipped: {n_skip}")


if __name__ == "__main__":
    main()

"""AIHub L2-Korean → 평가 manifest.jsonl 빌더.

입력: ``AI/datasets/aihub_l2_korean/{asia,cn_jp}/Sample/`` 추출본.
``02.라벨링데이터/pronunciation/lab/*.json`` 을 순회해 wav 경로 + reference
K-SAMPA 시퀀스 + 화자 메타를 한 줄씩 jsonl로 기록.

각 record:
    {
      "id": "<filename stem>",
      "wav": "<absolute path>",
      "ref_phones": ["p0", "aa", "pp", "xx", "t0", "aa"],
      "ref_phones_raw": ["ㅂ","ㅏ","ㅃ","ㅡ","ㄷ","ㅏ"],
      "prompt": "바쁘다",
      "orthographic": "바쁘다",
      "speaker": "00067",
      "l1": "Vietnamese",
      "l1_code": "VI",          # 파일명에서 추출
      "proficiency": "Intermediate",
      "topik_level": 5,
      "topik_score": 208,
      "recording_level": "Advanced",
      "duration": 0.97,
      "error_tags": ["초성"],
      "split": "asia"           # 또는 "cn_jp"
    }
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from compat_jamo import aihub_phones_to_ksampa

# 파일명: 00067-F-91-VI-A-RW026-0003938.wav
_FILENAME_RE = re.compile(r"^(\d+)-([FMO])-([\dA-Z]+)-([A-Z]{2,4})-")


def _l1_from_filename(stem: str) -> str | None:
    m = _FILENAME_RE.match(stem)
    return m.group(4) if m else None


def build_record(label_path: Path, split_name: str) -> dict | None:
    with label_path.open() as f:
        d = json.load(f)
    phonemic = d["RecordingMetadata"].get("phonemic")
    if not phonemic or not phonemic.get("phones"):
        return None

    stem = label_path.stem  # "00067-F-91-VI-A-RW026-0003938"
    wav_path = (
        label_path.parents[3] / "01.원천데이터" / "pronunciation" / "sound" / f"{stem}.wav"
    )
    if not wav_path.exists():
        return None

    raw_phones = [p["phone"] for p in phonemic["phones"]]
    ksampa = aihub_phones_to_ksampa(phonemic["phones"])
    if not ksampa:
        return None

    spk = d["SpeakerMetadata"]
    rec = d["RecordingMetadata"]

    return {
        "id": stem,
        "wav": str(wav_path.resolve()),
        "ref_phones": ksampa,
        "ref_phones_raw": raw_phones,
        "prompt": rec.get("prompt", ""),
        "orthographic": rec.get("orthographic", ""),
        "speaker": d["UserID"],
        "l1": spk.get("language", ""),
        "l1_code": _l1_from_filename(stem) or "",
        "proficiency": spk.get("proficiency", ""),
        "topik_level": spk.get("topik_level"),
        "topik_score": spk.get("topik_score"),
        "recording_level": spk.get("recording_level", ""),
        "duration": rec.get("RecordedTime"),
        "error_tags": [e.get("error_tag") for e in phonemic.get("error_tags", [])],
        "split": split_name,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--root",
        type=Path,
        default=Path("AI/datasets/aihub_l2_korean"),
        help="extracted root containing asia/ and cn_jp/",
    )
    ap.add_argument(
        "--out", type=Path, default=Path("AI/datasets/aihub_l2_korean/manifest.jsonl")
    )
    args = ap.parse_args()

    n_total = n_kept = n_skip = 0
    with args.out.open("w") as out:
        for split_name in ("asia", "cn_jp"):
            label_dir = (
                args.root
                / split_name
                / "Sample"
                / "02.라벨링데이터"
                / "pronunciation"
                / "lab"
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
    print(f"  total labels seen: {n_total}")
    print(f"  kept:              {n_kept}")
    print(f"  skipped:           {n_skip}")


if __name__ == "__main__":
    main()

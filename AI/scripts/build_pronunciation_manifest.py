"""AIHub-asia pronunciation-track manifest 빌더 (v1).

데이터: /home/j-k14a302/S14P31A302/AI/datasets/aihub-asia(without_chian_japan)/
        01-1.정식개방데이터/{Training,Validation}/02.라벨링데이터/TL|VL_pronunciation_lab.zip

출력:   AI/datasets/aihub_l2_korean/manifest_pronunciation.v1.jsonl

설계 결정:
  - 추출 금지: 오디오 zip을 디스크에 풀지 않음. wav 필드는 zip 내부 경로
    ("zip://<zip_abs_path>!/<inner_name>") 로 기록. 학습/평가 시 zipfile.read
    로 streaming.
  - 지원 L1: 요청 기준 VI / ZH / JA. 이 데이터셋에 ZH/JA 없음
    (폴더명 "without_chian_japan" 확인). → VI + 상위 10개 아시아 L1 포함 여부를
    --l1 플래그로 조정 가능. 기본값 VI 만.
  - phoneme_alignment: start/end는 초(float) → ms(int) 변환 후 기록.
  - 매핑: compat_jamo.py COMPAT_JAMO_TO_KSAMPA 테이블 (onset-기준 K-SAMPA).

출력 jsonl 스키마 (한 줄):
{
  "id": "NNNNN-G-YY-L1-A-task-soundid",
  "wav": "zip:///abs/.../TS_pronunciation_sound_1.zip!/NNNNN-...-soundid.wav",
  "prompt": "...",
  "orthographic": "",          # pronunciation-track에 미존재 → ""
  "speaker": "NNNNN",
  "l1": "Vietnamese",
  "l1_code": "VI",
  "proficiency": "Intermediate",
  "topik_level": 3,
  "topik_score": 128,
  "duration": 4.64,
  "phoneme_alignment": [
      {"phoneme": "k0", "start_ms": 0, "end_ms": 80},
      ...
  ],
  "error_tags": ["경계억양 오류"],
  "eval_scores": {"pronun": 3, "fluency": 3, "comprehend": 4},
  "source": "aihub_pronunciation_v1",
  "split": "train"             # train | val
}

사용법:
    cd AI
    uv run python scripts/build_pronunciation_manifest.py [--l1 VI ID MN ...]
    # 통계만 출력:
    uv run python scripts/build_pronunciation_manifest.py --stats-only
"""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from collections import Counter
from pathlib import Path

# ---------------------------------------------------------------------------
# Compat-jamo → K-SAMPA (from packages/asr/scripts/eval_aihub_l2/compat_jamo.py)
# 인라인으로 포함해 외부 의존성 없이 실행 가능하게 함.
# ---------------------------------------------------------------------------
COMPAT_JAMO_TO_KSAMPA: dict[str, str | None] = {
    # 자음 (onset 기준)
    "ㄱ": "k0", "ㄲ": "kk", "ㅋ": "kh",
    "ㄷ": "t0", "ㄸ": "tt", "ㅌ": "th",
    "ㅂ": "p0", "ㅃ": "pp", "ㅍ": "ph",
    "ㅈ": "c0", "ㅉ": "cc", "ㅊ": "ch",
    "ㅅ": "s0", "ㅆ": "ss",
    "ㅎ": "hh",
    "ㄴ": "nn", "ㅁ": "mm", "ㄹ": "ll",
    "ㅇ": "ng",  # AIHub는 onset ㅇ 미전사 — 등장하는 ㅇ는 종성
    # 모음
    "ㅏ": "aa", "ㅐ": "ee", "ㅑ": "ya", "ㅒ": "ye",
    "ㅓ": "vv", "ㅔ": "ee", "ㅕ": "yv", "ㅖ": "ye",
    "ㅗ": "oo", "ㅘ": "wa", "ㅙ": "we", "ㅚ": "we",
    "ㅛ": "yo",
    "ㅜ": "uu", "ㅝ": "wv", "ㅞ": "we", "ㅟ": "wi",
    "ㅠ": "yu",
    "ㅡ": "xx", "ㅢ": "xi",
    "ㅣ": "ii",
}  # fmt: skip

# L1 코드 → 언어 이름 (SpeakerMetadata.language가 불안정할 때 fallback)
L1_CODE_TO_LANG: dict[str, str] = {
    "VI": "Vietnamese",
    "ZH": "Chinese",
    "JA": "Japanese",
    "ID": "Indonesian",
    "MN": "Mongolian",
    "AZ": "Azerbaijani",
    "UZ": "Uzbek",
    "HY": "Armenian",
    "KK": "Kazakh",
    "TH": "Thai",
    "MY": "Burmese",
    "HI": "Hindi",
    "FA": "Persian",
    "MS": "Malay",
    "AR": "Arabic",
}

# 데이터 루트 (VI / 기타 비-CN/JP L1)
_DATA_ROOT = Path(
    "/home/j-k14a302/S14P31A302/AI/datasets/aihub-asia(without_chian_japan)"
    "/01-1.정식개방데이터"
)
_TRAIN_LABEL_ZIP = _DATA_ROOT / "Training/02.라벨링데이터/TL_pronunciation_lab.zip"
_TRAIN_AUDIO_ZIPS = [
    _DATA_ROOT / "Training/01.원천데이터/TS_pronunciation_sound_1.zip",
    _DATA_ROOT / "Training/01.원천데이터/TS_pronunciation_sound_2.zip",
]
_VAL_LABEL_ZIP = _DATA_ROOT / "Validation/02.라벨링데이터/VL_pronunciation_lab.zip"
_VAL_AUDIO_ZIPS = [
    _DATA_ROOT / "Validation/01.원천데이터/VS_pronunciation_sound.zip",
]

# 데이터 루트 (ZH / JA cohort — 2026-05-19 도착)
_DATA_ROOT_CNJP = Path(
    "/home/j-k14a302/S14P31A302/AI/datasets/aihub-china_japan/01-1.정식개방데이터"
)
_TRAIN_LABEL_ZIP_CNJP = _DATA_ROOT_CNJP / "Training/02.라벨링데이터/TL_pronunciation_lab.zip"
_TRAIN_AUDIO_ZIPS_CNJP = [
    _DATA_ROOT_CNJP / "Training/01.원천데이터/TS_pronunciation_sound_1.zip",
    _DATA_ROOT_CNJP / "Training/01.원천데이터/TS_pronunciation_sound_2.zip",
]
_VAL_LABEL_ZIP_CNJP = _DATA_ROOT_CNJP / "Validation/02.라벨링데이터/VL_pronunciation_lab.zip"
_VAL_AUDIO_ZIPS_CNJP = [
    _DATA_ROOT_CNJP / "Validation/01.원천데이터/VS_pronunciation_sound.zip",
]

# 파일명 패턴: NNNNN-G-YY-L1-A-task-soundid
_FILENAME_RE = re.compile(r"^(\d+)-([FMO])-([\dA-Z]+)-([A-Z]{2,4})-")

PROFICIENCY_MAP = {"A": "Advanced", "B": "Intermediate"}


def _l1_from_stem(stem: str) -> str | None:
    m = _FILENAME_RE.match(stem)
    return m.group(4) if m else None


def _proficiency_from_stem(stem: str) -> str:
    parts = stem.split("-")
    code = parts[4] if len(parts) > 4 else ""
    return PROFICIENCY_MAP.get(code, code)


def _build_audio_index(audio_zips: list[Path]) -> dict[str, tuple[Path, str]]:
    """stem → (zip_path, inner_name) 인덱스 구축."""
    index: dict[str, tuple[Path, str]] = {}
    for zpath in audio_zips:
        if not zpath.exists():
            continue
        with zipfile.ZipFile(zpath) as z:
            for inner in z.namelist():
                stem = inner.lstrip("/").replace(".wav", "")
                index[stem] = (zpath, inner.lstrip("/"))
    return index


def _phones_to_alignment(phones: list[dict]) -> list[dict]:
    """phones 리스트 → phoneme_alignment (ms 단위, K-SAMPA)."""
    alignment = []
    for p in phones:
        phone_str = p.get("phone", "")
        ksampa = COMPAT_JAMO_TO_KSAMPA.get(phone_str)
        if ksampa is None:
            continue  # spn / 매핑 실패 스킵
        start_s = p.get("start", 0.0)
        end_s = p.get("end", 0.0)
        alignment.append(
            {
                "phoneme": ksampa,
                "start_ms": int(round(start_s * 1000)),
                "end_ms": int(round(end_s * 1000)),
            }
        )
    return alignment


def _build_record(
    label_data: dict,
    stem: str,
    audio_index: dict[str, tuple[Path, str]],
    split: str,
    source_tag: str = "aihub_pronunciation_v1",
) -> dict | None:
    phonemic = label_data.get("RecordingMetadata", {}).get("phonemic")
    if not phonemic or not phonemic.get("phones"):
        return None

    # phoneme_alignment 생성
    alignment = _phones_to_alignment(phonemic["phones"])
    if not alignment:
        return None

    # wav 경로: zip streaming URI
    if stem not in audio_index:
        return None  # 오디오 없는 항목 스킵
    zip_path, inner_name = audio_index[stem]
    wav_uri = f"zip://{zip_path}!/{inner_name}"

    spk = label_data.get("SpeakerMetadata", {})
    rec = label_data.get("RecordingMetadata", {})
    eval_meta = label_data.get("EvaluationMetadata", {})
    l1_code = _l1_from_stem(stem) or ""

    return {
        "id": stem,
        "wav": wav_uri,
        "prompt": rec.get("prompt", ""),
        "orthographic": "",  # pronunciation-track 미존재
        "speaker": label_data.get("UserID", ""),
        "l1": L1_CODE_TO_LANG.get(l1_code, spk.get("language", "")),
        "l1_code": l1_code,
        "proficiency": _proficiency_from_stem(stem),
        "topik_level": spk.get("topik_level"),
        "topik_score": spk.get("topik_score"),
        "duration": rec.get("RecordedTime"),
        "phoneme_alignment": alignment,
        "error_tags": [
            e.get("error_tag") for e in phonemic.get("error_tags", []) if e.get("error_tag")
        ],
        "eval_scores": {
            "pronun": eval_meta.get("PronunProfEval"),
            "fluency": eval_meta.get("FluencyEval"),
            "comprehend": eval_meta.get("ComprehendEval"),
        },
        "source": source_tag,
        "split": split,
    }


def process_split(
    label_zip: Path,
    audio_index: dict[str, tuple[Path, str]],
    split: str,
    allowed_l1: set[str],
    source_tag: str = "aihub_pronunciation_v1",
) -> tuple[list[dict], Counter, Counter]:
    """label zip 전체 순회 → 레코드 리스트 + 통계."""
    records: list[dict] = []
    skip_counter: Counter = Counter()
    l1_counter: Counter = Counter()

    with zipfile.ZipFile(label_zip) as z:
        names = z.namelist()
        for i, inner_name in enumerate(names):
            stem = inner_name.lstrip("/").replace(".json", "")
            l1_code = _l1_from_stem(stem)
            if l1_code not in allowed_l1:
                skip_counter["l1_filtered"] += 1
                continue

            try:
                label_data = json.loads(z.read(inner_name))
            except Exception:
                skip_counter["json_parse_error"] += 1
                continue

            rec = _build_record(label_data, stem, audio_index, split, source_tag)
            if rec is None:
                skip_counter["no_alignment_or_audio"] += 1
                continue

            records.append(rec)
            l1_counter[l1_code] += 1

            if (i + 1) % 50000 == 0:
                total_seen = i + 1
                print(f"  [{split}] {total_seen:,} / {len(names):,} labels scanned, "
                      f"kept {len(records):,} ...", flush=True)

    return records, skip_counter, l1_counter


def validate_alignment(records: list[dict]) -> dict:
    """start_ms < end_ms 무결성 검증."""
    violations = 0
    total_phonemes = 0
    for rec in records:
        for ph in rec["phoneme_alignment"]:
            total_phonemes += 1
            if ph["start_ms"] >= ph["end_ms"]:
                violations += 1
    return {
        "total_phonemes": total_phonemes,
        "alignment_violations": violations,
        "avg_phonemes_per_utt": total_phonemes / max(len(records), 1),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Build AIHub pronunciation-track manifest")
    ap.add_argument(
        "--l1",
        nargs="+",
        default=["VI"],
        metavar="CODE",
        help="L1 codes to include (default: VI). Use ALL for all codes. "
        "VI is in the asia bundle; ZH/JA are in the cn_jp bundle. Both bundles "
        "are scanned automatically when their corresponding labels exist on disk.",
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=Path(
            "/home/j-k14a302/S14P31A302/AI/datasets/aihub_l2_korean"
            "/manifest_pronunciation.v1.jsonl"
        ),
    )
    ap.add_argument("--stats-only", action="store_true", help="Print stats, do not write manifest")
    args = ap.parse_args()

    # L1 필터 결정
    if "ALL" in args.l1:
        # L1 코드 전체 허용
        allowed_l1: set[str] = set()  # 빈 set = 전체 허용 표시로 아래에서 처리
        allow_all = True
    else:
        allowed_l1 = set(args.l1)
        allow_all = False

    print("=== AIHub Pronunciation-Track Manifest Builder ===")
    print(f"Allowed L1: {'ALL' if allow_all else sorted(allowed_l1)}")
    print()

    all_records: list[dict] = []
    total_skip: Counter = Counter()
    total_l1: Counter = Counter()

    # 두 bundle 을 순서대로 처리: (asia / VI 등 비 CN-JP) + (cn_jp / ZH-JA)
    bundle_groups = [
        # (bundle_tag, [(split_name, label_zip, audio_zips), ...])
        ("asia", [
            ("train", _TRAIN_LABEL_ZIP, _TRAIN_AUDIO_ZIPS),
            ("val", _VAL_LABEL_ZIP, _VAL_AUDIO_ZIPS),
        ]),
        ("cn_jp", [
            ("train", _TRAIN_LABEL_ZIP_CNJP, _TRAIN_AUDIO_ZIPS_CNJP),
            ("val", _VAL_LABEL_ZIP_CNJP, _VAL_AUDIO_ZIPS_CNJP),
        ]),
    ]

    for bundle_tag, splits in bundle_groups:
        for split_name, label_zip, audio_zips in splits:
            if not label_zip.exists():
                print(f"[WARN] [{bundle_tag}/{split_name}] label zip 없음: {label_zip}")
                continue

            print(f"[{bundle_tag}/{split_name}] Building audio index...")
            audio_index = _build_audio_index(audio_zips)
            print(f"[{bundle_tag}/{split_name}] Audio index: {len(audio_index):,} entries")

            effective_l1 = set() if allow_all else allowed_l1
            if allow_all:
                effective_l1 = set(L1_CODE_TO_LANG.keys()) | {
                    "ZH", "JA", "VI", "ID",
                    "MN", "AZ", "UZ", "HY", "KK", "TH", "MY", "HI", "FA", "MS",
                    "AR", "UR", "KY", "NE", "HE", "BN", "TG", "KM", "PS", "KU",
                    "TL", "TA", "LO", "AE", "TE", "KN", "MR",
                }

            print(f"[{bundle_tag}/{split_name}] Processing labels...")
            source_tag = (
                "aihub_pronunciation_v2_cnjp" if bundle_tag == "cn_jp"
                else "aihub_pronunciation_v1"
            )
            records, skip_ctr, l1_ctr = process_split(
                label_zip, audio_index, split_name, effective_l1, source_tag
            )

            print(f"[{bundle_tag}/{split_name}] Kept: {len(records):,}  Skip: {dict(skip_ctr)}")
            print(f"[{bundle_tag}/{split_name}] L1 dist: {dict(l1_ctr.most_common())}")

            all_records.extend(records)
            total_skip.update(skip_ctr)
            total_l1.update(l1_ctr)

    print()
    print("=== Summary ===")
    print(f"Total records: {len(all_records):,}")
    print(f"Total skip:    {dict(total_skip)}")
    print(f"L1 dist:       {dict(total_l1.most_common())}")

    # Alignment validation
    val_stats = validate_alignment(all_records)
    print(f"Alignment stats:")
    print(f"  total phonemes:        {val_stats['total_phonemes']:,}")
    print(f"  avg phonemes/utt:      {val_stats['avg_phonemes_per_utt']:.1f}")
    print(f"  start>=end violations: {val_stats['alignment_violations']}")

    if args.stats_only:
        print("\n[--stats-only] Manifest not written.")
        return

    # Write manifest
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fout:
        for rec in all_records:
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"\nManifest written: {args.out}")
    print(f"  lines: {len(all_records):,}")


if __name__ == "__main__":
    main()

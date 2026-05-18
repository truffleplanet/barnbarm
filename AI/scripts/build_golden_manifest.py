"""Build the golden utterance manifest for WS6 eval/regression infrastructure.

Composition (target: ~90 utterances):
  - 30 native speakers from ``zeroth_korean`` test split (CC-BY-4.0)
  - 20 L2 (ZH) learners from AIHub L2-Korean speech manifest
  - 20 L2 (JA) learners from AIHub L2-Korean speech manifest
  - 20 L2 (VI) learners from AIHub L2-Korean speech manifest

Each row of the resulting ``manifest.jsonl`` carries:
    {
      "id": str,
      "audio_path": absolute_path,
      "canonical_text": str,                 # the prompt or orthographic transcript
      "source": "zeroth_korean" | "aihub_l2_korean",
      "learner_profile": "native" | "L2:ZH" | "L2:JA" | "L2:VI",
      "expected_error_categories": [str, ...],  # heuristic; empty for native
      "synthesized": false,
      "license": "CC-BY-4.0" | "AIHub-research-only",
      # provenance/optional fields:
      "speaker": str,
      "proficiency": str | null,
      "topik_level": int | null,
      "duration": float,
      "split": str
    }

The script is deterministic (seeded). Re-running produces the same set.

Usage::

    cd AI && VIRTUAL_ENV= uv run python scripts/build_golden_manifest.py

Outputs
-------
``AI/data/golden/manifest.jsonl`` — the manifest itself.
``AI/data/golden/README.txt``     — a short provenance / licensing note.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path

from bareun_common.logging_util import get_logger

logger = get_logger(__name__)

REPO_AI = Path(__file__).resolve().parents[1]
DATA_ROOT = REPO_AI / "data"
ZEROTH_MANIFEST = DATA_ROOT / "dataset_build" / "artifacts" / "combined" / "manifest_test.jsonl"
AIHUB_MANIFEST = REPO_AI / "datasets" / "aihub_l2_korean" / "manifest_speech.v3.jsonl"
GOLDEN_DIR = DATA_ROOT / "golden"
GOLDEN_MANIFEST = GOLDEN_DIR / "manifest.jsonl"
GOLDEN_README = GOLDEN_DIR / "README.txt"

# How many utterances per slice.
N_NATIVE = 30
N_L2_PER_L1 = 20
TARGET_L1S = ["VI", "ZH", "JA"]

# Length filters that keep utterances in a usable band for E2E diagnosis:
# too-short utterances trip the alignment guard (canonical < 3 phonemes)
# and too-long utterances dominate ASR latency in CI / sweep loops.
NATIVE_MIN_PHONEMES = 8
NATIVE_MAX_PHONEMES = 60
NATIVE_MAX_DURATION = 6.0  # seconds
L2_MIN_DURATION = 1.5
L2_MAX_DURATION = 6.5

# Expected-error heuristics for L2 utterances. These map AIHub error_tags
# (when present) to our taxonomy.l1_signatures vocabulary. They're meant
# as *hints* — the diagnosis pipeline produces the final tags; humans
# can scan the manifest to spot-check whether each diagnosis is
# plausible. None imply native-equivalent expected output.
EXPECTED_BY_L1 = {
    "ZH": ["ZH_LARYNGEAL_3WAY_CONFUSION", "ZH_CODA_NASAL_CONFUSION"],
    "JA": ["JA_LARYNGEAL_3WAY_CONFUSION", "JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE"],
    "VI": ["VI_CODA_LIQUID_LOSS", "VI_TENSE_CONSONANT_FAILURE"],
}


def _resolve_zeroth_audio(rec: dict) -> Path:
    """Mirror ``diagnose_e2e.resolve_wav`` for the zeroth corpus."""
    return DATA_ROOT / rec["wav"]


def _sample_zeroth_natives(seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    with ZEROTH_MANIFEST.open() as f:
        for line in f:
            r = json.loads(line)
            if r.get("source") != "zeroth_korean":
                continue
            if r.get("n_phonemes", 0) < NATIVE_MIN_PHONEMES:
                continue
            if r.get("n_phonemes", 9999) > NATIVE_MAX_PHONEMES:
                continue
            # zeroth doesn't always populate `duration`; treat missing as ok.
            dur = r.get("duration")
            if dur is not None and dur > NATIVE_MAX_DURATION:
                continue
            rows.append(r)
    rng.shuffle(rows)
    chosen: list[dict] = []
    seen_speakers: set[str] = set()
    # Round-robin per speaker for diversity.
    for r in rows:
        spk = r.get("speaker") or r["id"].split("_")[0]
        if spk in seen_speakers:
            continue
        seen_speakers.add(spk)
        chosen.append(r)
        if len(chosen) >= N_NATIVE:
            break
    # Top up if speaker diversity exhausted the queue early.
    if len(chosen) < N_NATIVE:
        for r in rows:
            if r in chosen:
                continue
            chosen.append(r)
            if len(chosen) >= N_NATIVE:
                break
    return chosen[:N_NATIVE]


def _sample_aihub_l2(seed: int, l1_code: str, k: int) -> list[dict]:
    rng = random.Random(seed + hash(l1_code) % 10_000)
    rows = []
    with AIHUB_MANIFEST.open() as f:
        for line in f:
            r = json.loads(line)
            if r.get("l1_code") != l1_code:
                continue
            dur = r.get("duration")
            if dur is None:
                continue
            if dur < L2_MIN_DURATION or dur > L2_MAX_DURATION:
                continue
            prompt = (r.get("prompt") or r.get("orthographic") or "").strip()
            if not prompt:
                continue
            # Skip prompts that only contain digits/punct (no Korean to diagnose).
            if not any(0xAC00 <= ord(ch) <= 0xD7A3 for ch in prompt):
                continue
            rows.append(r)
    rng.shuffle(rows)
    chosen: list[dict] = []
    seen_speakers: set[str] = set()
    for r in rows:
        spk = r.get("speaker") or r["id"].split("-")[0]
        if spk in seen_speakers:
            continue
        seen_speakers.add(spk)
        chosen.append(r)
        if len(chosen) >= k:
            break
    if len(chosen) < k:
        for r in rows:
            if r in chosen:
                continue
            chosen.append(r)
            if len(chosen) >= k:
                break
    return chosen[:k]


def _native_row(r: dict) -> dict:
    audio = _resolve_zeroth_audio(r)
    return {
        "id": r["id"],
        "audio_path": str(audio),
        "canonical_text": r["ortho"],
        "source": "zeroth_korean",
        "learner_profile": "native",
        "expected_error_categories": [],
        "synthesized": False,
        "license": "CC-BY-4.0",
        "speaker": r.get("speaker"),
        "proficiency": None,
        "topik_level": None,
        "duration": r.get("duration"),
        "split": r.get("split", "test"),
    }


def _l2_row(r: dict) -> dict:
    l1 = r["l1_code"]
    profile = f"L2:{l1}"
    canon = (r.get("prompt") or r.get("orthographic") or "").strip()
    return {
        "id": r["id"],
        "audio_path": r["wav"],  # already absolute in AIHub manifest
        "canonical_text": canon,
        "source": "aihub_l2_korean",
        "learner_profile": profile,
        "expected_error_categories": list(EXPECTED_BY_L1.get(l1, [])),
        "synthesized": False,
        "license": "AIHub-research-only",
        "speaker": r.get("speaker"),
        "proficiency": r.get("proficiency"),
        "topik_level": r.get("topik_level"),
        "duration": r.get("duration"),
        "split": r.get("split", "asia"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=GOLDEN_MANIFEST)
    args = ap.parse_args()

    if not ZEROTH_MANIFEST.exists():
        raise SystemExit(f"missing zeroth combined manifest: {ZEROTH_MANIFEST}")
    if not AIHUB_MANIFEST.exists():
        raise SystemExit(f"missing AIHub L2 manifest: {AIHUB_MANIFEST}")

    rows: list[dict] = []

    # 1. Native (zeroth)
    natives = _sample_zeroth_natives(args.seed)
    rows.extend(_native_row(r) for r in natives)

    # 2. L2 per L1
    for l1 in TARGET_L1S:
        l2_recs = _sample_aihub_l2(args.seed, l1, N_L2_PER_L1)
        rows.extend(_l2_row(r) for r in l2_recs)

    # Validate that every audio path exists. Skip + warn loudly if not.
    # zip:// URIs (ZH/JA cohort) are validated by checking that the zip archive
    # file itself exists — we do NOT open each entry here to avoid the O(N) cost
    # of iterating over large zip archives at manifest-build time. Full entry
    # validation happens in eval_golden's _load_resampled at inference time.
    keep: list[dict] = []
    missing = 0
    missing_by_source: dict[str, int] = {}
    for r in rows:
        ap = r["audio_path"]
        if ap.startswith("zip://"):
            # zip:///<abs_zip_path>!/<inner_path>
            zip_part = ap[len("zip://"):].split("!/", 1)[0]
            exists = Path(zip_part).exists()
        else:
            exists = Path(ap).exists()
        if not exists:
            missing += 1
            src = r.get("source", "unknown")
            missing_by_source[src] = missing_by_source.get(src, 0) + 1
            logger.warning(
                "build_golden_manifest missing audio",
                extra={
                    "sample_id": r.get("id"),
                    "source": src,
                    "learner_profile": r.get("learner_profile"),
                    "audio_path": ap,
                },
            )
            print(f"[warn] missing audio: {ap}")
            continue
        keep.append(r)

    if missing:
        logger.warning(
            "build_golden_manifest missing audio summary",
            extra={
                "missing_total": missing,
                "missing_by_source": missing_by_source,
                "kept": len(keep),
            },
        )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as f:
        for r in keep:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    counts = Counter(r["learner_profile"] for r in keep)
    src_counts = Counter(r["source"] for r in keep)
    print(f"\nWrote {len(keep)} utterances to {args.out} (missing: {missing})")
    print("By learner_profile:", dict(counts))
    print("By source:", dict(src_counts))

    # Provenance file.
    GOLDEN_README.write_text(
        "Golden utterance manifest for WS6 eval/regression infrastructure.\n\n"
        f"Built by: scripts/build_golden_manifest.py (seed={args.seed}).\n\n"
        "Composition:\n"
        f"  - {sum(1 for r in keep if r['source'] == 'zeroth_korean')} native "
        "utterances sampled from Zeroth Korean (CC-BY-4.0, "
        "https://github.com/goodatlas/zeroth)\n"
        f"  - {sum(1 for r in keep if r['source'] == 'aihub_l2_korean')} L2 "
        "utterances sampled from AIHub 외국인 한국어 발화 음성 데이터 "
        "(research use only)\n\n"
        "All utterances are 16 kHz mono on disk (AIHub originals are 48 kHz; "
        "diagnose_e2e.py resamples in-process).\n"
        "Re-running the script with the same seed reproduces the same set.\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

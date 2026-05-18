"""Prepare AIHub L2-Korean speech manifest from the **new batch** archives.

Background
----------
The new AIHub L2-Korean download is split into two top-level bundles
(both under ``AI/datasets/`` of the main repo, gitignored):

* ``aihub-asia(without_chian_japan)/`` — has audio AND label zips for
  non-CN/JP Asian L1s (ID, VI, MN, AZ, UZ, HY, KK, TH, MY, HI, ...).
  This is where the Vietnamese labels live.

* ``aihub-china_japan/`` — has audio ONLY for ZH/JA (no label zip).
  These are unusable for supervised training/eval until the matching
  label archive becomes available.

Together they implement AIHub's "외국인 한국어 발화 음성" (formal release)
schema with filenames of the form::

    <UserID>-<Gender>-<BirthYear2>-<L1Code>-<Level>-<TaskID>-<SoundID>.<ext>

We support VI / JA / ZH per project policy. Of these the new batch only
gives **labeled VI** plus **unlabeled ZH/JA audio**. We therefore build
a VI-only ``manifest_speech.v2.jsonl`` and surface the missing ZH/JA
labels as a known anomaly in the stats report. The older ``aihub505``
dataset (different schema, ``JP10QC226_JP0003_*``) is intentionally not
mixed in — its label/audio pipeline is a separate effort.

Pipeline
--------
1. Stream-read the Speech-track label zips (Training + Validation) and
   keep only entries whose filename L1 code is VI.
2. For each kept label, extract the matching WAV from the source zips
   (``TS_Speech_sound_{1,2,3}.zip`` for train, ``VS_Speech_sound.zip``
   for validation) directly into ``audio/{split}/speech/``. No intermediate
   "flatten everything to disk" step — the source zips are >150 GB
   combined, and we only need ~26 % of them.
3. Emit one JSONL record per kept utterance with the exact field schema
   that ``build_speech_manifest.py`` / ``build_golden_manifest.py``
   already expect (``id``, ``wav``, ``prompt``, ``orthographic``,
   ``speaker``, ``l1``, ``l1_code``, ``proficiency``, ``topik_level``,
   ``topik_score``, ``duration``, ``split``).
4. Mark utterances outside the 0.5–30 s usable band with
   ``flag_filter`` (no rows are dropped on duration — downstream
   pipelines do the filtering).
5. Drop on (a) non-VI/JA/ZH L1, (b) empty/non-Hangul prompt, (c) wav
   resolution failure. Count each reason.
6. Run a soundfile.info() sanity check on a small random sample
   (--sample-check N).

Usage
-----
::

    cd AI && uv run python scripts/prepare_aihub_l2.py \\
        --archives-root /home/j-k14a302/S14P31A302/AI/datasets \\
        --out-root      /home/j-k14a302/S14P31A302/AI/datasets/aihub_l2_korean \\
        --manifest      /home/j-k14a302/S14P31A302/AI/datasets/aihub_l2_korean/manifest_speech.v2.jsonl

Outputs
-------
* ``audio/train/speech/*.wav`` + ``audio/val/speech/*.wav``
* ``manifest_speech.v2.jsonl``

Constraints
-----------
* sudo-free; uses only stdlib (zipfile, json, re, threading).
* Original archives are never deleted.
* The script is idempotent: re-running with the same args resumes — it
  skips any WAV that already exists at the target path.
* The script does NOT touch the existing ``manifest_speech.jsonl`` (v1).
* Audio sample-rate is preserved from the original (typically 48 kHz);
  downstream pipelines do their own resampling.
"""

from __future__ import annotations

import argparse
import collections
import json
import logging
import re
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

# Project policy — see CLAUDE.md and packages/common/.../taxonomy.py
SUPPORTED_L1: frozenset[str] = frozenset({"VI", "JA", "ZH"})

# AIHub flat filename: 00067-F-91-VI-A-ATQ004-0009060.{wav,json}
_FILENAME_RE = re.compile(r"^/?(\d+)-([FMO])-([\dA-Z]+)-([A-Z]{2,4})-")


def _l1_from_filename(stem: str) -> str | None:
    m = _FILENAME_RE.match(stem)
    return m.group(4) if m else None


def _is_hangul(text: str) -> bool:
    return any(0xAC00 <= ord(ch) <= 0xD7A3 for ch in text)


@dataclass
class Counts:
    """Per-stage rejection / acceptance counters for the stats report."""

    label_seen: int = 0
    label_unsupported_l1: int = 0
    label_no_match: int = 0  # filename didn't match _FILENAME_RE
    label_l1_dropped: collections.Counter[str] = field(default_factory=collections.Counter)
    label_empty_orthographic: int = 0
    label_non_hangul_orthographic: int = 0
    label_missing_audio: int = 0
    label_kept: int = 0


@dataclass
class ArchivePaths:
    """Resolved archive locations for the new AIHub L2 batch."""

    asia_root: Path  # aihub-asia(without_chian_japan)
    cn_jp_root: Path  # aihub-china_japan

    # Derived
    @property
    def train_speech_lab(self) -> Path:
        return self.asia_root / "01-1.정식개방데이터/Training/02.라벨링데이터/TL_Speech_lab.zip"

    @property
    def val_speech_lab(self) -> Path:
        return self.asia_root / "01-1.정식개방데이터/Validation/02.라벨링데이터/VL_Speech_lab.zip"

    @property
    def train_speech_sound_zips(self) -> list[Path]:
        base = self.asia_root / "01-1.정식개방데이터/Training/01.원천데이터"
        return [
            base / "TS_Speech_sound_1.zip",
            base / "TS_Speech_sound_2.zip",
            base / "TS_Speech_sound_3.zip",
        ]

    @property
    def val_speech_sound_zips(self) -> list[Path]:
        base = self.asia_root / "01-1.정식개방데이터/Validation/01.원천데이터"
        return [base / "VS_Speech_sound.zip"]

    @property
    def cn_jp_train_speech_sound_zips(self) -> list[Path]:
        base = self.cn_jp_root / "01-1.정식개방데이터/Training/01.원천데이터"
        return [
            base / "TS_Speech_sound_1.zip",
            base / "TS_Speech_sound_2.zip",
        ]

    @property
    def cn_jp_val_speech_sound_zips(self) -> list[Path]:
        base = self.cn_jp_root / "01-1.정식개방데이터/Validation/01.원천데이터"
        return [base / "VS_Speech_sound.zip"]

    @property
    def cn_jp_train_speech_lab(self) -> Path:
        return self.cn_jp_root / "01-1.정식개방데이터/Training/02.라벨링데이터/TL_Speech_lab.zip"

    @property
    def cn_jp_val_speech_lab(self) -> Path:
        return self.cn_jp_root / "01-1.정식개방데이터/Validation/02.라벨링데이터/VL_Speech_lab.zip"


def setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname).1s] %(message)s",
        datefmt="%H:%M:%S",
    )


def _open_zip(path: Path) -> zipfile.ZipFile | None:
    """Open a zip, returning None and logging on corrupt/missing files."""
    if not path.exists():
        logging.warning("zip missing: %s", path)
        return None
    try:
        return zipfile.ZipFile(path, "r")
    except zipfile.BadZipFile as e:
        logging.warning("zip corrupt (%s): %s", e, path)
        return None


def _index_audio_zips(audio_zips: list[Path]) -> dict[str, tuple[Path, str]]:
    """Build {stem: (zip_path, internal_path)} index for fast WAV extraction.

    The zips list internal paths like ``/00067-F-91-VI-A-ATQ004-0009060.wav``
    (leading slash). We strip the slash + ``.wav`` to key on the stem so we
    can look up by label-derived stem in O(1).
    """
    index: dict[str, tuple[Path, str]] = {}
    for zp in audio_zips:
        zf = _open_zip(zp)
        if zf is None:
            continue
        try:
            for name in zf.namelist():
                if not name.endswith(".wav"):
                    continue
                base = name.lstrip("/")
                stem = base[: -len(".wav")]
                if stem in index:
                    continue  # first archive wins
                index[stem] = (zp, name)
        finally:
            zf.close()
        logging.info(
            "indexed %s → %d wav stems so far", zp.name, len(index)
        )
    return index


def _iter_label_json(
    zip_path: Path,
    *,
    counts: Counts,
) -> Iterable[tuple[str, dict[str, Any]]]:
    """Yield (stem, label_dict) for VI/JA/ZH labels in a Speech-track zip.

    All rejections that depend purely on filename / JSON are counted here
    so we don't lose them. Audio-existence rejection happens at the caller.
    """
    zf = _open_zip(zip_path)
    if zf is None:
        return
    try:
        for info in zf.infolist():
            name = info.filename
            if not name.endswith(".json"):
                continue
            counts.label_seen += 1

            m = _FILENAME_RE.match(name)
            if m is None:
                counts.label_no_match += 1
                continue
            l1 = m.group(4)
            if l1 not in SUPPORTED_L1:
                counts.label_unsupported_l1 += 1
                counts.label_l1_dropped[l1] += 1
                continue

            try:
                with zf.open(info) as fp:
                    d = json.load(fp)
            except (json.JSONDecodeError, zipfile.BadZipFile) as e:
                logging.warning("bad json %s: %s", name, e)
                continue
            stem = Path(name).stem.lstrip("/")
            yield stem, d
    finally:
        zf.close()


def _extract_wav(
    audio_index: dict[str, tuple[Path, str]],
    stem: str,
    dest_dir: Path,
    open_zips: dict[Path, zipfile.ZipFile],
) -> Path | None:
    """Extract a single WAV to ``dest_dir/<stem>.wav``. Resume-safe."""
    target = dest_dir / f"{stem}.wav"
    if target.exists() and target.stat().st_size > 0:
        return target
    entry = audio_index.get(stem)
    if entry is None:
        return None
    zip_path, internal_name = entry
    zf = open_zips.get(zip_path)
    if zf is None:
        zf = _open_zip(zip_path)
        if zf is None:
            return None
        open_zips[zip_path] = zf
    tmp = target.with_suffix(".wav.partial")
    try:
        with zf.open(internal_name) as src, tmp.open("wb") as dst:
            while True:
                chunk = src.read(1 << 20)  # 1 MB
                if not chunk:
                    break
                dst.write(chunk)
        tmp.rename(target)
    except Exception as e:
        logging.warning("extract failed for %s from %s: %s", stem, zip_path.name, e)
        if tmp.exists():
            tmp.unlink()
        return None
    return target


def _build_record(
    stem: str,
    d: dict[str, Any],
    wav_path: Path,
    split_name: str,
) -> dict[str, Any] | None:
    rec_meta = d.get("RecordingMetadata") or {}
    spk_meta = d.get("SpeakerMetadata") or {}
    orthographic = (rec_meta.get("orthographic") or "").strip()
    prompt = (rec_meta.get("prompt") or "").strip()
    canonical = orthographic or prompt
    if not canonical:
        return None  # caller bumps counters
    if not _is_hangul(canonical):
        return None

    l1_code = _l1_from_filename(stem) or ""
    duration = rec_meta.get("RecordedTime")

    # Filter band (kept, just flagged)
    flag = None
    if isinstance(duration, (int, float)):
        if duration < 0.5:
            flag = "too_short"
        elif duration > 30:
            flag = "too_long"

    return {
        "id": stem,
        "wav": str(wav_path.resolve()),
        "prompt": prompt,
        "orthographic": orthographic,
        "speaker": d.get("UserID", ""),
        "l1": spk_meta.get("language", ""),
        "l1_code": l1_code,
        "proficiency": spk_meta.get("proficiency"),
        "topik_level": spk_meta.get("topik_level"),
        "topik_score": spk_meta.get("topik_score"),
        "duration": duration,
        "split": split_name,
        "flag_filter": flag,
        "source": "aihub_l2_korean_v2",
    }


def process_split(
    *,
    split_name: str,
    label_zip: Path,
    audio_zips: list[Path],
    out_audio_dir: Path,
    counts: Counts,
    max_workers: int,
    audio_limit: int | None,
) -> list[dict[str, Any]]:
    """Process one split (train|val). Returns list of manifest records."""
    out_audio_dir.mkdir(parents=True, exist_ok=True)
    logging.info("[%s] indexing audio zips...", split_name)
    audio_index = _index_audio_zips(audio_zips)
    logging.info("[%s] audio index size = %d", split_name, len(audio_index))

    # Collect labels first (small, ~128 MB total)
    logging.info("[%s] reading labels from %s ...", split_name, label_zip.name)
    label_items: list[tuple[str, dict[str, Any]]] = []
    for stem, d in _iter_label_json(label_zip, counts=counts):
        label_items.append((stem, d))
        if len(label_items) % 10000 == 0:
            logging.info("[%s] labels read: %d", split_name, len(label_items))

    logging.info(
        "[%s] kept %d labels for VI/JA/ZH after filename/L1 filter",
        split_name,
        len(label_items),
    )

    # Extract WAVs in parallel. Each zip-file handle is single-threaded
    # internally, so the parallelism is across zips. We use a small worker
    # pool to avoid file-descriptor pressure.
    records: list[dict[str, Any]] = []
    open_zips: dict[Path, zipfile.ZipFile] = {}

    # We must NOT do parallel reads of the same ZipFile handle (zipfile is
    # not thread-safe), so partition by source zip first, then process each
    # partition in a single worker.
    by_zip: dict[Path, list[tuple[str, dict[str, Any]]]] = collections.defaultdict(list)
    no_audio: list[tuple[str, dict[str, Any]]] = []
    for stem, d in label_items:
        entry = audio_index.get(stem)
        if entry is None:
            no_audio.append((stem, d))
            continue
        by_zip[entry[0]].append((stem, d))
    counts.label_missing_audio += len(no_audio)
    if no_audio:
        logging.warning(
            "[%s] %d labels have no matching audio in any source zip "
            "(likely corrupt/incomplete archive)",
            split_name,
            len(no_audio),
        )

    if audio_limit is not None:
        # Trim per-zip lists proportionally
        remaining = audio_limit
        trimmed: dict[Path, list[tuple[str, dict[str, Any]]]] = {}
        for zp, items in by_zip.items():
            if remaining <= 0:
                trimmed[zp] = []
                continue
            take = min(len(items), remaining)
            trimmed[zp] = items[:take]
            remaining -= take
        by_zip = trimmed

    total_to_extract = sum(len(v) for v in by_zip.values())
    logging.info(
        "[%s] %d wavs to extract across %d zip(s)",
        split_name,
        total_to_extract,
        len(by_zip),
    )

    def _worker(zip_path: Path, items: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        zf = _open_zip(zip_path)
        if zf is None:
            return out
        local_open = {zip_path: zf}
        try:
            start = time.time()
            for i, (stem, d) in enumerate(items):
                wav_path = _extract_wav(audio_index, stem, out_audio_dir, local_open)
                if wav_path is None:
                    continue
                rec = _build_record(stem, d, wav_path, split_name)
                if rec is None:
                    continue
                out.append(rec)
                if (i + 1) % 1000 == 0:
                    elapsed = time.time() - start
                    rate = (i + 1) / elapsed if elapsed > 0 else 0
                    logging.info(
                        "[%s/%s] %d/%d (%.1f/s)",
                        split_name,
                        zip_path.name,
                        i + 1,
                        len(items),
                        rate,
                    )
        finally:
            for z in local_open.values():
                z.close()
        return out

    # Run one worker per zip in parallel (each zip is independent)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_worker, zp, items): zp
            for zp, items in by_zip.items()
        }
        for fut in as_completed(futures):
            zp = futures[fut]
            try:
                worker_records = fut.result()
            except Exception as e:  # noqa: BLE001
                logging.error("worker for %s crashed: %s", zp.name, e)
                continue
            records.extend(worker_records)
            logging.info(
                "[%s] %s done: %d records produced",
                split_name,
                zp.name,
                len(worker_records),
            )

    # Count rejection reasons that _build_record returned None for.
    # We re-tally by inspecting source counts vs returned records.
    n_consumed = sum(len(items) for items in by_zip.values())
    n_kept = len(records)
    # Compute drops from canonical/empty/non-hangul. We need an exact
    # tally — re-run the cheap check on the source dicts.
    drop_empty = 0
    drop_nonhangul = 0
    for items in by_zip.values():
        for stem, d in items:
            rec_meta = d.get("RecordingMetadata") or {}
            orthographic = (rec_meta.get("orthographic") or "").strip()
            prompt = (rec_meta.get("prompt") or "").strip()
            canonical = orthographic or prompt
            if not canonical:
                drop_empty += 1
            elif not _is_hangul(canonical):
                drop_nonhangul += 1
    counts.label_empty_orthographic += drop_empty
    counts.label_non_hangul_orthographic += drop_nonhangul
    counts.label_kept += n_kept
    logging.info(
        "[%s] consumed=%d kept=%d drop_empty=%d drop_nonhangul=%d",
        split_name,
        n_consumed,
        n_kept,
        drop_empty,
        drop_nonhangul,
    )

    return records


def _index_audio_zips_uri(audio_zips: list[Path]) -> dict[str, tuple[Path, str]]:
    """Like _index_audio_zips but keeps the leading-slash form intact for URI use.

    The pronunciation-track builder writes ``zip://<abs>!/<inner>.wav`` where
    inner has no leading slash. We strip leading ``/`` here to match that
    convention so the resulting URIs are consistent across speech and
    pronunciation tracks.
    """
    index: dict[str, tuple[Path, str]] = {}
    for zp in audio_zips:
        zf = _open_zip(zp)
        if zf is None:
            continue
        try:
            for name in zf.namelist():
                if not name.endswith(".wav"):
                    continue
                base = name.lstrip("/")
                stem = base[: -len(".wav")]
                if stem in index:
                    continue
                index[stem] = (zp, base)
        finally:
            zf.close()
        logging.info(
            "[cnjp] indexed %s → %d wav stems so far", zp.name, len(index)
        )
    return index


def process_cnjp_split(
    *,
    split_name: str,
    label_zip: Path,
    audio_zips: list[Path],
    counts: Counts,
) -> list[dict[str, Any]]:
    """ZH/JA cohort builder using zip:// URI streaming (no extraction).

    Identical record schema to ``process_split``: VI-cohort records carry
    on-disk absolute ``wav`` paths, while ZH/JA records carry
    ``zip://<abs_zip>!/<inner>.wav`` URIs that downstream loaders unpack
    on-the-fly. This honors the "no audio extraction" policy required when
    integrating the cn_jp bundle, which is ~150 GB and would otherwise
    inflate disk usage drastically.
    """
    if not label_zip.exists():
        logging.warning("[%s] cn_jp label zip absent: %s", split_name, label_zip)
        return []

    logging.info("[%s] cn_jp: indexing audio zips...", split_name)
    audio_index = _index_audio_zips_uri(audio_zips)
    logging.info("[%s] cn_jp: audio index size = %d", split_name, len(audio_index))

    logging.info("[%s] cn_jp: reading labels from %s ...", split_name, label_zip.name)
    label_items: list[tuple[str, dict[str, Any]]] = []
    for stem, d in _iter_label_json(label_zip, counts=counts):
        label_items.append((stem, d))
        if len(label_items) % 10000 == 0:
            logging.info("[%s] cn_jp labels read: %d", split_name, len(label_items))
    logging.info(
        "[%s] cn_jp: %d labels kept after L1 filter (VI/JA/ZH)",
        split_name,
        len(label_items),
    )

    records: list[dict[str, Any]] = []
    no_audio = 0
    drop_empty = 0
    drop_nonhangul = 0

    for stem, d in label_items:
        entry = audio_index.get(stem)
        if entry is None:
            no_audio += 1
            continue
        zip_path, inner_name = entry
        wav_uri = f"zip://{zip_path}!/{inner_name}"

        rec_meta = d.get("RecordingMetadata") or {}
        spk_meta = d.get("SpeakerMetadata") or {}
        orthographic = (rec_meta.get("orthographic") or "").strip()
        prompt = (rec_meta.get("prompt") or "").strip()
        canonical = orthographic or prompt
        if not canonical:
            drop_empty += 1
            continue
        if not _is_hangul(canonical):
            drop_nonhangul += 1
            continue

        l1_code = _l1_from_filename(stem) or ""
        duration = rec_meta.get("RecordedTime")
        flag = None
        if isinstance(duration, (int, float)):
            if duration < 0.5:
                flag = "too_short"
            elif duration > 30:
                flag = "too_long"

        records.append(
            {
                "id": stem,
                "wav": wav_uri,
                "prompt": prompt,
                "orthographic": orthographic,
                "speaker": d.get("UserID", ""),
                "l1": spk_meta.get("language", ""),
                "l1_code": l1_code,
                "proficiency": spk_meta.get("proficiency"),
                "topik_level": spk_meta.get("topik_level"),
                "topik_score": spk_meta.get("topik_score"),
                "duration": duration,
                "split": split_name,
                "flag_filter": flag,
                "source": "aihub_l2_korean_v3_cnjp",
            }
        )

    counts.label_missing_audio += no_audio
    counts.label_empty_orthographic += drop_empty
    counts.label_non_hangul_orthographic += drop_nonhangul
    counts.label_kept += len(records)
    logging.info(
        "[%s] cn_jp consumed=%d kept=%d no_audio=%d drop_empty=%d drop_nonhangul=%d",
        split_name,
        len(label_items),
        len(records),
        no_audio,
        drop_empty,
        drop_nonhangul,
    )
    return records


def sample_check(records: list[dict[str, Any]], k: int) -> list[dict[str, Any]]:
    """Run soundfile.info() on a random k-sample for sanity. Returns rows
    of (id, declared_duration, actual_duration_or_None, samplerate_or_None).

    Supports both on-disk wav paths (VI cohort) and ``zip://<abs>!/<inner>``
    URIs (ZH/JA cohort) — the latter are read into a BytesIO buffer via
    zipfile before passing to soundfile.
    """
    import io
    import random

    rng = random.Random(20260518)
    pool = [r for r in records if r.get("flag_filter") is None]
    sample = rng.sample(pool, k=min(k, len(pool)))
    rows: list[dict[str, Any]] = []
    try:
        import soundfile as sf  # type: ignore
    except ImportError:
        logging.warning("soundfile not installed; skipping sample check")
        return rows
    for r in sample:
        info: dict[str, Any] = {
            "id": r["id"],
            "wav": r["wav"],
            "declared_duration": r.get("duration"),
            "actual_duration": None,
            "samplerate": None,
        }
        try:
            wav = r["wav"]
            if wav.startswith("zip://"):
                # Resolve and read into memory for soundfile.
                # AIHub zip entries are stored with a leading slash
                # ("/00042-...wav"), but the URI convention strips it
                # (loaders must prepend). Try both forms.
                zip_part, inner = wav[len("zip://"):].split("!/", 1)
                with zipfile.ZipFile(zip_part) as zf:
                    try:
                        raw = zf.read("/" + inner)
                    except KeyError:
                        raw = zf.read(inner)
                buf = io.BytesIO(raw)
                inf = sf.info(buf)
            else:
                inf = sf.info(wav)
            info["actual_duration"] = inf.frames / inf.samplerate if inf.samplerate else None
            info["samplerate"] = inf.samplerate
        except Exception as e:  # noqa: BLE001
            info["error"] = str(e)
        rows.append(info)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--archives-root",
        type=Path,
        default=Path("/home/j-k14a302/S14P31A302/AI/datasets"),
    )
    ap.add_argument(
        "--out-root",
        type=Path,
        default=Path("/home/j-k14a302/S14P31A302/AI/datasets/aihub_l2_korean"),
    )
    ap.add_argument(
        "--manifest",
        type=Path,
        default=Path(
            "/home/j-k14a302/S14P31A302/AI/datasets/aihub_l2_korean/manifest_speech.v2.jsonl"
        ),
    )
    ap.add_argument(
        "--max-workers", type=int, default=3,
        help="parallel zip-extractor workers (one per source zip)",
    )
    ap.add_argument(
        "--audio-limit", type=int, default=None,
        help="optional cap on wavs to extract per split (smoke test)",
    )
    ap.add_argument("--sample-check", type=int, default=5)
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument(
        "--cnjp-only",
        action="store_true",
        help="ZH/JA-only mode: read labels from cn_jp bundle, emit zip:// URI "
        "records WITHOUT extracting audio. Output goes to --manifest "
        "(does not touch VI v2 manifest).",
    )
    ap.add_argument(
        "--merge-with",
        type=Path,
        default=None,
        help="(cnjp-only mode) After writing the cn_jp manifest, also produce "
        "a merged v3 manifest at this path that concatenates the existing VI "
        "manifest (passed value) and the new cn_jp records.",
    )
    args = ap.parse_args()

    setup_logging(args.verbose)

    paths = ArchivePaths(
        asia_root=args.archives_root / "aihub-asia(without_chian_japan)",
        cn_jp_root=args.archives_root / "aihub-china_japan",
    )

    logging.info("archives root: %s", args.archives_root)
    logging.info("out root:      %s", args.out_root)
    logging.info("manifest:      %s", args.manifest)
    if args.cnjp_only:
        logging.info("mode:          cnjp-only (zip:// URI, no extraction)")

    counts = Counts()
    records: list[dict[str, Any]] = []

    if args.cnjp_only:
        # --- ZH/JA Training ---
        train_records = process_cnjp_split(
            split_name="train",
            label_zip=paths.cn_jp_train_speech_lab,
            audio_zips=paths.cn_jp_train_speech_sound_zips,
            counts=counts,
        )
        records.extend(train_records)
        # --- ZH/JA Validation ---
        val_records = process_cnjp_split(
            split_name="val",
            label_zip=paths.cn_jp_val_speech_lab,
            audio_zips=paths.cn_jp_val_speech_sound_zips,
            counts=counts,
        )
        records.extend(val_records)
    else:
        # --- Training split ---
        train_records = process_split(
            split_name="train",
            label_zip=paths.train_speech_lab,
            audio_zips=paths.train_speech_sound_zips
            + paths.cn_jp_train_speech_sound_zips,  # JA/ZH if/when labels exist
            out_audio_dir=args.out_root / "audio/train/speech",
            counts=counts,
            max_workers=args.max_workers,
            audio_limit=args.audio_limit,
        )
        records.extend(train_records)

        # --- Validation split ---
        val_records = process_split(
            split_name="val",
            label_zip=paths.val_speech_lab,
            audio_zips=paths.val_speech_sound_zips,
            out_audio_dir=args.out_root / "audio/val/speech",
            counts=counts,
            max_workers=args.max_workers,
            audio_limit=args.audio_limit,
        )
        records.extend(val_records)

    # Write manifest
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    with args.manifest.open("w") as fp:
        for r in records:
            fp.write(json.dumps(r, ensure_ascii=False) + "\n")

    logging.info("wrote %d records to %s", len(records), args.manifest)
    logging.info("counts:")
    logging.info("  label_seen:                 %d", counts.label_seen)
    logging.info("  label_unsupported_l1:       %d", counts.label_unsupported_l1)
    logging.info("  label_no_match:             %d", counts.label_no_match)
    logging.info("  label_missing_audio:        %d", counts.label_missing_audio)
    logging.info("  label_empty_orthographic:   %d", counts.label_empty_orthographic)
    logging.info("  label_non_hangul_orthographic: %d", counts.label_non_hangul_orthographic)
    logging.info("  label_kept:                 %d", counts.label_kept)

    # Sample audio check
    if args.sample_check:
        sample_rows = sample_check(records, args.sample_check)
        logging.info("sample check (%d records):", len(sample_rows))
        for s in sample_rows:
            logging.info("  %s", json.dumps(s, ensure_ascii=False))

    # Surface counts as JSON for downstream stats generator.
    # In cnjp-only mode we use a different sidecar filename so we don't
    # overwrite the v2 sidecar that documents VI counts.
    stats_blob = {
        "label_seen": counts.label_seen,
        "label_unsupported_l1": counts.label_unsupported_l1,
        "label_no_match": counts.label_no_match,
        "label_missing_audio": counts.label_missing_audio,
        "label_empty_orthographic": counts.label_empty_orthographic,
        "label_non_hangul_orthographic": counts.label_non_hangul_orthographic,
        "label_kept": counts.label_kept,
        "label_l1_dropped": dict(counts.label_l1_dropped),
    }
    sidecar_name = (
        f"{args.manifest.stem}.counts.json"
        if args.cnjp_only
        else "manifest_speech.v2.counts.json"
    )
    (args.manifest.parent / sidecar_name).write_text(
        json.dumps(stats_blob, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Optional merge step (cn_jp + existing VI → v3)
    if args.cnjp_only and args.merge_with is not None:
        if not args.merge_with.exists():
            logging.warning(
                "merge source not found, skipping merge: %s", args.merge_with
            )
        else:
            v3_path = args.manifest.parent / "manifest_speech.v3.jsonl"
            logging.info("merging %s + %s → %s", args.merge_with, args.manifest, v3_path)
            n_vi = 0
            n_cnjp = 0
            with v3_path.open("w") as fout:
                with args.merge_with.open() as fin:
                    for line in fin:
                        if not line.strip():
                            continue
                        fout.write(line)
                        n_vi += 1
                with args.manifest.open() as fin:
                    for line in fin:
                        if not line.strip():
                            continue
                        fout.write(line)
                        n_cnjp += 1
            logging.info(
                "v3 merge: VI=%d + cnjp=%d = %d total", n_vi, n_cnjp, n_vi + n_cnjp
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())

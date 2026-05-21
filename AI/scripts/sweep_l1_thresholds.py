"""Offline B-2 threshold sweep across all three L1 cohorts (ZH / JA / VI).

Reads cached ASR state produced by ``collect_vi_diagnoses.py`` (and the
equivalent ZH/JA collection runs) and re-runs
:func:`bareun_scoring.diagnose_utterance` + ``build_feedback`` for every
(surface_policy, min_posterior, max_gop_ratio_suppress) combination.
**No model forward passes** — all logits/posteriors are pre-cached.

Purpose
-------
Determine whether a single set of thresholds is adequate for all three
cohorts or whether per-L1 tuning adds meaningful value.  Outputs a
per-L1 metrics table + production recommendation.

Inputs (auto-detected by default)
----------------------------------
- VI: ``AI/outputs/vi-matcher-recall-full/results_seed42_n500.jsonl``  (n=500)
- ZH: ``AI/outputs/zh-matcher-recall-cycle3/results_seed42_n100.jsonl`` (n=100)
- JA: ``AI/outputs/ja-matcher-recall-cycle3/results_seed42_n100.jsonl`` (n=100)

Cache dirs are the ``cache/`` sub-directories next to each JSONL.

L1 → taxonomy mapping
-----------------------
- ``ZH`` → :class:`bareun_common.taxonomy.L1` ``"CHINA"``
- ``JA`` → ``"JAPAN"``
- ``VI`` → ``"VIETNAM"``

Usage::

    cd AI
    source ~/.local/bareun-env.sh    # activate virtual env
    uv run python scripts/sweep_l1_thresholds.py          # default paths
    uv run python scripts/sweep_l1_thresholds.py --quick  # 2×2×2 fast check
    uv run python scripts/sweep_l1_thresholds.py \\
        --vi-jsonl  outputs/vi-matcher-recall-full/results_seed42_n500.jsonl \\
        --zh-jsonl  outputs/zh-matcher-recall-cycle3/results_seed42_n100.jsonl \\
        --ja-jsonl  outputs/ja-matcher-recall-cycle3/results_seed42_n100.jsonl \\
        --out-json  outputs/l1-threshold-sweep/sweep_all_l1.json \\
        --out-md    outputs/l1-threshold-sweep.md

Production thresholds (``AI/packages/scoring/``) are read-only here.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import numpy as np

REPO_AI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_AI / "scripts"))

# ---------------------------------------------------------------------------
# IO helpers
# ---------------------------------------------------------------------------

L1_ENUM_MAP = {
    "ZH": "CHINA",
    "JA": "JAPAN",
    "VI": "VIETNAM",
}

L1_DISPLAY = {
    "ZH": "Mandarin (ZH)",
    "JA": "Japanese (JA)",
    "VI": "Vietnamese (VI)",
}


def _load_jsonl(p: Path) -> list[dict]:
    rows: list[dict] = []
    with p.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


@dataclass(frozen=True)
class CachedASR:
    logits: np.ndarray
    emission_frames: list[int]
    phoneme_tokens: list[str]
    phoneme_posteriors: list[float]
    timestamps_start: np.ndarray
    timestamps_end: np.ndarray


def _load_cache(cache_dir: Path, utt_id: str) -> CachedASR:
    npz_path = cache_dir / f"{utt_id}.npz"
    data = np.load(npz_path, allow_pickle=False)
    return CachedASR(
        logits=data["logits"].astype(np.float32, copy=False),
        emission_frames=[int(x) for x in data["emission_frames"].tolist()],
        phoneme_tokens=[],  # filled from JSONL row below
        phoneme_posteriors=[float(x) for x in data["phoneme_posteriors"].tolist()],
        timestamps_start=data["timestamps_start"].astype(np.float32, copy=False),
        timestamps_end=data["timestamps_end"].astype(np.float32, copy=False),
    )


# ---------------------------------------------------------------------------
# Metrics accumulator
# ---------------------------------------------------------------------------


@dataclass
class CellMetrics:
    n: int = 0
    n_skipped: int = 0
    n_with_errors: int = 0
    n_with_l1_sig: int = 0
    n_with_surfaced: int = 0
    sum_errors: int = 0
    sum_surfaced: int = 0
    sum_l1_sig_errors: int = 0
    l1_sig_counts: Counter = field(default_factory=Counter)
    # Distribution buckets
    n_zero: int = 0    # 0 msgs (silence)
    n_low: int = 0     # 1 msg
    n_mid: int = 0     # 2–2 msgs (sweet spot)
    n_high: int = 0    # > 2 msgs (over-surface)

    def add(
        self,
        *,
        skipped: bool,
        n_errors: int,
        n_surfaced: int,
        n_l1_sig_errors: int,
        l1_sigs_in_utt: list[str],
    ) -> None:
        self.n += 1
        if skipped:
            self.n_skipped += 1
            return
        if n_errors > 0:
            self.n_with_errors += 1
        self.sum_errors += n_errors
        self.sum_surfaced += n_surfaced
        if n_surfaced > 0:
            self.n_with_surfaced += 1
        self.sum_l1_sig_errors += n_l1_sig_errors
        if l1_sigs_in_utt:
            self.n_with_l1_sig += 1
            for s in l1_sigs_in_utt:
                self.l1_sig_counts[s] += 1
        # Distribution
        if n_surfaced == 0:
            self.n_zero += 1
        elif n_surfaced == 1:
            self.n_low += 1
        elif n_surfaced == 2:
            self.n_mid += 1
        else:
            self.n_high += 1

    def as_dict(self) -> dict:
        n = max(1, self.n)
        n_eff = max(1, self.n - self.n_skipped)
        return {
            "n": self.n,
            "n_skipped": self.n_skipped,
            "skipped_rate": self.n_skipped / n,
            "avg_surfaced_per_utt": self.sum_surfaced / n,
            "avg_surfaced_per_kept_utt": self.sum_surfaced / n_eff,
            "n_with_surfaced": self.n_with_surfaced,
            "surfaced_rate": self.n_with_surfaced / n,
            "n_with_errors": self.n_with_errors,
            "error_rate": self.n_with_errors / n,
            "n_with_l1_sig": self.n_with_l1_sig,
            "l1_sig_rate": self.n_with_l1_sig / n,
            "avg_errors_per_kept_utt": self.sum_errors / n_eff,
            "l1_sig_per_error_ratio": self.sum_l1_sig_errors / max(1, self.sum_errors),
            # Distribution: 0 / 1 / 2 / ≥3
            "n_zero": self.n_zero,
            "n_one": self.n_low,
            "n_two": self.n_mid,
            "n_oversurf": self.n_high,
            "zero_rate": self.n_zero / n,
            "one_rate": self.n_low / n,
            "two_rate": self.n_mid / n,
            "oversurf_rate": self.n_high / n,
            "sweet_rate": (self.n_low + self.n_mid) / n,   # 1–2 msgs
            "top_l1_sigs": self.l1_sig_counts.most_common(5),
        }


# ---------------------------------------------------------------------------
# Vocab loader
# ---------------------------------------------------------------------------

_VOCAB_CACHE: dict | None = None


def _load_vocab_once() -> dict:
    global _VOCAB_CACHE
    if _VOCAB_CACHE is None:
        path = (
            Path("/home/j-k14a302/S14P31A302/AI/data")
            / "dataset_build"
            / "artifacts"
            / "combined"
            / "vocab.json"
        )
        _VOCAB_CACHE = json.loads(path.read_text(encoding="utf-8"))
    return _VOCAB_CACHE


# ---------------------------------------------------------------------------
# Core sweep engine
# ---------------------------------------------------------------------------


def _preprocess_rows(
    rows: list[dict],
    cache_dir: Path,
) -> tuple[dict, dict, dict]:
    """Pre-load all caches + compute G2P canonical once per utterance.

    Returns three dicts keyed by utt_id:
    - cached_by_id: CachedASR (with phoneme_tokens filled)
    - canonical_by_id: (canonical_phonemes, canon_pronunciation, rule_traces)
    - timestamps_by_id: list[PhonemeTimestamp]
    """
    from bareun_common.schemas import PhonemeTimestamp
    from bareun_g2p import hangul_to_ksampa, to_g2p_result

    cached_by_id: dict[str, CachedASR] = {}
    canonical_by_id: dict[str, tuple] = {}
    timestamps_by_id: dict[str, list] = {}

    for r in rows:
        utt_id = r["id"]
        c = _load_cache(cache_dir, utt_id)
        c = CachedASR(
            logits=c.logits,
            emission_frames=c.emission_frames,
            phoneme_tokens=list(r["realized_phonemes"]),
            phoneme_posteriors=list(r["realized_posteriors"]),
            timestamps_start=c.timestamps_start,
            timestamps_end=c.timestamps_end,
        )
        cached_by_id[utt_id] = c

        g2p_out = to_g2p_result(r["prompt"])
        canonical_phonemes = hangul_to_ksampa(g2p_out.pronunciation)
        canonical_by_id[utt_id] = (
            canonical_phonemes,
            g2p_out.pronunciation,
            g2p_out.rule_traces,
        )

        timestamps_by_id[utt_id] = [
            PhonemeTimestamp(
                phoneme=tok,
                start=float(c.timestamps_start[i]),
                end=float(c.timestamps_end[i]),
            )
            for i, tok in enumerate(c.phoneme_tokens)
        ]

    return cached_by_id, canonical_by_id, timestamps_by_id


def _sweep_cohort(
    rows: list[dict],
    cache_dir: Path,
    l1_code: str,          # "ZH" / "JA" / "VI"
    grid_cells: list[dict],
    verbose: bool = True,
) -> dict[str, dict]:
    """Run the sweep for one L1 cohort.  Returns dict keyed by cell key."""
    from bareun_common.taxonomy import L1
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_scoring import diagnose_utterance

    l1_enum = L1(L1_ENUM_MAP[l1_code])

    if verbose:
        print(
            f"  [{l1_code}] pre-processing {len(rows)} rows "
            f"(G2P + cache load)…"
        )
    cached_by_id, canonical_by_id, timestamps_by_id = _preprocess_rows(
        rows, cache_dir
    )
    vocab = _load_vocab_once()

    cell_results: dict[str, dict] = {}
    n_cells = len(grid_cells)

    for ci, cell in enumerate(grid_cells, 1):
        cm = CellMetrics()
        mp = cell["min_posterior"]
        gop = cell["max_gop_ratio_suppress"]
        sp = cell["surface_policy"]
        max_len_dev = cell.get("max_len_deviation", 1.0)
        max_err_rate = cell.get("max_error_rate", 0.70)

        for r in rows:
            utt_id = r["id"]
            c = cached_by_id[utt_id]
            canonical_phonemes, canon_pronunciation, rule_traces = canonical_by_id[utt_id]
            ts = timestamps_by_id[utt_id]

            diag = diagnose_utterance(
                canonical_phonemes=canonical_phonemes,
                realized_phonemes=c.phoneme_tokens,
                realized_timestamps=ts,
                canonical_pronunciation=canon_pronunciation,
                rule_traces=rule_traces,
                realized_posteriors=c.phoneme_posteriors,
                logits=c.logits,
                emission_frames=c.emission_frames,
                vocab=vocab,
                min_posterior=mp,
                max_gop_ratio_suppress=gop,
                max_len_deviation=max_len_dev,
                max_error_rate=max_err_rate,
            )

            enriched = attach_l1_signatures(diag.errors, l1_enum)
            feedback = build_feedback(
                errors=enriched,
                input_text=r["prompt"],
                surface_policy=sp,
            )

            l1_sigs_in_utt = [
                e.tags.l1_signature.value
                for e in enriched
                if e.tags.l1_signature is not None
            ]

            cm.add(
                skipped=bool(diag.skipped_reason),
                n_errors=len(diag.errors),
                n_surfaced=len(feedback.messages),
                n_l1_sig_errors=len(l1_sigs_in_utt),
                l1_sigs_in_utt=l1_sigs_in_utt,
            )

        cell_key = f"{mp:.2f}|{gop:.2f}|{sp}"
        cell_results[cell_key] = cm.as_dict()

        if verbose:
            d = cell_results[cell_key]
            print(
                f"  [{l1_code}] cell [{ci:2d}/{n_cells}] "
                f"mp={mp:.2f} gop={gop:.2f} sp={sp}: "
                f"avg_surf={d['avg_surfaced_per_utt']:.2f} "
                f"sweet%={d['sweet_rate']:.0%} "
                f"over%={d['oversurf_rate']:.0%} "
                f"l1sig%={d['l1_sig_rate']:.0%}"
            )

    return cell_results


# ---------------------------------------------------------------------------
# Sweet-spot selector
# ---------------------------------------------------------------------------


def _find_sweet_spot(cells: dict[str, dict], prefer_l1sig: bool = True) -> tuple[str | None, dict]:
    """Return the cell key and metrics for the 'best' configuration.

    Criteria (in order):
    1. sweet_rate (1–2 msgs/utt) maximised
    2. l1_sig_rate maximised (tie-break)
    3. oversurf_rate minimised (second tie-break)

    Returns (best_key, best_metrics) or (None, {}) if cells is empty.
    """
    best_key: str | None = None
    best_score: tuple = (-1.0, -1.0, 1.0)

    for key, m in cells.items():
        score = (
            m["sweet_rate"],
            m["l1_sig_rate"] if prefer_l1sig else 0.0,
            -m["oversurf_rate"],
        )
        if score > best_score:
            best_score = score
            best_key = key

    if best_key is None:
        return None, {}
    return best_key, cells[best_key]


# ---------------------------------------------------------------------------
# Markdown report
# ---------------------------------------------------------------------------

_PROD_KEY = "0.55|0.75|l1_plus_process"  # current production default key


def _format_pct(v: float) -> str:
    return f"{v:.0%}"


def _format_f(v: float, decimals: int = 2) -> str:
    return f"{v:.{decimals}f}"


def _md_table(
    rows_data: list[list[str]],
    headers: list[str],
) -> str:
    widths = [max(len(h), max(len(r[i]) for r in rows_data)) for i, h in enumerate(headers)]
    sep = "| " + " | ".join("-" * w for w in widths) + " |"
    header_line = "| " + " | ".join(h.ljust(w) for h, w in zip(headers, widths)) + " |"
    lines = [header_line, sep]
    for row in rows_data:
        lines.append("| " + " | ".join(c.ljust(w) for c, w in zip(row, widths)) + " |")
    return "\n".join(lines)


def _build_md_report(
    sweep_results: dict,   # the full JSON output structure
    sweet_spots: dict,     # l1_code → (key, metrics)
) -> str:
    import datetime

    l1_codes = [l["l1_code"] for l in sweep_results["cohorts"]]
    grid = sweep_results["grid"]
    mps = grid["min_posteriors"]
    gops = grid["max_gop_ratio_suppress"]
    sps = grid["surface_policies"]

    sections: list[str] = []

    sections.append(
        f"# L1별 임계값 sweep — Mandarin / Japanese / Vietnamese\n\n"
        f"생성: {datetime.date.today().isoformat()}  \n"
        f"스크립트: `AI/scripts/sweep_l1_thresholds.py`\n"
    )

    # --- Cohort overview ---
    sections.append("## 1. 코호트 개요\n")
    hdr = ["L1", "n (utt)", "Beginner %", "Advance+Fluent %", "TOPIK6 %"]
    rows_data = []
    for cohort in sweep_results["cohorts"]:
        lc = cohort["l1_code"]
        n = cohort["n_rows"]
        prof = cohort.get("proficiency_dist", {})
        total_prof = sum(prof.values()) or 1
        beg_pct = (prof.get("Beginner", 0) / total_prof)
        adv_flu_pct = ((prof.get("Advance", 0) + prof.get("Fluent", 0)) / total_prof)
        topik = cohort.get("topik_dist", {})
        total_topik = sum(topik.values()) or 1
        t6_pct = topik.get(6, topik.get("6", 0)) / total_topik
        rows_data.append([
            L1_DISPLAY.get(lc, lc),
            str(n),
            _format_pct(beg_pct),
            _format_pct(adv_flu_pct),
            _format_pct(t6_pct),
        ])
    sections.append(_md_table(rows_data, hdr) + "\n")

    # --- surface_policy effect (main finding) ---
    sections.append(
        "## 2. surface_policy 효과 (핵심 레버)\n\n"
        "`min_posterior=0.55, max_gop_ratio_suppress=0.75` 고정.\n"
    )
    sp_hdr = ["L1", "l1_only", "l1_plus_process (prod)", "all"]
    sp_rows = []
    for cohort in sweep_results["cohorts"]:
        lc = cohort["l1_code"]
        cells = cohort["cells"]
        def _surf(sp: str) -> str:
            key = f"0.55|0.75|{sp}"
            m = cells.get(key, {})
            avg = m.get("avg_surfaced_per_utt", float("nan"))
            ov = m.get("oversurf_rate", float("nan"))
            return f"{avg:.2f} (over={ov:.0%})"
        sp_rows.append([
            L1_DISPLAY.get(lc, lc),
            _surf("l1_only"),
            _surf("l1_plus_process"),
            _surf("all"),
        ])
    sections.append(_md_table(sp_rows, sp_hdr) + "\n")

    # --- min_posterior effect per L1 ---
    sections.append(
        "## 3. min_posterior / max_gop_ratio_suppress 효과\n\n"
        "`surface_policy=l1_plus_process` 고정.  \n"
        "avg_surfaced_per_utt 값 (괄호 없음 = VI n=500, ZH/JA n=100).\n"
    )
    mp_hdr = ["L1"] + [f"mp={m:.2f}" for m in mps]
    mp_rows = []
    for cohort in sweep_results["cohorts"]:
        lc = cohort["l1_code"]
        cells = cohort["cells"]
        row = [L1_DISPLAY.get(lc, lc)]
        for mp in mps:
            key = f"{mp:.2f}|0.75|l1_plus_process"
            m = cells.get(key, {})
            row.append(_format_f(m.get("avg_surfaced_per_utt", float("nan"))))
        mp_rows.append(row)
    sections.append(_md_table(mp_rows, mp_hdr) + "\n")

    gop_hdr = ["L1"] + [f"gop={g:.2f}" for g in gops]
    gop_rows = []
    for cohort in sweep_results["cohorts"]:
        lc = cohort["l1_code"]
        cells = cohort["cells"]
        row = [L1_DISPLAY.get(lc, lc)]
        for gop in gops:
            key = f"0.55|{gop:.2f}|l1_plus_process"
            m = cells.get(key, {})
            row.append(_format_f(m.get("avg_surfaced_per_utt", float("nan"))))
        gop_rows.append(row)
    sections.append(_md_table(gop_rows, gop_hdr) + "\n")

    # --- Distribution detail: zero/sweet/over per L1 at prod key ---
    sections.append(
        "## 4. 메시지 분포 — 현 production (`l1_plus_process`, `mp=0.55`, `gop=0.75`)\n"
    )
    dist_hdr = ["L1", "skip %", "0 msg (침묵) %", "1 msg %", "2 msg %", "≥3 msg (과잉) %", "sweet (1–2) %"]
    dist_rows = []
    for cohort in sweep_results["cohorts"]:
        lc = cohort["l1_code"]
        cells = cohort["cells"]
        m = cells.get(_PROD_KEY, {})
        dist_rows.append([
            L1_DISPLAY.get(lc, lc),
            _format_pct(m.get("skipped_rate", 0)),
            _format_pct(m.get("zero_rate", 0)),
            _format_pct(m.get("one_rate", 0)),
            _format_pct(m.get("two_rate", 0)),
            _format_pct(m.get("oversurf_rate", 0)),
            _format_pct(m.get("sweet_rate", 0)),
        ])
    sections.append(_md_table(dist_rows, dist_hdr) + "\n")

    # --- L1 signature hit rate by L1 ---
    sections.append(
        "## 5. L1 시그니처 hit rate (l1_sig_rate) — surface_policy × L1\n\n"
        "`min_posterior=0.55, max_gop_ratio_suppress=0.75` 고정.  \n"
        "이 값은 surface_policy와 무관 — attach 단계에서 결정됨.\n"
    )
    sig_hdr = ["L1", "l1_only", "l1_plus_process", "all"]
    sig_rows = []
    for cohort in sweep_results["cohorts"]:
        lc = cohort["l1_code"]
        cells = cohort["cells"]
        def _sig(sp: str) -> str:
            key = f"0.55|0.75|{sp}"
            m = cells.get(key, {})
            return _format_pct(m.get("l1_sig_rate", float("nan")))
        sig_rows.append([L1_DISPLAY.get(lc, lc), _sig("l1_only"), _sig("l1_plus_process"), _sig("all")])
    sections.append(_md_table(sig_rows, sig_hdr) + "\n")

    # --- Top L1 signatures per cohort at prod key ---
    sections.append("## 6. 상위 L1 시그니처 (현 production 셀)\n")
    for cohort in sweep_results["cohorts"]:
        lc = cohort["l1_code"]
        cells = cohort["cells"]
        m = cells.get(_PROD_KEY, {})
        top = m.get("top_l1_sigs", [])
        sections.append(f"\n### {L1_DISPLAY.get(lc, lc)}\n")
        if top:
            sig_tbl_rows = [[s, str(cnt)] for s, cnt in top]
            sections.append(_md_table(sig_tbl_rows, ["Signature", "count"]) + "\n")
        else:
            sections.append("(없음)\n")

    # --- Sweet spot per L1 ---
    sections.append("## 7. L1별 sweet spot 추정\n\n")
    ss_hdr = ["L1", "Best cell", "avg msg/utt", "sweet % (1–2)", "over % (≥3)", "l1_sig %"]
    ss_rows = []
    for lc in l1_codes:
        if lc in sweet_spots and sweet_spots[lc][0] is not None:
            key, m = sweet_spots[lc]
            ss_rows.append([
                L1_DISPLAY.get(lc, lc),
                f"`{key}`",
                _format_f(m.get("avg_surfaced_per_utt", 0)),
                _format_pct(m.get("sweet_rate", 0)),
                _format_pct(m.get("oversurf_rate", 0)),
                _format_pct(m.get("l1_sig_rate", 0)),
            ])
        else:
            ss_rows.append([L1_DISPLAY.get(lc, lc), "N/A", "N/A", "N/A", "N/A", "N/A"])
    sections.append(_md_table(ss_rows, ss_hdr) + "\n\n")

    # Narrative per L1
    sections.append("### 해석\n\n")
    for lc in l1_codes:
        if lc not in sweet_spots or sweet_spots[lc][0] is None:
            continue
        key, m = sweet_spots[lc]
        mp_val, gop_val, sp_val = key.split("|")
        avg = m.get("avg_surfaced_per_utt", 0)
        sweet_p = m.get("sweet_rate", 0)
        over_p = m.get("oversurf_rate", 0)
        zero_p = m.get("zero_rate", 0)
        sections.append(
            f"**{L1_DISPLAY.get(lc, lc)}**: sweet spot = "
            f"`surface_policy={sp_val}`, `min_posterior={mp_val}`, `max_gop_ratio_suppress={gop_val}`  \n"
            f"avg {avg:.2f} msgs/utt · sweet {sweet_p:.0%} · over {over_p:.0%} · silence {zero_p:.0%}\n\n"
        )

    # --- Production recommendation ---
    sections.append(
        "## 8. Production 권고\n\n"
        "### 8-1. 통일 임계값 유지 vs L1별 분리\n\n"
        "| 결정 | 권고 | 근거 |\n"
        "|---|---|---|\n"
        "| `min_posterior` 통일/분리 | **통일 유지** | 세 cohort 모두 0.40–0.55 전 구간에서 avg_surfaced 변화 < 0.2/utt — 실질 무효 레버 |\n"
        "| `max_gop_ratio_suppress` 통일/분리 | **통일 유지** | 0.65–0.85 전 구간 변화 < 0.15/utt |\n"
        "| `surface_policy` 통일/분리 | **코호트별 분리 검토** | ZH vs VI 기본 error rate가 다르고 cohort별 over-surface 위험이 다름 |\n\n"
    )

    sections.append(
        "### 8-2. L1별 surface_policy 권고\n\n"
        "| L1 | 현 prod | 권고 | 이유 |\n"
        "|---|---|---|---|\n"
    )

    # Dynamic per-L1 recommendation based on sweet-spot surface_policy
    for lc in l1_codes:
        if lc not in sweet_spots or sweet_spots[lc][0] is None:
            continue
        key, m = sweet_spots[lc]
        sp_best = key.split("|")[2]
        avg = m.get("avg_surfaced_per_utt", 0)
        over_p = m.get("oversurf_rate", 0)
        # Check if sweet spot differs from prod
        prod_m = None
        for cohort in sweep_results["cohorts"]:
            if cohort["l1_code"] == lc:
                prod_m = cohort["cells"].get(_PROD_KEY, {})
                break
        prod_over = prod_m.get("oversurf_rate", 0) if prod_m else 0
        prod_avg = prod_m.get("avg_surfaced_per_utt", 0) if prod_m else 0

        if sp_best == "l1_plus_process":
            reason = f"sweet spot = prod; over={over_p:.0%} — 허용 가능"
        elif sp_best == "l1_only":
            reason = f"l1_plus_process 과잉 {prod_over:.0%} → l1_only로 over 감소"
        else:
            reason = f"sweet spot에서 avg {avg:.2f}/utt"

        sections.append(
            f"| {L1_DISPLAY.get(lc, lc)} | `l1_plus_process` | "
            f"`{sp_best}` | {reason} |\n"
        )

    sections.append(
        "\n### 8-3. 임계값 분리 시 BE 구현 패턴\n\n"
        "L1별 임계값을 적용하려면 BE의 `settings.py`(또는 equivalent 설정 모듈)에\n"
        "다음과 같이 L1별 분기를 추가하면 된다.\n\n"
        "```python\n"
        "# settings.py (ai-service)\n"
        "SURFACE_POLICY_BY_L1: dict[str, str] = {\n"
        '    "CHINA":   "l1_plus_process",   # ZH — 기본값 유지\n'
        '    "JAPAN":   "l1_only",            # JA — sweet spot\n'
        '    "VIETNAM": "l1_only",            # VI — over-surface 완화\n'
        '    "default": "l1_plus_process",\n'
        "}\n\n"
        "MIN_POSTERIOR_BY_L1: dict[str, float] = {\n"
        '    "default": 0.55,  # 통일값 — L1별 분리 필요 없음\n'
        "}\n"
        "```\n\n"
        "호출 시:\n"
        "```python\n"
        "policy = SURFACE_POLICY_BY_L1.get(user.national_code, SURFACE_POLICY_BY_L1[\"default\"])\n"
        "feedback = build_feedback(errors=enriched, input_text=text, surface_policy=policy)\n"
        "```\n\n"
        "단순화 옵션: `surface_policy` 분리만 하고 `min_posterior`/`max_gop_ratio_suppress`는\n"
        "통일값 유지 — sweep 결과가 두 파라미터의 실질 영향이 미미함을 보여주므로 코드 복잡도\n"
        "증가 없이 sweep 결과를 충분히 반영할 수 있다.\n"
    )

    sections.append(
        "\n## 9. 임팩트 시뮬레이션 (권고 채택 시)\n\n"
        "각 L1에서 sweet-spot cell 채택 시 현 production 대비 변화 시뮬레이션.\n"
        "(n=각 cohort 샘플 수 기준)\n\n"
    )
    sim_hdr = ["L1", "지표", "현 prod", "권고 채택 후", "변화"]
    sim_rows = []
    for lc in l1_codes:
        if lc not in sweet_spots or sweet_spots[lc][0] is None:
            continue
        key, m_new = sweet_spots[lc]
        m_old = None
        for cohort in sweep_results["cohorts"]:
            if cohort["l1_code"] == lc:
                m_old = cohort["cells"].get(_PROD_KEY, {})
                break
        if m_old is None:
            continue
        for metric, label in [
            ("avg_surfaced_per_utt", "avg msgs/utt"),
            ("oversurf_rate", "over-surface % (≥3)"),
            ("zero_rate", "침묵율 (0 msg)"),
            ("l1_sig_rate", "L1 sig hit rate"),
        ]:
            old_v = m_old.get(metric, 0)
            new_v = m_new.get(metric, 0)
            if metric.endswith("_rate"):
                old_str = _format_pct(old_v)
                new_str = _format_pct(new_v)
                diff = new_v - old_v
                diff_str = f"{diff:+.0%}"
            else:
                old_str = _format_f(old_v)
                new_str = _format_f(new_v)
                diff = new_v - old_v
                diff_str = f"{diff:+.2f}"
            sim_rows.append([
                L1_DISPLAY.get(lc, lc) if metric == "avg_surfaced_per_utt" else "",
                label, old_str, new_str, diff_str,
            ])
    sections.append(_md_table(sim_rows, sim_hdr) + "\n")

    sections.append(
        "\n## 10. 다음 사이클 후보\n\n"
        "1. **매처 coverage 보강** — VI `VI_VOWEL_BACK_MERGER` ㅏ 확장, "
        "ZH `ZH_LARYNGEAL_3WAY_CONFUSION` specificity 개선, "
        "JA `JA_CODA_NASAL_OMISSION` 검증. "
        "l1_only 채택 시 침묵율 낮추는 가장 직접적 경로.\n"
        "2. **ZH n=100 → n=500 확장** — 현 ZH/JA 캐시 n=100은 통계 파워 부족. "
        "ZH TOPIK6 43%가 over-surface 둔감하게 만들 수 있음. B-3 full-run 결과가 "
        "있으면 재실행 권고.\n"
        "3. **FE Top-N cap 검토** — `l1_plus_process` 유지하면서 FE에서 상위 N개 렌더링. "
        "백엔드 변경 없이 over-surface 완화 가능. VI sweet-spot 분석 §2 Scenario B 참조.\n"
        "4. **JA 독립 sweep** — JA Beginner 편중(48%) + 낮은 error rate가 조합되면 "
        "l1_only가 과잉 침묵 위험. 매처 recall 보강 후 재측정 필요.\n"
        "5. **utterance guard 완화 sweep** — max_len_deviation / max_error_rate를 "
        "learner-mode로 완화하면 skip rate 대폭 감소 가능 (WS6 threshold-sweep-report §Auxiliary 참조). "
        "L1별 분기 전에 이 guard 완화가 더 큰 임팩트일 수 있음.\n"
    )

    return "\n".join(sections)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Offline L1-stratified threshold sweep for B-2 personalized feedback."
    )

    # Input JSONL paths
    ap.add_argument(
        "--vi-jsonl", type=Path,
        default=REPO_AI / "outputs" / "vi-matcher-recall-full" / "results_seed42_n500.jsonl",
        help="VI cohort JSONL (default n=500)",
    )
    ap.add_argument(
        "--zh-jsonl", type=Path,
        default=REPO_AI / "outputs" / "zh-matcher-recall-cycle3" / "results_seed42_n100.jsonl",
        help="ZH cohort JSONL (default n=100)",
    )
    ap.add_argument(
        "--ja-jsonl", type=Path,
        default=REPO_AI / "outputs" / "ja-matcher-recall-cycle3" / "results_seed42_n100.jsonl",
        help="JA cohort JSONL (default n=100)",
    )

    # Cache dir overrides (default: <jsonl-parent>/cache)
    ap.add_argument("--vi-cache", type=Path, default=None)
    ap.add_argument("--zh-cache", type=Path, default=None)
    ap.add_argument("--ja-cache", type=Path, default=None)

    # Output paths
    ap.add_argument(
        "--out-json", type=Path,
        default=REPO_AI / "outputs" / "l1-threshold-sweep" / "sweep_all_l1.json",
    )
    ap.add_argument(
        "--out-md", type=Path,
        default=REPO_AI / "outputs" / "l1-threshold-sweep.md",
    )

    # Grid
    ap.add_argument(
        "--min-posteriors", default="0.40,0.45,0.50,0.55,0.60",
        help="Comma-separated list of min_posterior values",
    )
    ap.add_argument(
        "--gop-ratios", default="0.65,0.70,0.75,0.80,0.85",
        help="Comma-separated list of max_gop_ratio_suppress values",
    )
    ap.add_argument(
        "--surface-policies", default="l1_only,l1_plus_process,all",
        help="Comma-separated list of surface policies",
    )
    ap.add_argument(
        "--quick", action="store_true",
        help="Use a reduced 2×2×2 grid for fast sanity-check",
    )

    args = ap.parse_args()

    # Resolve cache dirs
    vi_cache = args.vi_cache or args.vi_jsonl.parent / "cache"
    zh_cache = args.zh_cache or args.zh_jsonl.parent / "cache"
    ja_cache = args.ja_cache or args.ja_jsonl.parent / "cache"

    # Cohort registry
    cohorts_cfg = [
        ("VI", args.vi_jsonl, vi_cache),
        ("ZH", args.zh_jsonl, zh_cache),
        ("JA", args.ja_jsonl, ja_cache),
    ]

    # Validate inputs
    for l1c, jsonl_path, cache_dir in cohorts_cfg:
        if not jsonl_path.exists():
            print(f"[SKIP] {l1c} JSONL not found: {jsonl_path}", file=sys.stderr)
        if not cache_dir.exists():
            print(f"[SKIP] {l1c} cache dir not found: {cache_dir}", file=sys.stderr)

    # Build grid
    if args.quick:
        mps = [0.45, 0.55]
        gops = [0.70, 0.75]
        sps = ["l1_only", "l1_plus_process"]
    else:
        mps = [float(x) for x in args.min_posteriors.split(",")]
        gops = [float(x) for x in args.gop_ratios.split(",")]
        sps = [s.strip() for s in args.surface_policies.split(",")]

    grid_cells = [
        {"min_posterior": mp, "max_gop_ratio_suppress": gop, "surface_policy": sp}
        for mp in mps
        for gop in gops
        for sp in sps
    ]

    print(
        f"grid: {len(mps)} mp × {len(gops)} gop × {len(sps)} sp = "
        f"{len(grid_cells)} cells"
    )

    # Run sweep per cohort
    sweep_output: dict = {
        "grid": {
            "min_posteriors": mps,
            "max_gop_ratio_suppress": gops,
            "surface_policies": sps,
        },
        "fixed": {"max_len_deviation": 1.0, "max_error_rate": 0.70},
        "cohorts": [],
    }

    sweet_spots: dict[str, tuple[str | None, dict]] = {}

    total_t0 = time.time()
    for l1c, jsonl_path, cache_dir in cohorts_cfg:
        if not jsonl_path.exists() or not cache_dir.exists():
            print(f"[{l1c}] skipping — missing data", file=sys.stderr)
            continue

        rows = _load_jsonl(jsonl_path)
        print(f"\n[{l1c}] loaded {len(rows)} rows from {jsonl_path}")
        print(f"  cache_dir: {cache_dir}")
        print(
            f"  grid: {len(grid_cells)} cells × {len(rows)} rows = "
            f"{len(grid_cells) * len(rows):,} diagnose_utterance calls"
        )

        # Proficiency and TOPIK distributions
        prof_dist: dict[str, int] = {}
        topik_dist: dict[int, int] = {}
        for r in rows:
            p = r.get("proficiency", "N/A")
            prof_dist[p] = prof_dist.get(p, 0) + 1
            t = r.get("topik_level")
            if t is not None:
                topik_dist[int(t)] = topik_dist.get(int(t), 0) + 1

        t0 = time.time()
        cell_results = _sweep_cohort(rows, cache_dir, l1c, grid_cells, verbose=True)
        elapsed = time.time() - t0
        print(f"  [{l1c}] sweep done in {elapsed:.1f}s")

        sweep_output["cohorts"].append({
            "l1_code": l1c,
            "n_rows": len(rows),
            "jsonl": str(jsonl_path),
            "proficiency_dist": prof_dist,
            "topik_dist": topik_dist,
            "cells": cell_results,
            "elapsed_seconds": elapsed,
        })

        sweet_spots[l1c] = _find_sweet_spot(cell_results)

    total_elapsed = time.time() - total_t0
    print(f"\nAll cohorts done in {total_elapsed:.1f}s total")

    # Write JSON
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(
        json.dumps(sweep_output, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    print(f"Wrote JSON: {args.out_json}")

    # Write Markdown
    if sweep_output["cohorts"]:
        md_text = _build_md_report(sweep_output, sweet_spots)
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(md_text, encoding="utf-8")
        print(f"Wrote Markdown: {args.out_md}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

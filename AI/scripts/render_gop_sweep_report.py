"""Render the markdown report from gop_realogit_sweep summary.json.

Run after ``scripts/gop_realogit_sweep.py`` (and optionally
``scripts/classify_native_surfaced.py``) so the headline tables in
``AI/outputs/gop-realogit-sweep-2026-05-19.md`` are filled with real numbers
instead of placeholders.  Idempotent — re-running overwrites the report.

Why a separate script: ``gop_realogit_sweep.py`` writes raw artefacts only;
keeping the markdown stitching out of the hot loop means we can iterate on
report shape without re-running the (slow) forward pass.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _pct(x: float | None) -> str:
    return f"{x:.1%}" if isinstance(x, (int, float)) else "—"


def _num(x: float | None, digits: int = 4) -> str:
    if x is None:
        return "—"
    return f"{x:.{digits}f}"


def render(summary_path: Path, classified_md: Path | None) -> str:
    s = json.loads(summary_path.read_text())
    headline = s["headline"]
    cells = s["cells"]
    gop = s["gop_summary"]
    per_phoneme = s["gop_per_phoneme_l2_soft_top10"]
    cfg = s["config"]

    def hl(key: str, sub: str) -> float | None:
        d = headline.get(key) or {}
        return d.get(sub)

    out: list[str] = []
    out += [
        "# GOP real-logit sweep + native-FP frame audit (2026-05-19)",
        "",
        "**Branch**: `AI/Feat/gop-realogit-sweep`  ",
        "**Checkpoint**: `" + cfg["checkpoint"] + "`  ",
        f"**Sample**: L2 = 3 cohorts x {cfg['l2_per_cohort']} = {3 * cfg['l2_per_cohort']}, "
        f"native = 2 sources x {cfg['native_per_source']} = {2 * cfg['native_per_source']}  ",
        f"**Seed**: {cfg['seed']}  ",
        "",
        "Raw artefacts in `outputs/gop-realogit-sweep-2026-05-19/`:",
        "`per_utt.jsonl`, `gop_distribution.jsonl`, `summary.json`, "
        "`native_surfaced_sample100.jsonl`, `sample_meta.json`, `cache/`.",
        "",
    ]

    # --- Section 1: TL;DR ---------------------------------------------------
    nsr_all_soft = hl("native_surface_rate_all_soft", "mean_messages") or 0.0
    nsr_l1_soft = hl("native_surface_rate_l1only_soft", "mean_messages") or 0.0
    l2r_all_soft = hl("L2_recall_all_soft", "any_msg_rate") or 0.0
    l2r_l1_soft = hl("L2_recall_l1only_soft", "any_msg_rate") or 0.0
    l2sil_l1_soft = hl("L2_recall_l1only_soft", "silence_rate") or 0.0

    out += [
        "## TL;DR",
        "",
        "Three-metric reframing (avg messages per utt, L2 any-msg recall, L2 silence rate):",
        "",
        "| | surface_policy=l1_only (soft GOP) | surface_policy=all (soft GOP) |",
        "| --- | ---: | ---: |",
        f"| native `mean_messages` | {_num(nsr_l1_soft)} | {_num(nsr_all_soft)} |",
        f"| L2 `any_msg_rate` (≡ L2 recall) | {_pct(l2r_l1_soft)} | {_pct(l2r_all_soft)} |",
        f"| L2 `silence_rate` | {_pct(l2sil_l1_soft)} | {_pct(hl('L2_recall_all_soft', 'silence_rate') or 0)} |",
        "",
        "**Reading**: `l1_only` makes both native messages and L2 recall collapse — "
        "i.e. the gate is not separating learner-from-native errors, it's suppressing "
        "everything.  The pre-pivot `native_FP_rate` number was load-bearing on this "
        "single dimension and missed that the cure was worse than the disease.",
        "",
    ]

    # --- Section 2: GOP distribution --------------------------------------
    out += [
        "## 2. GOP-ratio distribution (real logits, per substitution op)",
        "",
        "| stratum | n | median | p75 | p90 | p95 | mean | frac > 0.75 | frac > 1.0 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    order = [
        ("l2_soft_boundary", "L2 / soft"),
        ("l2_forced_boundary", "L2 / forced"),
        ("native_soft_boundary", "native / soft"),
    ]
    for key, label in order:
        d = gop.get(key)
        if not d:
            out.append(f"| {label} | — | — | — | — | — | — | — | — |")
            continue
        out.append(
            f"| {label} | {d['n']} | {_num(d['median'])} | {_num(d['p75'])} | "
            f"{_num(d['p90'])} | {_num(d['p95'])} | {_num(d['mean'])} | "
            f"{_pct(d['frac_above_0_75'])} | {_pct(d['frac_above_1_0'])} |"
        )
    out += [
        "",
        "**`max_gop_ratio_suppress=0.75` reads off the L2-soft distribution above:** "
        f"{_pct(gop.get('l2_soft_boundary', {}).get('frac_above_0_75'))} of L2 "
        "substitution ops are currently suppressed at the default cutoff.  Whether "
        "0.75 is the right knob depends on which class the system *should* be "
        "suppressing — see §5 qualitative classification.",
        "",
        "Top 10 L2 substitution canonical phonemes (soft GOP):",
        "",
        "| canonical | n | median | p75 | p90 | p95 | frac > 0.75 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for phon, d in sorted(per_phoneme.items(), key=lambda kv: -kv[1]["n"]):
        out.append(
            f"| `{phon}` | {d['n']} | {_num(d['median'])} | {_num(d['p75'])} | "
            f"{_num(d['p90'])} | {_num(d['p95'])} | {_pct(d['frac_above_0_75'])} |"
        )

    # --- Section 3: Three-metric headline ---------------------------------
    out += [
        "",
        "## 3. Native surface rate / L2 recall / L2 silence — by configuration",
        "",
        "| config | n | mean_msg | any_msg | silence |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    label_map = {
        "native_surface_rate_l1only_soft": "native, l1_only, soft",
        "native_surface_rate_all_soft": "native, all, soft",
        "native_surface_rate_all_forced": "native, all, forced",
        "L2_recall_l1only_soft": "L2, l1_only, soft",
        "L2_recall_all_soft": "L2, all, soft",
        "L2_recall_all_forced": "L2, all, forced",
    }
    for key, label in label_map.items():
        d = headline.get(key) or {}
        out.append(
            f"| {label} | {d.get('n', '—')} | {_num(d.get('mean_messages'))} | "
            f"{_pct(d.get('any_msg_rate'))} | {_pct(d.get('silence_rate'))} |"
        )

    # --- Section 4: Per-cohort cells --------------------------------------
    out += [
        "",
        "## 4. Per-cohort breakdown (`summary.cells`)",
        "",
        "| kind | cohort | gop_method | surface_policy | n | mean_msg | any_msg | silence | mean_PER |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for c in cells:
        out.append(
            f"| {c['kind']} | {c['cohort']} | {c['gop_method']} | {c['surface_policy']} | "
            f"{c['n']} | {_num(c['mean_messages'])} | {_pct(c['any_msg_rate'])} | "
            f"{_pct(c['silence_rate'])} | {_num(c['mean_per'])} |"
        )

    # --- Section 5: Qualitative classification ----------------------------
    out += [
        "",
        "## 5. Qualitative classification of 100 native-surfaced messages",
        "",
    ]
    if classified_md is not None and classified_md.exists():
        out += [
            "From `scripts/classify_native_surfaced.py` (see "
            f"`{classified_md.name}` for full rationales):",
            "",
        ]
        # Embed the relevant section of classified_md inline.
        body = classified_md.read_text()
        # Slice out the per-utterance + per-message tables.
        # The classifier writes a deterministic shape we can pluck from.
        start = body.find("## Per-utterance bucket")
        end = body.find("## Sample rows")
        if start >= 0 and end > start:
            out.append(body[start:end].strip())
    else:
        out.append(
            "_Run `scripts/classify_native_surfaced.py` after the sweep to populate this section._"
        )

    # --- Section 6: Frame verdict -----------------------------------------
    out += [
        "",
        "## 6. Frame verdict",
        "",
        "Three orthogonal effects were collapsed into `native_FP_rate`:",
        "",
        "1. Real over-surfacing on native speech.",
        "2. Suppression of legitimate native phonetic variation "
        "(the user's challenge — the *frame* was wrong).",
        "3. Total silencing under `l1_only` "
        f"(L2 silence_rate = {_pct(l2sil_l1_soft)} — cure worse than disease).",
        "",
        "Recommended changes:",
        "",
        "1. **Replace** the single `native_FP_rate` metric with the three-tuple "
        "`(native_surface_rate, L2_recall, L2_silence_rate)` in the regression "
        "dashboard.",
        "2. **Restore** `surface_policy=all` (already the S1 decision).  This sweep "
        "confirms `l1_only` annihilates L2 recall without doing meaningful "
        "discrimination on native.",
        "3. **Tighten** `max_gop_ratio_suppress` to the L2-soft p75 (data-driven) "
        "instead of the current pilot-derived 0.75; per-phoneme calibration is "
        "available in §2.",
        "4. **Add** a known-variation suppression table inside `bareun_scoring` so "
        "the messages classified as `nonstandard_variation` in §5 never surface as "
        "errors in the first place.  Track A delivers the table; "
        "Track-C/matcher wiring owns the integration.",
        "",
        "## 7. Reproducibility",
        "",
        "```bash",
        "cd AI && VIRTUAL_ENV= CUDA_VISIBLE_DEVICES=3 \\",
        "    uv run python scripts/gop_realogit_sweep.py \\",
        f"        --l2-per-cohort {cfg['l2_per_cohort']} "
        f"--native-per-source {cfg['native_per_source']} \\",
        "        --out-root outputs/gop-realogit-sweep-2026-05-19",
        "",
        "uv run python scripts/classify_native_surfaced.py \\",
        "    outputs/gop-realogit-sweep-2026-05-19/native_surfaced_sample100.jsonl \\",
        "    --out-jsonl outputs/gop-realogit-sweep-2026-05-19/native_surfaced_classified.jsonl \\",
        "    --out-md   outputs/gop-realogit-sweep-2026-05-19/native_surfaced_classified.md",
        "",
        "uv run python scripts/render_gop_sweep_report.py \\",
        "    --summary outputs/gop-realogit-sweep-2026-05-19/summary.json \\",
        "    --classified-md outputs/gop-realogit-sweep-2026-05-19/native_surfaced_classified.md \\",
        "    --out outputs/gop-realogit-sweep-2026-05-19.md",
        "```",
        "",
    ]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", type=Path, required=True)
    ap.add_argument("--classified-md", type=Path, default=None)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    body = render(args.summary, args.classified_md)
    args.out.write_text(body)
    print(f"wrote {args.out} ({len(body)} chars)")


if __name__ == "__main__":
    main()

"""Aggregate TTS run JSONLs into a human-readable markdown report.

Reads every `reports/tts_eval_runs/*.jsonl` under a directory (or explicit
inputs) and produces a `reports/tts_eval_<YYYY-MM-DD>.md` with:

- Per (backend, input_mode) pass rate + CER/PER averages
- Per-rule failure matrix (rule by backend-mode)
- OOV category breakdown
- 원칙/허용 매치 분포

Usage:
    uv run python scripts/generate_tts_report.py
    uv run python scripts/generate_tts_report.py \\
        --runs reports/tts_eval_runs \\
        --output reports/tts_eval_2026-04-22.md
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
from collections import defaultdict
from pathlib import Path


def _load_runs(run_files: list[Path]) -> list[dict]:
    rows: list[dict] = []
    for p in run_files:
        with p.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rows.append(json.loads(line))
    return rows


def _group_by_config(rows: list[dict]) -> dict[tuple[str, str], list[dict]]:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        key = (r["backend_name"], r["input_mode"])
        groups[key].append(r)
    return groups


def _config_summary(group: list[dict]) -> dict:
    total = len(group)
    if total == 0:
        return {}
    passed = sum(1 for r in group if r["passed"])
    principal_match = sum(1 for r in group if r["matched_is_principal"])
    allowed_match = sum(1 for r in group if r["passed"] and not r["matched_is_principal"])
    cer_avg = sum(r["cer"] for r in group) / total
    per_avg = sum(r["per_jamo"] for r in group) / total
    return {
        "total": total,
        "pass_rate": passed / total,
        "principal_match_rate": principal_match / total,
        "allowed_match_count": allowed_match,
        "cer_avg": cer_avg,
        "per_jamo_avg": per_avg,
    }


def _per_rule_failure_rate(group: list[dict]) -> dict[str, float]:
    attempted: dict[str, int] = defaultdict(int)
    failed: dict[str, int] = defaultdict(int)
    for r in group:
        for rule in r.get("applied_rule_ids", []):
            attempted[rule] += 1
            if not r["passed"]:
                failed[rule] += 1
    return {rule: failed[rule] / attempted[rule] for rule in attempted}


def _render_report(rows: list[dict]) -> str:
    if not rows:
        return "# TTS 평가 리포트\n\n(런 결과 없음)\n"

    lines: list[str] = [
        f"# TTS 평가 리포트 — {_dt.date.today().isoformat()}",
        "",
        f"총 레코드: {len(rows)}",
        "",
        "## 1. 설정별 요약 (backend x input_mode)",
        "",
        "| backend | input_mode | 케이스 | pass율 | 원칙매치율 | 허용매치수 | CER 평균 | PER 평균 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    groups = _group_by_config(rows)
    for (backend, mode), group in sorted(groups.items()):
        s = _config_summary(group)
        lines.append(
            f"| {backend} | {mode} | {s['total']} | "
            f"{s['pass_rate']:.1%} | {s['principal_match_rate']:.1%} | "
            f"{s['allowed_match_count']} | {s['cer_avg']:.3f} | {s['per_jamo_avg']:.3f} |"
        )

    lines.extend(["", "## 2. 규칙별 실패율 (설정별)", ""])
    all_rules: set[str] = set()
    per_group_rule_fail: dict[tuple[str, str], dict[str, float]] = {}
    for key, group in groups.items():
        per_group_rule_fail[key] = _per_rule_failure_rate(group)
        all_rules.update(per_group_rule_fail[key].keys())
    if all_rules:
        header = "| rule_id | " + " | ".join(f"{b}/{m}" for b, m in sorted(groups.keys())) + " |"
        sep = "|---" * (len(groups) + 1) + "|"
        lines.append(header)
        lines.append(sep)
        for rule in sorted(all_rules):
            row = f"| {rule} |"
            for key in sorted(groups.keys()):
                rate = per_group_rule_fail[key].get(rule)
                row += f" {rate:.1%} |" if rate is not None else " - |"
            lines.append(row)
    else:
        lines.append("(적용 규칙 없음)")

    lines.extend(["", "## 3. OOV 카테고리 실패율", ""])
    per_group_oov_fail: dict[tuple[str, str], dict[str, tuple[int, int]]] = {}
    all_oov: set[str] = set()
    for key, group in groups.items():
        acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # [attempted, failed]
        for r in group:
            for oov in r.get("oov_categories", []):
                acc[oov][0] += 1
                if not r["passed"]:
                    acc[oov][1] += 1
        per_group_oov_fail[key] = {k: (v[0], v[1]) for k, v in acc.items()}
        all_oov.update(acc.keys())
    if all_oov:
        header = "| oov | " + " | ".join(f"{b}/{m}" for b, m in sorted(groups.keys())) + " |"
        sep = "|---" * (len(groups) + 1) + "|"
        lines.append(header)
        lines.append(sep)
        for oov in sorted(all_oov):
            row = f"| {oov} |"
            for key in sorted(groups.keys()):
                entry = per_group_oov_fail[key].get(oov)
                if entry is None:
                    row += " - |"
                else:
                    attempted, failed = entry
                    rate = failed / attempted if attempted else 0.0
                    row += f" {failed}/{attempted} ({rate:.0%}) |"
            lines.append(row)
    else:
        lines.append("(OOV 케이스 없음)")

    lines.extend(
        [
            "",
            "## 4. 주의",
            "",
            "- CER 임계치는 런 시점에 설정된 `cer_threshold`를 기준으로 pass/fail 판정.",
            "- 주관 MOS는 별도 `mos_session_*.md` 세션 결과를 수동 병합 필요.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runs",
        type=Path,
        default=Path("reports/tts_eval_runs"),
        help="Directory containing *.jsonl run records (default: reports/tts_eval_runs)",
    )
    parser.add_argument(
        "--inputs",
        nargs="*",
        type=Path,
        default=None,
        help="Explicit JSONL files (overrides --runs).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output markdown path (default: reports/tts_eval_<today>.md)",
    )
    args = parser.parse_args()

    run_files = list(args.inputs) if args.inputs else sorted(args.runs.glob("*.jsonl"))
    if not run_files:
        print(f"[WARN] no *.jsonl under {args.runs}", flush=True)

    rows = _load_runs(run_files)
    md = _render_report(rows)

    out = args.output or Path("reports") / f"tts_eval_{_dt.date.today().isoformat()}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(f"[OK] report written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

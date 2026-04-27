"""Aggregate exported MOS scores against the session blind key.

Joins the `mos_scores_*.json` produced by `session.html`'s Export button with
the `key.json` from the same session directory. Prints means by backend and
by (backend, input_mode), plus all memo entries, and optionally writes a
markdown summary next to the scores file.

Usage:
    uv run python scripts/aggregate_mos_scores.py \\
        --scores reports/mos_session_20260427/mos_scores_2026-04-27.json \\
        --key reports/mos_session_20260427/key.json \\
        [--write-md]
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path


def _load_scores(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {row["tag"]: row for row in data["scores"]}


def _load_key(path: Path) -> dict[str, dict]:
    return {row["tag"]: row for row in json.loads(path.read_text(encoding="utf-8"))}


def _mean_or_none(xs: list[float | int]) -> float | None:
    return statistics.mean(xs) if xs else None


def _fmt(x: float | None) -> str:
    return "—" if x is None else f"{x:.2f}"


def aggregate(scores: dict[str, dict], key: dict[str, dict]) -> dict:
    by_backend: dict[str, dict[str, list[int]]] = defaultdict(
        lambda: {"natural": [], "accuracy": []}
    )
    by_pair: dict[tuple[str, str], dict[str, list[int]]] = defaultdict(
        lambda: {"natural": [], "accuracy": []}
    )
    rows: list[dict] = []
    skipped: list[str] = []
    for tag, score in scores.items():
        meta = key.get(tag)
        if meta is None:
            skipped.append(tag)
            continue
        n, a = score.get("natural"), score.get("accuracy")
        if n is None and a is None:
            continue  # blank rows (not scored)
        backend = meta["backend"]
        input_mode = meta["input_mode"]
        if n is not None:
            by_backend[backend]["natural"].append(n)
            by_pair[(backend, input_mode)]["natural"].append(n)
        if a is not None:
            by_backend[backend]["accuracy"].append(a)
            by_pair[(backend, input_mode)]["accuracy"].append(a)
        rows.append(
            {
                "tag": tag,
                "backend": backend,
                "input_mode": input_mode,
                "case_id": meta["case_id"],
                "cer": meta["cer"],
                "passed": meta["passed"],
                "natural": n,
                "accuracy": a,
                "memo": (score.get("memo") or "").strip(),
            }
        )

    backend_summary = sorted(
        (
            {
                "backend": b,
                "n_natural": len(v["natural"]),
                "n_accuracy": len(v["accuracy"]),
                "natural_mean": _mean_or_none(v["natural"]),
                "accuracy_mean": _mean_or_none(v["accuracy"]),
            }
            for b, v in by_backend.items()
        ),
        key=lambda r: -(r["natural_mean"] or 0),
    )
    pair_summary = sorted(
        (
            {
                "backend": b,
                "input_mode": m,
                "n_natural": len(v["natural"]),
                "n_accuracy": len(v["accuracy"]),
                "natural_mean": _mean_or_none(v["natural"]),
                "accuracy_mean": _mean_or_none(v["accuracy"]),
            }
            for (b, m), v in by_pair.items()
        ),
        key=lambda r: (r["backend"], r["input_mode"]),
    )
    return {
        "backend_summary": backend_summary,
        "pair_summary": pair_summary,
        "rows": rows,
        "skipped": skipped,
    }


def _print_table(title: str, rows: list[dict], cols: list[tuple[str, str, int]]) -> str:
    lines: list[str] = [title, ""]
    header = "| " + " | ".join(c[1] for c in cols) + " |"
    sep = "|" + "|".join("-" * (c[2] + 2) for c in cols) + "|"
    lines.append(header)
    lines.append(sep)
    for r in rows:
        cells = []
        for key, _, width in cols:
            v = r.get(key)
            if isinstance(v, float):
                v = f"{v:.2f}"
            cells.append(str(v if v is not None else "—").ljust(width))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def render_markdown(agg: dict) -> str:
    parts: list[str] = ["# MOS 집계 결과", ""]
    parts.append("## 백엔드별 평균 (입력모드 통합)\n")
    parts.append(
        _print_table(
            "",
            agg["backend_summary"],
            [
                ("backend", "backend", 22),
                ("n_natural", "n", 3),
                ("natural_mean", "자연성", 6),
                ("accuracy_mean", "정확성", 6),
            ],
        )
    )
    parts.append("\n## 백엔드 x 입력모드 평균\n")
    parts.append(
        _print_table(
            "",
            agg["pair_summary"],
            [
                ("backend", "backend", 22),
                ("input_mode", "input_mode", 10),
                ("n_natural", "n", 3),
                ("natural_mean", "자연성", 6),
                ("accuracy_mean", "정확성", 6),
            ],
        )
    )
    memos = [r for r in agg["rows"] if r["memo"]]
    if memos:
        parts.append("\n## 메모\n")
        for r in memos:
            parts.append(
                f"- **{r['tag']}** ({r['backend']} / {r['input_mode']} / {r['case_id']}): "
                f"자연성={r['natural']}, 정확성={r['accuracy']} — {r['memo']}"
            )
        parts.append("")
    return "\n".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument(
        "--write-md",
        action="store_true",
        help="Write markdown summary next to the scores file as mos_summary.md",
    )
    args = parser.parse_args()

    scores = _load_scores(args.scores)
    key = _load_key(args.key)
    agg = aggregate(scores, key)

    if agg["skipped"]:
        print(f"[WARN] {len(agg['skipped'])} score tags missing in key: {agg['skipped'][:5]}")

    md = render_markdown(agg)
    print(md)

    if args.write_md:
        out = args.scores.parent / "mos_summary.md"
        out.write_text(md, encoding="utf-8")
        print(f"[OK] wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Generate a blinded MOS listening session from run JSONLs.

Reads one or more `reports/tts_eval_runs/*.jsonl`, samples cases (default:
top-priority failures + random stratified picks), shuffles, and emits a
markdown checklist with hidden model/mode identity (mapped via a key at
the end of the file).

Usage:
    uv run python scripts/generate_mos_session.py \\
        --inputs reports/tts_eval_runs/20260422_*.jsonl \\
        --output reports/mos_session_$(date +%Y%m%d).md \\
        --samples 20
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass
from pathlib import Path


@dataclass
class _Row:
    case_id: str
    backend_name: str
    input_mode: str
    wav_path: str
    priority: str
    passed: bool
    cer: float


def _load(paths: list[Path]) -> list[_Row]:
    rows: list[_Row] = []
    for p in paths:
        with p.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                d = json.loads(line)
                rows.append(
                    _Row(
                        case_id=d["case_id"],
                        backend_name=d["backend_name"],
                        input_mode=d["input_mode"],
                        wav_path=d["wav_path"],
                        priority=d["priority"],
                        passed=d["passed"],
                        cer=d["cer"],
                    )
                )
    return rows


def _sample(rows: list[_Row], n: int, rng: random.Random) -> list[_Row]:
    # Prefer P0 failures; pad with P0 passes, then P1.
    p0_fail = [r for r in rows if r.priority == "P0" and not r.passed]
    p0_pass = [r for r in rows if r.priority == "P0" and r.passed]
    p1_any = [r for r in rows if r.priority == "P1"]
    rng.shuffle(p0_fail)
    rng.shuffle(p0_pass)
    rng.shuffle(p1_any)
    picked = (p0_fail + p0_pass + p1_any)[:n]
    rng.shuffle(picked)
    return picked


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    rows = _load(args.inputs)
    if not rows:
        print("[FAIL] no rows loaded from inputs", flush=True)
        return 1
    sampled = _sample(rows, args.samples, rng)

    lines: list[str] = [
        "# MOS 청취 세션 (블라인드)",
        "",
        "각 항목을 재생하고 **자연성**(1=부자연, 5=사람 수준)과 **정확성**(1=틀린 발음, 5=완벽) 점수를 기록하세요.",
        "모델·입력모드 식별은 문서 하단 키에 있습니다. 평가 완료 후 열람하세요.",
        "",
    ]
    key: list[tuple[str, str]] = []
    for i, row in enumerate(sampled, start=1):
        tag = f"S{i:02d}"
        key.append(
            (tag, f"{row.backend_name} / {row.input_mode} / {row.case_id} / cer={row.cer:.3f}")
        )
        lines.extend(
            [
                f"## {tag}",
                f"- wav: `{row.wav_path}`",
                "- 자연성 (1-5): ",
                "- 정확성 (1-5): ",
                "- 메모: ",
                "",
            ]
        )
    lines.extend(["---", "", "## 블라인드 키 (청취 완료 후 열람)", ""])
    for tag, meta in key:
        lines.append(f"- **{tag}**: {meta}")
    lines.append("")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(f"[OK] wrote {len(sampled)} samples to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

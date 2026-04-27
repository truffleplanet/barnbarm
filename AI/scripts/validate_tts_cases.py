"""Validate the TTS evaluation test suite and print coverage statistics.

Usage:
    uv run python scripts/validate_tts_cases.py
    uv run python scripts/validate_tts_cases.py --suite datasets/tts_eval/suite.yaml

Exits non-zero if the suite fails schema validation or coverage sanity checks.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from bareun_tts.eval_loader import load_suite, summarize
from bareun_tts.taxonomy import OOV_CATEGORIES, STANDARD_RULE_IDS

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SUITE = REPO_ROOT / "datasets" / "tts_eval" / "suite.yaml"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--suite",
        type=Path,
        default=DEFAULT_SUITE,
        help=f"Path to suite.yaml (default: {DEFAULT_SUITE.relative_to(REPO_ROOT)})",
    )
    parser.add_argument(
        "--strict-coverage",
        action="store_true",
        help="Fail if any STANDARD_RULE_ID or OOV_CATEGORY has zero cases.",
    )
    args = parser.parse_args()

    try:
        suite = load_suite(args.suite)
    except Exception as e:
        print(f"[FAIL] {args.suite}: {e}", file=sys.stderr)
        return 1

    stats = summarize(suite)
    print(json.dumps(stats, ensure_ascii=False, indent=2))

    if args.strict_coverage:
        missing_rules = sorted(STANDARD_RULE_IDS - stats["by_rule"].keys())
        missing_oov = sorted(OOV_CATEGORIES - stats["by_oov_category"].keys())
        if missing_rules:
            print(f"[FAIL] rules with zero cases: {missing_rules}", file=sys.stderr)
        if missing_oov:
            print(f"[FAIL] oov categories with zero cases: {missing_oov}", file=sys.stderr)
        if missing_rules or missing_oov:
            return 2

    print(f"[OK] {suite.name} ({suite.version}): {stats['total_cases']} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""YAML loader for TTS evaluation test suites.

Suite layout (see `AI/datasets/tts_eval/suite.yaml`):

    name: <suite name>
    version: <str, must match TAXONOMY_VERSION by convention>
    includes:
      - standard_rules/*.yaml
      - oov/*.yaml
      - sentence_level/*.yaml

Each included YAML file contains:

    cases:
      - case_id: ...
        text: ...
        ...
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from bareun_tts.eval_schemas import TTSTestCase, TTSTestSuite


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a YAML mapping at the top level")
    return data


def load_suite(suite_path: str | Path) -> TTSTestSuite:
    """Load and validate a TTS evaluation suite from `suite_path`.

    Raises ValidationError on schema drift or value violations.
    """
    suite_file = Path(suite_path).resolve()
    suite_dir = suite_file.parent
    head = _read_yaml(suite_file)

    includes = head.get("includes", [])
    if not isinstance(includes, list):
        raise ValueError(f"{suite_file}: 'includes' must be a list of glob patterns")

    cases: list[dict[str, Any]] = []
    seen_files: set[Path] = set()
    for pattern in includes:
        matches = sorted(suite_dir.glob(pattern))
        if not matches:
            raise FileNotFoundError(f"{suite_file}: include pattern matched no files: {pattern!r}")
        for match in matches:
            if match in seen_files:
                continue
            seen_files.add(match)
            sub = _read_yaml(match)
            sub_cases = sub.get("cases", [])
            if not isinstance(sub_cases, list):
                raise ValueError(f"{match}: 'cases' must be a list")
            cases.extend(sub_cases)

    suite_payload = {
        "name": head["name"],
        "version": head.get("version"),
        "cases": cases,
    }
    # Strip None so defaults apply (e.g., TAXONOMY_VERSION fallback for version).
    suite_payload = {k: v for k, v in suite_payload.items() if v is not None}
    return TTSTestSuite.model_validate(suite_payload)


def summarize(suite: TTSTestSuite) -> dict[str, Any]:
    """Quick statistics useful for the validator CLI and notebooks."""
    rule_counts: dict[str, int] = {}
    oov_counts: dict[str, int] = {}
    priority_counts: dict[str, int] = {}
    tier_counts: dict[str, int] = {}
    principal_only = 0
    with_allowed = 0

    cases: list[TTSTestCase] = suite.cases
    for case in cases:
        for rule in case.applied_rule_ids:
            rule_counts[rule] = rule_counts.get(rule, 0) + 1
        for oov in case.oov_categories:
            oov_counts[oov] = oov_counts.get(oov, 0) + 1
        priority_counts[case.priority] = priority_counts.get(case.priority, 0) + 1
        tier_counts[case.tier] = tier_counts.get(case.tier, 0) + 1
        if len(case.variants) == 1:
            principal_only += 1
        else:
            with_allowed += 1

    return {
        "total_cases": len(cases),
        "by_rule": dict(sorted(rule_counts.items())),
        "by_oov_category": dict(sorted(oov_counts.items())),
        "by_priority": dict(sorted(priority_counts.items())),
        "by_tier": dict(sorted(tier_counts.items())),
        "principal_only_cases": principal_only,
        "cases_with_allowed_variants": with_allowed,
    }

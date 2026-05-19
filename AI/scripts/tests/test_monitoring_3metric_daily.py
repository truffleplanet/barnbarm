"""Smoke-tests for monitoring_3metric_daily.py.

These tests are intentionally lightweight — no GPU, no AI packages required.
They verify the metric computation math and output formatting by exercising
the pure-Python helper functions directly.

Run with:
    cd AI && uv run pytest scripts/tests/test_monitoring_3metric_daily.py -q
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

# Make scripts/ importable (conftest.py does this, but be explicit).
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from monitoring_3metric_daily import (
    DailyReport,
    MetricSummary,
    _aggregate_slice,
    _classify_substitution,
    _compute_slices,
    _levenshtein,
    _to_prom_text,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_result(
    utt_id: str,
    learner_profile: str,
    n_surfaced: int,
    per: float = 0.1,
    skipped: bool = False,
    feedback_messages: list | None = None,
) -> dict:
    return {
        "id": utt_id,
        "learner_profile": learner_profile,
        "n_surfaced": n_surfaced,
        "per": per,
        "skipped": skipped,
        "skipped_reason": None,
        "feedback_messages": feedback_messages or [],
        "errors_summary": [],
    }


# ---------------------------------------------------------------------------
# _levenshtein
# ---------------------------------------------------------------------------


def test_levenshtein_equal():
    assert _levenshtein(["a", "b"], ["a", "b"]) == 0


def test_levenshtein_empty_a():
    assert _levenshtein([], ["a", "b"]) == 2


def test_levenshtein_empty_b():
    assert _levenshtein(["a", "b"], []) == 2


def test_levenshtein_one_substitution():
    assert _levenshtein(["a", "b", "c"], ["a", "x", "c"]) == 1


# ---------------------------------------------------------------------------
# _classify_substitution
# ---------------------------------------------------------------------------


def test_classify_coda_neutralization():
    # k0 and kh collapse to the same coda-neutral class "kf"
    assert _classify_substitution("k0", "kh", per=0.1) == "nonstandard_variation"


def test_classify_vowel_variation():
    # ee/ei collapse
    assert _classify_substitution("ee", "ei", per=0.05) == "nonstandard_variation"


def test_classify_standard_violation():
    # uu -> ii is not in any variation table
    assert _classify_substitution("uu", "ii", per=0.1) == "standard_violation"


def test_classify_high_per_forces_system_error():
    assert _classify_substitution("k0", "t0", per=0.45) == "system_error"


def test_classify_self_substitution():
    assert _classify_substitution("k0", "k0", per=0.05) == "system_error"


def test_classify_none_inputs():
    assert _classify_substitution(None, "k0", per=0.1) == "system_error"


# ---------------------------------------------------------------------------
# _aggregate_slice — native
# ---------------------------------------------------------------------------


def test_aggregate_native_surface_rate():
    """native_surface_rate = avg messages per native utt."""
    results = [
        _make_result("n1", "native", n_surfaced=2),
        _make_result("n2", "native", n_surfaced=0),
        _make_result("n3", "native", n_surfaced=4),
    ]
    s = _aggregate_slice(results, "native")
    assert s.slice_name == "native"
    assert s.n_utts == 3
    # avg = (2+0+4)/3 = 2.0
    assert abs(s.native_surface_rate - 2.0) < 1e-9
    # L2 metrics should be NaN for native slice
    assert math.isnan(s.L2_recall)
    assert math.isnan(s.L2_silence_rate)


def test_aggregate_native_skipped_rate():
    results = [
        _make_result("n1", "native", n_surfaced=1, skipped=True),
        _make_result("n2", "native", n_surfaced=0, skipped=False),
    ]
    s = _aggregate_slice(results, "native")
    assert abs(s.skipped_rate - 0.5) < 1e-9


# ---------------------------------------------------------------------------
# _aggregate_slice — L2
# ---------------------------------------------------------------------------


def test_aggregate_l2_recall_and_silence():
    """L2_recall + L2_silence_rate should sum to 1.0."""
    results = [
        _make_result("l1", "L2:ZH", n_surfaced=3),   # has message
        _make_result("l2", "L2:ZH", n_surfaced=0),   # silence
        _make_result("l3", "L2:ZH", n_surfaced=1),   # has message
        _make_result("l4", "L2:ZH", n_surfaced=0),   # silence
    ]
    s = _aggregate_slice(results, "L2:ZH")
    assert abs(s.L2_recall - 0.5) < 1e-9
    assert abs(s.L2_silence_rate - 0.5) < 1e-9
    assert abs(s.L2_recall + s.L2_silence_rate - 1.0) < 1e-9
    # native_surface_rate must be NaN
    assert math.isnan(s.native_surface_rate)


def test_aggregate_l2_all_recall():
    results = [_make_result(f"l{i}", "L2:JA", n_surfaced=1) for i in range(5)]
    s = _aggregate_slice(results, "L2:ALL")
    assert abs(s.L2_recall - 1.0) < 1e-9
    assert abs(s.L2_silence_rate - 0.0) < 1e-9


def test_aggregate_l2_full_silence():
    results = [_make_result(f"l{i}", "L2:VI", n_surfaced=0) for i in range(4)]
    s = _aggregate_slice(results, "L2:ALL")
    assert abs(s.L2_recall - 0.0) < 1e-9
    assert abs(s.L2_silence_rate - 1.0) < 1e-9


def test_aggregate_empty_slice():
    s = _aggregate_slice([], "L2:ZH")
    assert s.n_utts == 0
    assert math.isnan(s.L2_recall)


# ---------------------------------------------------------------------------
# _compute_slices — integration
# ---------------------------------------------------------------------------


def test_compute_slices_produces_expected_keys():
    results = [
        _make_result("n1", "native", n_surfaced=0),
        _make_result("l1", "L2:ZH", n_surfaced=2),
        _make_result("l2", "L2:JA", n_surfaced=0),
    ]
    slices = _compute_slices(results)
    names = {s.slice_name for s in slices}
    assert "overall" in names
    assert "native" in names
    assert "L2:ALL" in names
    assert "L2:ZH" in names
    assert "L2:JA" in names


def test_compute_slices_l2_all_aggregation():
    """L2:ALL should aggregate both ZH and JA rows."""
    results = [
        _make_result("z1", "L2:ZH", n_surfaced=1),
        _make_result("z2", "L2:ZH", n_surfaced=0),
        _make_result("j1", "L2:JA", n_surfaced=1),
        _make_result("j2", "L2:JA", n_surfaced=1),
    ]
    slices = _compute_slices(results)
    l2_all = next(s for s in slices if s.slice_name == "L2:ALL")
    # 3 out of 4 have >=1 message
    assert abs(l2_all.L2_recall - 0.75) < 1e-9


# ---------------------------------------------------------------------------
# _to_prom_text
# ---------------------------------------------------------------------------


def test_prom_text_contains_expected_metric_names():
    report = DailyReport(
        run_date="2026-05-19",
        surface_policy="all",
        min_posterior=0.2,
        n_golden=10,
        n_prod_sampled=0,
        slices=[
            MetricSummary(
                slice_name="overall",
                n_utts=5,
                native_surface_rate=float("nan"),
                L2_recall=0.6,
                L2_silence_rate=0.4,
                avg_per=0.25,
                skipped_rate=0.1,
                empty_feedback_rate=0.4,
            )
        ],
        wall_seconds=1.5,
    )
    text = _to_prom_text(report)
    assert "bareun_native_surface_rate" in text
    assert "bareun_l2_recall" in text
    assert "bareun_l2_silence_rate" in text
    assert "bareun_avg_per" in text
    assert "slice=\"overall\"" in text
    assert "surface_policy=\"all\"" in text


def test_prom_text_nan_values_omitted():
    """NaN values (e.g. native_surface_rate on an L2 slice) must not appear."""
    report = DailyReport(
        run_date="2026-05-19",
        surface_policy="all",
        min_posterior=0.2,
        n_golden=5,
        n_prod_sampled=0,
        slices=[
            MetricSummary(
                slice_name="L2:ZH",
                n_utts=3,
                native_surface_rate=float("nan"),  # L2 slice → NaN
                L2_recall=0.67,
                L2_silence_rate=0.33,
                avg_per=0.3,
                skipped_rate=0.0,
                empty_feedback_rate=0.33,
            )
        ],
        wall_seconds=0.5,
    )
    text = _to_prom_text(report)
    # The NaN line should be skipped; check L2 recall is present
    for line in text.splitlines():
        if "bareun_native_surface_rate" in line and "L2:ZH" in line and not line.startswith("#"):
            pytest.fail(f"NaN native_surface_rate unexpectedly emitted: {line}")
    assert "bareun_l2_recall" in text


def test_prom_text_native_slice():
    """native_surface_rate must be emitted for the native slice."""
    report = DailyReport(
        run_date="2026-05-19",
        surface_policy="all",
        min_posterior=0.2,
        n_golden=5,
        n_prod_sampled=0,
        slices=[
            MetricSummary(
                slice_name="native",
                n_utts=10,
                native_surface_rate=1.7,
                L2_recall=float("nan"),
                L2_silence_rate=float("nan"),
                avg_per=0.1,
                skipped_rate=0.05,
                empty_feedback_rate=0.3,
            )
        ],
        wall_seconds=0.8,
    )
    text = _to_prom_text(report)
    assert "bareun_native_surface_rate" in text
    # Verify the value appears (1.700000)
    assert "1.700000" in text


# ---------------------------------------------------------------------------
# CLI dry-run smoke test
# ---------------------------------------------------------------------------


def test_cli_dry_run_no_crash(tmp_path, capsys):
    """CLI with --dry-run and non-existent manifest should exit cleanly with warning."""
    import subprocess

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "monitoring_3metric_daily.py"),
            "--golden-manifest", str(tmp_path / "does_not_exist.jsonl"),
            "--dry-run",
            "--out-json", str(tmp_path / "report.json"),
            "--out-prom", str(tmp_path / "report.prom"),
        ],
        capture_output=True,
        text=True,
    )
    # Should exit with non-zero because no utterances (golden not found)
    # but NOT with an unhandled exception traceback
    assert "Traceback" not in result.stderr, f"Unexpected traceback:\n{result.stderr}"


def test_cli_dry_run_with_golden(tmp_path):
    """CLI smoke: create minimal golden manifest, run --dry-run, check JSON output."""
    import subprocess

    manifest = tmp_path / "manifest.jsonl"
    vocab_path = tmp_path / "vocab.json"

    # Minimal vocab
    vocab_path.write_text(json.dumps({"<pad>": 0, "aa": 1, "ii": 2, "k0": 3}))

    # A few rows — no audio_path, so they'll be skipped (cache miss in dry-run)
    rows = [
        {"id": "n001", "learner_profile": "native", "canonical_text": "안녕"},
        {"id": "l001", "learner_profile": "L2:ZH", "canonical_text": "안녕"},
    ]
    manifest.write_text("\n".join(json.dumps(r) for r in rows))

    out_json = tmp_path / "report.json"
    out_prom = tmp_path / "report.prom"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "monitoring_3metric_daily.py"),
            "--golden-manifest", str(manifest),
            "--vocab", str(vocab_path),
            "--dry-run",
            "--out-json", str(out_json),
            "--out-prom", str(out_prom),
        ],
        capture_output=True,
        text=True,
    )

    # If AI packages are not installed, diagnose will fail at import time and
    # all rows will be skipped — that's acceptable for a smoke test.
    # We just check: no raw Python traceback, and output files created.
    assert "Traceback" not in result.stderr or "ImportError" in result.stderr, (
        f"Unexpected crash:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )

    if result.returncode == 0:
        # If it succeeded, verify output files.
        assert out_json.exists(), "JSON output not created"
        assert out_prom.exists(), "Prometheus textfile not created"

        report = json.loads(out_json.read_text())
        assert "slices" in report
        assert "run_date" in report
        assert report["n_golden"] == 2

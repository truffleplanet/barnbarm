"""Unit tests for the WS6 eval/regression helpers.

These cover the pieces that don't need an actual ASR forward pass:
  - cache round-trip (save + load preserves all fields exactly)
  - DiagnosedRow shape after a fake CachedASR
  - aggregate() math against handcrafted rows
  - format_table() output shape

The forward-pass-heavy paths (build_or_load_cache, diagnose_one_cached
end-to-end) are exercised by scripts/run_golden_baseline.py and
scripts/regression_check.py, which require a checkpoint+GPU and are
out of scope for an offline CI lane.
"""

from __future__ import annotations

import numpy as np
import pytest

from eval_golden import (  # type: ignore[import-not-found]
    CachedASR,
    DiagnosedRow,
    MetricBlock,
    aggregate,
    cache_path_for,
    format_table,
    load_cached_asr,
    save_cached_asr,
)


# ---------------------------------------------------------------------------
# Cache round-trip
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_cache():
    return CachedASR(
        logits=np.random.RandomState(0).randn(120, 39).astype(np.float32),
        emission_frames=[3, 8, 15, 22],
        phoneme_tokens=["vv", "mm", "vv", "nn"],
        phoneme_posteriors=[0.91, 0.62, 0.55, 0.83],
        timestamps_start=np.asarray([0.06, 0.16, 0.30, 0.44], dtype=np.float32),
        timestamps_end=np.asarray([0.16, 0.30, 0.44, 0.60], dtype=np.float32),
        sample_rate=16000,
        vocab_version="k_sampa_39",
        audio_path="/tmp/fake-utt.flac",
    )


def test_cache_round_trip_preserves_all_fields(tmp_path, monkeypatch, sample_cache):
    # Redirect cache root into tmp_path so the test doesn't write into
    # the real golden cache.
    import eval_golden

    monkeypatch.setattr(eval_golden, "GOLDEN_CACHE", tmp_path)

    save_cached_asr("ut_001", sample_cache)
    loaded = load_cached_asr("ut_001")
    assert loaded is not None
    np.testing.assert_array_equal(loaded.logits, sample_cache.logits)
    assert loaded.emission_frames == sample_cache.emission_frames
    assert loaded.phoneme_tokens == sample_cache.phoneme_tokens
    # float32 round-trip drift is < 1e-6; bitwise equality not required.
    assert loaded.phoneme_posteriors == pytest.approx(
        sample_cache.phoneme_posteriors, abs=1e-5
    )
    np.testing.assert_array_equal(
        loaded.timestamps_start, sample_cache.timestamps_start
    )
    np.testing.assert_array_equal(loaded.timestamps_end, sample_cache.timestamps_end)
    assert loaded.sample_rate == sample_cache.sample_rate
    assert loaded.vocab_version == sample_cache.vocab_version
    assert loaded.audio_path == sample_cache.audio_path


def test_cache_miss_returns_none(tmp_path, monkeypatch):
    import eval_golden

    monkeypatch.setattr(eval_golden, "GOLDEN_CACHE", tmp_path)
    assert load_cached_asr("does-not-exist") is None


def test_cache_path_for_uses_npz_extension(tmp_path, monkeypatch):
    import eval_golden

    monkeypatch.setattr(eval_golden, "GOLDEN_CACHE", tmp_path)
    p = cache_path_for("foo")
    assert p.suffix == ".npz"
    assert "foo" in p.name


# ---------------------------------------------------------------------------
# Aggregate / format_table
# ---------------------------------------------------------------------------


def _fake_row(profile: str, **overrides) -> DiagnosedRow:
    defaults = dict(
        id="x",
        learner_profile=profile,
        source="zeroth_korean" if profile == "native" else "aihub_l2_korean",
        expected_error_categories=[],
        canonical_text="t",
        canonical_pronunciation="t",
        canonical_phonemes=["t0", "aa"],
        realized_phonemes=["t0", "aa"],
        asr_recognized_tokens=["t0", "aa"],
        asr_recognized_nonempty=True,
        skipped_reason=None,
        n_errors=0,
        n_l1_matched=0,
        n_surfaced=0,
        has_empty_feedback=True,
        user_pronunciation_unclear=False,
        wer=0.0,
        per=0.0,
        feedback_messages=[],
        errors_summary=[],
    )
    defaults.update(overrides)
    return DiagnosedRow(**defaults)


def test_aggregate_slices_by_learner_profile():
    rows = [
        _fake_row(
            "native",
            n_errors=2,
            n_l1_matched=0,
            n_surfaced=0,
            has_empty_feedback=True,
            per=0.05,
        ),
        _fake_row(
            "L2:ZH",
            n_errors=4,
            n_l1_matched=2,
            n_surfaced=1,
            has_empty_feedback=False,
            per=0.30,
        ),
        _fake_row(
            "L2:ZH",
            n_errors=3,
            n_l1_matched=1,
            n_surfaced=2,
            has_empty_feedback=False,
            user_pronunciation_unclear=True,
            skipped_reason="length deviation",
            per=0.50,
        ),
    ]
    metrics = aggregate(rows)
    assert metrics["overall"]["n"] == 3
    assert metrics["overall"]["n_total_errors"] == 9
    # ZH slice
    zh = metrics["L2:ZH"]
    assert zh["n"] == 2
    assert zh["avg_surfaced_per_utt"] == pytest.approx(1.5)
    assert zh["l1_match_rate"] == pytest.approx(3 / 7)
    assert zh["unclear_rate"] == pytest.approx(0.5)
    # Native slice
    nat = metrics["native"]
    assert nat["empty_feedback_rate"] == pytest.approx(1.0)
    assert nat["avg_surfaced_per_utt"] == pytest.approx(0.0)


def test_format_table_includes_known_slices():
    metrics = aggregate(
        [
            _fake_row("native"),
            _fake_row("L2:ZH", n_surfaced=2, has_empty_feedback=False),
        ]
    )
    out = format_table(metrics)
    assert "overall" in out
    assert "native" in out
    assert "L2:ZH" in out
    # Header row always present.
    assert "avg_surfaced_per_utt" in out


def test_metric_block_handles_empty_input():
    m = MetricBlock()
    d = m.as_dict()
    assert d["n"] == 0
    assert d["unclear_rate"] == 0.0
    assert d["avg_surfaced_per_utt"] == 0.0

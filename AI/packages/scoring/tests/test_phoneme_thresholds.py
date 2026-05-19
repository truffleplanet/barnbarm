"""Unit tests for the phoneme-aware GOP threshold lookup.

Covers:
* JSON loading (full schema + compact form + missing file + corrupt file).
* ``get()`` semantics with present / missing / None phoneme.
* Env-driven default loading via ``BAREUN_GOP_PHONEME_AWARE``.
* End-to-end: ``diagnose_utterance`` honors the lookup for a single
  substitute op (suppresses below threshold, surfaces above) without
  changing behavior when the lookup is absent.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from bareun_scoring.phoneme_thresholds import (
    ENV_ENABLE,
    ENV_LOOKUP_PATH,
    PhonemeThresholdLookup,
    load_phoneme_threshold_lookup,
    phoneme_aware_enabled,
)

# ---------------------------------------------------------------------------
# Lookup object
# ---------------------------------------------------------------------------


def test_lookup_get_present():
    lookup = PhonemeThresholdLookup(
        default_threshold=0.75,
        thresholds={"uu": 0.66, "ll": 0.42},
    )
    assert lookup.get("uu") == 0.66
    assert lookup.get("ll") == 0.42


def test_lookup_get_missing_returns_default():
    lookup = PhonemeThresholdLookup(default_threshold=0.75, thresholds={"uu": 0.66})
    assert lookup.get("kh") == 0.75


def test_lookup_get_none_returns_default():
    lookup = PhonemeThresholdLookup(default_threshold=0.75, thresholds={"uu": 0.66})
    assert lookup.get(None) == 0.75


def test_lookup_contains_and_len():
    lookup = PhonemeThresholdLookup(thresholds={"a": 0.5, "b": 0.6})
    assert "a" in lookup
    assert "c" not in lookup
    assert len(lookup) == 2


# ---------------------------------------------------------------------------
# JSON loading
# ---------------------------------------------------------------------------


def test_load_full_schema(tmp_path: Path):
    payload = {
        "_meta": {"generated_at": "2026-05-19", "default_threshold": 0.80},
        "thresholds": {
            "uu": {"threshold": 0.66, "method": "native_substitute_percentile", "n_used": 97},
            "ll": {"threshold": 0.42, "method": "native_substitute_percentile", "n_used": 74},
        },
    }
    path = tmp_path / "thresholds.json"
    path.write_text(json.dumps(payload))

    lookup = load_phoneme_threshold_lookup(path)
    assert lookup.get("uu") == 0.66
    assert lookup.get("ll") == 0.42
    # File default overrides arg default.
    assert lookup.get("kh") == 0.80
    assert lookup.meta["generated_at"] == "2026-05-19"


def test_load_compact_schema(tmp_path: Path):
    payload = {
        "thresholds": {"uu": 0.66, "ll": 0.42},
    }
    path = tmp_path / "thresholds.json"
    path.write_text(json.dumps(payload))
    lookup = load_phoneme_threshold_lookup(path)
    assert lookup.get("uu") == 0.66
    assert lookup.get("kh") == 0.75  # default fallback (no _meta in file)


def test_load_missing_file_falls_back_quietly(tmp_path: Path):
    path = tmp_path / "missing.json"
    lookup = load_phoneme_threshold_lookup(path, default_threshold=0.71)
    # No crash; flat lookup with given default.
    assert len(lookup) == 0
    assert lookup.get("uu") == 0.71


def test_load_corrupt_file_falls_back_quietly(tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text("{not valid json")
    lookup = load_phoneme_threshold_lookup(path, default_threshold=0.71)
    assert len(lookup) == 0
    assert lookup.get("uu") == 0.71


def test_load_env_path_override(tmp_path: Path):
    payload = {"thresholds": {"uu": 0.55}}
    path = tmp_path / "env_threshold.json"
    path.write_text(json.dumps(payload))
    with patch.dict(os.environ, {ENV_LOOKUP_PATH: str(path)}):
        lookup = load_phoneme_threshold_lookup()
        assert lookup.get("uu") == 0.55


def test_phoneme_aware_enabled_truthy():
    with patch.dict(os.environ, {ENV_ENABLE: "1"}):
        assert phoneme_aware_enabled() is True
    with patch.dict(os.environ, {ENV_ENABLE: "true"}):
        assert phoneme_aware_enabled() is True
    with patch.dict(os.environ, {ENV_ENABLE: "false"}):
        assert phoneme_aware_enabled() is False
    with patch.dict(os.environ, {ENV_ENABLE: ""}):
        assert phoneme_aware_enabled() is False


def test_load_skips_malformed_entries(tmp_path: Path):
    payload = {
        "thresholds": {
            "uu": {"threshold": 0.66},
            "broken1": {"no_threshold": True},
            "broken2": "not-a-number",
            "compact": 0.42,
        }
    }
    path = tmp_path / "mixed.json"
    path.write_text(json.dumps(payload))
    lookup = load_phoneme_threshold_lookup(path)
    assert lookup.get("uu") == 0.66
    assert lookup.get("compact") == 0.42
    # Broken entries fall back to default.
    assert lookup.get("broken1") == 0.75
    assert lookup.get("broken2") == 0.75


# ---------------------------------------------------------------------------
# Integration: diagnose_utterance honors the lookup
# ---------------------------------------------------------------------------


@pytest.fixture
def _gop_setup():
    """Tiny end-to-end fixture: a substitute op whose ratio sits between
    the flat default (0.75) and a tighter per-phoneme threshold (0.40).

    Two emission frames; canonical ['k0', 'uu'], realized ['k0', 'oo'].
    Frame for 'oo' has softmax {'oo': 0.6, 'uu': 0.3} → ratio = 0.5.
    """
    vocab = {"k0": 0, "uu": 1, "oo": 2}
    # Logits shaped so softmax at the 'oo' emission frames gives
    # oo=0.6, uu=0.3 (ratio 0.5). Build a 4-frame stream paired with
    # the duplicated canonical/realized below.
    odd = [np.log(0.1), np.log(0.3), np.log(0.6)]
    logits = np.array(
        [
            [10.0, 0.0, 0.0],  # frame 0 → 'k0' dominates
            odd,                # frame 1 → 'oo' 0.6, 'uu' 0.3
            [10.0, 0.0, 0.0],  # frame 2 → 'k0' dominates
            odd,                # frame 3 → 'oo' 0.6, 'uu' 0.3
        ],
        dtype=np.float32,
    )
    emission_frames = [0, 1, 2, 3]
    canonical = ["k0", "uu", "k0", "uu"]
    realized = ["k0", "oo", "k0", "oo"]
    # PhonemeTimestamp stubs.
    from bareun_common.schemas import PhonemeTimestamp

    timestamps = [
        PhonemeTimestamp(phoneme="k0", start=0.0, end=0.02),
        PhonemeTimestamp(phoneme="oo", start=0.02, end=0.04),
        PhonemeTimestamp(phoneme="k0", start=0.04, end=0.06),
        PhonemeTimestamp(phoneme="oo", start=0.06, end=0.08),
    ]
    return {
        "vocab": vocab,
        "logits": logits,
        "emission_frames": emission_frames,
        "canonical": canonical,
        "realized": realized,
        "timestamps": timestamps,
    }


def test_diagnose_default_threshold_surfaces_substitution(_gop_setup):
    """Without a phoneme-aware lookup, the substitute op surfaces because
    its ratio (0.5) is below the flat 0.75 threshold."""
    from bareun_scoring import diagnose_utterance

    diag = diagnose_utterance(
        canonical_phonemes=_gop_setup["canonical"],
        realized_phonemes=_gop_setup["realized"],
        realized_timestamps=_gop_setup["timestamps"],
        canonical_pronunciation="구구",
        rule_traces=[],
        realized_posteriors=[0.9, 0.6, 0.9, 0.6],
        logits=_gop_setup["logits"],
        emission_frames=_gop_setup["emission_frames"],
        vocab=_gop_setup["vocab"],
        max_len_deviation=1.5,
    )
    # Substitute ops should not be suppressed by the GOP gate (ratio < 0.75).
    sub_errors = [e for e in diag.errors if e.op.op == "substitute"]
    assert len(sub_errors) >= 1


def test_diagnose_phoneme_lookup_tightens_threshold(_gop_setup):
    """When the lookup sets `uu`'s threshold below the op's ratio (0.5),
    the substitute is suppressed (ratio >= threshold) — observed as
    fewer surfaced substitutions."""
    from bareun_scoring import diagnose_utterance

    tight = PhonemeThresholdLookup(
        default_threshold=0.75,
        thresholds={"uu": 0.40},  # below 0.5 → suppression kicks in
    )
    diag = diagnose_utterance(
        canonical_phonemes=_gop_setup["canonical"],
        realized_phonemes=_gop_setup["realized"],
        realized_timestamps=_gop_setup["timestamps"],
        canonical_pronunciation="구구",
        rule_traces=[],
        realized_posteriors=[0.9, 0.6, 0.9, 0.6],
        logits=_gop_setup["logits"],
        emission_frames=_gop_setup["emission_frames"],
        vocab=_gop_setup["vocab"],
        max_len_deviation=1.5,
        phoneme_threshold_lookup=tight,
    )
    # All substitute ops on 'uu' should be suppressed.
    sub_errors = [
        e for e in diag.errors
        if e.op.op == "substitute" and e.op.canon == "uu"
    ]
    # Either suppressed entirely (0 errors) OR reclassified as DISTORTION
    # via the forced_align_score path — but no forced_align_spans passed,
    # so DISTORTION isn't possible: expect zero.
    assert sub_errors == []


def test_diagnose_phoneme_lookup_missing_falls_back_to_flat(_gop_setup):
    """A lookup that doesn't cover ``uu`` falls back to the flat default —
    behaviour matches the no-lookup path."""
    from bareun_scoring import diagnose_utterance

    sparse = PhonemeThresholdLookup(default_threshold=0.75, thresholds={"oo": 0.30})
    diag = diagnose_utterance(
        canonical_phonemes=_gop_setup["canonical"],
        realized_phonemes=_gop_setup["realized"],
        realized_timestamps=_gop_setup["timestamps"],
        canonical_pronunciation="구구",
        rule_traces=[],
        realized_posteriors=[0.9, 0.6, 0.9, 0.6],
        logits=_gop_setup["logits"],
        emission_frames=_gop_setup["emission_frames"],
        vocab=_gop_setup["vocab"],
        max_len_deviation=1.5,
        phoneme_threshold_lookup=sparse,
    )
    sub_errors = [
        e for e in diag.errors
        if e.op.op == "substitute" and e.op.canon == "uu"
    ]
    # Flat default (0.75) > ratio (0.5) so the op surfaces.
    assert len(sub_errors) >= 1


def test_diagnose_env_flag_loads_default_lookup(_gop_setup, tmp_path: Path):
    """With BAREUN_GOP_PHONEME_AWARE=1 + a env-pointed file, the call
    auto-loads the lookup. We point the env var at a tight table."""
    from bareun_scoring import diagnose_utterance

    payload = {"thresholds": {"uu": 0.40}, "_meta": {"default_threshold": 0.75}}
    path = tmp_path / "phon_t.json"
    path.write_text(json.dumps(payload))

    with patch.dict(os.environ, {ENV_ENABLE: "1", ENV_LOOKUP_PATH: str(path)}):
        diag = diagnose_utterance(
            canonical_phonemes=_gop_setup["canonical"],
            realized_phonemes=_gop_setup["realized"],
            realized_timestamps=_gop_setup["timestamps"],
            canonical_pronunciation="구구",
            rule_traces=[],
            realized_posteriors=[0.9, 0.6, 0.9, 0.6],
            logits=_gop_setup["logits"],
            emission_frames=_gop_setup["emission_frames"],
            vocab=_gop_setup["vocab"],
            max_len_deviation=1.5,
        )
    sub_errors = [
        e for e in diag.errors
        if e.op.op == "substitute" and e.op.canon == "uu"
    ]
    assert sub_errors == []

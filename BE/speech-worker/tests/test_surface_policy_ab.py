"""Unit tests for Track 2 (request-level surface_policy A/B infrastructure).

Covers:
* ``settings.surface_policy_ab_*`` defaults + env overrides.
* ``_ab_bucket_for_request`` determinism (same jobId → same bucket) and
  rough 50/50 distribution across 2000 synthetic jobIds.
* ``_surface_policy_for_bucket`` maps A/B → configured mode, off →
  static ``settings.surface_policy``.
* End-to-end: when ``SURFACE_POLICY_AB_ENABLED=true``, the pipeline
  stamps ``abBucket`` on the response and the bucket agrees with the
  helper, so ai-service can echo it forward to ``UserPractice``.

Implementation note: ``app.core.pipeline`` registers Prometheus collectors at
import time, so we *cannot* reload it inside a test (the second registration
raises ``Duplicated timeseries``). We monkeypatch attributes on the live
``settings`` singleton — which is exactly what the pipeline reads at runtime.
"""

from __future__ import annotations

from collections import Counter as _PyCounter
from types import SimpleNamespace

import numpy as np
import pytest


# ─────────────────────────── Settings tests ────────────────────────────────


class TestAbSettingsDefaults:
    def test_ab_disabled_by_default(self, monkeypatch):
        monkeypatch.delenv("SURFACE_POLICY_AB_ENABLED", raising=False)
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy_ab_enabled is False

    def test_mode_a_default_all(self, monkeypatch):
        monkeypatch.delenv("SURFACE_POLICY_AB_MODE_A", raising=False)
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy_ab_mode_a == "all"

    def test_mode_b_default_l1_plus_process(self, monkeypatch):
        """Mode B defaults to ``l1_plus_process`` — the legacy WS1 behaviour
        we want to A/B against the new ``all`` default.
        """
        monkeypatch.delenv("SURFACE_POLICY_AB_MODE_B", raising=False)
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy_ab_mode_b == "l1_plus_process"

    def test_env_override_enables(self, monkeypatch):
        monkeypatch.setenv("SURFACE_POLICY_AB_ENABLED", "true")
        from app.config.settings import Settings

        s = Settings()
        assert s.surface_policy_ab_enabled is True

    def test_invalid_mode_rejected(self, monkeypatch):
        monkeypatch.setenv("SURFACE_POLICY_AB_MODE_A", "bogus_mode")
        import pydantic
        from app.config.settings import Settings

        with pytest.raises((pydantic.ValidationError, ValueError)):
            Settings()


# ─────────────────────────── Helper tests ──────────────────────────────────


class TestAbBucketHelper:
    def test_disabled_returns_off(self, monkeypatch):
        import app.core.pipeline as pipeline_mod

        monkeypatch.setattr(pipeline_mod.settings, "surface_policy_ab_enabled", False)
        assert pipeline_mod._ab_bucket_for_request("job-1") == "off"
        assert pipeline_mod._ab_bucket_for_request("job-2") == "off"

    def test_enabled_assigns_AB_deterministically(self, monkeypatch):
        import app.core.pipeline as pipeline_mod

        monkeypatch.setattr(pipeline_mod.settings, "surface_policy_ab_enabled", True)
        # Same jobId must yield the same bucket across calls (and processes,
        # since we use blake2b not Python's per-process hash()).
        b1 = pipeline_mod._ab_bucket_for_request("job-abc-123")
        b2 = pipeline_mod._ab_bucket_for_request("job-abc-123")
        assert b1 == b2
        assert b1 in {"A", "B"}

    def test_distribution_roughly_50_50(self, monkeypatch):
        import app.core.pipeline as pipeline_mod

        monkeypatch.setattr(pipeline_mod.settings, "surface_policy_ab_enabled", True)
        c = _PyCounter(
            pipeline_mod._ab_bucket_for_request(f"job-{i}") for i in range(2000)
        )
        # blake2b is a uniform hash; 2000 trials gives plenty of margin.
        # Allow ±3% absolute deviation per bucket.
        assert 0.47 <= c["A"] / 2000 <= 0.53, c
        assert 0.47 <= c["B"] / 2000 <= 0.53, c
        assert c["A"] + c["B"] == 2000

    def test_surface_policy_for_off_uses_static(self, monkeypatch):
        import app.core.pipeline as pipeline_mod

        monkeypatch.setattr(pipeline_mod.settings, "surface_policy_ab_enabled", False)
        monkeypatch.setattr(pipeline_mod.settings, "surface_policy", "l1_only")
        assert pipeline_mod._surface_policy_for_bucket("off") == "l1_only"

    def test_surface_policy_for_A_and_B(self, monkeypatch):
        import app.core.pipeline as pipeline_mod

        monkeypatch.setattr(pipeline_mod.settings, "surface_policy_ab_enabled", True)
        monkeypatch.setattr(pipeline_mod.settings, "surface_policy_ab_mode_a", "all")
        monkeypatch.setattr(
            pipeline_mod.settings, "surface_policy_ab_mode_b", "l1_plus_process"
        )
        assert pipeline_mod._surface_policy_for_bucket("A") == "all"
        assert pipeline_mod._surface_policy_for_bucket("B") == "l1_plus_process"


# ─────────────────────────── End-to-end pipeline stub ─────────────────────


def _install_pipeline_stubs(monkeypatch):
    """Stub out recognizer + heavy bareun_* modules so process_speech_request
    runs without torch/torchaudio.
    """
    import sys

    import app.core.pipeline as pipeline_mod

    fake_logits = np.zeros((100, 5), dtype=np.float32)
    fake_asr = SimpleNamespace(
        result=SimpleNamespace(
            phoneme_tokens=["k0", "aa"],
            timestamps=[
                SimpleNamespace(start_ms=0, end_ms=100),
                SimpleNamespace(start_ms=100, end_ms=200),
            ],
            phoneme_posteriors=[0.9, 0.85],
            recognized_text="",
        ),
        logits=fake_logits,
        emission_frames=[2, 7],
    )
    fake_rec = SimpleNamespace(
        sample_rate=16000,
        lm=None,
        blank_id=0,
        transcribe_full=lambda audio, sample_rate, options=None: fake_asr,
    )
    fake_vocab = {"k0": 1, "aa": 2}

    async def fake_get_recognizer():
        return fake_rec, fake_vocab

    monkeypatch.setattr(pipeline_mod, "get_recognizer", fake_get_recognizer)
    monkeypatch.setattr(
        pipeline_mod,
        "_decode_audio",
        lambda audio_b64, target_sr: (np.zeros(16000, dtype=np.float32), target_sr),
    )
    import app.core.reading_gate as rg_mod

    monkeypatch.setattr(rg_mod, "run_reading_gate", lambda a, sr, t: None)

    monkeypatch.setitem(
        sys.modules,
        "bareun_g2p",
        SimpleNamespace(
            to_g2p_result=lambda text: SimpleNamespace(pronunciation="가", rule_traces=[]),
            # Track N (analysis-speedup): pipeline now consumes the cached
            # wrapper so memo'd inputs skip the g2pk2 cold-start. Mock both
            # entry points to the same fake to keep the stub minimal.
            to_g2p_result_cached=lambda text: SimpleNamespace(
                pronunciation="가", rule_traces=[]
            ),
            hangul_to_ksampa=lambda s: ["k0", "aa"],
            ksampa_to_hangul=lambda toks, ts: "".join(toks),
            # pipeline._phoneme_results_per_word now converts phonemeResults to
            # 한글 자모; identity stub is enough (these tests don't assert display).
            ksampa_to_jamo=lambda tok: tok,
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "bareun_feedback",
        SimpleNamespace(
            attach_l1_signatures=lambda errs, l1: errs,
            build_feedback=lambda errors, input_text, surface_policy: SimpleNamespace(
                messages=[]
            ),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "bareun_asr",
        SimpleNamespace(
            TranscribeOptions=lambda **kw: SimpleNamespace(**kw),
            ctc_forced_align=lambda **kw: None,
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "bareun_scoring",
        SimpleNamespace(
            diagnose_utterance=lambda **kw: SimpleNamespace(
                errors=[], events=[], alignment=[], skipped_reason=None
            )
        ),
    )
    import app.adapters.feedback_adapter as adapter_mod

    monkeypatch.setattr(adapter_mod, "_should_surface", lambda err, policy: True)
    monkeypatch.setattr(pipeline_mod, "to_drill_pairs", lambda fb: [])
    monkeypatch.setattr(pipeline_mod, "to_word_results", lambda **kw: [])


async def test_ab_enabled_stamps_response_bucket(monkeypatch):
    """SURFACE_POLICY_AB_ENABLED=true must stamp abBucket=A|B on response."""
    import app.core.pipeline as pipeline_mod

    monkeypatch.setattr(pipeline_mod.settings, "gop_method", "soft")
    monkeypatch.setattr(pipeline_mod.settings, "surface_policy_ab_enabled", True)
    monkeypatch.setattr(pipeline_mod.settings, "surface_policy_ab_mode_a", "all")
    monkeypatch.setattr(
        pipeline_mod.settings, "surface_policy_ab_mode_b", "l1_plus_process"
    )

    _install_pipeline_stubs(monkeypatch)

    from app.core.models import SpeechRequest

    req = SpeechRequest(jobId="job-ab-1", inputText="가", audio="ZmFrZQ==")
    resp = await pipeline_mod.process_speech_request(req)

    assert resp.abBucket in {"A", "B"}
    # The bucket must agree with the helper called separately.
    assert resp.abBucket == pipeline_mod._ab_bucket_for_request("job-ab-1")


async def test_ab_disabled_stamps_off(monkeypatch):
    """SURFACE_POLICY_AB_ENABLED=false must stamp abBucket=off."""
    import app.core.pipeline as pipeline_mod

    monkeypatch.setattr(pipeline_mod.settings, "gop_method", "soft")
    monkeypatch.setattr(pipeline_mod.settings, "surface_policy_ab_enabled", False)

    _install_pipeline_stubs(monkeypatch)

    from app.core.models import SpeechRequest

    req = SpeechRequest(jobId="job-ab-off", inputText="가", audio="ZmFrZQ==")
    resp = await pipeline_mod.process_speech_request(req)

    assert resp.abBucket == "off"

"""Unit tests for Track 1 (GOP method toggle).

Covers:
* ``settings.gop_method`` default + env override.
* ``_spans_to_phoneme_alignment`` frame→ms conversion.
* ``GOP_METHOD=forced`` propagates ``use_forced_boundary_gop=True`` to
  ``diagnose_utterance`` (verified via a monkeypatched diagnose).
* When ``ctc_forced_align`` returns ``None`` the pipeline degrades to
  soft GOP and does NOT request forced-boundary GOP from diagnose.

Implementation note: ``app.core.pipeline`` registers Prometheus collectors at
import time, so we *cannot* reload it inside a test (the second registration
raises ``Duplicated timeseries`` from the prometheus_client global registry).
Instead we monkeypatch attributes on the live ``settings`` singleton —
which is exactly what the pipeline reads at runtime.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest


# ─────────────────────────── Track 1: settings + helpers ───────────────────


class TestGopMethodSetting:
    def test_default_is_soft(self, monkeypatch):
        """Default GOP method must remain ``soft`` to preserve prod behaviour."""
        monkeypatch.delenv("GOP_METHOD", raising=False)
        from app.config.settings import Settings

        s = Settings()
        assert s.gop_method == "soft"

    def test_env_override_forced(self, monkeypatch):
        monkeypatch.setenv("GOP_METHOD", "forced")
        from app.config.settings import Settings

        s = Settings()
        assert s.gop_method == "forced"

    def test_invalid_value_raises(self, monkeypatch):
        monkeypatch.setenv("GOP_METHOD", "bogus")
        import pydantic
        from app.config.settings import Settings

        with pytest.raises((pydantic.ValidationError, ValueError)):
            Settings()

    def test_frame_rate_default(self, monkeypatch):
        monkeypatch.delenv("GOP_FRAME_RATE_HZ", raising=False)
        from app.config.settings import Settings

        s = Settings()
        # wav2vec2-large = 20 ms stride = 50 Hz
        assert s.gop_frame_rate_hz == pytest.approx(50.0)

    def test_frame_rate_env_override(self, monkeypatch):
        monkeypatch.setenv("GOP_FRAME_RATE_HZ", "100.0")
        from app.config.settings import Settings

        s = Settings()
        assert s.gop_frame_rate_hz == pytest.approx(100.0)


class TestSpansToPhonemeAlignment:
    def test_none_passthrough(self):
        from app.core.pipeline import _spans_to_phoneme_alignment

        assert _spans_to_phoneme_alignment(None, frame_rate_hz=50.0) is None

    def test_empty_list(self):
        from app.core.pipeline import _spans_to_phoneme_alignment

        assert _spans_to_phoneme_alignment([], frame_rate_hz=50.0) == []

    def test_frame_to_ms_conversion_50hz(self):
        """50 Hz → 20 ms/frame. start_frame=5, end_frame=15 → 100 ms..300 ms."""
        from app.core.pipeline import _spans_to_phoneme_alignment

        spans = [
            SimpleNamespace(phoneme="k0", start_frame=5, end_frame=15, score=-0.4),
            SimpleNamespace(phoneme="aa", start_frame=15, end_frame=25, score=-0.3),
        ]
        out = _spans_to_phoneme_alignment(spans, frame_rate_hz=50.0)
        assert out == [
            {"phoneme": "k0", "start_ms": 100, "end_ms": 300},
            {"phoneme": "aa", "start_ms": 300, "end_ms": 500},
        ]

    def test_frame_to_ms_conversion_100hz(self):
        """100 Hz → 10 ms/frame."""
        from app.core.pipeline import _spans_to_phoneme_alignment

        spans = [SimpleNamespace(phoneme="k0", start_frame=10, end_frame=20, score=-0.4)]
        out = _spans_to_phoneme_alignment(spans, frame_rate_hz=100.0)
        assert out == [{"phoneme": "k0", "start_ms": 100, "end_ms": 200}]


# ─────────────────────────── End-to-end pipeline stubs ────────────────────


def _install_pipeline_stubs(monkeypatch, *, ctc_spans):
    """Stub out recognizer + heavy bareun_* modules so process_speech_request
    runs without torch/torchaudio. Returns the dict that captures the kwargs
    passed to diagnose_utterance.
    """
    import sys

    import app.core.pipeline as pipeline_mod

    # Recognizer stub.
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

    fake_g2p_result = SimpleNamespace(pronunciation="가", rule_traces=[])
    monkeypatch.setitem(
        sys.modules,
        "bareun_g2p",
        SimpleNamespace(
            to_g2p_result=lambda text: fake_g2p_result,
            # Track N (analysis-speedup): pipeline calls the cached wrapper.
            # The test exercises the same code path, so route to the same
            # fake result.
            to_g2p_result_cached=lambda text: fake_g2p_result,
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
            ctc_forced_align=lambda **kw: ctc_spans,
        ),
    )

    captured: dict = {}

    def fake_diagnose(**kw):
        captured.update(kw)
        return SimpleNamespace(
            errors=[], events=[], alignment=[], skipped_reason=None
        )

    monkeypatch.setitem(
        sys.modules, "bareun_scoring", SimpleNamespace(diagnose_utterance=fake_diagnose)
    )

    import app.adapters.feedback_adapter as adapter_mod

    monkeypatch.setattr(adapter_mod, "_should_surface", lambda err, policy: True)
    monkeypatch.setattr(pipeline_mod, "to_drill_pairs", lambda fb: [])
    monkeypatch.setattr(pipeline_mod, "to_word_results", lambda **kw: [])

    return captured


async def test_forced_gop_propagates_phoneme_alignment_to_diagnose(monkeypatch):
    """When ``GOP_METHOD=forced``, ``diagnose_utterance`` must receive
    ``use_forced_boundary_gop=True`` and a non-None ``phoneme_alignment``.
    """
    import app.core.pipeline as pipeline_mod

    monkeypatch.setattr(pipeline_mod.settings, "gop_method", "forced")
    monkeypatch.setattr(pipeline_mod.settings, "gop_frame_rate_hz", 50.0)

    fake_spans = [
        SimpleNamespace(phoneme="k0", start_frame=0, end_frame=5, score=-0.4),
        SimpleNamespace(phoneme="aa", start_frame=5, end_frame=10, score=-0.3),
    ]
    captured = _install_pipeline_stubs(monkeypatch, ctc_spans=fake_spans)

    from app.core.models import SpeechRequest

    req = SpeechRequest(jobId="job-forced-1", inputText="가", audio="ZmFrZQ==")
    await pipeline_mod.process_speech_request(req)

    # forced GOP path: must pass use_forced_boundary_gop=True + alignment
    assert captured.get("use_forced_boundary_gop") is True
    pa = captured.get("phoneme_alignment")
    assert pa is not None and len(pa) == 2
    assert pa[0] == {"phoneme": "k0", "start_ms": 0, "end_ms": 100}
    assert pa[1] == {"phoneme": "aa", "start_ms": 100, "end_ms": 200}


async def test_forced_gop_falls_back_to_soft_when_align_returns_none(monkeypatch):
    """If ``ctc_forced_align`` returns None the pipeline must NOT pass
    ``use_forced_boundary_gop=True`` — fall back to soft cleanly.
    """
    import app.core.pipeline as pipeline_mod

    monkeypatch.setattr(pipeline_mod.settings, "gop_method", "forced")

    captured = _install_pipeline_stubs(monkeypatch, ctc_spans=None)

    from app.core.models import SpeechRequest

    req = SpeechRequest(jobId="job-forced-2", inputText="가", audio="ZmFrZQ==")
    await pipeline_mod.process_speech_request(req)

    assert captured.get("use_forced_boundary_gop") is False
    assert captured.get("phoneme_alignment") is None


async def test_soft_gop_default_does_not_request_forced(monkeypatch):
    """Default GOP_METHOD=soft must keep use_forced_boundary_gop=False."""
    import app.core.pipeline as pipeline_mod

    monkeypatch.setattr(pipeline_mod.settings, "gop_method", "soft")

    captured = _install_pipeline_stubs(monkeypatch, ctc_spans=None)

    from app.core.models import SpeechRequest

    req = SpeechRequest(jobId="job-soft-1", inputText="가", audio="ZmFrZQ==")
    await pipeline_mod.process_speech_request(req)

    assert captured.get("use_forced_boundary_gop") is False

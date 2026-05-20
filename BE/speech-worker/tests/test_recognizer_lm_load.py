"""Tests for LM-aware recognizer loading and pipeline decoder selection.

Covers:
* decoder_lm_path=None → greedy, lm is None
* decoder_lm_path set but file absent → graceful fallback + warning, lm is None
* decoder_lm_path set and file exists → lm is not None
* pipeline decoder_mode="greedy" forced even when lm is loaded
* pipeline decoder_mode="auto" selects beam+lm when lm is loaded
* pipeline decoder_mode="auto" falls back to greedy when lm is None

No real model checkpoint is needed — PhonemeRecognizer and the
pipeline call are monkey-patched.
"""

from __future__ import annotations

import asyncio
import json
import logging
import unittest.mock as mock
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_mock_rec(*, lm=None):
    """Return a minimal PhonemeRecognizer-like mock."""
    rec = mock.MagicMock()
    rec.lm = lm
    rec.vocab = {"a": 0, "<pad>": 1}
    rec.sample_rate = 16_000
    return rec


# ---------------------------------------------------------------------------
# _load_recognizer / get_recognizer LM wiring
# ---------------------------------------------------------------------------

class TestLoadRecognizerLmPath:
    """Unit tests for _load_recognizer helper — patched so no real model loads."""

    def test_lm_path_none_passes_none_to_from_checkpoint(self):
        """When lm_path=None, from_checkpoint is called without an LM."""
        from app.core.recognizer import _load_recognizer

        with mock.patch("bareun_asr.PhonemeRecognizer") as MockRec:
            MockRec.from_checkpoint.return_value = _make_mock_rec(lm=None)
            _load_recognizer(
                Path("/fake/checkpoint"),
                Path("/fake/vocab.json"),
                "cpu",
                None,
            )
            _args, _kwargs = MockRec.from_checkpoint.call_args
            assert _kwargs.get("lm_path") is None

    def test_lm_path_set_passes_path_to_from_checkpoint(self, tmp_path):
        """When lm_path is a real file, it is forwarded to from_checkpoint."""
        lm_json = tmp_path / "lm.json"
        lm_json.write_text("{}")  # dummy content

        from app.core.recognizer import _load_recognizer

        with mock.patch("bareun_asr.PhonemeRecognizer") as MockRec:
            MockRec.from_checkpoint.return_value = _make_mock_rec(lm=mock.MagicMock())
            _load_recognizer(
                Path("/fake/checkpoint"),
                Path("/fake/vocab.json"),
                "cpu",
                lm_json,
            )
            _args, _kwargs = MockRec.from_checkpoint.call_args
            assert _kwargs.get("lm_path") == lm_json


class TestGetRecognizerGracefulFallback:
    """Integration test for get_recognizer LM missing-file fallback."""

    def test_missing_lm_file_warns_and_falls_back_to_none(self, tmp_path, caplog):
        """If MODEL_LM_PATH points at a non-existent file, emit WARN and use lm=None."""
        checkpoint = tmp_path / "ckpt"
        checkpoint.mkdir()
        vocab = tmp_path / "vocab.json"
        vocab.write_text(json.dumps({"a": 0, "<pad>": 1}))
        lm_path_missing = tmp_path / "missing_lm.json"  # intentionally absent

        import app.core.recognizer as rec_module

        # Reset the singleton so the test is isolated.
        original_rec = rec_module._recognizer
        original_vocab = rec_module._vocab
        rec_module._recognizer = None
        rec_module._vocab = None
        rec_module._load_lock = asyncio.Lock()

        fake_rec = _make_mock_rec(lm=None)

        # Patch the settings *instance* attributes directly.
        fake_settings = mock.MagicMock()
        fake_settings.model_checkpoint_dir = str(checkpoint)
        fake_settings.model_vocab_path = str(vocab)
        fake_settings.decoder_lm_path = lm_path_missing
        fake_settings.model_device = "cpu"

        try:
            with (
                mock.patch.object(rec_module, "settings", fake_settings),
                mock.patch(
                    "app.core.recognizer._load_recognizer",
                    return_value=fake_rec,
                ) as mock_loader,
                mock.patch(
                    "app.core.pipeline._worker_model_loaded",
                    new=mock.MagicMock(),
                ),
                caplog.at_level(logging.WARNING, logger="app.core.recognizer"),
            ):
                asyncio.get_event_loop().run_until_complete(rec_module.get_recognizer())

                # Verify _load_recognizer was called with lm_path=None (fallback applied).
                _args, _kwargs = mock_loader.call_args
                assert _args[3] is None, "lm_path should be None after missing-file fallback"

                # Verify a WARNING was emitted.
                assert any(
                    "falling back to greedy" in r.message for r in caplog.records
                ), "Expected warning about fallback to greedy"
        finally:
            rec_module._recognizer = original_rec
            rec_module._vocab = original_vocab


# ---------------------------------------------------------------------------
# pipeline.py decoder selection
# ---------------------------------------------------------------------------

class TestPipelineDecoderSelection:
    """Unit tests for decoder selection logic in process_speech_request.

    We test the two decision branches without running the full pipeline by
    inspecting how TranscribeOptions is constructed when given a recognizer
    with/without an LM and different decoder_mode settings.
    """

    def _run_pipeline_with_mocks(
        self, *, lm_loaded: bool, decoder_mode: str, onset_blank_penalty: float = 0.0
    ):
        """Return the TranscribeOptions instance passed to transcribe_full."""
        import importlib
        import app.core.pipeline as pipeline_mod

        mock_lm = mock.MagicMock() if lm_loaded else None
        mock_rec = _make_mock_rec(lm=mock_lm)
        mock_vocab = mock_rec.vocab

        captured_options: list = []

        def fake_transcribe_full(audio, *, sample_rate, options=None):
            captured_options.append(options)
            # Return a minimal TranscribeOutput-like object.
            from bareun_common.schemas import ASRResult
            result = ASRResult(
                phoneme_tokens=["k0", "aa"],
                logits_path="",
                timestamps=[],
                vocab_version="k_sampa_39",
                phoneme_posteriors=[0.9, 0.8],
            )
            import numpy as np
            return mock.MagicMock(
                result=result,
                logits=np.zeros((10, 39)),
                emission_frames=[0, 1],
            )

        mock_rec.transcribe_full = fake_transcribe_full
        mock_rec.sample_rate = 16_000

        import base64, io
        import soundfile as sf
        import numpy as np

        # Build a tiny valid WAV payload.
        buf = io.BytesIO()
        sf.write(buf, np.zeros(160, dtype="float32"), 16_000, format="WAV")
        audio_b64 = base64.b64encode(buf.getvalue()).decode()

        from app.core.models import SpeechRequest

        req = SpeechRequest(
            jobId="test-job",
            inputText="달",
            audio=audio_b64,
            l1=None,
        )

        with (
            mock.patch("app.core.pipeline.get_recognizer", return_value=(mock_rec, mock_vocab)),
            mock.patch("app.core.pipeline.settings") as mock_settings,
            mock.patch("bareun_g2p.to_g2p_result") as mock_g2p,
            mock.patch("bareun_g2p.hangul_to_ksampa", return_value=["t0", "aa", "ll"]),
            mock.patch("bareun_g2p.ksampa_to_hangul", return_value="달"),
            mock.patch("bareun_scoring.diagnose_utterance") as mock_diag,
            mock.patch("bareun_feedback.build_feedback") as mock_fb,
            mock.patch("bareun_feedback.attach_l1_signatures", side_effect=lambda e, _l: e),
            mock.patch("app.adapters.feedback_adapter.to_word_results", return_value=[]),
            mock.patch("app.adapters.feedback_adapter.to_drill_pairs", return_value=[]),
            mock.patch("app.adapters.feedback_adapter._should_surface", return_value=False),
        ):
            from bareun_common.schemas import G2PResult, FeedbackResult
            mock_g2p.return_value = mock.MagicMock(
                pronunciation="달",
                rule_traces=[],
            )
            mock_diag.return_value = mock.MagicMock(errors=[], skipped_reason=None)
            mock_fb.return_value = FeedbackResult(messages=[], highlights=[], drills=[])

            mock_settings.decoder_mode = decoder_mode
            mock_settings.onset_blank_penalty = onset_blank_penalty
            mock_settings.onset_blank_window = 8
            mock_settings.surface_policy = "l1_plus_process"
            mock_settings.default_l1 = None
            mock_settings.min_posterior = None
            mock_settings.max_error_rate = None

            # Wrap in async runner.
            asyncio.get_event_loop().run_until_complete(
                pipeline_mod.process_speech_request(req)
            )

        assert captured_options, "transcribe_full was never called"
        return captured_options[0]

    def test_auto_mode_no_lm_uses_greedy(self):
        """decoder_mode='auto' with no LM → greedy (options=None)."""
        opts = self._run_pipeline_with_mocks(lm_loaded=False, decoder_mode="auto")
        assert opts is None, "Expected options=None (greedy) when no LM is loaded"

    def test_auto_mode_with_lm_uses_beam_lm(self):
        """decoder_mode='auto' with LM loaded → TranscribeOptions(decoder='beam+lm')."""
        from bareun_asr import TranscribeOptions

        opts = self._run_pipeline_with_mocks(lm_loaded=True, decoder_mode="auto")
        assert isinstance(opts, TranscribeOptions), "Expected TranscribeOptions"
        assert opts.decoder == "beam+lm"
        assert opts.lm_alpha == pytest.approx(0.3)

    def test_greedy_mode_forces_greedy_even_with_lm(self):
        """decoder_mode='greedy' → greedy regardless of LM presence."""
        opts = self._run_pipeline_with_mocks(lm_loaded=True, decoder_mode="greedy")
        assert opts is None, "Expected options=None (greedy) when decoder_mode='greedy'"

    def test_greedy_with_onset_penalty_passes_options(self):
        """No LM + onset_blank_penalty>0 → greedy TranscribeOptions carrying the
        leading-onset blank penalty (the LM-free 가카→아카 fix)."""
        from bareun_asr import TranscribeOptions

        opts = self._run_pipeline_with_mocks(
            lm_loaded=False, decoder_mode="auto", onset_blank_penalty=1.0
        )
        assert isinstance(opts, TranscribeOptions)
        assert opts.decoder == "greedy"
        assert opts.onset_blank_penalty == pytest.approx(1.0)

    def test_onset_penalty_ignored_under_beam_lm(self):
        """When the LM is loaded (beam+lm path), the onset penalty is not
        applied — beam+lm already handles the onset regime."""
        from bareun_asr import TranscribeOptions

        opts = self._run_pipeline_with_mocks(
            lm_loaded=True, decoder_mode="auto", onset_blank_penalty=1.0
        )
        assert isinstance(opts, TranscribeOptions)
        assert opts.decoder == "beam+lm"
        # onset_blank_penalty stays at its default (0.0) on the beam+lm options.
        assert opts.onset_blank_penalty == pytest.approx(0.0)

    def test_zero_onset_penalty_still_greedy_none(self):
        """onset_blank_penalty=0.0 (default) preserves the options=None greedy
        path — no behavioral change for non-adopters."""
        opts = self._run_pipeline_with_mocks(
            lm_loaded=False, decoder_mode="auto", onset_blank_penalty=0.0
        )
        assert opts is None

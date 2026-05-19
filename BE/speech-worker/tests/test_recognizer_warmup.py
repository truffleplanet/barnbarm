"""Tests for the startup warmup hooks in ``app.core.recognizer``.

Track N (analysis speedup) wraps the model load with an immediate dummy
forward pass so the first real request doesn't pay the JIT / CUDA
autotune cost. We verify here that:

* ``get_recognizer`` calls ``rec.warmup()`` once, after construction.
* A warmup exception is logged but doesn't break ``get_recognizer``.
* Repeat ``get_recognizer`` calls don't re-trigger warmup (singleton).
"""

from __future__ import annotations

import asyncio
import json
import logging
import unittest.mock as mock


def _make_mock_rec():
    """Return a minimal mock recognizer with a tracked ``warmup`` method."""
    rec = mock.MagicMock()
    rec.lm = None
    rec.vocab = {"a": 0, "<pad>": 1}
    rec.sample_rate = 16_000
    # Default: 42 ms warmup (the value is only used for the log line).
    rec.warmup.return_value = 42
    return rec


def _prep_settings(tmp_path):
    """Build fake settings with a real checkpoint dir / vocab file.

    ``get_recognizer`` checks both for existence before loading, so we
    have to materialize them on disk even when ``_load_recognizer`` is
    monkeypatched.
    """
    checkpoint = tmp_path / "ckpt"
    checkpoint.mkdir()
    vocab = tmp_path / "vocab.json"
    vocab.write_text(json.dumps({"a": 0, "<pad>": 1}))
    fake_settings = mock.MagicMock()
    fake_settings.model_checkpoint_dir = str(checkpoint)
    fake_settings.model_vocab_path = str(vocab)
    fake_settings.decoder_lm_path = None
    fake_settings.model_device = "cpu"
    return fake_settings


def _reset_recognizer_singleton(rec_module):
    rec_module._recognizer = None
    rec_module._vocab = None
    rec_module._load_lock = asyncio.Lock()


class TestRecognizerWarmupTrigger:
    """``get_recognizer`` must drive ``rec.warmup`` exactly once at boot."""

    def test_warmup_called_after_load(self, tmp_path):
        """A successful load triggers exactly one rec.warmup() call."""
        import app.core.recognizer as rec_module

        original_rec, original_vocab = rec_module._recognizer, rec_module._vocab
        _reset_recognizer_singleton(rec_module)
        fake_rec = _make_mock_rec()

        try:
            with (
                mock.patch.object(rec_module, "settings", _prep_settings(tmp_path)),
                mock.patch(
                    "app.core.recognizer._load_recognizer",
                    return_value=fake_rec,
                ),
                mock.patch(
                    "app.core.pipeline._worker_model_loaded",
                    new=mock.MagicMock(),
                ),
            ):
                asyncio.get_event_loop().run_until_complete(
                    rec_module.get_recognizer()
                )
                assert fake_rec.warmup.call_count == 1
        finally:
            rec_module._recognizer = original_rec
            rec_module._vocab = original_vocab

    def test_warmup_failure_is_non_fatal(self, tmp_path, caplog):
        """Warmup raising should not break get_recognizer.

        Production must continue to serve even if (e.g.) the warmup
        forward hits an OOM or driver glitch — the recognizer is still
        loaded and the next real request will just absorb the cold
        cost.
        """
        import app.core.recognizer as rec_module

        original_rec, original_vocab = rec_module._recognizer, rec_module._vocab
        _reset_recognizer_singleton(rec_module)
        fake_rec = _make_mock_rec()
        fake_rec.warmup.side_effect = RuntimeError("simulated CUDA OOM")

        try:
            with (
                mock.patch.object(rec_module, "settings", _prep_settings(tmp_path)),
                mock.patch(
                    "app.core.recognizer._load_recognizer",
                    return_value=fake_rec,
                ),
                mock.patch(
                    "app.core.pipeline._worker_model_loaded",
                    new=mock.MagicMock(),
                ),
                caplog.at_level(logging.WARNING, logger="app.core.recognizer"),
            ):
                rec, _ = asyncio.get_event_loop().run_until_complete(
                    rec_module.get_recognizer()
                )
                assert rec is fake_rec, "load result must still be returned"
                assert any(
                    "warmup forward failed" in r.message for r in caplog.records
                ), "expected a WARN log when warmup raises"
        finally:
            rec_module._recognizer = original_rec
            rec_module._vocab = original_vocab

    def test_warmup_only_runs_once_across_calls(self, tmp_path):
        """Second get_recognizer() returns the singleton — no extra warmup."""
        import app.core.recognizer as rec_module

        original_rec, original_vocab = rec_module._recognizer, rec_module._vocab
        _reset_recognizer_singleton(rec_module)
        fake_rec = _make_mock_rec()

        try:
            with (
                mock.patch.object(rec_module, "settings", _prep_settings(tmp_path)),
                mock.patch(
                    "app.core.recognizer._load_recognizer",
                    return_value=fake_rec,
                ),
                mock.patch(
                    "app.core.pipeline._worker_model_loaded",
                    new=mock.MagicMock(),
                ),
            ):
                loop = asyncio.get_event_loop()
                loop.run_until_complete(rec_module.get_recognizer())
                loop.run_until_complete(rec_module.get_recognizer())
                assert fake_rec.warmup.call_count == 1, (
                    "warmup must not re-fire on subsequent get_recognizer calls"
                )
        finally:
            rec_module._recognizer = original_rec
            rec_module._vocab = original_vocab

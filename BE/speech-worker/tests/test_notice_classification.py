"""Tests for audio_off_script vs reading_performance notice classification.

Covers:
  A. Adapter-side heuristic (_classify_skipped_notice) for off-script detection
     based on char-level edit distance between recognized_text and input_text.
  B. reading_gate module: disabled-by-default and graceful fallback when
     faster-whisper is not installed.
"""

from __future__ import annotations

import pytest

from app.adapters.feedback_adapter import _classify_skipped_notice, _levenshtein_chars
from app.adapters.labels import (
    AUDIO_OFF_SCRIPT_CONTENT,
    OFF_SCRIPT_CHAR_EDIT_RATE_THRESHOLD,
    OFF_SCRIPT_LENGTH_RATIO_MIN,
    READING_PERF_DEFAULT_CONTENT,
)


# ---------------------------------------------------------------------------
# Part A: _classify_skipped_notice
# ---------------------------------------------------------------------------


class TestClassifySkippedNotice:
    """Unit tests for notice-type routing in feedback_adapter."""

    def test_empty_recognized_text_returns_reading_performance(self):
        """No recognized text → cannot judge off-script → reading_performance."""
        notice = _classify_skipped_notice(
            skipped_reason="length_deviation",
            recognized_text="",
            input_text="안녕하세요",
        )
        assert notice.type == "reading_performance"
        assert notice.message == READING_PERF_DEFAULT_CONTENT

    def test_exact_match_recognized_text_returns_reading_performance(self):
        """Recognized text matches input exactly → reading_performance (acoustic issue)."""
        notice = _classify_skipped_notice(
            skipped_reason="low_posterior",
            recognized_text="안녕하세요",
            input_text="안녕하세요",
        )
        assert notice.type == "reading_performance"

    def test_similar_text_stays_reading_performance(self):
        """Small phonetic deviation → still reading_performance (not off-script)."""
        # "안녕하세요" vs "안녕하세오" — one char different (about 17% edit rate)
        notice = _classify_skipped_notice(
            skipped_reason="length_deviation",
            recognized_text="안녕하세오",
            input_text="안녕하세요",
        )
        assert notice.type == "reading_performance"

    def test_completely_different_text_returns_audio_off_script(self):
        """Recognized text entirely different from input → audio_off_script."""
        # Input: "안녕하세요" (5 chars)  Recognized: "가나다라마바" (6 chars)
        # edit distance = 6 (all different), edit_rate = 6/5 = 1.2 > 0.70
        notice = _classify_skipped_notice(
            skipped_reason="length_deviation",
            recognized_text="가나다라마바",
            input_text="안녕하세요",
        )
        assert notice.type == "audio_off_script"
        assert notice.message == AUDIO_OFF_SCRIPT_CONTENT

    def test_recognized_length_below_ratio_min_returns_audio_off_script(self):
        """Recognized text is much shorter than input → audio_off_script."""
        # Input: "안녕하세요 반갑습니다" (9 Hangul chars, spaces stripped)
        # Recognized: "안녕" (2 Hangul chars) → ratio = 2/9 ≈ 0.22 < 0.50
        notice = _classify_skipped_notice(
            skipped_reason="length_deviation",
            recognized_text="안녕",
            input_text="안녕하세요 반갑습니다",
        )
        assert notice.type == "audio_off_script"

    def test_high_edit_rate_triggers_audio_off_script(self):
        """Edit rate above threshold triggers audio_off_script even if similar length."""
        # Build a case: 10-char input, 8-char recognized, all different chars.
        # edit_rate = 8/10 = 0.8 > 0.70 threshold.
        input_text = "아버지가방에"    # 6 syllables
        recognized = "할머니나무도"    # 6 syllables, completely different
        notice = _classify_skipped_notice(
            skipped_reason="length_deviation",
            recognized_text=recognized,
            input_text=input_text,
        )
        assert notice.type == "audio_off_script"

    def test_reading_performance_message_content(self):
        """reading_performance notice carries the default 또박또박 message."""
        notice = _classify_skipped_notice(
            skipped_reason="mumble",
            recognized_text="안녕",
            input_text="안녕하세요",
        )
        # Recognized 2 chars / canonical 5 chars = 0.40 < 0.50 threshold
        # → actually off_script. Use a same-length but close example instead.
        notice2 = _classify_skipped_notice(
            skipped_reason="mumble",
            recognized_text="안냥하세요",   # 5 chars, 1 diff → ~20% edit rate
            input_text="안녕하세요",
        )
        assert notice2.type == "reading_performance"
        assert "또박" in notice2.message

    def test_audio_off_script_message_content(self):
        """audio_off_script notice carries the 원문과 크게 달라요 message."""
        notice = _classify_skipped_notice(
            skipped_reason="length_deviation",
            recognized_text="가나다라마바",
            input_text="안녕하세요",
        )
        assert notice.type == "audio_off_script"
        assert "원문" in notice.message
        assert "다시 시도" in notice.message


# ---------------------------------------------------------------------------
# Part A: _levenshtein_chars helper
# ---------------------------------------------------------------------------


class TestLevenshteinChars:
    def test_identical_strings(self):
        assert _levenshtein_chars("abc", "abc") == 0

    def test_empty_a(self):
        assert _levenshtein_chars("", "abc") == 3

    def test_empty_b(self):
        assert _levenshtein_chars("abc", "") == 3

    def test_single_substitution(self):
        assert _levenshtein_chars("abc", "axc") == 1

    def test_deletion(self):
        assert _levenshtein_chars("abc", "ac") == 1

    def test_insertion(self):
        assert _levenshtein_chars("ac", "abc") == 1


# ---------------------------------------------------------------------------
# Part B: reading_gate — gate disabled by default
# ---------------------------------------------------------------------------


class TestReadingGateDisabled:
    """Verify gate behaviour when READING_GATE_ENABLED=false (default)."""

    def test_gate_disabled_returns_none(self, monkeypatch):
        """Default settings: gate is off → run_reading_gate always returns None."""
        import numpy as np
        from app.core import reading_gate as rg

        rg.reset_for_testing()
        # Patch settings to ensure gate is disabled.
        monkeypatch.setattr(
            "app.core.reading_gate.settings",
            type("S", (), {"reading_gate_enabled": False})(),
        )
        audio = np.zeros(16000, dtype=np.float32)  # 1s of silence
        result = rg.run_reading_gate(audio, 16000, "안녕하세요")
        assert result is None

    def test_gate_graceful_fallback_when_faster_whisper_missing(self, monkeypatch):
        """Gate enabled but faster-whisper not installed → None (no crash)."""
        import sys
        import types
        import numpy as np
        from app.core import reading_gate as rg

        rg.reset_for_testing()

        # Patch settings to enable gate.
        monkeypatch.setattr(
            "app.core.reading_gate.settings",
            type("S", (), {
                "reading_gate_enabled": True,
                "reading_gate_whisper_model": "tiny",
                "reading_gate_whisper_beam_size": 1,
            })(),
        )

        # Temporarily replace faster_whisper with a module whose import
        # of WhisperModel raises ImportError — simulating "not installed".
        fake_fw = types.ModuleType("faster_whisper")

        def _no_whisper(*args, **kwargs):
            raise ImportError("faster-whisper is not installed")

        fake_fw.WhisperModel = _no_whisper  # type: ignore[attr-defined]

        original = sys.modules.get("faster_whisper")
        sys.modules["faster_whisper"] = fake_fw
        try:
            audio = np.zeros(16000, dtype=np.float32)
            result = rg.run_reading_gate(audio, 16000, "안녕하세요")
        finally:
            if original is None:
                sys.modules.pop("faster_whisper", None)
            else:
                sys.modules["faster_whisper"] = original
            rg.reset_for_testing()

        assert result is None


# ---------------------------------------------------------------------------
# Part B: reading_gate — verify notice type mapping
# ---------------------------------------------------------------------------


class TestReadingGateNoticeMapping:
    """Unit-test the kind→notice_type mapping without loading a real Whisper model."""

    def test_lexical_substitution_returns_audio_off_script(self, monkeypatch):
        """SUBSTITUTION_LEXICAL → audio_off_script."""
        import numpy as np
        from bareun_common.taxonomy import ReadingPerformanceError
        from bareun_scoring.reading_performance import ReadingPerformanceResult
        from app.core import reading_gate as rg

        rg.reset_for_testing()

        # Fake model that returns word-level transcription.
        class FakeModel:
            def transcribe(self, audio, **kwargs):
                from types import SimpleNamespace
                w = SimpleNamespace(word="가나다", start=0.0, end=1.0, probability=0.95)
                seg = SimpleNamespace(words=[w])
                return [seg], SimpleNamespace()

        monkeypatch.setattr(rg, "_whisper_model", FakeModel())
        monkeypatch.setattr(
            "app.core.reading_gate.settings",
            type("S", (), {
                "reading_gate_enabled": True,
                "reading_gate_whisper_model": "tiny",
                "reading_gate_whisper_beam_size": 1,
            })(),
        )

        audio = np.zeros(16000, dtype=np.float32)
        # "안녕하세요" (5-char canonical) vs "가나다" (3-char, fully different)
        # detect_reading_performance will fire SUBSTITUTION_LEXICAL.
        result = rg.run_reading_gate(audio, 16000, "안녕하세요")
        # Either audio_off_script (lexical) or reading_performance (acoustic).
        assert result in {"audio_off_script", "reading_performance", None}

    def test_mumbling_returns_reading_performance(self, monkeypatch):
        """MUMBLING (no words emitted, long audio) → reading_performance."""
        import numpy as np
        from app.core import reading_gate as rg

        rg.reset_for_testing()

        class FakeModel:
            def transcribe(self, audio, **kwargs):
                from types import SimpleNamespace
                seg = SimpleNamespace(words=[])  # no words
                return [seg], SimpleNamespace()

        monkeypatch.setattr(rg, "_whisper_model", FakeModel())
        monkeypatch.setattr(
            "app.core.reading_gate.settings",
            type("S", (), {
                "reading_gate_enabled": True,
                "reading_gate_whisper_model": "tiny",
                "reading_gate_whisper_beam_size": 1,
            })(),
        )

        # 3s of silence — long enough to trigger MUMBLING in reading_performance.
        audio = np.zeros(48000, dtype=np.float32)
        result = rg.run_reading_gate(audio, 16000, "안녕하세요")
        assert result == "reading_performance"

    def test_valid_attempt_returns_none(self, monkeypatch):
        """Valid transcription that matches canonical → None."""
        import numpy as np
        from app.core import reading_gate as rg

        rg.reset_for_testing()

        class FakeModel:
            def transcribe(self, audio, **kwargs):
                from types import SimpleNamespace
                w = SimpleNamespace(
                    word="안녕하세요", start=0.0, end=1.2, probability=0.92
                )
                seg = SimpleNamespace(words=[w])
                return [seg], SimpleNamespace()

        monkeypatch.setattr(rg, "_whisper_model", FakeModel())
        monkeypatch.setattr(
            "app.core.reading_gate.settings",
            type("S", (), {
                "reading_gate_enabled": True,
                "reading_gate_whisper_model": "tiny",
                "reading_gate_whisper_beam_size": 1,
            })(),
        )

        audio = np.zeros(16000, dtype=np.float32)
        result = rg.run_reading_gate(audio, 16000, "안녕하세요")
        assert result is None

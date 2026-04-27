from __future__ import annotations

import pytest
from bareun_tts.synth import BackendError, InputMode, TTSBackend


class _FakeBackend(TTSBackend):
    name = "fake"
    version = "0.0.0"
    supported_input_modes = frozenset({"raw", "g2p_pron"})

    def synthesize(
        self,
        text: str,
        *,
        input_mode: InputMode,
        voice_id: str | None = None,
    ) -> bytes:
        self._check_mode(input_mode)
        return f"WAV:{input_mode}:{text}".encode()


def test_synthesize_ok_in_supported_mode():
    be = _FakeBackend()
    out = be.synthesize("안녕", input_mode="raw")
    assert out == b"WAV:raw:\xec\x95\x88\xeb\x85\x95"


def test_unsupported_mode_rejected():
    be = _FakeBackend()
    with pytest.raises(ValueError, match="not supported"):
        be.synthesize("안녕", input_mode="jamo")


def test_close_is_idempotent_noop():
    be = _FakeBackend()
    assert be.close() is None
    assert be.close() is None


def test_abstract_cannot_be_instantiated():
    with pytest.raises(TypeError):
        TTSBackend()  # type: ignore[abstract]


def test_backend_error_is_runtime_error():
    assert issubclass(BackendError, RuntimeError)

"""device / dtype resolver — torch 없이 동작하는 부분만 검증.

전체 모델 로드는 통합 테스트에서. 여기선 silent-CPU-fallback 가드 (트랙 J1
약속) 가 유지되는지에 집중.
"""

from __future__ import annotations

import pytest

from app.core import whisper_service


class TestResolveDevice:
    def test_auto_returns_cpu_when_no_cuda(self, monkeypatch):
        monkeypatch.setattr(whisper_service, "_cuda_available", lambda: False)
        assert whisper_service._resolve_device("auto") == "cpu"

    def test_auto_returns_cuda_when_available(self, monkeypatch):
        monkeypatch.setattr(whisper_service, "_cuda_available", lambda: True)
        assert whisper_service._resolve_device("auto") == "cuda"

    def test_cpu_explicit(self, monkeypatch):
        monkeypatch.setattr(whisper_service, "_cuda_available", lambda: True)
        assert whisper_service._resolve_device("cpu") == "cpu"

    def test_cuda_explicit_with_gpu(self, monkeypatch):
        monkeypatch.setattr(whisper_service, "_cuda_available", lambda: True)
        assert whisper_service._resolve_device("cuda") == "cuda"

    def test_cuda_zero_explicit_with_gpu(self, monkeypatch):
        monkeypatch.setattr(whisper_service, "_cuda_available", lambda: True)
        assert whisper_service._resolve_device("cuda:0") == "cuda:0"

    def test_cuda_explicit_without_gpu_hard_fails(self, monkeypatch):
        # 사고 방지: cuda 명시 + CUDA 미가용 → ValueError. silent cpu fallback X.
        monkeypatch.setattr(whisper_service, "_cuda_available", lambda: False)
        with pytest.raises(ValueError, match="CUDA is not available"):
            whisper_service._resolve_device("cuda")

    def test_unknown_value_raises(self):
        with pytest.raises(ValueError, match="Unknown WHISPER_DEVICE"):
            whisper_service._resolve_device("tpu")


class TestSegmentParser:
    """transformers timestamp 디코딩 텍스트 파싱."""

    def test_parse_two_segments(self):
        decoded = "<|0.00|>안녕하세요<|2.50|><|2.50|>오늘 날씨가 좋네요<|5.00|>"
        out = whisper_service._parse_segments_with_timestamps(decoded)
        # 첫 segment (0.00→2.50) + 두 번째 (2.50→5.00).
        assert len(out) >= 1
        assert out[0]["start"] == 0.0
        assert out[0]["end"] == 2.5
        assert "안녕" in out[0]["text"]

    def test_parse_empty(self):
        assert whisper_service._parse_segments_with_timestamps("") == []

    def test_parse_skips_empty_text(self):
        decoded = "<|0.00|><|2.00|>안녕<|3.00|>"
        out = whisper_service._parse_segments_with_timestamps(decoded)
        # 첫 segment 는 text 비어 있어 skip, 두 번째만 남음.
        assert len(out) == 1
        assert out[0]["text"].strip() == "안녕"

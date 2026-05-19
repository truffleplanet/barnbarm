"""deploy.py 의 POD_NAME 분기 단위 테스트.

runpod SDK 호출 없이 ``_build_pod_env`` / ``_resolve_pod_ports`` 만 검증.
"""

from __future__ import annotations

import importlib

import pytest


def _reload(monkeypatch, env: dict[str, str | None]):
    for k, v in env.items():
        if v is None:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, v)
    import deploy  # type: ignore[import]
    importlib.reload(deploy)
    return deploy


class TestWhisperPodEnv:
    def test_whisper_pod_includes_model_toggles(self, monkeypatch):
        d = _reload(
            monkeypatch,
            {
                "POD_NAME": "bareun-whisper-worker",
                "WHISPER_MODEL_ID": "openai/whisper-small",
                "WHISPER_DEVICE": "cuda",
                "WHISPER_DTYPE": "fp16",
                "WHISPER_LANGUAGE": "ko",
                "WHISPER_BEAM_SIZE": "1",
                "HF_TOKEN": "hf_secret",
                # Track Q (2026-05-19) — whisper-worker 도 Kafka 통신.
                "KAFKA_BOOTSTRAP_SERVERS": "10.0.0.1:9092",
            },
        )
        env = d._build_pod_env("dh/img:abc")
        assert env["WHISPER_MODEL_ID"] == "openai/whisper-small"
        assert env["WHISPER_DEVICE"] == "cuda"
        assert env["WHISPER_DTYPE"] == "fp16"
        assert env["WHISPER_LANGUAGE"] == "ko"
        assert env["WHISPER_BEAM_SIZE"] == "1"
        assert env["DEPLOYED_IMAGE"] == "dh/img:abc"
        # HF_TOKEN 은 런타임 다운로드 가능성 위해 전달.
        assert env["HF_TOKEN"] == "hf_secret"
        # Track Q 이후 Kafka env 필수 — speech / conversation Pod 과 동일.
        assert env["KAFKA_BOOTSTRAP_SERVERS"] == "10.0.0.1:9092"
        # speech-worker 전용 키는 빠져 있어야.
        assert "SURFACE_POLICY" not in env
        assert "MODEL_DEVICE" not in env

    def test_whisper_pod_without_hf_token_omits_it(self, monkeypatch):
        d = _reload(
            monkeypatch,
            {
                "POD_NAME": "bareun-whisper-worker",
                "HF_TOKEN": None,
                "KAFKA_BOOTSTRAP_SERVERS": "kafka:9092",
            },
        )
        env = d._build_pod_env("img:x")
        assert "HF_TOKEN" not in env  # 미설정이면 누락 (빈 문자열 노출 X)
        assert env["KAFKA_BOOTSTRAP_SERVERS"] == "kafka:9092"


class TestSpeechPodEnvUnchanged:
    """speech / conversation Pod 의 env 셋은 기존 동작 보존 (회귀 0)."""

    def test_speech_pod_keeps_kafka_env(self, monkeypatch):
        d = _reload(
            monkeypatch,
            {
                "POD_NAME": "bareun-speech-worker",
                "KAFKA_BOOTSTRAP_SERVERS": "10.0.0.1:9092",
                "MODEL_DEVICE": "auto",
                "SURFACE_POLICY": "all",
            },
        )
        env = d._build_pod_env("dh/speech:t1")
        assert env["KAFKA_BOOTSTRAP_SERVERS"] == "10.0.0.1:9092"
        assert env["MODEL_DEVICE"] == "auto"
        assert env["SURFACE_POLICY"] == "all"
        assert env["DEPLOYED_IMAGE"] == "dh/speech:t1"
        # whisper 전용 키는 들어가지 않아야.
        assert "WHISPER_MODEL_ID" not in env

    def test_conversation_pod_keeps_kafka_env(self, monkeypatch):
        d = _reload(
            monkeypatch,
            {
                "POD_NAME": "bareun-conversation-worker",
                "KAFKA_BOOTSTRAP_SERVERS": "10.0.0.1:9092",
            },
        )
        env = d._build_pod_env("dh/conv:t1")
        assert env["KAFKA_BOOTSTRAP_SERVERS"] == "10.0.0.1:9092"
        assert "WHISPER_MODEL_ID" not in env


class TestResolvePorts:
    def test_whisper_pod_has_no_ports(self, monkeypatch):
        # Track Q (2026-05-19): whisper-worker 가 HTTP/WS → Kafka 로 전환.
        # 따라서 Pod inbound proxy port 노출 불필요 — speech / conversation Pod
        # 과 동일하게 빈 문자열.
        d = _reload(
            monkeypatch,
            {"POD_NAME": "bareun-whisper-worker", "POD_PORTS": None},
        )
        assert d._resolve_pod_ports() == ""

    def test_speech_pod_has_no_ports(self, monkeypatch):
        d = _reload(
            monkeypatch,
            {"POD_NAME": "bareun-speech-worker", "POD_PORTS": None},
        )
        assert d._resolve_pod_ports() == ""

    def test_conversation_pod_has_no_ports(self, monkeypatch):
        d = _reload(
            monkeypatch,
            {"POD_NAME": "bareun-conversation-worker", "POD_PORTS": None},
        )
        assert d._resolve_pod_ports() == ""

    def test_pod_ports_override_wins(self, monkeypatch):
        d = _reload(
            monkeypatch,
            {
                "POD_NAME": "bareun-whisper-worker",
                "POD_PORTS": "9090/http,9091/tcp",
            },
        )
        assert d._resolve_pod_ports() == "9090/http,9091/tcp"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

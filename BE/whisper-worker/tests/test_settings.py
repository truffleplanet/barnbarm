"""Settings 단위 — 기본값 + env 토글 회귀 가드.

Track Q (2026-05-19): HTTP/WS streaming knobs(``ws_max_audio_seconds``,
``ws_first_chunk_timeout_s``) 제거 + Kafka 설정(``kafka_*``) 신설.
"""

from __future__ import annotations

import importlib

import pytest


def _fresh_settings():
    # functools.lru_cache 가 process scope 라 reload + cache clear.
    import app.config.settings as s

    importlib.reload(s)
    s.get_settings.cache_clear()
    return s.Settings()


class TestDefaults:
    def test_default_model_id(self, monkeypatch):
        for k in (
            "WHISPER_MODEL_ID",
            "WHISPER_MODEL_SIZE",
            "WHISPER_DEVICE",
            "WHISPER_LANGUAGE",
            "HF_TOKEN",
        ):
            monkeypatch.delenv(k, raising=False)
        s = _fresh_settings()
        assert s.whisper_model_id == "openai/whisper-small"
        assert s.whisper_device == "auto"
        assert s.whisper_dtype == "auto"
        assert s.whisper_language == "ko"
        assert s.whisper_task == "transcribe"
        assert s.whisper_beam_size == 1
        assert s.server_port == 8004
        assert s.target_sample_rate == 16_000

    def test_legacy_alias_model_size(self, monkeypatch):
        # 트랙 J1 의 `WHISPER_MODEL_SIZE` 도 받아들여 호환.
        monkeypatch.delenv("WHISPER_MODEL_ID", raising=False)
        monkeypatch.setenv("WHISPER_MODEL_SIZE", "openai/whisper-tiny")
        s = _fresh_settings()
        assert s.whisper_model_id == "openai/whisper-tiny"

    def test_kafka_defaults(self, monkeypatch):
        for k in (
            "KAFKA_BOOTSTRAP_SERVERS",
            "DEV_KAFKA_BOOTSTRAP_SERVERS",
            "LOCAL_KAFKA_BOOTSTRAP_SERVERS",
            "KAFKA_WHISPER_REQUEST_TOPIC",
            "KAFKA_WHISPER_RESPONSE_TOPIC",
            "KAFKA_GROUP_ID",
            "KAFKA_AUTO_OFFSET_RESET",
        ):
            monkeypatch.delenv(k, raising=False)
        s = _fresh_settings()
        assert s.kafka_bootstrap_servers == "kafka:9092"
        assert s.kafka_whisper_request_topic == "whisper_request"
        assert s.kafka_whisper_response_topic == "whisper_response"
        assert s.kafka_group_id == "whisper-worker-group"
        assert s.kafka_auto_offset_reset == "earliest"


class TestEnvOverride:
    def test_override_model_id(self, monkeypatch):
        monkeypatch.setenv(
            "WHISPER_MODEL_ID", "ghost613/whisper-large-v3-turbo-korean"
        )
        s = _fresh_settings()
        assert s.whisper_model_id == "ghost613/whisper-large-v3-turbo-korean"

    def test_override_device_and_dtype(self, monkeypatch):
        monkeypatch.setenv("WHISPER_DEVICE", "cpu")
        monkeypatch.setenv("WHISPER_DTYPE", "fp32")
        s = _fresh_settings()
        assert s.whisper_device == "cpu"
        assert s.whisper_dtype == "fp32"

    def test_invalid_dtype_rejected(self, monkeypatch):
        monkeypatch.setenv("WHISPER_DTYPE", "bogus")
        import pydantic

        with pytest.raises((pydantic.ValidationError, ValueError)):
            _fresh_settings()

    def test_server_port_override(self, monkeypatch):
        monkeypatch.setenv("HEALTH_PORT", "9099")
        s = _fresh_settings()
        assert s.server_port == 9099

    def test_hf_token_alias(self, monkeypatch):
        monkeypatch.delenv("HF_TOKEN", raising=False)
        monkeypatch.setenv("HUGGINGFACE_HUB_TOKEN", "hf_xxx")
        s = _fresh_settings()
        assert s.hf_token == "hf_xxx"

    def test_kafka_bootstrap_aliases(self, monkeypatch):
        # speech-worker / conversation-worker 와 동일 alias 셋.
        monkeypatch.delenv("KAFKA_BOOTSTRAP_SERVERS", raising=False)
        monkeypatch.setenv("LOCAL_KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
        s = _fresh_settings()
        assert s.kafka_bootstrap_servers == "localhost:9092"

    def test_kafka_topic_override(self, monkeypatch):
        monkeypatch.setenv("KAFKA_WHISPER_REQUEST_TOPIC", "custom_whisper_in")
        monkeypatch.setenv("KAFKA_WHISPER_RESPONSE_TOPIC", "custom_whisper_out")
        s = _fresh_settings()
        assert s.kafka_whisper_request_topic == "custom_whisper_in"
        assert s.kafka_whisper_response_topic == "custom_whisper_out"

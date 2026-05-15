"""LS4 — speech_router Prometheus 메트릭 등록 단위 테스트.

메트릭 실제 동작(observe/inc)을 테스트하는 대신,
레지스트리에 메트릭이 올바른 이름과 레이블로 등록되어 있는지 검증한다.
"""

from __future__ import annotations

import pytest
from prometheus_client import REGISTRY


def _find_metric(name: str):
    """REGISTRY에서 name(또는 name에서 _total 접미사 제거한 기본 이름)으로
    등록된 collector를 반환.

    prometheus_client는 Counter를 '_total' 접미사 없는 기본 이름과
    '_total' 포함 이름 모두 _names_to_collectors에 등록한다.
    Histogram은 기본 이름만 등록된다.
    """
    # 우선 정확한 이름으로 검색, 없으면 _total 없는 기본 이름으로 재시도
    candidates = [name, name.removesuffix("_total")]
    for candidate in candidates:
        collector = REGISTRY._names_to_collectors.get(candidate)
        if collector is not None:
            return collector
    return None


def test_speech_create_duration_histogram_registered():
    """bareun_speech_create_duration_seconds 히스토그램이 등록되어 있어야 한다."""
    # speech_router 임포트 시 메트릭이 등록됨
    import app.api.routes.speech_router  # noqa: F401

    metric = _find_metric("bareun_speech_create_duration_seconds")
    assert metric is not None, "bareun_speech_create_duration_seconds 미등록"
    assert "phase" in metric._labelnames


def test_speech_records_counter_registered():
    """bareun_speech_records_total 카운터가 등록되어 있어야 한다."""
    import app.api.routes.speech_router  # noqa: F401

    metric = _find_metric("bareun_speech_records_total")
    assert metric is not None, "bareun_speech_records_total 미등록"
    assert "result" in metric._labelnames


def test_speech_get_duration_histogram_registered():
    """bareun_speech_get_duration_seconds 히스토그램이 등록되어 있어야 한다."""
    import app.api.routes.speech_router  # noqa: F401

    metric = _find_metric("bareun_speech_get_duration_seconds")
    assert metric is not None, "bareun_speech_get_duration_seconds 미등록"
    assert "phase" in metric._labelnames


def test_speech_schema_version_counter_registered():
    """bareun_speech_schema_version_total 카운터가 등록되어 있어야 한다."""
    import app.api.routes.speech_router  # noqa: F401

    metric = _find_metric("bareun_speech_schema_version_total")
    assert metric is not None, "bareun_speech_schema_version_total 미등록"
    assert "source" in metric._labelnames


def test_speech_augment_source_counter_registered():
    """bareun_speech_augment_source_total 카운터가 등록되어 있어야 한다."""
    import app.api.routes.speech_router  # noqa: F401

    metric = _find_metric("bareun_speech_augment_source_total")
    assert metric is not None, "bareun_speech_augment_source_total 미등록"
    assert "source" in metric._labelnames


def test_create_duration_has_correct_bucket_range():
    """bucket 설계 검증 — 최소(0.005s)·최대(5s) 확인."""
    import app.api.routes.speech_router as mod

    buckets = mod._SHORT_BUCKETS
    assert buckets[0] <= 0.005, f"최소 bucket이 너무 큼: {buckets[0]}"
    assert buckets[-1] >= 5.0, f"최대 bucket이 너무 작음: {buckets[-1]}"
    assert len(buckets) <= 12, f"bucket 수가 너무 많음(cardinality 주의): {len(buckets)}"

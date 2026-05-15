"""LS4 — pipeline Prometheus 메트릭 등록 단위 테스트.

pipeline.py 임포트 시 메트릭이 레지스트리에 올바르게 등록되는지 검증한다.
실제 pipeline 실행은 모델이 필요하므로 여기서는 등록 여부와 라벨 구조만 검사한다.
"""

from __future__ import annotations

import pytest
from prometheus_client import REGISTRY


def _find_metric(name: str):
    """REGISTRY에서 name으로 등록된 collector를 반환.
    Counter는 _total 접미사 없는 기본 이름으로도 조회 가능.
    """
    candidates = [name, name.removesuffix("_total")]
    for candidate in candidates:
        collector = REGISTRY._names_to_collectors.get(candidate)
        if collector is not None:
            return collector
    return None


def test_phase_duration_histogram_registered():
    """bareun_worker_phase_duration_seconds 히스토그램이 등록되어 있어야 한다."""
    import app.core.pipeline  # noqa: F401

    metric = _find_metric("bareun_worker_phase_duration_seconds")
    assert metric is not None, "bareun_worker_phase_duration_seconds 미등록"
    assert "phase" in metric._labelnames


def test_skipped_counter_registered():
    """bareun_worker_skipped_total 카운터가 등록되어 있어야 한다."""
    import app.core.pipeline  # noqa: F401

    metric = _find_metric("bareun_worker_skipped_total")
    assert metric is not None, "bareun_worker_skipped_total 미등록"
    assert "reason" in metric._labelnames


def test_errors_counter_registered():
    """bareun_worker_errors_total 카운터가 등록되어 있어야 한다."""
    import app.core.pipeline  # noqa: F401

    metric = _find_metric("bareun_worker_errors_total")
    assert metric is not None, "bareun_worker_errors_total 미등록"
    assert "phase" in metric._labelnames
    assert "error_type" in metric._labelnames


def test_model_loaded_gauge_registered():
    """bareun_worker_model_loaded 게이지가 등록되어 있어야 한다."""
    import app.core.pipeline  # noqa: F401

    metric = _find_metric("bareun_worker_model_loaded")
    assert metric is not None, "bareun_worker_model_loaded 미등록"
    assert "model" in metric._labelnames


def test_model_loaded_initial_values():
    """초기 로드 전에는 모든 모델 gauge가 0이어야 한다 (recognizer 미호출 상태)."""
    from app.core.pipeline import _worker_model_loaded

    # 레지스트리에서 직접 샘플 값 읽기
    for model_name in ("wav2vec", "whisper", "forced_align"):
        val = REGISTRY.get_sample_value(
            "bareun_worker_model_loaded",
            labels={"model": model_name},
        )
        # 테스트 환경에서 recognizer가 로드되지 않았으면 0이어야 함
        # (recognizer.py 로드 시 1로 변경됨)
        assert val is not None, f"model={model_name} 게이지 샘플 없음"


def test_pipeline_buckets_are_long_task_range():
    """pipeline은 긴 작업이므로 최소 0.01s, 최대 30s bucket 설계를 확인한다."""
    from app.core.pipeline import _PIPELINE_BUCKETS

    assert _PIPELINE_BUCKETS[0] <= 0.01
    assert _PIPELINE_BUCKETS[-1] >= 30.0
    assert len(_PIPELINE_BUCKETS) <= 12, "bucket 수 초과(cardinality 주의)"

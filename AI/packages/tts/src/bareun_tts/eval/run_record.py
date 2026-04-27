"""Pydantic model for one (backend, input_mode, case) synthesis+eval result.

Run records are serialized as JSONL to `reports/tts_eval_runs/` so a crashed
run can resume by reading back completed case_ids. The file is tracked so
reviewers can diff results across branches.
"""

from __future__ import annotations

import datetime as _dt
from typing import Literal

from pydantic import BaseModel, Field

from bareun_tts.synth import InputMode


class RunRecord(BaseModel):
    case_id: str
    backend_name: str
    backend_version: str
    input_mode: InputMode
    voice_id: str | None = None
    seed: int | None = None

    wav_path: str
    wav_sha256: str
    duration_s: float | None = None

    asr_text: str
    asr_model: str  # e.g. "faster-whisper:large-v3"

    matched_variant_idx: int
    matched_is_principal: bool
    cer: float
    per_jamo: float
    passed: bool  # cer <= threshold (threshold chosen at run time)
    cer_threshold: float

    applied_rule_ids: list[str] = Field(default_factory=list)
    oov_categories: list[str] = Field(default_factory=list)
    priority: Literal["P0", "P1", "P2"]

    error_notes: str | None = None
    timestamp: _dt.datetime = Field(default_factory=lambda: _dt.datetime.now(_dt.UTC))

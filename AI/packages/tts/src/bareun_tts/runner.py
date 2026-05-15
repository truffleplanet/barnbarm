"""End-to-end experiment runner for a single (backend, input_mode, suite) triple.

Callable both from `scripts/run_tts_experiment.py` (Hydra CLI) and from
notebooks. Handles: input preparation, synthesis, wav persistence, ASR,
variant matching, metric computation, and JSONL record writing. Resumable:
on restart, cases whose `case_id` is already in the JSONL are skipped.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from bareun_common.logging_util import get_logger
from bareun_tts.eval import RunRecord, match_variant
from bareun_tts.eval.metrics import cer, per_jamo
from bareun_tts.eval.whisper_scorer import WhisperScorer
from bareun_tts.eval_loader import load_suite
from bareun_tts.eval_schemas import TTSTestCase, TTSTestSuite
from bareun_tts.g2p_frontend import prepare_input
from bareun_tts.synth import InputMode, TTSBackend

logger = get_logger(__name__)


@dataclass
class RunConfig:
    backend: TTSBackend
    input_mode: InputMode
    suite_path: str | Path
    priority_filter: str | None = None  # "P0" | "P1" | "P2" | None for all
    output_root: str | Path = "outputs/tts_eval"
    reports_root: str | Path = "reports/tts_eval_runs"
    cer_threshold: float = 0.10
    voice_id: str | None = None
    seed: int | None = None
    whisper: WhisperScorer | None = None


def _filter_cases(suite: TTSTestSuite, priority: str | None) -> list[TTSTestCase]:
    if priority is None:
        return list(suite.cases)
    return [c for c in suite.cases if c.priority == priority]


def _load_completed_ids(jsonl_path: Path) -> set[str]:
    if not jsonl_path.exists():
        return set()
    seen: set[str] = set()
    malformed = 0
    with jsonl_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                seen.add(json.loads(line)["case_id"])
            except (json.JSONDecodeError, KeyError):
                # Skip malformed line; tally for one summary WARN at end.
                malformed += 1
                continue
    if malformed:
        logger.warning(
            "TTS jsonl loader skipped malformed lines",
            extra={
                "jsonl_path": str(jsonl_path),
                "malformed_count": malformed,
                "valid_count": len(seen),
            },
        )
    return seen


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(cfg: RunConfig) -> Path:
    """Execute the experiment, returning the JSONL path populated with records.

    Safe to re-invoke: cases already present in the JSONL are skipped.
    """
    suite = load_suite(cfg.suite_path)
    cases = _filter_cases(suite, cfg.priority_filter)

    out_dir = Path(cfg.output_root) / cfg.backend.name / cfg.input_mode
    out_dir.mkdir(parents=True, exist_ok=True)
    reports_dir = Path(cfg.reports_root)
    reports_dir.mkdir(parents=True, exist_ok=True)

    stamp = _dt.datetime.now().strftime("%Y%m%d")
    jsonl_path = reports_dir / f"{stamp}_{cfg.backend.name}_{cfg.input_mode}.jsonl"
    completed = _load_completed_ids(jsonl_path)

    scorer = cfg.whisper or WhisperScorer()

    logger.info(
        "tts.runner start",
        extra={
            "backend": cfg.backend.name,
            "input_mode": cfg.input_mode,
            "suite_path": str(cfg.suite_path),
            "priority_filter": cfg.priority_filter,
            "case_count": len(cases),
            "completed_count": len(completed),
        },
    )

    failure_count = 0
    success_count = 0
    with jsonl_path.open("a", encoding="utf-8") as fp:
        for case in cases:
            if case.case_id in completed:
                continue
            try:
                record = _run_single_case(case, cfg, out_dir, scorer)
                success_count += 1
            except Exception as e:
                logger.warning(
                    "tts.runner case failed",
                    exc_info=True,
                    extra={
                        "backend": cfg.backend.name,
                        "case_id": case.case_id,
                        "input_mode": cfg.input_mode,
                        "error_type": type(e).__name__,
                    },
                )
                record = _failure_record(case, cfg, scorer, str(e))
                failure_count += 1
            fp.write(record.model_dump_json() + "\n")
            fp.flush()

    logger.info(
        "tts.runner done",
        extra={
            "backend": cfg.backend.name,
            "input_mode": cfg.input_mode,
            "success_count": success_count,
            "failure_count": failure_count,
            "jsonl_path": str(jsonl_path),
        },
    )
    return jsonl_path


def _run_single_case(
    case: TTSTestCase,
    cfg: RunConfig,
    out_dir: Path,
    scorer: WhisperScorer,
) -> RunRecord:
    synthesis_text = prepare_input(case.text, cfg.input_mode)
    audio_bytes = cfg.backend.synthesize(
        synthesis_text,
        input_mode=cfg.input_mode,
        voice_id=cfg.voice_id,
    )
    wav_path = out_dir / f"{case.case_id}.wav"
    wav_path.write_bytes(audio_bytes)
    wav_sha = _sha256(audio_bytes)

    asr_text = scorer.transcribe(wav_path)

    match = match_variant(asr_text, case.variants)
    passed = match.cer <= cfg.cer_threshold

    return RunRecord(
        case_id=case.case_id,
        backend_name=cfg.backend.name,
        backend_version=cfg.backend.version,
        input_mode=cfg.input_mode,
        voice_id=cfg.voice_id,
        seed=cfg.seed,
        wav_path=str(wav_path),
        wav_sha256=wav_sha,
        asr_text=asr_text,
        asr_model=scorer.version,
        matched_variant_idx=match.matched_idx,
        matched_is_principal=match.is_principal,
        cer=match.cer,
        per_jamo=match.per_jamo,
        passed=passed,
        cer_threshold=cfg.cer_threshold,
        applied_rule_ids=case.applied_rule_ids,
        oov_categories=case.oov_categories,
        priority=case.priority,
    )


def _failure_record(
    case: TTSTestCase,
    cfg: RunConfig,
    scorer: WhisperScorer,
    error: str,
) -> RunRecord:
    # Use reference itself as asr_text so downstream aggregation doesn't break
    # on missing fields; passed=False and error_notes carries the cause.
    primary = case.variants[0]
    return RunRecord(
        case_id=case.case_id,
        backend_name=cfg.backend.name,
        backend_version=cfg.backend.version,
        input_mode=cfg.input_mode,
        voice_id=cfg.voice_id,
        seed=cfg.seed,
        wav_path="",
        wav_sha256="",
        asr_text="",
        asr_model=scorer.version,
        matched_variant_idx=0,
        matched_is_principal=primary.is_principal,
        cer=1.0,
        per_jamo=1.0,
        passed=False,
        cer_threshold=cfg.cer_threshold,
        applied_rule_ids=case.applied_rule_ids,
        oov_categories=case.oov_categories,
        priority=case.priority,
        error_notes=error[:500],
    )


__all__ = ["RunConfig", "cer", "per_jamo", "run"]

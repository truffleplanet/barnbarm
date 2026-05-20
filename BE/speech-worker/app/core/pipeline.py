"""Transport-agnostic speech pipeline.

This is the single function every transport calls. Inputs and outputs are
plain Pydantic — no Kafka, no FastAPI types — so the same coroutine fits a
Kafka consumer, a FastAPI handler, or a RunPod Serverless handler without
any awareness of the wire format.

Reference implementation: ``AI/scripts/diagnose_e2e.py:diagnose_one``.
This module extracts that flow, drops the Whisper reading-gate (kept
optional, off by default — the gate is a separate model and not part of
the L1-only production path yet), and ends with the BE-contract adapter
instead of the rich FeedbackResult dump used by the audit CLI.

WS3 (Feedback Hybrid): after the adapter produces wordResults, we
attach per-word phonemeResults derived from the diagnosis output. The
diagnosis itself stays untouched (WS1's territory); we only project the
classification onto the word buckets so the downstream LLM augmentation
in ai-service has the context it needs without having to re-run
diagnosis.
"""

from __future__ import annotations

import asyncio
import base64
import functools
import io
import time

import numpy as np
from prometheus_client import Counter, Gauge, Histogram

from app.adapters.feedback_adapter import to_drill_pairs, to_word_results
from app.common.logging import get_logger
from app.config.settings import settings
from app.core.models import (
    PhonemeResult,
    SpeechRequest,
    SpeechResponse,
    WordFeedback,
    WordPronunciationResult,
)
from app.core.recognizer import get_recognizer

logger = get_logger(__name__)

# ── Prometheus 메트릭 ─────────────────────────────────────────────────────────
# pipeline 5단계 지연 — 각 단계는 수초~수십 초 범위이므로 긴 bucket 사용
_PIPELINE_BUCKETS = (0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0)
_worker_phase_duration = Histogram(
    "bareun_worker_phase_duration_seconds",
    "Wall-clock duration of each pipeline phase.",
    labelnames=("phase",),
    buckets=_PIPELINE_BUCKETS,
)
# 스킵 이유 분포 (cardinality 낮음 — skipped_reason은 enum 수준)
_worker_skipped_total = Counter(
    "bareun_worker_skipped_total",
    "Total utterances skipped in pipeline, by reason.",
    labelnames=("reason",),
)
# 단계별 오류 분포 (phase × error_type — 두 축 모두 enum 수준으로 cardinality 제한)
_worker_errors_total = Counter(
    "bareun_worker_errors_total",
    "Total pipeline errors, by phase and error_type.",
    labelnames=("phase", "error_type"),
)
# 모델 로드 상태 gauge (0/1)
_worker_model_loaded = Gauge(
    "bareun_worker_model_loaded",
    "Whether the named model is loaded and ready (1=loaded, 0=not loaded).",
    labelnames=("model",),
)
# 초기값 0으로 설정 — recognizer.py 로드 완료 시 1로 설정
_worker_model_loaded.labels(model="wav2vec").set(0)
_worker_model_loaded.labels(model="whisper").set(0)
_worker_model_loaded.labels(model="forced_align").set(0)
# surface_policy 별 완료 utterance 수 — policy 전환 시 어떤 policy로 처리됐는지 추적
# label: surface_policy ∈ {l1_only, l1_plus_process, all}
# gop_method ∈ {soft, forced, soft_boundary_fallback, none} — Track 1 (2026-05-19) GOP 활성
#   - "soft": compute_substitution_gop (default, 단일 emission 프레임)
#   - "forced": compute_forced_boundary_gop + ctc_forced_align span
#   - "soft_boundary_fallback": forced 요청됐으나 ctc_forced_align None 반환으로
#                                soft GOP로 자동 fallback (관찰 가능성용)
#   - "none": reading gate 등으로 진단 자체가 스킵됨
# ab_bucket ∈ {A, B, off} — Track 2 request-level A/B split.
#   "off"는 SURFACE_POLICY_AB_ENABLED=false에서 모든 utterance가 받는 라벨.
# cardinality: 3 × 4 × 3 = 36 — enum 수준 고정이므로 안전.
_worker_utterances_total = Counter(
    "bareun_worker_utterances_total",
    "Total utterances processed, labelled by the active surface_policy / gop_method / ab_bucket.",
    labelnames=("surface_policy", "gop_method", "ab_bucket"),
)
# ─────────────────────────────────────────────────────────────────────────────


_HANGUL_LO = 0xAC00
_HANGUL_HI = 0xD7A3


def _syllable_to_word_map(input_text: str) -> dict[int, int]:
    """Map canonical syllable index → word index for ``input_text``.

    Mirrors ``feedback_adapter._build_syllable_to_word`` so the
    phoneme-level bucketing here lines up with the existing word-level
    bucketing. Kept private to pipeline.py to avoid touching the adapter
    (which is WS1's territory).
    """
    if not input_text.split():
        return {}
    syl_to_word: dict[int, int] = {}
    syl_idx = 0
    word_idx = 0
    seen_text_in_word = False
    for ch in input_text:
        if ch.isspace():
            if seen_text_in_word:
                word_idx += 1
                seen_text_in_word = False
            continue
        if _HANGUL_LO <= ord(ch) <= _HANGUL_HI:
            syl_to_word[syl_idx] = word_idx
            syl_idx += 1
        seen_text_in_word = True
    return syl_to_word


def _phoneme_results_per_word(
    *,
    errors,
    n_words: int,
    syl_to_word: dict[int, int],
) -> list[list[PhonemeResult]]:
    """Bucket diagnosed errors into per-word PhonemeResult lists.

    Each entry exposes the canonical/realized **한글 자모** pair (for FE
    "음소 단위 비교" display), the syllableIndex, and the classification tags
    (errorForm / l1Signature) that the LLM prompt needs.

    canonical/realized are converted to 한글 자모 via ``ksampa_to_jamo`` —
    identical to ``feedback_adapter._build_phoneme_results``. This step
    (WS3 ``_attach_diagnosis_to_word_results``) OVERWRITES the phonemeResults
    that ``to_word_results`` already produced, so it must apply the same jamo
    conversion or it silently re-introduces raw K-SAMPA (k0/ii/yv …) to the
    learner — the phoneme-jamo-display fix (d5c1fef) only covered the adapter
    builder, not this one. L1 matching ran on raw K-SAMPA upstream in
    diagnosis, so converting here is display-only and changes no logic;
    ai-service ``_diag_payload`` re-normalizes to jamo idempotently.
    """
    from bareun_g2p import ksampa_to_jamo

    buckets: list[list[PhonemeResult]] = [[] for _ in range(n_words)]
    for err in errors:
        syl = err.canonical_syllable_index
        if syl is None:
            continue
        word_idx = syl_to_word.get(syl)
        if word_idx is None or word_idx >= n_words:
            continue
        buckets[word_idx].append(
            PhonemeResult(
                canonical=ksampa_to_jamo(err.op.canon) if err.op.canon is not None else "",
                realized=(
                    ksampa_to_jamo(err.op.realized)
                    if err.op.realized is not None
                    else None
                ),
                isCorrect=False,
                syllableIndex=syl,
                errorForm=err.tags.error_form.value if err.tags.error_form else None,
                l1Signature=(
                    err.tags.l1_signature.value if err.tags.l1_signature else None
                ),
                posterior=err.asr_posterior,
            )
        )
    return buckets


def _enrich_feedback_with_context(
    *,
    feedback_items: list[WordFeedback],
    phoneme_results: list[PhonemeResult],
) -> list[WordFeedback]:
    """Copy phoneme-level classification fields onto matching WordFeedback
    entries. WS1's adapter only set type/content; WS3 augments each entry
    with the diagnostic context so ai-service can branch without
    re-running diagnosis.
    """
    if not feedback_items or not phoneme_results:
        return feedback_items
    out: list[WordFeedback] = []
    # Pair by position: the adapter zips errors→messages in order, so the
    # i-th feedback corresponds to the i-th surfaced error in this word.
    for i, fb in enumerate(feedback_items):
        diag = phoneme_results[i] if i < len(phoneme_results) else None
        if diag is None:
            out.append(fb)
            continue
        out.append(
            fb.model_copy(
                update={
                    "syllableIndex": diag.syllableIndex,
                    "errorForm": diag.errorForm,
                    "l1Signature": diag.l1Signature,
                    "canonical": diag.canonical or None,
                    "realized": diag.realized,
                    "source": fb.source or "rule",
                }
            )
        )
    return out


def _attach_diagnosis_to_word_results(
    *,
    word_results: list[WordPronunciationResult],
    input_text: str,
    surfaced_errors,
) -> list[WordPronunciationResult]:
    """Return new wordResults carrying phonemeResults + enriched feedback.

    ``surfaced_errors`` are the same errors the adapter zipped with
    feedback messages — usually the post-``_should_surface`` list. Pass
    through the adapter's exact filter to keep alignment.
    """
    syl_to_word = _syllable_to_word_map(input_text)
    per_word = _phoneme_results_per_word(
        errors=surfaced_errors,
        n_words=len(word_results),
        syl_to_word=syl_to_word,
    )
    enriched: list[WordPronunciationResult] = []
    for i, wr in enumerate(word_results):
        bucket = per_word[i] if i < len(per_word) else []
        new_feedback = _enrich_feedback_with_context(
            feedback_items=wr.feedback,
            phoneme_results=bucket,
        )
        enriched.append(
            wr.model_copy(
                update={
                    "feedback": new_feedback,
                    "phonemeResults": bucket or None,
                }
            )
        )
    return enriched


def _decode_audio(audio_b64: str, target_sr: int) -> tuple[np.ndarray, int]:
    """Decode the base64 audio payload into a float32 mono numpy array.

    Mirrors ``bareun_common.audio.load_wav`` semantics (raise on sr
    mismatch, downmix multi-channel) but reads from a BytesIO so we don't
    have to spill the upload to disk. soundfile auto-detects WAV/FLAC/etc.
    from the container header.
    """
    import soundfile as sf

    raw = base64.b64decode(audio_b64)
    buf = io.BytesIO(raw)
    audio, sr = sf.read(buf, dtype="float32")
    if sr != target_sr:
        raise ValueError(
            f"audio sample_rate={sr} does not match target_sr={target_sr}"
        )
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    return audio.astype(np.float32, copy=False), sr


def _resolve_l1(req: SpeechRequest):
    """Convert a string L1 (from request or settings default) to the enum.
    Returns None when no L1 is configured — caller will skip attach.
    """
    raw = req.l1 or settings.default_l1
    if not raw:
        return None
    from bareun_common.taxonomy import L1

    try:
        return L1(raw)
    except ValueError:
        logger.warning("unknown L1=%r, treating as no L1", raw)
        return None


# ── Track 2: request-level A/B split ────────────────────────────────────────
def _ab_bucket_for_request(job_id: str) -> str:
    """Deterministic 50/50 split keyed by ``job_id``.

    Returns ``"A"`` / ``"B"`` when ``settings.surface_policy_ab_enabled`` is
    true, ``"off"`` otherwise. The hash uses blake2b over the utf-8 bytes;
    we deliberately avoid Python's ``hash()`` because it salts per-process
    (PYTHONHASHSEED) and the split must be reproducible across worker
    restarts and processes for log/metric joins to make sense.
    """
    if not settings.surface_policy_ab_enabled:
        return "off"
    import hashlib

    h = hashlib.blake2b(job_id.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(h, "big")
    return "A" if val % 2 == 0 else "B"


def _surface_policy_for_bucket(ab_bucket: str) -> str:
    """Map an A/B bucket label to the active surface_policy.

    ``off`` and any unrecognised label fall back to the static
    ``settings.surface_policy`` so the field-disabled path matches the
    pre-A/B behaviour exactly.
    """
    if ab_bucket == "A":
        return settings.surface_policy_ab_mode_a
    if ab_bucket == "B":
        return settings.surface_policy_ab_mode_b
    return settings.surface_policy


# ── Track 1: forced-boundary GOP — frame→ms conversion ─────────────────────
def _spans_to_phoneme_alignment(
    spans, frame_rate_hz: float
) -> list[dict] | None:
    """Convert ``ForcedAlignSpan`` list (frame-indexed) to the ms-indexed
    dicts ``compute_forced_boundary_gop`` expects.

    Returns ``None`` when ``spans`` is None (forced_align skipped) so the
    caller can fall back to soft GOP. An empty list (e.g. empty canonical
    sequence) is preserved as ``[]`` — diagnose_utterance treats it the
    same as no spans available.
    """
    if spans is None:
        return None
    ms_per_frame = 1000.0 / frame_rate_hz
    out: list[dict] = []
    for s in spans:
        start_ms = int(round(s.start_frame * ms_per_frame))
        end_ms = int(round(s.end_frame * ms_per_frame))
        out.append(
            {"phoneme": s.phoneme, "start_ms": start_ms, "end_ms": end_ms}
        )
    return out


async def process_speech_request(req: SpeechRequest) -> SpeechResponse:
    """Run G2P → ASR → forced-align (via diagnose) → scoring → feedback for one utterance.

    Logs per-phase elapsed_ms at INFO so we can debug regressions
    without per-frame noise. The per-phoneme inner loops stay
    metric-only (LS4's territory) — never per-token log lines.
    """
    rec, vocab = await get_recognizer()

    # Lazy imports keep the recognizer-less paths (unit tests) light.
    from bareun_asr import TranscribeOptions, ctc_forced_align
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_g2p import hangul_to_ksampa, ksampa_to_hangul, to_g2p_result_cached
    from bareun_scoring import diagnose_utterance

    total_start = time.perf_counter()
    phase_breakdown: dict[str, int] = {}

    # ── Track 2: pick the surface_policy for this request via A/B split ────
    ab_bucket = _ab_bucket_for_request(req.jobId or "")
    surface_policy_effective = _surface_policy_for_bucket(ab_bucket)

    # ── G2P 단계 ────────────────────────────────────────────────────────────
    # ``to_g2p_result_cached`` memoizes by input_text so repeat-prompt
    # learners (the common case) skip the g2pk2 + mecab + table walk.
    # First call for any unique text still pays the full ~20 ms warm
    # cost; the cache lives at the process level and survives across
    # Kafka messages handled by the same worker.
    t_g2p_start = time.perf_counter()
    try:
        g2p_out = to_g2p_result_cached(req.inputText)
        canonical_phonemes = hangul_to_ksampa(g2p_out.pronunciation)
    except Exception as exc:
        _worker_errors_total.labels(phase="g2p", error_type=type(exc).__name__).inc()
        raise
    finally:
        elapsed = time.perf_counter() - t_g2p_start
        _worker_phase_duration.labels(phase="g2p").observe(elapsed)
        phase_breakdown["g2p"] = round(elapsed * 1000.0)
    logger.info(
        "pipeline.phase done",
        extra={
            "phase": "g2p",
            "elapsedMs": phase_breakdown["g2p"],
            "phonemeCount": len(canonical_phonemes),
        },
    )

    # ── Audio decode (공통) ─────────────────────────────────────────────────
    audio, sr = _decode_audio(req.audio, target_sr=rec.sample_rate)

    # ── Reading gate (optional, READING_GATE_ENABLED=true 시 활성) ────────────
    # Part 0: faster-whisper word-level로 발화 자체가 분석 가능한지 사전 판정.
    # - mumble / 속삭임 → reading_performance notice 즉시 반환
    # - 원문과 크게 다른 발화 → audio_off_script notice 즉시 반환
    # - 정상 발화 or gate 비활성 → None, 이후 wav2vec2 ASR 진행
    # Graceful fallback: faster-whisper 로드 실패 시 None 반환, pipeline 정상 진행.
    t_gate_start = time.perf_counter()
    _gate_loop = asyncio.get_running_loop()
    from app.core.reading_gate import run_reading_gate
    gate_notice_type: str | None = await _gate_loop.run_in_executor(
        None,
        lambda: run_reading_gate(audio, sr, req.inputText),
    )
    gate_ms = round((time.perf_counter() - t_gate_start) * 1000.0)
    if gate_notice_type is not None:
        # Gate fired — short-circuit phoneme diagnosis.
        _worker_skipped_total.labels(reason=f"gate:{gate_notice_type}").inc()
        logger.info(
            "pipeline.reading_gate fired",
            extra={
                "noticeType": gate_notice_type,
                "gateMs": gate_ms,
            },
        )
        from app.adapters.labels import (
            AUDIO_OFF_SCRIPT_CONTENT,
            READING_PERF_DEFAULT_CONTENT,
        )
        from app.core.models import ReadingPerformanceNotice

        msg = (
            AUDIO_OFF_SCRIPT_CONTENT
            if gate_notice_type == "audio_off_script"
            else READING_PERF_DEFAULT_CONTENT
        )
        notice = ReadingPerformanceNotice(type=gate_notice_type, message=msg)
        word_tokens = req.inputText.split()
        gate_word_results = [
            WordPronunciationResult(
                original=tok,
                standardPronunciation="",
                userPronunciation="",
                isCorrect=False,
                feedback=[],
                phonemeResults=None,
                notice=notice if i == 0 else None,
            )
            for i, tok in enumerate(word_tokens)
        ]
        total_ms = round((time.perf_counter() - total_start) * 1000.0)
        logger.info(
            "pipeline.done (gate short-circuit)",
            extra={
                "totalElapsedMs": total_ms,
                "noticeType": gate_notice_type,
                "wordCount": len(gate_word_results),
            },
        )
        # Gate-short-circuited utterances are tracked with gop_method="none"
        # since diagnosis didn't run; surface_policy + ab_bucket still
        # label the active configuration so downstream reward analysis can
        # attribute the request.
        _worker_utterances_total.labels(
            surface_policy=surface_policy_effective,
            gop_method="none",
            ab_bucket=ab_bucket,
        ).inc()
        return SpeechResponse(
            jobId=req.jobId,
            wordResults=gate_word_results,
            abBucket=ab_bucket,
        )

    # ── ASR 단계 ────────────────────────────────────────────────────────────
    # Decoder selection: "auto" uses beam+lm when LM is loaded (diagnosis paths).
    # "greedy" forces greedy regardless of LM presence.
    _use_beam_lm = (
        settings.decoder_mode == "auto"
        and rec.lm is not None
    )
    _decoder_name = "beam+lm" if _use_beam_lm else "greedy"
    if _use_beam_lm:
        _asr_options = TranscribeOptions(decoder="beam+lm", lm_alpha=0.3)
    elif settings.onset_blank_penalty > 0.0:
        # Greedy path with the leading-onset blank-penalty fix enabled.
        # (Pass through even though it's "greedy" so the onset deletion fix
        # is wired without forcing the heavier beam+lm path.)
        _asr_options = TranscribeOptions(
            decoder="greedy",
            onset_blank_penalty=settings.onset_blank_penalty,
            onset_blank_window=settings.onset_blank_window,
        )
        _decoder_name = "greedy+onset_penalty"
    else:
        _asr_options = None
    t_asr_start = time.perf_counter()
    try:
        # ASR is CPU/GPU-bound; push off the loop so concurrent Kafka messages
        # can interleave (loading is already executor'd in get_recognizer).
        loop = asyncio.get_running_loop()
        asr_out = await loop.run_in_executor(
            None,
            functools.partial(
                rec.transcribe_full, audio, sample_rate=sr, options=_asr_options
            ),
        )
    except Exception as exc:
        _worker_errors_total.labels(phase="asr", error_type=type(exc).__name__).inc()
        raise
    finally:
        elapsed = time.perf_counter() - t_asr_start
        _worker_phase_duration.labels(phase="asr").observe(elapsed)
        phase_breakdown["asr"] = round(elapsed * 1000.0)
    logger.info(
        "pipeline.phase done",
        extra={
            "phase": "asr",
            "elapsedMs": phase_breakdown["asr"],
            "audioSamples": int(audio.shape[0]),
            "phonemeTokenCount": len(asr_out.result.phoneme_tokens),
            "decoder": _decoder_name,
        },
    )

    # WS2: fill ASRResult.recognized_text with surface Hangul reconstructed
    # from the K-SAMPA phoneme tokens. Downstream (feedback_adapter) slices
    # this string per-word for the userPronunciation field. Empty when the
    # recognizer produced no tokens — the adapter falls back gracefully.
    # ── Forced-align / recognized_text 재구성 단계 ──────────────────────────
    t_align_start = time.perf_counter()
    try:
        asr_out.result.recognized_text = ksampa_to_hangul(
            asr_out.result.phoneme_tokens,
            asr_out.result.timestamps,
        )
    except Exception as exc:
        _worker_errors_total.labels(phase="forced_align", error_type=type(exc).__name__).inc()
        raise
    finally:
        elapsed = time.perf_counter() - t_align_start
        _worker_phase_duration.labels(phase="forced_align").observe(elapsed)
        phase_breakdown["forced_align"] = round(elapsed * 1000.0)

    # ── Forced alignment (Track 1, conditional) ───────────────────────────
    # When GOP_METHOD=forced, produce per-canonical-phoneme CTC forced-align
    # spans and pass them as phoneme_alignment (ms-converted) so scoring
    # aggregates canonical posterior over the ground-truth span instead of
    # a single frame. ctc_forced_align returns None on CPU envs without
    # torchaudio, vocab mismatches, or audio too short — we then drop back
    # to soft GOP and surface the fallback via the gop_method metric label.
    phoneme_alignment_arg: list[dict] | None = None
    gop_method_used = "soft"
    if settings.gop_method == "forced":
        try:
            spans = ctc_forced_align(
                logits=asr_out.logits,
                vocab=vocab,
                canonical_phonemes=canonical_phonemes,
                blank_id=rec.blank_id,
            )
        except Exception as exc:
            logger.warning(
                "ctc_forced_align raised — falling back to soft GOP",
                extra={"error": str(exc), "errorType": type(exc).__name__},
            )
            spans = None
        if spans is None or len(spans) == 0:
            gop_method_used = "soft_boundary_fallback"
            phoneme_alignment_arg = None
        else:
            phoneme_alignment_arg = _spans_to_phoneme_alignment(
                spans, frame_rate_hz=settings.gop_frame_rate_hz
            )
            gop_method_used = "forced"

    # ── Scoring 단계 ─────────────────────────────────────────────────────────
    t_scoring_start = time.perf_counter()
    try:
        diag = diagnose_utterance(
            canonical_phonemes=canonical_phonemes,
            realized_phonemes=asr_out.result.phoneme_tokens,
            realized_timestamps=asr_out.result.timestamps,
            canonical_pronunciation=g2p_out.pronunciation,
            rule_traces=g2p_out.rule_traces,
            realized_posteriors=asr_out.result.phoneme_posteriors,
            logits=asr_out.logits,
            emission_frames=asr_out.emission_frames,
            vocab=vocab,
            use_forced_boundary_gop=phoneme_alignment_arg is not None,
            phoneme_alignment=phoneme_alignment_arg,
            frame_rate_hz=settings.gop_frame_rate_hz,
        )
    except Exception as exc:
        _worker_errors_total.labels(phase="scoring", error_type=type(exc).__name__).inc()
        raise
    finally:
        elapsed = time.perf_counter() - t_scoring_start
        _worker_phase_duration.labels(phase="scoring").observe(elapsed)
        phase_breakdown["scoring"] = round(elapsed * 1000.0)
    logger.info(
        "pipeline.phase done",
        extra={
            "phase": "scoring",
            "elapsedMs": phase_breakdown["scoring"],
            "errorCount": len(diag.errors),
            "skippedReason": diag.skipped_reason,
            "gopMethod": gop_method_used,
        },
    )

    # 스킵된 발화 카운터 — skipped_reason이 있으면 기록
    if diag.skipped_reason:
        _worker_skipped_total.labels(reason=str(diag.skipped_reason)).inc()

    # ── Feedback 단계 ────────────────────────────────────────────────────────
    t_feedback_start = time.perf_counter()
    try:
        l1 = _resolve_l1(req)
        enriched = attach_l1_signatures(diag.errors, l1) if l1 else diag.errors

        feedback = build_feedback(
            errors=enriched,
            input_text=req.inputText,
            surface_policy=surface_policy_effective,
        )

        # H2 hotfix 2026-05-19 — propagate recognized_text so userPronunciation
        # carries the K-SAMPA→한글 reconstruction the learner actually said.
        # Without it every wordResults entry had userPronunciation="" (UX
        # degradation; FE rendered an empty cell for the learner column).
        word_results = to_word_results(
            input_text=req.inputText,
            g2p=g2p_out,
            diagnosed=enriched,
            feedback=feedback,
            surface_policy=surface_policy_effective,
            skipped_reason=diag.skipped_reason,
            recognized_text=asr_out.result.recognized_text or "",
            # diag.alignment is the canonical↔realized phoneme alignment;
            # the adapter projects it onto word boundaries to slice the
            # delimiter-less recognized_text per word (the word-split fix).
            alignment=diag.alignment,
        )
        drill_pairs = to_drill_pairs(feedback)
    except Exception as exc:
        _worker_errors_total.labels(phase="feedback", error_type=type(exc).__name__).inc()
        raise
    finally:
        elapsed = time.perf_counter() - t_feedback_start
        _worker_phase_duration.labels(phase="feedback").observe(elapsed)
        phase_breakdown["feedback"] = round(elapsed * 1000.0)
    logger.info(
        "pipeline.phase done",
        extra={
            "phase": "feedback",
            "elapsedMs": phase_breakdown["feedback"],
            "feedbackCount": len(feedback.messages) if feedback is not None else 0,
            "l1": str(l1.value) if l1 is not None else None,
        },
    )

    # WS3: attach phonemeResults + diagnostic context to wordResults so
    # the downstream LLM augmentation in ai-service has classification
    # without re-running diagnosis. Mirror the adapter's surface filter
    # exactly so positions zip.
    from app.adapters.feedback_adapter import _should_surface

    surfaced = [
        err
        for err in enriched
        if _should_surface(err, surface_policy_effective)
    ]
    phase_start = time.perf_counter()
    if not diag.skipped_reason:
        word_results = _attach_diagnosis_to_word_results(
            word_results=word_results,
            input_text=req.inputText,
            surfaced_errors=surfaced,
        )
    adapter_ms = round((time.perf_counter() - phase_start) * 1000.0)
    phase_breakdown["adapter"] = adapter_ms
    logger.info(
        "pipeline.phase done",
        extra={
            "phase": "adapter",
            "elapsedMs": adapter_ms,
            "wordCount": len(word_results),
        },
    )

    total_ms = round((time.perf_counter() - total_start) * 1000.0)
    logger.info(
        "pipeline.done",
        extra={
            "totalElapsedMs": total_ms,
            "phaseBreakdown": phase_breakdown,
            "wordCount": len(word_results),
            "skippedReason": diag.skipped_reason,
            "decoder": _decoder_name,
            "gopMethod": gop_method_used,
            "surfacePolicy": surface_policy_effective,
            "abBucket": ab_bucket,
        },
    )
    # Track which (surface_policy, gop_method, ab_bucket) processed this utt
    # so policy transitions, GOP changes and A/B splits are all visible in
    # dashboards without log-scraping. Labels are enum-bounded so cardinality
    # stays small.
    _worker_utterances_total.labels(
        surface_policy=surface_policy_effective,
        gop_method=gop_method_used,
        ab_bucket=ab_bucket,
    ).inc()

    return SpeechResponse(
        jobId=req.jobId,
        wordResults=word_results,
        drills=drill_pairs if drill_pairs else None,
        abBucket=ab_bucket,
    )

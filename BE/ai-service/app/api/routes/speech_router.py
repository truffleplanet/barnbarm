import base64
import time
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, UploadFile
from prometheus_client import Counter, Histogram

from app.common.responses import ApiResponse, SuccessResponse
from app.config.settings import settings
from app.kafka.consumer import CURRENT_SCHEMA_VERSION
from app.kafka.producer import publish
from app.models.records import CreateRecordResult, RecordStatusResult
from app.models.speech import (
    PronunciationRequest,
    PronunciationResult,
    ScriptRefineRequest,
    ScriptRefineResult,
    TTSAudioResult,
    TTSRequest,
    WordPronunciationResult,
)
from app.services.redis_service import get_job_result, set_job_result
from app.services.speech_service import (
    augment_word_results,
    get_pronunciation,
    refine_script,
)
from app.services.tts_service import synthesize as tts_synthesize
from app.services.vad_service import preprocess_audio

# ── Prometheus 메트릭 ─────────────────────────────────────────────────────────
# POST /speech/records — 단계별 지연 (짧은 작업, 0.005~5초)
_SHORT_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0)
_speech_create_duration = Histogram(
    "bareun_speech_create_duration_seconds",
    "Wall-clock duration of POST /speech/records phases.",
    labelnames=("phase",),
    buckets=_SHORT_BUCKETS,
)
_speech_records_total = Counter(
    "bareun_speech_records_total",
    "Total POST /speech/records requests.",
    labelnames=("result",),
)

# GET /speech/records/{job_id} — 단계별 지연 (매우 짧은 I/O 위주)
_speech_get_duration = Histogram(
    "bareun_speech_get_duration_seconds",
    "Wall-clock duration of GET /speech/records/{job_id} phases.",
    labelnames=("phase",),
    buckets=_SHORT_BUCKETS,
)
# schemaVersion 경로 분포 (enum 값: explicit / auto_promote / legacy)
_speech_schema_version_total = Counter(
    "bareun_speech_schema_version_total",
    "Count of speech records resolved by schemaVersion source.",
    labelnames=("source",),
)
# LLM augmentation 결과 분포 (enum 값: rule / llm / fallback)
_speech_augment_source_total = Counter(
    "bareun_speech_augment_source_total",
    "Per-word augmentation source distribution from augment_word_results.",
    labelnames=("source",),
)
# ─────────────────────────────────────────────────────────────────────────────

speech_router = APIRouter(prefix="/speech", tags=["Speech"])


@speech_router.post(
    "/scripts",
    summary="스크립트 맞춤법 교정",
    description=(
        "입력된 한국어 텍스트의 오탈자와 띄어쓰기를 AI로 교정합니다.\n\n"
        "- `original`: 교정 전 원본 텍스트\n"
        "- `processed`: 교정된 텍스트"
    ),
)
async def refine_script_handler(body: ScriptRefineRequest) -> SuccessResponse[ScriptRefineResult]:
    result = await refine_script(body.inputText)
    return ApiResponse.ok(result)


@speech_router.post(
    "",
    summary="한국어 표준 발음 변환",
    description=(
        "입력된 한국어 텍스트를 실제 발음(표준 발음법 적용)으로 변환합니다.\n\n"
        "- `original`: 변환 전 원본 텍스트\n"
        "- `pronunciation`: 발음 기호로 변환된 텍스트"
    ),
)
def get_pronunciation_handler(body: PronunciationRequest) -> SuccessResponse[PronunciationResult]:
    result = get_pronunciation(body.inputText)
    return ApiResponse.ok(result)


@speech_router.post(
    "/audio",
    summary="텍스트 → 음성 합성 (Gemini TTS)",
    description=(
        "Gemini API 의 native TTS 로 한국어 텍스트를 합성한 WAV 오디오를"
        " base64 로 돌려줍니다. `voiceId` 는 Gemini prebuilt voice ID"
        " (예: `Kore`, `Charon`, `Puck`).\n\n"
        "- `audioBase64`: base64 인코딩된 RIFF/WAV (24kHz / 16-bit / mono)\n"
        "- `mime`: 항상 `audio/wav`\n"
        "- `sampleRate`: 24000\n"
        "- `voiceId`: 요청한 음성 ID echo"
    ),
)
async def synthesize_tts_handler(body: TTSRequest) -> SuccessResponse[TTSAudioResult]:
    result = await tts_synthesize(text=body.text, voice_id=body.voiceId)
    return ApiResponse.ok(result)


@speech_router.post(
    "/records",
    summary="발음 평가 요청",
    description="WAV 음성 파일과 입력 텍스트를 받아 발음 평가를 요청하고 jobId를 반환합니다.",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["inputText", "audio"],
                        "properties": {
                            "inputText": {
                                "type": "string",
                                "description": "발음 평가 기준 문장",
                            },
                            "audio": {
                                "type": "string",
                                "format": "binary",
                                "description": "녹음한 음성 파일(WAV 권장)",
                            },
                        },
                    }
                }
            },
        }
    },
)
async def create_record(
    inputText: Annotated[str, Form(description="발음 평가 기준 문장")],
    audio: Annotated[
        UploadFile,
        File(
            description="녹음한 음성 파일을 업로드하세요. Swagger UI에서 파일 선택 입력으로 표시됩니다.",
            media_type="audio/wav",
        ),
    ],
) -> SuccessResponse[CreateRecordResult]:
    t0 = time.perf_counter()
    try:
        audio_bytes = await audio.read()
        t_validate = time.perf_counter()
        _speech_create_duration.labels(phase="validate").observe(t_validate - t0)

        processed_audio = preprocess_audio(audio_bytes)
        t_preprocess = time.perf_counter()
        _speech_create_duration.labels(phase="preprocess_audio").observe(t_preprocess - t_validate)

        job_id = str(uuid.uuid4())
        await set_job_result(job_id, {"status": "PENDING"})

        # LS3: producer.publish stamps ``requestId`` onto the payload from the
        # request-scoped contextvar (see ``app.common.logging``), so workers
        # can rebind for correlation. We don't pass it explicitly here — the
        # producer reads ``current_context()`` to avoid threading it through
        # every router signature.
        await publish(
            settings.kafka_topics.speech_request,
            {
                "jobId": job_id,
                # WS4 — phoneme-level 응답을 받기 위해 신규 schemaVersion 명시.
                "schemaVersion": CURRENT_SCHEMA_VERSION,
                "inputText": inputText,
                "audio": base64.b64encode(processed_audio).decode("utf-8"),
            },
        )
        t_publish = time.perf_counter()
        _speech_create_duration.labels(phase="publish").observe(t_publish - t_preprocess)
        _speech_create_duration.labels(phase="total").observe(t_publish - t0)

        _speech_records_total.labels(result="ok").inc()
        return ApiResponse.ok(CreateRecordResult(jobId=job_id))
    except Exception:
        _speech_records_total.labels(result="error").inc()
        raise


@speech_router.get(
    "/records/{job_id}",
    summary="발음 평가 결과 조회",
    description="jobId로 발음 평가 결과를 조회합니다. 처리 중이면 PENDING 상태를 반환합니다.",
)
async def get_record(job_id: str) -> SuccessResponse[Any]:
    """Read the speech-worker result and apply the WS3 hybrid LLM
    augmentation before returning to the client.

    NOTE: WS4 will move the augmentation call into the Kafka consumer so
    the augmented payload is what lands in Redis (and so the LLM is
    invoked exactly once per utterance). Until then, the call lives here
    — augmentation is idempotent and tolerant of already-augmented input
    (rule-source feedback is preserved through subsequent runs).
    """
    t0 = time.perf_counter()
    job = await get_job_result(job_id)
    t_redis = time.perf_counter()
    _speech_get_duration.labels(phase="redis_read").observe(t_redis - t0)

    if job is None or job.get("status") == "PENDING":
        return ApiResponse.ok(RecordStatusResult(status="PENDING"))

    # schemaVersion 경로 카운터 — LS3 schemaVersion 분기와 대응
    schema_source = job.get("_schema_source")  # LS3가 주입할 필드(없으면 redis raw 참조)
    if schema_source is None:
        raw_version = job.get("schemaVersion")
        if raw_version is None:
            schema_source = "legacy"
        elif raw_version == 1:
            schema_source = "legacy"
        elif isinstance(raw_version, int) and raw_version >= 2:
            # job에 schemaVersion이 명시되어 있으면 explicit; consumer가 auto_promote한
            # 경우는 _schema_source 필드로 구분 (LS3가 주입). 여기서는 명시값으로 간주.
            schema_source = "explicit"
        else:
            schema_source = "legacy"
    _speech_schema_version_total.labels(source=schema_source).inc()

    # WS3 + WS4 결합:
    #   (a) WS3 augment_word_results — 룰 메시지에 LLM 보강을 덧붙여 빈 피드백 방지.
    #   (b) WS4 WordPronunciationResult 통과 — 신규 optional 필드(phonemeResults/notice/
    #       diagnosis context)가 응답 스키마에 명시적으로 포함되고, exclude_none으로
    #       누락 필드는 키 자체를 빼서 구버전 FE 호환성 유지.
    raw_word_results = job.get("wordResults", [])
    t_before_augment = time.perf_counter()
    augmented = await augment_word_results(raw_word_results)
    t_augment = time.perf_counter()
    _speech_get_duration.labels(phase="augment").observe(t_augment - t_before_augment)

    # augmentation source 분포 카운터 — 단어별 source 필드 집계
    for w in augmented:
        if isinstance(w, dict):
            src = w.get("source", "rule")
        else:
            src = getattr(w, "source", None) or "rule"
        # enum 방어: rule / llm / fallback 외 값은 fallback으로 처리
        if src not in ("rule", "llm", "fallback"):
            src = "fallback"
        _speech_augment_source_total.labels(source=src).inc()

    word_results = [
        WordPronunciationResult.model_validate(
            w if isinstance(w, dict) else w.model_dump(mode="json")
        ).model_dump(mode="json", exclude_none=True)
        for w in augmented
    ]
    t_serialize = time.perf_counter()
    _speech_get_duration.labels(phase="serialize").observe(t_serialize - t_augment)
    _speech_get_duration.labels(phase="total").observe(t_serialize - t0)

    # drills: passthrough from speech-worker payload stored in Redis.
    # None/absent when speech-worker did not produce drills (legacy jobs,
    # skipped utterances, or jobs with no diagnosed contrasts).
    drills = job.get("drills")

    # Track 2 (2026-05-19) — surface_policy A/B bucket label echoed from
    # speech-worker. FE forwards this verbatim on the bookmark/retry write
    # so core-service can persist it on UserPractice.ab_bucket for
    # bucket-level reward (bookmark/utterance) analysis. None when the
    # speech-worker payload predates V8 or A/B was disabled.
    ab_bucket = job.get("abBucket")

    payload: dict = {"wordResults": word_results, "drills": drills}
    if ab_bucket is not None:
        payload["abBucket"] = ab_bucket
    return ApiResponse.ok(payload)

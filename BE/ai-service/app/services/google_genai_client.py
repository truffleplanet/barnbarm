import base64
import json
import logging

from google import genai
from google.genai import types
from google.genai.errors import APIError, ClientError
from google.oauth2 import service_account

from app.config.settings import settings
from app.common.exceptions import AppException

logger = logging.getLogger(__name__)

_client: genai.Client | None = None

# Vertex AI(Agent Platform) 와 Cloud TTS 공통 인증 scope.
_SA_SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]


def _load_sa_credentials() -> service_account.Credentials:
    """GCP_SA_KEY_B64(서비스 계정 JSON 의 base64) 에서 자격을 로드한다.

    AI Studio API 키를 폐기하고 서비스 계정 1개로 Gemini Flash + Gemini-TTS 를
    모두 인증한다. JSON 을 디스크에 떨구지 않고 base64 env 에서 직접 읽어
    현재 .env-as-secret(file credential) 배포 패턴과 맞물린다.
    """
    if not settings.gcp_sa_key_b64:
        raise RuntimeError(
            "GCP_SA_KEY_B64 is not configured. 서비스 계정 JSON 을 base64(-w0) 로 "
            "인코딩해 ai-service .env 의 GCP_SA_KEY_B64 에 주입하세요."
        )
    info = json.loads(base64.b64decode(settings.gcp_sa_key_b64))
    return service_account.Credentials.from_service_account_info(info, scopes=_SA_SCOPES)


def get_genai_client() -> genai.Client:
    global _client
    if _client is None:
        if not settings.gcp_project_id:
            raise RuntimeError(
                "GCP_PROJECT_ID is not configured. Add it to the ai-service .env."
            )
        # vertexai=True → Vertex AI(Agent Platform) 백엔드. API 키 대신 SA 인증.
        _client = genai.Client(
            vertexai=True,
            project=settings.gcp_project_id,
            location=settings.gcp_location,
            credentials=_load_sa_credentials(),
        )
    return _client


async def generate_text(
    prompt: str,
    model: str = "gemini-2.5-flash",
    system_instruction: str | None = None,
    temperature: float = 1.0,
    max_output_tokens: int = 2048,
) -> str:
    client = get_genai_client()

    config = types.GenerateContentConfig(
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        system_instruction=system_instruction,
    )

    try:
        response = await client.aio.models.generate_content(
            model=model,
            contents=prompt,
            config=config,
        )
    except ClientError as e:
        if e.code == 429:
            raise AppException(
                code="AI_QUOTA_EXCEEDED",
                message="AI 서비스 요청 한도를 초과했습니다. 잠시 후 다시 시도해주세요.",
                status_code=429,
            ) from e
        raise

    return response.text


async def synthesize_tts(
    text: str,
    voice_name: str,
    model: str = "gemini-2.5-flash-tts",
    *,
    max_attempts: int = 3,
) -> tuple[bytes, str, int]:
    """Synthesize speech via Gemini native TTS.

    Returns ``(pcm_bytes, mime_type, sample_rate_hz)``. Gemini's TTS models
    emit raw PCM 16-bit little-endian mono at 24 kHz, advertised in
    ``inline_data.mime_type`` as ``audio/L16;rate=24000`` (or
    ``audio/pcm;rate=24000`` on some revisions). Callers are expected to
    wrap the PCM in a RIFF/WAV header before handing to a browser.

    Raises ``AppException(AI_QUOTA_EXCEEDED, 429)`` on quota errors so the
    speech_router can echo a learner-friendly message; other ClientErrors
    propagate.

    Empty-response handling: a 200 with no audio at the parsed location makes
    us raise ``AI_TTS_EMPTY_RESPONSE`` (502). The official docs
    (ai.google.dev/gemini-api/docs/speech-generation) state this model "may
    occasionally return text tokens instead of audio tokens, causing the
    server to fail the request ... requiring automated retry logic." That
    surfaces two ways: HTTP 200 with a non-audio (text) part, or a 5xx server
    error. We retry both up to ``max_attempts`` (429 quota and other 4xx are
    not retried). ``_first_audio_part`` scans every part in case the audio is
    not ``parts[0]``; ``_describe_empty_tts`` logs ``finish_reason`` + part
    shapes so empty responses stay diagnosable. Raises 502 only if every
    attempt yields no audio.
    """
    client = get_genai_client()

    config = types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=voice_name,
                )
            )
        ),
    )

    for attempt in range(1, max_attempts + 1):
        try:
            response = await client.aio.models.generate_content(
                model=model,
                contents=text,
                config=config,
            )
        except APIError as e:
            if e.code == 429:
                raise AppException(
                    code="AI_QUOTA_EXCEEDED",
                    message="AI 서비스 요청 한도를 초과했습니다. 잠시 후 다시 시도해주세요.",
                    status_code=429,
                ) from e
            # 공식 문서: TTS 모델이 오디오 대신 텍스트를 낼 때 서버가 5xx 로
            # 실패할 수 있으며 자동 재시도 권장. transient 5xx 는 재시도하고,
            # 그 외 4xx 는 그대로 전파한다.
            if e.code is not None and 500 <= e.code < 600 and attempt < max_attempts:
                logger.warning(
                    "Gemini TTS server error %s (attempt %d/%d), retrying",
                    e.code,
                    attempt,
                    max_attempts,
                )
                continue
            raise

        inline = _first_audio_part(response)
        if inline is not None:
            mime = inline.mime_type or "audio/L16;rate=24000"
            return inline.data, mime, _parse_pcm_rate(mime, default=24000)

        # 200 인데 오디오 part 가 없음(보통 finish_reason=OTHER). preview TTS
        # 모델군에서 간헐 보고되는 비결정적 빈응답이라 즉시 재시도하면 대개
        # 성공한다. 실제 원인 추적을 위해 finish_reason / part 종류를 남긴다.
        logger.warning(
            "Gemini TTS returned no audio (attempt %d/%d): %s",
            attempt,
            max_attempts,
            _describe_empty_tts(response),
        )

    raise AppException(
        code="AI_TTS_EMPTY_RESPONSE",
        message="TTS 응답이 비어있어요. 잠시 후 다시 시도해 주세요.",
        status_code=502,
    )


def _first_audio_part(response: types.GenerateContentResponse) -> types.Blob | None:
    """First inline audio Blob across all parts (not only ``parts[0]``).

    Gemini can prepend non-audio parts (e.g. a thought/text part); scanning
    every part avoids a spurious empty-response when audio isn't first.
    """
    candidates = response.candidates or []
    if not candidates:
        return None
    content = candidates[0].content
    if content is None or not content.parts:
        return None
    for part in content.parts:
        inline = part.inline_data
        if inline is not None and inline.data is not None:
            return inline
    return None


def _describe_empty_tts(response: types.GenerateContentResponse) -> dict[str, object]:
    """Compact diagnostic snapshot for the 'HTTP 200 but no audio' case."""
    candidates = response.candidates or []
    candidate = candidates[0] if candidates else None
    parts = (
        candidate.content.parts
        if candidate is not None and candidate.content is not None and candidate.content.parts
        else []
    )
    kinds: list[str] = []
    for part in parts:
        if part.inline_data is not None:
            kinds.append("inline_data")
        elif part.text:
            kinds.append("text")
        elif getattr(part, "thought", None):
            kinds.append("thought")
        else:
            kinds.append("other")
    return {
        "finish_reason": str(getattr(candidate, "finish_reason", None)),
        "finish_message": getattr(candidate, "finish_message", None),
        "n_candidates": len(candidates),
        "part_kinds": kinds,
    }


def _parse_pcm_rate(mime: str, *, default: int) -> int:
    """Extract ``rate=<int>`` from a PCM mime advertisement.

    Gemini variants include ``audio/L16;rate=24000`` and ``audio/pcm;rate=24000``;
    if a future revision drops the param entirely we fall back to ``default``.
    """
    for token in mime.split(";"):
        token = token.strip()
        if token.startswith("rate="):
            try:
                return int(token[len("rate=") :])
            except ValueError:
                return default
    return default


async def generate_text_stream(
    prompt: str,
    model: str = "gemini-2.0-flash",
    system_instruction: str | None = None,
    temperature: float = 1.0,
    max_output_tokens: int = 2048,
):
    client = get_genai_client()

    config = types.GenerateContentConfig(
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        system_instruction=system_instruction,
    )

    try:
        async for chunk in await client.aio.models.generate_content_stream(
            model=model,
            contents=prompt,
            config=config,
        ):
            if chunk.text:
                yield chunk.text
    except ClientError as e:
        if e.code == 429:
            raise AppException(
                code="AI_QUOTA_EXCEEDED",
                message="AI 서비스 요청 한도를 초과했습니다. 잠시 후 다시 시도해주세요.",
                status_code=429,
            ) from e
        raise

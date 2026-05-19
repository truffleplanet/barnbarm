from google import genai
from google.genai import types
from google.genai.errors import ClientError

from app.config.settings import settings
from app.common.exceptions import AppException


_client: genai.Client | None = None


def get_genai_client() -> genai.Client:
    global _client
    if _client is None:
        if not settings.google_api_key:
            raise RuntimeError(
                "GOOGLE_API_KEY is not configured. Add it to BE/.env and restart the service."
            )
        _client = genai.Client(api_key=settings.google_api_key)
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
    model: str = "gemini-2.5-flash-preview-tts",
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

    try:
        response = await client.aio.models.generate_content(
            model=model,
            contents=text,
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

    candidates = response.candidates or []
    if not candidates or not candidates[0].content or not candidates[0].content.parts:
        raise AppException(
            code="AI_TTS_EMPTY_RESPONSE",
            message="TTS 응답이 비어있어요. 잠시 후 다시 시도해 주세요.",
            status_code=502,
        )
    inline = candidates[0].content.parts[0].inline_data
    if inline is None or inline.data is None:
        raise AppException(
            code="AI_TTS_EMPTY_RESPONSE",
            message="TTS 응답이 비어있어요. 잠시 후 다시 시도해 주세요.",
            status_code=502,
        )

    mime = inline.mime_type or "audio/L16;rate=24000"
    sample_rate = _parse_pcm_rate(mime, default=24000)
    return inline.data, mime, sample_rate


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

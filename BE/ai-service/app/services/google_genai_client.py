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

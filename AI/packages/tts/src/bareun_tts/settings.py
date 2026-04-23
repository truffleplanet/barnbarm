"""Secrets for TTS experimentation loaded from .env.local.

Never log or include these values in reports. The `.env.local` file is
gitignored; copy `.env.example` to seed it.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _env_file() -> Path:
    # Walk up from cwd to find the nearest .env.local. Falls back silently.
    here = Path.cwd().resolve()
    for candidate in (here, *here.parents):
        local = candidate / ".env.local"
        if local.exists():
            return local
    return here / ".env.local"


class TTSSecrets(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_env_file(),
        env_file_encoding="utf-8",
        env_prefix="BAREUN_TTS_",
        extra="ignore",
    )

    google_application_credentials: str | None = Field(default=None)
    clova_client_id: str | None = Field(default=None)
    clova_client_secret: str | None = Field(default=None)
    openai_api_key: str | None = Field(default=None)
    typecast_api_key: str | None = Field(default=None)
    hf_token: str | None = Field(default=None)
    dashscope_api_key: str | None = Field(default=None)
    dashscope_intl: bool = Field(default=False)

    def require(self, attr: str) -> str:
        value = getattr(self, attr)
        if not value:
            raise RuntimeError(
                f"TTSSecrets.{attr} not set. Add BAREUN_TTS_{attr.upper()} to .env.local "
                "(copy .env.example to start)."
            )
        return value

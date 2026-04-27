"""Secrets for TTS experimentation loaded from .env.local.

Never log or include these values in reports. The `.env.local` file is
gitignored; copy `.env.example` to seed it.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> Path:
    # Walk up from cwd to find the nearest .env.local. Falls back silently.
    here = Path.cwd().resolve()
    for candidate in (here, *here.parents):
        local = candidate / ".env.local"
        if local.exists():
            return local
    return here / ".env.local"


_ENV_FILE = _find_env_file()
_ENV_DIR = _ENV_FILE.parent


def _resolve_path_setting(value: str | None) -> str | None:
    """Resolve a path-valued secret so relative paths are portable.

    Absolute paths are returned unchanged. Relative paths are anchored to the
    directory holding `.env.local` so the same `.env.local` works on any
    machine when the referenced file (e.g. a service-account JSON) lives
    inside the repo (e.g. `BAREUN_TTS_GOOGLE_APPLICATION_CREDENTIALS=secrets/sa.json`).
    Returns None when the input is None or empty.
    """
    if not value:
        return None
    p = Path(value)
    if p.is_absolute():
        return str(p)
    return str((_ENV_DIR / p).resolve())


class TTSSecrets(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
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

    def model_post_init(self, _context) -> None:
        # Path-valued secrets accept either absolute or .env.local-relative paths.
        self.google_application_credentials = _resolve_path_setting(
            self.google_application_credentials
        )

    def require(self, attr: str) -> str:
        value = getattr(self, attr)
        if not value:
            raise RuntimeError(
                f"TTSSecrets.{attr} not set. Add BAREUN_TTS_{attr.upper()} to .env.local "
                "(copy .env.example to start)."
            )
        return value

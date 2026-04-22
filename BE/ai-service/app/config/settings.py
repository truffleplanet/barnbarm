from functools import lru_cache
from typing import Literal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    environment: Literal["local", "dev"] = "local"
    debug: bool = False
    log_level: str = "INFO"

    app_name: str = "ai-service"
    app_description: str = "AI service backend built with FastAPI"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"

    docs_url: str | None = "/docs"
    redoc_url: str | None = "/redoc"
    openapi_url: str | None = "/openapi.json"

    allowed_origins: list[str] = ["*"]

    postgres_host: str = Field(default="localhost", validation_alias="LOCAL_POSTGRES_HOST")
    postgres_port: int = Field(default=5432, validation_alias="LOCAL_POSTGRES_PORT")
    postgres_db: str = Field(default="postgres", validation_alias="LOCAL_POSTGRES_DB")
    postgres_user: str = Field(default="postgres", validation_alias="LOCAL_POSTGRES_USER")
    postgres_password: str = Field(default="postgres", validation_alias="LOCAL_POSTGRES_PASSWORD")

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str | None = None

    @computed_field
    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field
    @property
    def redis_url(self) -> str:
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/0"

@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

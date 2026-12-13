from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModeSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    paisa_mode: Literal["real", "demo"] = "real"


class Settings(ModeSettings):
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    paisa_token_key: SecretStr | None = None
    gmail_client_file: Path | None = None
    chat_daily_tokens: int = 100_000
    chat_question_max_tokens: int = 30_000
    aws_region: str = "ap-south-1"
    aws_bearer_token_bedrock: SecretStr | None = None
    aws_access_key_id: str | None = None
    aws_secret_access_key: SecretStr | None = None
    bedrock_guardrail_id: str | None = None
    bedrock_guardrail_version: str | None = None
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_host: str = Field(
        default="https://cloud.langfuse.com",
        validation_alias=AliasChoices("langfuse_base_url", "langfuse_host"),
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_mode() -> Literal["real", "demo"]:
    return ModeSettings().paisa_mode

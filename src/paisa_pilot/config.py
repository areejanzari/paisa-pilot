from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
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
    # Card bills from Gmail (real setup only). The key encrypts the stored Gmail grant; the
    # file is the OAuth client downloaded from Google Cloud, kept outside the repo.
    paisa_token_key: SecretStr | None = None
    gmail_client_file: Path | None = None
    # Daily cap on chat model spending, estimated from token counts at these prices. The
    # defaults are on the high side for small models, so the estimate errs safe.
    chat_daily_tokens: int = 100_000  # tokens sent + received, all chat questions in a day
    chat_question_max_tokens: int = 30_000  # one question is stopped past this


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_mode() -> Literal["real", "demo"]:
    return ModeSettings().paisa_mode

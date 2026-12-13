import pytest
from pydantic import ValidationError

from paisa_pilot.config import Settings

REQUIRED = {"postgres_user": "u", "postgres_password": "p", "postgres_db": "d"}


def test_mode_defaults_to_real(monkeypatch):
    monkeypatch.delenv("PAISA_MODE", raising=False)

    assert Settings(_env_file=None, **REQUIRED).paisa_mode == "real"


def test_demo_mode_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("PAISA_MODE", "demo")

    assert Settings(_env_file=None, **REQUIRED).paisa_mode == "demo"


def test_unknown_mode_is_refused(monkeypatch):
    monkeypatch.setenv("PAISA_MODE", "prod")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **REQUIRED)


def test_card_bill_settings_are_optional(monkeypatch):
    monkeypatch.delenv("PAISA_TOKEN_KEY", raising=False)
    monkeypatch.delenv("GMAIL_CLIENT_FILE", raising=False)
    settings = Settings(_env_file=None, **REQUIRED)
    assert (settings.paisa_token_key, settings.gmail_client_file) == (None, None)


def test_gmail_client_file_is_a_path(monkeypatch):
    monkeypatch.setenv("GMAIL_CLIENT_FILE", "C:/secrets/client.json")
    assert Settings(_env_file=None, **REQUIRED).gmail_client_file.name == "client.json"


def test_chat_token_limits_default(monkeypatch):
    for name in ("CHAT_DAILY_TOKENS", "CHAT_QUESTION_MAX_TOKENS"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None, **REQUIRED)
    assert settings.chat_daily_tokens == 100_000
    assert settings.chat_question_max_tokens == 30_000


def test_aws_defaults(monkeypatch):
    for name in ("AWS_REGION", "BEDROCK_GUARDRAIL_ID", "BEDROCK_GUARDRAIL_VERSION"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None, **REQUIRED)
    assert settings.aws_region == "ap-south-1"
    assert (settings.bedrock_guardrail_id, settings.bedrock_guardrail_version) == (None, None)


@pytest.mark.parametrize("name", ["LANGFUSE_HOST", "LANGFUSE_BASE_URL"])
def test_langfuse_address_from_either_name(monkeypatch, name):
    for other in ("LANGFUSE_HOST", "LANGFUSE_BASE_URL"):
        monkeypatch.delenv(other, raising=False)
    monkeypatch.setenv(name, "https://jp.cloud.langfuse.com")
    assert Settings(_env_file=None, **REQUIRED).langfuse_host == "https://jp.cloud.langfuse.com"


def test_langfuse_address_default(monkeypatch):
    for other in ("LANGFUSE_HOST", "LANGFUSE_BASE_URL"):
        monkeypatch.delenv(other, raising=False)
    assert Settings(_env_file=None, **REQUIRED).langfuse_host == "https://cloud.langfuse.com"

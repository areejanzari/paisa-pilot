import os
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from paisa_pilot.guardrails.aws import MissingAwsKey, aws_client


def settings(token=None, key_id=None, secret=None):
    return SimpleNamespace(
        aws_region="ap-south-1",
        aws_bearer_token_bedrock=SecretStr(token) if token else None,
        aws_access_key_id=key_id,
        aws_secret_access_key=SecretStr(secret) if secret else None,
    )


def test_no_key_raises():
    with pytest.raises(MissingAwsKey):
        aws_client("bedrock-runtime", settings())


def test_bearer_token_reaches_boto3_env(monkeypatch):
    # set then delete, so monkeypatch restores the original afterwards
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "placeholder")
    monkeypatch.delenv("AWS_BEARER_TOKEN_BEDROCK")
    client = aws_client("bedrock-runtime", settings(token="test-token"))
    assert os.environ["AWS_BEARER_TOKEN_BEDROCK"] == "test-token"
    assert client.meta.region_name == "ap-south-1"


def test_access_key_pair_is_used():
    client = aws_client("bedrock", settings(key_id="AKIATEST", secret="s3cret"))
    assert client.meta.region_name == "ap-south-1"


def test_client_gives_up_fast():
    from paisa_pilot.guardrails.aws import CLIENT_CONFIG

    assert CLIENT_CONFIG.read_timeout <= 4 and CLIENT_CONFIG.connect_timeout <= 3
    assert CLIENT_CONFIG.retries["total_max_attempts"] <= 2


def test_access_key_pair_wins_over_bearer(monkeypatch):
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "placeholder")
    monkeypatch.delenv("AWS_BEARER_TOKEN_BEDROCK")
    both = settings(token="test-token", key_id="AKIATEST", secret="s3cret")
    client = aws_client("bedrock", both)
    assert "AWS_BEARER_TOKEN_BEDROCK" not in os.environ
    assert client._request_signer._credentials.access_key == "AKIATEST"


def test_settings_token_replaces_stale_shell_token(monkeypatch):
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "stale")
    aws_client("bedrock-runtime", settings(token="fresh"))
    assert os.environ["AWS_BEARER_TOKEN_BEDROCK"] == "fresh"

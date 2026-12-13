"""AWS clients for Bedrock, built from the app's settings."""

import os
from typing import Any, Literal

import boto3
from botocore.config import Config

CLIENT_CONFIG = Config(
    connect_timeout=3, read_timeout=4, retries={"total_max_attempts": 2, "mode": "standard"}
)


class MissingAwsKey(Exception):
    """No Bedrock API key and no access key pair in the settings."""


def aws_client(service: Literal["bedrock", "bedrock-runtime"], settings: Any) -> Any:
    """A client from the access key pair if set (the fallback for what a Bedrock API key may
    not do), else from the Bedrock API key."""
    if settings.aws_access_key_id and settings.aws_secret_access_key is not None:
        os.environ.pop("AWS_BEARER_TOKEN_BEDROCK", None)
        return boto3.session.Session().client(
            service,
            region_name=settings.aws_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key.get_secret_value(),
            config=CLIENT_CONFIG,
        )
    token = settings.aws_bearer_token_bedrock
    if token is not None:
        os.environ["AWS_BEARER_TOKEN_BEDROCK"] = token.get_secret_value()
        return boto3.session.Session().client(
            service, region_name=settings.aws_region, config=CLIENT_CONFIG
        )
    raise MissingAwsKey(
        "set AWS_BEARER_TOKEN_BEDROCK, or AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, in .env"
    )

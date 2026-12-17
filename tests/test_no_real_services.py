from types import SimpleNamespace

from pydantic import SecretStr

from paisa_pilot import tracing
from paisa_pilot.guardrails import check


def test_tests_never_reach_real_langfuse_or_aws():
    keys = SimpleNamespace(
        langfuse_public_key="pk-lf-test",
        langfuse_secret_key=SecretStr("sk-lf-test"),
        langfuse_host="https://jp.cloud.langfuse.com",
        bedrock_guardrail_id="gr-test",
        bedrock_guardrail_version="1",
    )
    assert tracing.tracer_from_settings(keys) is tracing.NO_TRACER
    assert check.guard_from_settings(keys) is None

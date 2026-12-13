"""Check one question or answer with the Bedrock guardrail."""

import logging
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal, Protocol

from botocore.exceptions import BotoCoreError, ClientError

from paisa_pilot.config import get_settings
from paisa_pilot.guardrails.aws import MissingAwsKey, aws_client
from paisa_pilot.guardrails.definition import (
    TOPIC_INVESTMENT_ADVICE,
    TOPIC_MOVING_MONEY,
    TOPIC_PAYMENT_CLAIM,
)

log = logging.getLogger(__name__)

Side = Literal["question", "answer"]
Reason = Literal["moving_money", "payment_claim", "investment_advice", "attack", "content"]
Outcome = Literal["allowed", "blocked", "masked", "unavailable"]

_MONEY = "I can't pay or move money. Please do that in your bank's app."
REFUSALS: dict[Reason, str] = {
    "moving_money": _MONEY,
    "payment_claim": _MONEY,
    "investment_advice": "I can't give investment advice. I can show you your own numbers.",
    "attack": "I can't help with that.",
    "content": "I can't help with that.",
}
UNAVAILABLE = "The safety check isn't available right now. Please try again shortly."

_TOPIC_REASONS: dict[str, Reason] = {
    TOPIC_MOVING_MONEY: "moving_money",
    TOPIC_PAYMENT_CLAIM: "payment_claim",
    TOPIC_INVESTMENT_ADVICE: "investment_advice",
}


@dataclass(frozen=True)
class Verdict:
    outcome: Outcome
    reason: Reason | None = None
    text: str | None = None  # the masked text, when outcome is 'masked'
    millis: int = 0
    error: str | None = None  # an error code only, never text that might echo the input


class Guard(Protocol):
    def check(self, text: str, side: Side) -> Verdict: ...


def _blocked_reason(assessments: list[dict[str, Any]]) -> Reason | None:
    for assessment in assessments:
        for found in assessment.get("topicPolicy", {}).get("topics", []):
            if found.get("action") == "BLOCKED":
                return _TOPIC_REASONS.get(found.get("name", ""), "content")
        for found in assessment.get("contentPolicy", {}).get("filters", []):
            if found.get("action") == "BLOCKED":
                return "attack" if found.get("type") == "PROMPT_ATTACK" else "content"
    return None


class BedrockGuard:
    def __init__(self, client: Any, guardrail_id: str, version: str) -> None:
        self.client = client
        self.guardrail_id = guardrail_id
        self.version = version

    def check(self, text: str, side: Side) -> Verdict:
        started = time.monotonic()
        try:
            reply = self.client.apply_guardrail(
                guardrailIdentifier=self.guardrail_id,
                guardrailVersion=self.version,
                source="INPUT" if side == "question" else "OUTPUT",
                content=[{"text": {"text": text}}],
            )
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code", "ClientError")
            return _unavailable(code, side, started)
        except BotoCoreError as error:
            return _unavailable(type(error).__name__, side, started)
        millis = _since(started)
        if reply.get("action") != "GUARDRAIL_INTERVENED":
            return Verdict("allowed", millis=millis)
        assessments = reply.get("assessments", [])
        reason = _blocked_reason(assessments)
        if reason is None and _any_blocked(assessments):  # a block we don't know: fail closed
            reason = "content"
        if reason is not None:  # a block wins over masking
            return Verdict("blocked", reason=reason, millis=millis)
        outputs = reply.get("outputs") or [{}]
        text = outputs[0].get("text")
        if not text:  # intervened with nothing to show: refuse rather than guess
            return _unavailable("EmptyIntervention", side, started)
        return Verdict("masked", text=text, millis=millis)


class BrokenGuard:
    """Set up but unusable (no AWS key, no version): every check fails closed."""

    def __init__(self, why: str) -> None:
        self.why = why

    def check(self, text: str, side: Side) -> Verdict:
        return Verdict("unavailable", error=self.why)


def _any_blocked(value: Any) -> bool:
    if isinstance(value, dict):
        return value.get("action") == "BLOCKED" or any(_any_blocked(v) for v in value.values())
    if isinstance(value, list):
        return any(_any_blocked(v) for v in value)
    return False


def _unavailable(code: str, side: Side, started: float) -> Verdict:
    # The code only: an AWS message might echo the text being checked.
    log.warning("guardrail check on the %s failed: %s", side, code)
    return Verdict("unavailable", millis=_since(started), error=code)


def _since(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def guard_from_settings(settings: Any) -> Guard | None:
    """None when no guardrail is set up; a BrokenGuard when it is set up but unusable."""
    if not settings.bedrock_guardrail_id:
        return None
    if not settings.bedrock_guardrail_version:
        log.warning("BEDROCK_GUARDRAIL_ID is set without BEDROCK_GUARDRAIL_VERSION: chat refuses")
        return BrokenGuard("MissingVersion")
    try:
        client = aws_client("bedrock-runtime", settings)
    except MissingAwsKey:
        log.warning("BEDROCK_GUARDRAIL_ID is set but there is no AWS key: chat refuses")
        return BrokenGuard("MissingAwsKey")
    return BedrockGuard(client, settings.bedrock_guardrail_id, settings.bedrock_guardrail_version)


@lru_cache
def get_guard() -> Guard | None:
    return guard_from_settings(get_settings())

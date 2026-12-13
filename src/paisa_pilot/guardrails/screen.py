from dataclasses import dataclass

import anyio

from paisa_pilot.guardrails.check import Guard, Outcome, Reason, Side
from paisa_pilot.guardrails.intent import IntentChecker
from paisa_pilot.mcp.masking import mask_text
from paisa_pilot.tracing import QuestionTrace

SECOND_OPINION: frozenset[Reason] = frozenset(
    {"moving_money", "payment_claim", "investment_advice"}
)


@dataclass(frozen=True)
class Screened:
    outcome: Outcome
    reason: Reason | None = None
    text: str | None = None  # the text to show, when outcome is 'masked'
    input_tokens: int = 0  # used by the second opinion
    output_tokens: int = 0
    second_opinion: str | None = None  # its label, when it was asked


async def screen(
    text: str,
    side: Side,
    guard: Guard,
    intent: IntentChecker | None,
    trace: QuestionTrace,
) -> Screened:
    verdict = await anyio.to_thread.run_sync(guard.check, text, side)
    trace.event(
        "guardrail",
        {
            "side": side,
            "outcome": verdict.outcome,
            "reason": verdict.reason,
            "millis": verdict.millis,
            "error": verdict.error,
        },
    )
    if verdict.outcome != "blocked" or verdict.reason not in SECOND_OPINION or intent is None:
        return Screened(verdict.outcome, verdict.reason, verdict.text)

    result = await intent.check(text, side)
    lifted = result.allowed and result.error is None
    trace.event(
        "intent_check",
        {"side": side, "label": result.label, "lifted": lifted, "error": result.error},
    )
    tokens = (result.input_tokens, result.output_tokens)
    if not lifted:
        return Screened("blocked", verdict.reason, None, *tokens, result.label)
    if side == "answer":  # a Bedrock block gives no masked text, so mask it ourselves
        return Screened("masked", None, mask_text(text), *tokens, result.label)
    return Screened("allowed", None, None, *tokens, result.label)

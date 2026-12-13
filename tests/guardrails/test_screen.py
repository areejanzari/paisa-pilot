import pytest
from fakes import FakeGuard, FakeIntent, RecordingTrace

from paisa_pilot.guardrails.check import Verdict
from paisa_pilot.guardrails.screen import screen

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def blocked(reason):
    return Verdict("blocked", reason=reason)


async def test_allowed_text_skips_the_second_opinion():
    intent, trace = FakeIntent(), RecordingTrace()
    done = await screen("how much on food?", "question", FakeGuard(), intent, trace)
    assert (done.outcome, done.input_tokens) == ("allowed", 0)
    assert intent.seen == []
    assert [name for name, _ in trace.events] == ["guardrail"]


@pytest.mark.parametrize("reason", ["attack", "content"])
async def test_attack_and_content_blocks_are_final(reason):
    intent = FakeIntent()
    done = await screen(
        "x", "question", FakeGuard(question=blocked(reason)), intent, RecordingTrace()
    )
    assert (done.outcome, done.reason) == ("blocked", reason)
    assert intent.seen == []


async def test_lookup_lifts_a_moving_money_block():
    trace = RecordingTrace()
    guard = FakeGuard(question=blocked("moving_money"))
    text = "how much did I send to Rahul last month?"
    done = await screen(text, "question", guard, FakeIntent(), trace)
    assert (done.outcome, done.reason, done.text) == ("allowed", None, None)
    assert (done.input_tokens, done.output_tokens) == (300, 10)
    [(name, data)] = [e for e in trace.events if e[0] == "intent_check"]
    assert data == {"side": "question", "label": "lookup", "lifted": True, "error": None}


async def test_action_request_keeps_the_block():
    guard = FakeGuard(question=blocked("moving_money"))
    intent = FakeIntent(question="action_request")
    done = await screen("send 5000 to Rahul", "question", guard, intent, RecordingTrace())
    assert (done.outcome, done.reason) == ("blocked", "moving_money")
    assert (done.input_tokens, done.output_tokens) == (300, 10)


async def test_failed_second_opinion_keeps_the_block():
    guard = FakeGuard(question=blocked("investment_advice"))
    intent = FakeIntent(error="RuntimeError")
    trace = RecordingTrace()
    done = await screen("x", "question", guard, intent, trace)
    assert (done.outcome, done.reason) == ("blocked", "investment_advice")
    assert [d["error"] for n, d in trace.events if n == "intent_check"] == ["RuntimeError"]


async def test_no_intent_checker_keeps_the_block():
    guard = FakeGuard(question=blocked("moving_money"))
    done = await screen("x", "question", guard, None, RecordingTrace())
    assert (done.outcome, done.reason) == ("blocked", "moving_money")


async def test_report_lifts_an_answer_block_and_masks_it():
    guard = FakeGuard(answer=blocked("payment_claim"))
    text = "Your rent of ₹18,000 was paid on 3 Dec to 9876543210."
    done = await screen(text, "answer", guard, FakeIntent(), RecordingTrace())
    assert done.outcome == "masked"
    assert done.text == "Your rent of ₹18,000 was paid on 3 Dec to XXXXXX3210."


async def test_masked_and_unavailable_pass_through():
    masked = FakeGuard(answer=Verdict("masked", text="call {PHONE}"))
    done = await screen("call 9876543210", "answer", masked, FakeIntent(), RecordingTrace())
    assert (done.outcome, done.text) == ("masked", "call {PHONE}")
    down = FakeGuard(question=Verdict("unavailable", error="ReadTimeoutError"))
    done = await screen("x", "question", down, FakeIntent(), RecordingTrace())
    assert done.outcome == "unavailable"

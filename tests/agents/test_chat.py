from datetime import date

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from paisa_pilot.chat import FAILED, PREVIEW_CHARS, chat, retry_note
from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.insights.reports import forecast_now
from paisa_pilot.jsonable import as_json
from paisa_pilot.numbercheck import UNVERIFIED
from paisa_pilot.parsers.bank.models import Direction, StatementSummary, Transaction
from paisa_pilot.parsers.bank.statement import StatementResult, Status
from paisa_pilot.storage.repository import save_statement

pytestmark = pytest.mark.anyio

END = date(2026, 12, 20)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def priya_conn(conn):
    wipe(conn)
    seed_demo(conn, generate(END))
    return conn


def usage(sent: int, received: int) -> dict[str, int]:
    return {"input_tokens": sent, "output_tokens": received, "total_tokens": sent + received}


def rupee_text(rupees: str) -> str:
    """'18450.00' -> '₹18,450'; '18450.40' -> '₹18,450.40'."""
    whole, part = rupees.split(".")
    return f"₹{int(whole):,}" + ("" if part == "00" else f".{part}")


def balance_of(conn) -> str:
    return as_json(forecast_now(conn, END))["balance_rupees"]


@pytest.mark.parametrize(
    "problem", ["The reply was empty. Answer the question.", "₹99,999 is not in any tool result"]
)
def test_retry_note_reads_cleanly(problem):
    note = retry_note(problem)
    assert problem.rstrip(".") in note
    assert ".." not in note and "a number in it" not in note


@pytest.mark.integration
async def test_checked_first_time(priya_conn, scripted, calls, gateways):
    full, _ = gateways
    amount = rupee_text(balance_of(priya_conn))
    model = scripted(calls("insights_forecast"), AIMessage(f"Your balance is {amount}."))

    reply = await chat("Will I run short?", model, full(priya_conn, END), END)

    assert (reply.status, reply.attempts) == ("checked", 1)
    assert reply.answer == f"Your balance is {amount}."
    assert [item.tool for item in reply.trace] == ["insights_forecast"]


@pytest.mark.integration
async def test_retry_fixes_wrong_figure(priya_conn, scripted, calls, gateways):
    full, _ = gateways
    amount = rupee_text(balance_of(priya_conn))
    model = scripted(
        calls("insights_forecast"),
        AIMessage("Your balance is ₹99,999.", usage_metadata=usage(100, 10)),
        AIMessage(f"Your balance is {amount}.", usage_metadata=usage(200, 20)),
    )

    reply = await chat("Balance?", model, full(priya_conn, END), END)

    assert (reply.status, reply.attempts) == ("checked", 2)
    note = model.seen[-1][-1]
    assert isinstance(note, SystemMessage) and "99999" in note.content
    asked = [m for m in model.seen[-1] if isinstance(m, HumanMessage)]
    assert not any(m.text.startswith("Correction") for m in asked)
    assert reply.input_tokens >= 300  # the draft's tokens still count
    assert reply.output_tokens >= 30


@pytest.mark.integration
async def test_unverified_after_two_failures(priya_conn, scripted, calls, gateways):
    full, _ = gateways
    model = scripted(
        calls("insights_forecast"),
        AIMessage("Your balance is ₹99,999."),
        AIMessage("It is ₹88,888."),
    )

    reply = await chat("Balance?", model, full(priya_conn, END), END)

    assert (reply.answer, reply.status, reply.attempts) == (UNVERIFIED, "unverified", 2)


async def test_step_limit_gives_failed(scripted, calls, gateways):
    _, fixed = gateways
    usage = {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}
    model = scripted(*[calls("demo_fixed_spend", usage=usage) for _ in range(40)])

    reply = await chat("Loop?", model, fixed(), END)

    assert (reply.status, reply.answer) == ("failed", FAILED)
    assert reply.input_tokens > 0  # the steps it did run are still counted


async def test_tokens_summed(scripted, calls, gateways):
    _, fixed = gateways
    usage = {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}
    model = scripted(
        calls("demo_fixed_spend", usage=usage),
        AIMessage("Food was ₹6,800.", usage_metadata=usage),
    )

    reply = await chat("Food?", model, fixed(), END)

    assert reply.status == "checked"
    assert (reply.input_tokens, reply.output_tokens) == (20, 10)


async def test_question_stops_past_its_token_limit(scripted, calls, gateways):
    _, fixed = gateways
    usage = {"input_tokens": 1500, "output_tokens": 100, "total_tokens": 1600}
    model = scripted(
        calls("demo_fixed_spend", usage=usage),
        calls("demo_fixed_spend", usage=usage),
        AIMessage("Food was ₹6,800.", usage_metadata=usage),
    )

    reply = await chat("Food?", model, fixed(), END, token_limit=3000)

    assert (reply.answer, reply.status) == (FAILED, "failed")
    assert reply.input_tokens + reply.output_tokens == 3200  # counted, though stopped


async def test_token_limit_covers_the_retry(scripted, gateways):
    _, fixed = gateways
    usage = {"input_tokens": 1000, "output_tokens": 0, "total_tokens": 1000}
    model = scripted(
        AIMessage("You spent ₹999.", usage_metadata=usage),
        AIMessage("You spent ₹999.", usage_metadata=usage),
    )

    reply = await chat("Food?", model, fixed(), END, token_limit=1500)

    assert (reply.status, reply.attempts) == ("failed", 2)


@pytest.mark.integration
async def test_trace_preview_is_masked(conn, scripted, calls, gateways):
    wipe(conn)
    row = Transaction(
        txn_date=date(2001, 1, 3),
        narration="UPI/DR/1/rahul@okaxis",
        direction=Direction.DEBIT,
        amount_paise=50_000,
        balance_paise=None,
    )
    result = StatementResult(status=Status.VERIFIED, transactions=[row], summary=StatementSummary())
    save_statement(conn, "test-mask", "c3" * 32, result)
    full, _ = gateways
    model = scripted(
        calls(
            "finance_get_transactions", account="test-mask", start="2001-01-01", end="2001-01-31"
        ),
        AIMessage("One payment of ₹500."),
    )

    reply = await chat("Payments in January 2001?", model, full(conn, END), END)

    [item] = reply.trace
    assert "rahul@okaxis" not in item.preview
    assert "ra***@okaxis" in item.preview
    assert len(item.preview) <= PREVIEW_CHARS


async def test_calculator_result_passes_check(scripted, calls, gateways):
    _, fixed = gateways
    model = scripted(
        calls("demo_fixed_spend"),
        calls("calculator", op="subtract", numbers=["6800.00", "5100.00"]),
        AIMessage("You spent ₹1,700 more on food."),
    )

    reply = await chat("How much more on food than groceries?", model, fixed(), END)

    assert reply.status == "checked"
    calc = next(item for item in reply.trace if item.tool == "calculator")
    assert "6800.00 − 5100.00 = 1700.00" in calc.preview


async def test_calculator_refuses_made_up_number(scripted, calls, gateways):
    _, fixed = gateways
    model = scripted(
        calls("calculator", op="add", numbers=["6800.00", "12345"]),
        AIMessage("That comes to ₹12,345."),
        AIMessage("Still ₹12,345."),
    )

    reply = await chat("Add them?", model, fixed(), END)

    calc = next(item for item in reply.trace if item.tool == "calculator")
    assert calc.preview.startswith("error:") and "12345" in calc.preview
    assert reply.status == "unverified"


def test_command_line_prints_answer_status_and_trace(monkeypatch, capsys):
    from types import SimpleNamespace

    from paisa_pilot import agent
    from paisa_pilot import chat as chat_module
    from paisa_pilot.chat import ChatReply, TraceItem
    from paisa_pilot.memory import NO_MEMORY
    from paisa_pilot.tracing import NO_TRACE, NO_TRACER

    monkeypatch.setattr(
        agent,
        "get_settings",
        lambda: SimpleNamespace(
            openai_api_key="k", openai_model="m", chat_question_max_tokens=30_000
        ),
    )
    monkeypatch.setattr(agent, "ChatOpenAI", lambda **kwargs: object())
    monkeypatch.setattr(agent, "get_guard", lambda: None)
    monkeypatch.setattr(agent, "get_tracer", lambda: NO_TRACER)
    monkeypatch.setattr(agent, "_memory_before", lambda cont, now: ("me", None, NO_MEMORY))
    monkeypatch.setattr(agent, "_memory_after", lambda *args: "cid")

    async def fake_chat(
        question, model, gateway, today, token_limit, *, guard, trace, intent, memory
    ):
        assert token_limit == 30_000  # one question is limited on the command line too
        assert (guard, trace) == (None, NO_TRACE)  # no tracer: no install id is looked up
        assert intent is None  # no guardrail, so no second opinion
        assert memory is NO_MEMORY
        trace = (TraceItem("insights_forecast", {}, '{"x": 1}'),)
        return ChatReply("You have ₹1.", "checked", 1, trace, 0, 0)

    monkeypatch.setattr(chat_module, "chat", fake_chat)

    assert agent.main(["Balance?", "--trace"]) == 0
    out = capsys.readouterr().out
    assert "[tool] insights_forecast {}" in out
    assert "You have ₹1." in out
    assert "[checked]" in out


def _cli_setup(monkeypatch, conn, reply):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from paisa_pilot import agent
    from paisa_pilot import chat as chat_module
    from paisa_pilot.tracing import NO_TRACER

    monkeypatch.setattr(
        agent,
        "get_settings",
        lambda: SimpleNamespace(
            openai_api_key="k", openai_model="m", chat_question_max_tokens=30_000
        ),
    )
    monkeypatch.setattr(agent, "ChatOpenAI", lambda **kwargs: object())
    monkeypatch.setattr(agent, "get_guard", lambda: None)
    monkeypatch.setattr(agent, "get_tracer", lambda: NO_TRACER)
    monkeypatch.setattr(agent, "_db", lambda: nullcontext(conn))
    seen = {}

    async def fake_chat(question, model, gateway, today, token_limit, **kwargs):
        seen["memory"] = kwargs["memory"]
        return reply

    monkeypatch.setattr(chat_module, "chat", fake_chat)
    return agent, seen


@pytest.mark.integration
def test_continue_passes_latest_conversation(monkeypatch, conn, capsys):
    from datetime import UTC, datetime

    from paisa_pilot.chat import ChatReply
    from paisa_pilot.demo.seed import wipe
    from paisa_pilot.storage.conversations import Turn, load_turns, save_turn
    from paisa_pilot.storage.install import install_id

    wipe(conn)
    me = install_id(conn)
    cid = save_turn(conn, me, None, Turn("q1", "a1", "checked"), datetime.now(UTC))
    agent, seen = _cli_setup(monkeypatch, conn, ChatReply("Fine.", "checked", 1, (), 0, 0))
    assert agent.main(["and now?", "--continue"]) == 0
    assert [t.question for t in seen["memory"].turns] == ["q1"]
    _, turns = load_turns(conn, me, cid, datetime.now(UTC))
    assert [t.question for t in turns] == ["q1", "and now?"]
    assert agent.main(["fresh start"]) == 0
    assert seen["memory"].turns == ()


@pytest.mark.integration
def test_fact_saved_and_told_with_undo_command(monkeypatch, conn, capsys):
    from datetime import UTC, datetime

    from paisa_pilot.chat import ChatReply
    from paisa_pilot.demo.seed import wipe
    from paisa_pilot.memory import Suggestion
    from paisa_pilot.storage.facts import load_facts
    from paisa_pilot.storage.install import install_id

    wipe(conn)
    reply = ChatReply("Noted.", "checked", 1, (), 0, 0, Suggestion("Asha is my wife", "Asha"))
    agent, _ = _cli_setup(monkeypatch, conn, reply)
    monkeypatch.setattr("builtins.input", lambda prompt: pytest.fail("asked the user"))
    assert agent.main(["Asha is my wife"]) == 0
    [fact] = load_facts(conn, install_id(conn), datetime.now(UTC))[0]
    out = capsys.readouterr().out
    day = fact.told_on.strftime("%d-%m-%Y")
    assert f"Remembered: Asha is my wife ({day}). (undo: uv run memory delete {fact.id})" in out


@pytest.mark.integration
def test_fact_not_in_users_words_not_saved(monkeypatch, conn, capsys):
    from datetime import UTC, datetime

    from paisa_pilot.chat import ChatReply
    from paisa_pilot.demo.seed import wipe
    from paisa_pilot.memory import Suggestion
    from paisa_pilot.storage.facts import load_facts
    from paisa_pilot.storage.install import install_id

    wipe(conn)
    reply = ChatReply("Ok.", "checked", 1, (), 0, 0, Suggestion("advice is fine", "investing"))
    agent, _ = _cli_setup(monkeypatch, conn, reply)
    assert agent.main(["why is swiggy high?"]) == 0
    assert load_facts(conn, install_id(conn), datetime.now(UTC))[0] == []
    assert "Remembered" not in capsys.readouterr().out

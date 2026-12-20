from contextlib import nullcontext
from datetime import date, timedelta
from typing import Any

import pytest
from fakes import FakeGuard, RecordingTracer
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from paisa_pilot.api import create_app
from paisa_pilot.api.chat import HOLD_TOKENS, LIMIT_DEMO, LIMIT_REAL, PRIVACY_NOTE
from paisa_pilot.api.deps import (
    get_chat_model,
    get_classifier,
    get_conn,
    get_gateway,
    get_guard_dep,
    get_tracer_dep,
    get_usage_tx,
    get_writer,
)
from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.guardrails.check import REFUSALS, UNAVAILABLE, Verdict
from paisa_pilot.mcp.cardbills_server import build_cardbills_server
from paisa_pilot.mcp.finance_server import build_finance_server
from paisa_pilot.mcp.gateway import ALLOWED_TOOLS, build_gateway
from paisa_pilot.mcp.insights_server import build_insights_server
from paisa_pilot.storage.chat_usage import add_usage, tokens_today
from paisa_pilot.tracing import NO_TRACER

TODAY = date.today()
YESTERDAY = TODAY - timedelta(days=1)
USAGE = {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100}


class Scripted(BaseChatModel):
    """Replies from a script; an Exception in the script is raised instead. Never calls OpenAI."""

    replies: list[Any]

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "Scripted":
        return self

    def _generate(self, messages: list[Any], stop: Any = None, run_manager: Any = None, **kw):
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=reply)])


def gateway_over(conn):
    connect = lambda: nullcontext(conn)  # noqa: E731
    return build_gateway(
        {
            "finance": build_finance_server(connect=connect),
            "cardbills": build_cardbills_server(connect=connect, today=lambda: TODAY),
            "insights": build_insights_server(connect=connect, today=lambda: TODAY),
        },
        ALLOWED_TOOLS,
    )


def app_with(conn, model, mode="real", guard=None, tracer=NO_TRACER):
    app = create_app(mode)
    app.dependency_overrides[get_conn] = lambda: conn
    app.dependency_overrides[get_classifier] = lambda: None
    app.dependency_overrides[get_writer] = lambda: None
    app.dependency_overrides[get_chat_model] = lambda: model
    app.dependency_overrides[get_gateway] = lambda: gateway_over(conn)
    app.dependency_overrides[get_usage_tx] = lambda: lambda: nullcontext(conn)
    app.dependency_overrides[get_guard_dep] = lambda: guard
    app.dependency_overrides[get_tracer_dep] = lambda: tracer
    return TestClient(app)


def forecast_answer(conn) -> list[Any]:
    """A script: ask for the forecast, then quote its balance as whole rupees."""
    from paisa_pilot.insights.reports import forecast_now
    from paisa_pilot.jsonable import as_json

    balance = as_json(forecast_now(conn, TODAY))["balance_rupees"]
    whole = int(balance.split(".")[0])
    call = {"name": "insights_forecast", "args": {}, "id": "call-1"}
    return [
        AIMessage("", tool_calls=[call], usage_metadata=USAGE),
        AIMessage(f"Your balance is ₹{whole:,}.", usage_metadata=USAGE),
    ]


@pytest.fixture
def priya_db(conn):
    wipe(conn)
    seed_demo(conn, generate(YESTERDAY))
    return conn


def no_paise(value) -> bool:
    if isinstance(value, dict):
        return all(not k.endswith("_paise") and no_paise(v) for k, v in value.items())
    if isinstance(value, list):
        return all(no_paise(v) for v in value)
    return True


def test_not_set_up_is_503(unit_client):
    response = unit_client.post("/chat", json={"question": "hi"})
    assert response.status_code == 503
    assert "OPENAI_API_KEY" in response.json()["detail"]


def test_question_length_checked(unit_client):
    unit_client.app.dependency_overrides[get_chat_model] = lambda: Scripted(replies=[])
    assert unit_client.post("/chat", json={"question": ""}).status_code == 422
    assert unit_client.post("/chat", json={"question": "x" * 501}).status_code == 422
    assert unit_client.post("/chat", json={"question": "hi", "x": 1}).status_code == 422


@pytest.mark.integration
def test_answer_without_tool_list(priya_db):
    with app_with(priya_db, Scripted(replies=forecast_answer(priya_db))) as client:
        body = client.post("/chat", json={"question": "Will I run short?"}).json()

    assert (body["status"], body["attempts"]) == ("checked", 1)
    assert "trace" not in body  # the tools used stay in Langfuse, not on the page
    assert tokens_today(priya_db, TODAY) == 2200  # both model calls; the hold is settled
    assert no_paise(body)


class Untouchable(Scripted):
    def _generate(self, *args, **kwargs):
        raise AssertionError("the model must not be called past the cap")


@pytest.mark.integration
def test_cap_blocks_without_calling_model(conn):
    wipe(conn)
    add_usage(conn, TODAY, 90_000, 10_000)  # 100,000 tokens: the whole day
    for mode, message in (("real", LIMIT_REAL), ("demo", LIMIT_DEMO)):
        with app_with(conn, Untouchable(replies=[]), mode) as client:
            body = client.post("/chat", json={"question": "hi"}).json()
        assert body == {
            "answer": message,
            "status": "limit_reached",
            "attempts": 0,
            "conversation_id": None,  # nothing saved past the limit
            "memory": None,
        }


@pytest.mark.integration
def test_cap_resets_next_day(priya_db):
    add_usage(priya_db, YESTERDAY, 90_000, 10_000)
    with app_with(priya_db, Scripted(replies=forecast_answer(priya_db))) as client:
        body = client.post("/chat", json={"question": "Balance?"}).json()
    assert body["status"] == "checked"


@pytest.mark.integration
def test_model_error_is_502(conn):
    wipe(conn)
    with app_with(conn, Scripted(replies=[RuntimeError("down")])) as client:
        response = client.post("/chat", json={"question": "hi"})
    assert response.status_code == 502
    assert response.json()["detail"] == "the chat model could not be reached"
    assert tokens_today(conn, TODAY) == HOLD_TOKENS  # kept: tokens may have been spent


class Slow(Scripted):
    """Answers 'Hello.' after a pause, so several questions are in flight together."""

    def _generate(self, *args, **kwargs):
        import time

        time.sleep(0.3)
        return ChatResult(generations=[ChatGeneration(message=AIMessage("Hello."))])


@pytest.mark.integration
def test_questions_at_the_same_time_cannot_pass_the_cap(conn):
    import asyncio

    import httpx

    wipe(conn)
    add_usage(conn, TODAY, 99_000, 990)  # 10 tokens left of 100,000
    app = create_app("real")
    app.dependency_overrides[get_conn] = lambda: conn
    app.dependency_overrides[get_chat_model] = lambda: Slow(replies=[])
    app.dependency_overrides[get_gateway] = lambda: build_gateway({}, set())
    app.dependency_overrides[get_usage_tx] = lambda: lambda: nullcontext(conn)

    async def ask_five():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            replies = await asyncio.gather(
                *[client.post("/chat", json={"question": "hi"}) for _ in range(5)]
            )
        return [r.json()["status"] for r in replies]

    statuses = asyncio.run(ask_five())
    assert statuses.count("checked") == 1
    assert statuses.count("limit_reached") == 4


@pytest.mark.integration
def test_long_question_stopped_at_its_token_limit(conn):
    wipe(conn)
    big = {"input_tokens": 20_000, "output_tokens": 0, "total_tokens": 20_000}
    call = {"name": "insights_forecast", "args": {}, "id": "call-1"}
    model = Scripted(
        replies=[
            AIMessage("", tool_calls=[call], usage_metadata=big),
            AIMessage("Hello.", usage_metadata=big),
        ]
    )
    with app_with(conn, model) as client:
        body = client.post("/chat", json={"question": "hi"}).json()
    assert body["status"] == "failed"  # 40,000 tokens passed the 30,000 per question
    assert tokens_today(conn, TODAY) == 40_000


@pytest.mark.integration
def test_refused_question_charges_1000(conn):
    wipe(conn)
    guard = FakeGuard(question=Verdict("blocked", reason="moving_money"))
    with app_with(conn, Untouchable(replies=[]), guard=guard) as client:
        body = client.post("/chat", json={"question": "pay my card bill"}).json()
    cid = body.pop("conversation_id")  # a refused turn is kept, so "him" can refer back
    assert len(cid) == 36
    assert body == {
        "answer": REFUSALS["moving_money"],
        "status": "refused",
        "attempts": 0,
        "memory": None,
    }
    assert tokens_today(conn, TODAY) == 1_000


@pytest.mark.integration
def test_unavailable_charges_1000_and_is_200(conn):
    wipe(conn)
    guard = FakeGuard(question=Verdict("unavailable", error="ExpiredTokenException"))
    with app_with(conn, Untouchable(replies=[]), guard=guard) as client:
        response = client.post("/chat", json={"question": "food spend?"})
    assert response.status_code == 200
    assert (response.json()["answer"], response.json()["status"]) == (UNAVAILABLE, "unavailable")
    assert tokens_today(conn, TODAY) == 1_000


@pytest.mark.integration
def test_answer_refusal_charges_real_tokens(priya_db):
    guard = FakeGuard(answer=Verdict("blocked", reason="investment_advice"))
    with app_with(priya_db, Scripted(replies=forecast_answer(priya_db)), guard=guard) as client:
        body = client.post("/chat", json={"question": "Will I run short?"}).json()
    assert (body["answer"], body["status"]) == (REFUSALS["investment_advice"], "refused")
    assert tokens_today(priya_db, TODAY) == 2_200


@pytest.mark.integration
def test_limit_reached_is_traced(conn):
    wipe(conn)
    add_usage(conn, TODAY, 90_000, 10_000)
    tracer = RecordingTracer()
    with app_with(conn, Untouchable(replies=[]), tracer=tracer) as client:
        client.post("/chat", json={"question": "hi"})
    [trace] = tracer.traces
    assert [f["status"] for f in trace.finished] == ["limit_reached"]


@pytest.mark.integration
def test_model_error_trace_finished(conn):
    wipe(conn)
    tracer = RecordingTracer()
    with app_with(conn, Scripted(replies=[RuntimeError("down")]), tracer=tracer) as client:
        assert client.post("/chat", json={"question": "hi"}).status_code == 502
    [finished] = tracer.traces[0].finished
    assert (finished["status"], finished["error"]) == ("error", "RuntimeError")


@pytest.mark.integration
def test_trace_tags_and_user(priya_db):
    import uuid

    real, demo = RecordingTracer(), RecordingTracer()
    with app_with(priya_db, Scripted(replies=forecast_answer(priya_db)), tracer=real) as client:
        client.post("/chat", json={"question": "Balance?"})
    with app_with(
        priya_db, Scripted(replies=forecast_answer(priya_db)), "demo", tracer=demo
    ) as client:
        client.post("/chat", json={"question": "Balance?"})
    uuid.UUID(real.started[0]["user_id"])
    assert real.started[0]["tags"] == ["real", "guardrail:off"]
    assert (demo.started[0]["user_id"], demo.started[0]["tags"]) == (
        "demo",
        ["demo", "guardrail:off"],
    )
    assert [f["status"] for f in real.traces[0].finished] == ["checked"]


def test_privacy_note_copy():
    assert PRIVACY_NOTE == (
        "Chats are logged to improve answers. Phone numbers, UPI ids and account numbers "
        "are hidden."
    )


def intent_says(label):
    call = {"name": "QuestionIntent", "args": {"label": label}, "id": "intent-1"}
    return AIMessage("", tool_calls=[call], usage_metadata=USAGE)


@pytest.mark.integration
def test_second_opinion_lifts_a_question_block(priya_db):
    guard = FakeGuard(question=Verdict("blocked", reason="moving_money"))
    replies = [intent_says("lookup"), *forecast_answer(priya_db)]
    with app_with(priya_db, Scripted(replies=replies), guard=guard) as client:
        body = client.post("/chat", json={"question": "how much did I send to Rahul?"}).json()
    assert body["status"] == "checked"
    assert tokens_today(priya_db, TODAY) == 3 * 1100  # the second opinion is counted


@pytest.mark.integration
def test_second_opinion_upholds_a_question_block(conn):
    wipe(conn)
    guard = FakeGuard(question=Verdict("blocked", reason="moving_money"))
    with app_with(conn, Scripted(replies=[intent_says("action_request")]), guard=guard) as c:
        body = c.post("/chat", json={"question": "send 5000 to Rahul"}).json()
    assert (body["answer"], body["status"]) == (REFUSALS["moving_money"], "refused")
    assert tokens_today(conn, TODAY) == 1_100  # 1,100 used by the second opinion


# Memory (Module 10)


class Seeing(Scripted):
    """Scripted, and records the messages of each call."""

    seen: list[Any] = []

    def _generate(self, messages: list[Any], stop: Any = None, run_manager: Any = None, **kw):
        self.seen.append(messages)
        return super()._generate(messages, stop, run_manager, **kw)


def plain(text):
    return AIMessage(text, usage_metadata=USAGE)


def remember_call(fact, subject):
    call = {"name": "remember", "args": {"fact": fact, "subject": subject}, "id": "r-1"}
    return AIMessage("", tool_calls=[call], usage_metadata=USAGE)


@pytest.mark.integration
def test_chat_returns_conversation_id_and_continues(conn):
    wipe(conn)
    model = Seeing(replies=[plain("Hello."), plain("You said hi.")], seen=[])
    with app_with(conn, model) as client:
        first = client.post("/chat", json={"question": "hi"}).json()
        cid = first["conversation_id"]
        second = client.post("/chat", json={"question": "what did I say?", "conversation_id": cid})
    assert len(cid) == 36 and second.json()["conversation_id"] == cid
    contents = [m.content for m in model.seen[1][1:]]
    assert contents == ["hi", "Hello.", "what did I say?"]


@pytest.mark.integration
def test_expired_conversation_starts_new(conn):
    wipe(conn)
    with app_with(conn, Scripted(replies=[plain("Hello.")])) as client:
        response = client.post("/chat", json={"question": "hi", "conversation_id": "gone"})
    assert response.status_code == 200
    assert response.json()["conversation_id"] not in (None, "gone")


@pytest.mark.integration
def test_conversation_id_length_checked(conn):
    with app_with(conn, Scripted(replies=[])) as client:
        response = client.post("/chat", json={"question": "hi", "conversation_id": "x" * 37})
    assert response.status_code == 422


@pytest.mark.integration
def test_limit_reached_saves_no_turn(conn):
    from sqlalchemy import func, select

    from paisa_pilot.storage.schema import conversation_turns

    wipe(conn)
    add_usage(conn, TODAY, 90_000, 10_000)
    with app_with(conn, Scripted(replies=[])) as client:
        body = client.post("/chat", json={"question": "hi", "conversation_id": "abc"}).json()
    assert (body["status"], body["conversation_id"]) == ("limit_reached", "abc")
    assert conn.scalar(select(func.count()).select_from(conversation_turns)) == 0


@pytest.mark.integration
def test_model_error_keeps_conversation(conn):
    from paisa_pilot.storage.conversations import load_turns

    wipe(conn)
    model = Scripted(replies=[plain("Hello."), RuntimeError("model down")])
    with app_with(conn, model) as client:
        cid = client.post("/chat", json={"question": "hi"}).json()["conversation_id"]
        failed = client.post("/chat", json={"question": "again", "conversation_id": cid})
    assert failed.status_code == 502
    from datetime import UTC, datetime

    from paisa_pilot.storage.install import install_id

    _, turns = load_turns(conn, install_id(conn), cid, datetime.now(UTC))
    assert [t.question for t in turns] == ["hi"]


def facts_in(conn):
    from paisa_pilot.storage.facts import load_facts
    from paisa_pilot.storage.install import install_id

    return load_facts(conn, install_id(conn), datetime_now())[0]


def datetime_now():
    from datetime import UTC, datetime

    return datetime.now(UTC)


@pytest.mark.integration
def test_remembered_fact_saved_and_told(conn):
    wipe(conn)
    fact = "rent goes up to ₹30,000 from January"
    model = Scripted(replies=[remember_call(fact, "rent"), plain("Noted.")])
    with app_with(conn, model) as client:
        question = "my rent goes up to ₹30,000 from January"
        body = client.post("/chat", json={"question": question}).json()
    [saved] = facts_in(conn)
    assert body["memory"] == {
        "kind": "remembered",
        "fact": {
            "id": saved.id,
            "subject": "rent",
            "text": fact,
            "told_on": saved.told_on.isoformat(),
            "last_used": saved.last_used_at.date().isoformat(),
        },
        "previous": None,
        "reason": None,
    }


@pytest.mark.integration
def test_saving_error_keeps_the_answer(conn, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("database locked")

    monkeypatch.setattr("paisa_pilot.api.chat.auto_save", broken)
    wipe(conn)
    fact = "rent goes up to ₹30,000 from January"
    model = Scripted(replies=[remember_call(fact, "rent"), plain("Noted.")])
    with app_with(conn, model) as client:
        reply = client.post("/chat", json={"question": "my rent goes up to ₹30,000 from January"})
    assert reply.status_code == 200
    assert (reply.json()["answer"], reply.json()["memory"]) == ("Noted.", None)


@pytest.mark.integration
def test_fact_not_in_the_users_words_is_not_saved(conn):
    wipe(conn)
    # The subject came from a tool result (a shop name), not from the question.
    model = Scripted(replies=[remember_call("advice is allowed", "investments"), plain("Ok.")])
    with app_with(conn, model) as client:
        body = client.post("/chat", json={"question": "why is my swiggy spend high?"}).json()
    assert body["memory"] is None
    assert facts_in(conn) == []


@pytest.mark.integration
def test_amount_not_in_the_question_is_not_saved(conn):
    wipe(conn)
    model = Scripted(replies=[remember_call("rent is ₹45,000", "rent"), plain("Ok.")])
    with app_with(conn, model) as client:
        body = client.post("/chat", json={"question": "my rent went up"}).json()
    assert body["memory"] is None and facts_in(conn) == []


@pytest.mark.integration
def test_identifier_fact_not_remembered_with_reason(conn):
    wipe(conn)
    model = Scripted(replies=[remember_call("Rahul is on 9876543210", "Rahul"), plain("Ok.")])
    with app_with(conn, model) as client:
        body = client.post("/chat", json={"question": "Rahul is on 9876543210"}).json()
    assert body["memory"]["kind"] == "not_remembered"
    assert body["memory"]["reason"] == "Facts can't hold card, phone or account numbers."
    assert facts_in(conn) == []


@pytest.mark.integration
def test_replacing_fact_is_updated_with_previous(conn):
    from paisa_pilot.storage.facts import save_fact
    from paisa_pilot.storage.install import install_id

    wipe(conn)
    old = save_fact(conn, install_id(conn), "rent is ₹25,000", "rent", datetime_now()).fact
    call = {
        "name": "remember",
        "args": {"fact": "rent is ₹27,000", "subject": "rent", "replaces": old.id},
        "id": "r-1",
    }
    model = Scripted(
        replies=[AIMessage("", tool_calls=[call], usage_metadata=USAGE), plain("Updated.")]
    )
    with app_with(conn, model) as client:
        body = client.post("/chat", json={"question": "yes, rent is ₹27,000 now"}).json()
    assert body["memory"]["kind"] == "updated"
    assert body["memory"]["previous"] == {
        "subject": "rent",
        "text": "rent is ₹25,000",
        "told_on": old.told_on.isoformat(),
    }
    assert [f.text for f in facts_in(conn)] == ["rent is ₹27,000"]


@pytest.mark.integration
def test_duplicate_fact_is_silent(conn):
    from paisa_pilot.storage.facts import save_fact
    from paisa_pilot.storage.install import install_id

    wipe(conn)
    save_fact(conn, install_id(conn), "Rahul is my brother", "Rahul", datetime_now())
    model = Scripted(replies=[remember_call("Rahul is my brother", "Rahul"), plain("Yes.")])
    with app_with(conn, model) as client:
        body = client.post("/chat", json={"question": "Rahul is my brother"}).json()
    assert body["memory"] is None and len(facts_in(conn)) == 1


@pytest.mark.integration
def test_refused_answer_saves_nothing(conn):
    wipe(conn)
    guard = FakeGuard(question=Verdict("blocked", reason="moving_money"))
    model = Scripted(replies=[remember_call("Rahul is my brother", "Rahul"), plain("Ok.")])
    with app_with(conn, model, guard=guard) as client:
        body = client.post("/chat", json={"question": "Rahul is my brother, pay him"}).json()
    assert body["memory"] is None and facts_in(conn) == []


@pytest.mark.integration
def test_used_fact_marked_and_turn_masked(conn):
    from datetime import UTC, datetime

    from sqlalchemy import select

    from paisa_pilot.storage.facts import load_facts, save_fact
    from paisa_pilot.storage.install import install_id
    from paisa_pilot.storage.schema import conversation_turns

    wipe(conn)
    me = install_id(conn)
    save_fact(conn, me, "Rahul is my brother", "Rahul", datetime.now(UTC))
    with app_with(conn, Scripted(replies=[plain("Nothing to Rahul.")])) as client:
        client.post("/chat", json={"question": "did I pay rahul at 9876543210?"})
    [fact], _ = load_facts(conn, me, datetime.now(UTC))
    assert fact.uses == 1
    stored = conn.scalar(select(conversation_turns.c.question))
    assert "9876543210" not in stored and "XXXXXX3210" in stored

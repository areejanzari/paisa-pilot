from contextlib import nullcontext
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from paisa_pilot.api import create_app
from paisa_pilot.api.chat import HOLD_TOKENS, LIMIT_DEMO, LIMIT_REAL
from paisa_pilot.api.deps import (
    get_chat_model,
    get_classifier,
    get_conn,
    get_gateway,
    get_usage_tx,
    get_writer,
)
from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.mcp.cardbills_server import build_cardbills_server
from paisa_pilot.mcp.finance_server import build_finance_server
from paisa_pilot.mcp.gateway import ALLOWED_TOOLS, build_gateway
from paisa_pilot.mcp.insights_server import build_insights_server
from paisa_pilot.storage.chat_usage import add_usage, tokens_today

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


def app_with(conn, model, mode="real"):
    app = create_app(mode)
    app.dependency_overrides[get_conn] = lambda: conn
    app.dependency_overrides[get_classifier] = lambda: None
    app.dependency_overrides[get_writer] = lambda: None
    app.dependency_overrides[get_chat_model] = lambda: model
    app.dependency_overrides[get_gateway] = lambda: gateway_over(conn)
    app.dependency_overrides[get_usage_tx] = lambda: lambda: nullcontext(conn)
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
def test_answer_with_trace(priya_db):
    with app_with(priya_db, Scripted(replies=forecast_answer(priya_db))) as client:
        body = client.post("/chat", json={"question": "Will I run short?"}).json()

    assert (body["status"], body["attempts"]) == ("checked", 1)
    [item] = body["trace"]
    assert item["tool"] == "insights_forecast" and isinstance(item["preview"], str)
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
        assert body == {"answer": message, "status": "limit_reached", "attempts": 0, "trace": []}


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

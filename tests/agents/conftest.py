"""A scripted stand-in model and gateways over the test connection, for chat tests.

Nothing here calls OpenAI.
"""

from contextlib import nullcontext
from datetime import date
from typing import Any

import pytest
from fastmcp import FastMCP
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from paisa_pilot.mcp.cardbills_server import build_cardbills_server
from paisa_pilot.mcp.finance_server import build_finance_server
from paisa_pilot.mcp.gateway import ALLOWED_TOOLS, build_gateway
from paisa_pilot.mcp.insights_server import build_insights_server


class Scripted(BaseChatModel):
    """Replies from a script and records what it was sent."""

    replies: list[AIMessage]
    seen: list[list[Any]] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "Scripted":
        return self

    def _generate(
        self, messages: list[Any], stop: Any = None, run_manager: Any = None, **kwargs: Any
    ) -> ChatResult:
        self.seen.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=reply)])


def _calls(name: str, usage: dict | None = None, **arguments: Any) -> AIMessage:
    return AIMessage(
        "",
        tool_calls=[{"name": name, "args": arguments, "id": f"call-{name}-{id(arguments)}"}],
        usage_metadata=usage,
    )


@pytest.fixture
def scripted():
    """scripted(reply, ...) -> a stand-in model that gives these replies in order."""
    return lambda *replies: Scripted(replies=list(replies), seen=[])


@pytest.fixture
def calls():
    """calls(tool_name, usage=None, **arguments) -> an AIMessage asking for one tool call."""
    return _calls


def full_gateway(conn, today: date) -> FastMCP:
    """Every real server, all reading the test connection."""
    connect = lambda: nullcontext(conn)  # noqa: E731
    return build_gateway(
        {
            "finance": build_finance_server(connect=connect),
            "cardbills": build_cardbills_server(connect=connect, today=lambda: today),
            "insights": build_insights_server(connect=connect, today=lambda: today),
        },
        ALLOWED_TOOLS,
    )


def fixed_gateway() -> FastMCP:
    """A stand-in server with one tool giving fixed figures, for calculator tests."""
    server = FastMCP("demo")

    @server.tool
    def fixed_spend() -> dict[str, str]:
        return {"food_rupees": "6800.00", "groceries_rupees": "5100.00"}

    return build_gateway({"demo": server}, {"demo_fixed_spend"})


@pytest.fixture
def gateways():
    """(full_gateway(conn, today), fixed_gateway())."""
    return full_gateway, fixed_gateway

from contextlib import nullcontext
from datetime import date
from typing import Any

import pytest
from fastmcp import Client
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from sqlalchemy import update

from paisa_pilot.agent import INSTRUCTIONS, ask, gateway_tools
from paisa_pilot.mcp.finance_server import build_finance_server
from paisa_pilot.mcp.gateway import ALLOWED_TOOLS, build_gateway
from paisa_pilot.mcp.gateway import gateway as real_gateway
from paisa_pilot.parsers.bank.models import Direction, StatementSummary, Transaction
from paisa_pilot.parsers.bank.statement import StatementResult, Status
from paisa_pilot.storage.repository import save_statement
from paisa_pilot.storage.schema import transactions

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


class ScriptedModel(BaseChatModel):
    """Stands in for the real model: replies from a script and records what it was sent.

    Never calls OpenAI, so these tests run anywhere.
    """

    replies: list[AIMessage]
    seen: list[list[Any]] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedModel":
        return self

    def _generate(
        self, messages: list[Any], stop: Any = None, run_manager: Any = None, **kwargs: Any
    ) -> ChatResult:
        self.seen.append(messages)
        return ChatResult(generations=[ChatGeneration(message=self.replies.pop(0))])


def calls(name: str, **arguments: Any) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": arguments, "id": f"call-{name}"}])


def gateway_over(conn):
    finance = build_finance_server(connect=lambda: nullcontext(conn))
    return build_gateway({"finance": finance}, ALLOWED_TOOLS)


def store_food(conn) -> None:
    """Two invented food payments in a month long ago, so no real data falls in range."""
    rows = [
        Transaction(
            txn_date=date(2001, 1, day),
            narration="UPI/TEA",
            direction=Direction.DEBIT,
            amount_paise=paise,
            balance_paise=None,
        )
        for day, paise in ((3, 10_050), (4, 20_025))
    ]
    result = StatementResult(status=Status.VERIFIED, transactions=rows, summary=StatementSummary())
    save_statement(conn, "test-agent", "a1" * 32, result)
    conn.execute(
        update(transactions)
        .where(transactions.c.account == "test-agent")
        .values(category="food", category_source="llm")
    )


async def test_the_agent_gets_exactly_the_gateways_allowed_tools():
    async with Client(real_gateway) as client:
        tools = gateway_tools(client, await client.list_tools())

    assert {tool.name for tool in tools} == ALLOWED_TOOLS


async def test_todays_date_is_in_the_instructions():
    model = ScriptedModel(replies=[AIMessage("Hello.")], seen=[])
    gateway = build_gateway({"finance": build_finance_server()}, ALLOWED_TOOLS)

    await ask("hi", model, gateway, today=date(2026, 12, 10))

    system = model.seen[0][0]
    assert "Today is 2026-12-10" in system.content
    assert system.content == INSTRUCTIONS.format(today="2026-12-10")


def test_instructions_explain_masking_and_remembered_amounts():
    assert "hidden for privacy" in INSTRUCTIONS
    assert "separated by commas" in INSTRUCTIONS
    assert "you told me on" in INSTRUCTIONS
    assert INSTRUCTIONS.rstrip().endswith("Today is {today}.")


async def test_an_answer_in_content_blocks_comes_out_as_plain_text():
    # Some models reply with a list of blocks (text plus metadata) instead of a string.
    blocks = [{"type": "text", "text": "Hello.", "annotations": [], "id": "msg-1"}]
    model = ScriptedModel(replies=[AIMessage(content=blocks)], seen=[])
    gateway = build_gateway({"finance": build_finance_server()}, ALLOWED_TOOLS)

    answer = await ask("hi", model, gateway)

    assert answer.text == "Hello."


@pytest.mark.integration
async def test_the_answer_is_built_from_the_tools_exact_total(conn):
    store_food(conn)
    model = ScriptedModel(
        replies=[
            calls("finance_totals_by_category", start="2001-01-01", end="2001-01-31"),
            AIMessage("You spent ₹300.75 on food in January 2001."),
        ],
        seen=[],
    )

    answer = await ask("How much on food in January 2001?", model, gateway_over(conn))

    # The second model call was given the gateway's result, with the exact total in it.
    tool_result = next(m for m in model.seen[1] if isinstance(m, ToolMessage))
    assert '"total_rupees": "300.75"' in tool_result.content
    assert answer.tool_calls == [
        ("finance_totals_by_category", {"start": "2001-01-01", "end": "2001-01-31"})
    ]
    assert answer.text == "You spent ₹300.75 on food in January 2001."


@pytest.mark.integration
async def test_a_tool_error_goes_back_to_the_model_instead_of_crashing(conn):
    model = ScriptedModel(
        replies=[
            calls("finance_totals_by_category", start="2001-01-31", end="2001-01-01"),
            AIMessage("Those dates were the wrong way round."),
        ],
        seen=[],
    )

    answer = await ask("Spending?", model, gateway_over(conn))

    tool_result = next(m for m in model.seen[1] if isinstance(m, ToolMessage))
    assert "start must be on or before end" in tool_result.content
    assert answer.text == "Those dates were the wrong way round."


def test_instructions_refuse_and_prefer_insights():
    for phrase in (
        "insights_",
        "₹",
        "lakh",
        "count",
        "calculator",
        "move, pay or cancel money yourself",
    ):
        assert phrase in INSTRUCTIONS, phrase


def test_instructions_check_stated_figures():
    assert "figure the user states" in INSTRUCTIONS


def test_instructions_keep_to_users_own_accounts():
    assert "only the user's own accounts" in INSTRUCTIONS


def test_instructions_allow_how_to():
    assert "how the user can" in INSTRUCTIONS


def test_instructions_end_with_today():
    # The date changes daily, so it stays last for the cached prompt prefix.
    assert INSTRUCTIONS.endswith("Today is {today}.")


def test_instructions_remember_only_after_the_lookup():
    assert "only after the lookup" in INSTRUCTIONS


def test_instructions_answer_what_people_owe_the_user():
    assert "what a person owes the user" in " ".join(INSTRUCTIONS.split())


def test_instructions_how_to_uses_no_outside_numbers():
    assert "no numbers that are not in a tool result" in " ".join(INSTRUCTIONS.split())


def test_instructions_never_mention_tools_to_the_user():
    assert "Never mention tools" in " ".join(INSTRUCTIONS.split())


def test_instructions_remember_a_figure_only_when_no_tool_has_it():
    text = " ".join(INSTRUCTIONS.split())
    assert "remember a figure only when no tool has it" in text
    assert "agrees with it or differs from it" in text
